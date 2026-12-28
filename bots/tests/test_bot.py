#!/usr/bin/env python3
"""Tests for the market-making bot.

Run from the repo root:
    python -m unittest discover -s bots/tests -v

Parts:
  1. unit tests for Maker (the strategy, no sockets, fully deterministic);
  2. full sessions: the simulator in bots/tests/simulator.py plays a market
     on localhost and the bot runs as a separate process;
  3. integration: the bot plays through a bridge that forwards every order
     to our real exchange (exchange/main.py).

The simulator is our own test tool, not the organisers' simulator.
"""

import importlib.util
import json
import os
import queue
import random
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BOTS_DIR = os.path.dirname(HERE)
BOT_PATH = os.path.join(BOTS_DIR, "main.py")
REPO_ROOT = os.path.dirname(BOTS_DIR)
EXCHANGE_DIR = os.path.join(REPO_ROOT, "exchange")

sys.path.insert(0, HERE)
from simulator import SessionConfig, SimSession  # noqa: E402


def load_bot_module():
    spec = importlib.util.spec_from_file_location("bot_main", BOT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BOT = load_bot_module()


# ===========================================================================
# Helpers
# ===========================================================================

def start_session(maker, tick=5, steps=100, max_inventory=100, max_msgs=5):
    maker.start_session({
        "type": "session_start", "session": "unit", "tick": tick,
        "steps": steps, "step_ms": 100, "max_inventory": max_inventory,
        "max_msgs_per_step": max_msgs,
    })


def send_book(maker, bids, asks, last_trade=None):
    maker.on_book({"type": "book_update", "seq": 1, "bids": bids,
                   "asks": asks, "last_trade": last_trade})


def send_step(maker, n, inventory=0, cash=0):
    return maker.on_step({"type": "step", "n": n, "t_ms": n * 100,
                          "inventory": inventory, "cash": cash})


def orders_only(replies):
    return [m for m in replies if m["type"] in ("new_order", "cancel")]


class FakeExchange:
    """Answers the bot's messages like a server so state stays consistent."""

    def __init__(self, maker):
        self.maker = maker
        self.next_oid = 500
        self.live_cids = {}
        self.cancelled = []
        self.client_ids = []

    def apply(self, replies):
        for msg in replies:
            kind = msg["type"]
            if kind == "new_order":
                self.next_oid += 1
                self.live_cids[msg["client_id"]] = self.next_oid
                self.client_ids.append(msg["client_id"])
                self.maker.on_ack({"type": "ack", "for": "new_order",
                                   "client_id": msg["client_id"],
                                   "order_id": self.next_oid,
                                   "status": "accepted"})
            elif kind == "cancel":
                self.cancelled.append(msg["order_id"])
                self.maker.on_ack({"type": "ack", "for": "cancel",
                                   "order_id": msg["order_id"],
                                   "status": "cancelled", "remaining": 1})


def check_bot_message(test, msg, tick):
    """Contract checks for one message the bot sends."""
    kind = msg.get("type")
    if kind == "new_order":
        test.assertEqual(set(msg) - {"type", "client_id", "side", "price",
                                     "qty", "order_type"}, set())
        cid = msg.get("client_id")
        test.assertIsInstance(cid, str)
        test.assertTrue(1 <= len(cid) <= 32)
        test.assertIn(msg.get("side"), ("buy", "sell"))
        test.assertIsInstance(msg.get("qty"), int)
        test.assertGreaterEqual(msg["qty"], 1)
        test.assertIsInstance(msg.get("price"), int)
        test.assertGreaterEqual(msg["price"], tick)
        test.assertEqual(msg["price"] % tick, 0)
    elif kind == "cancel":
        test.assertEqual(set(msg), {"type", "order_id"})
        test.assertIsInstance(msg.get("order_id"), int)
    elif kind == "end_step":
        test.assertEqual(set(msg), {"type", "n"})
        test.assertIsInstance(msg.get("n"), int)
    else:
        test.fail("unknown message type sent by bot: %r" % (msg,))


def run_bot_session(cfg):
    """Run one full session: SimSession server + bot subprocess."""
    session = SimSession(cfg)
    session.start()
    proc = subprocess.Popen(
        [sys.executable, BOT_PATH, "--host", "127.0.0.1", "--port", str(session.port)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    session.join(timeout=cfg.timeout + 15)
    try:
        out, err = proc.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
    result = session.result_data
    if result is None:
        raise AssertionError("simulator failed: %s / bot stderr: %s"
                             % (session.error, err.decode()[-400:]))
    result["bot_exit"] = proc.returncode
    result["bot_stdout"] = out.decode()
    result["bot_stderr"] = err.decode()
    return result


# ===========================================================================
# 1. Unit tests for the strategy
# ===========================================================================

class MakerUnitTests(unittest.TestCase):

    def test_session_limits_and_cap(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=1000, max_inventory=100, max_msgs=5)
        self.assertEqual(maker.tick, 5)
        self.assertEqual(maker.cap, 90)            # 10% kept free
        self.assertEqual(maker.flatten_steps, 5)   # 1000 // 200
        start_session(maker, tick=1, steps=100, max_inventory=10)
        self.assertEqual(maker.cap, 9)
        self.assertEqual(maker.flatten_steps, 3)   # minimum
        start_session(maker, tick=1, steps=100, max_inventory=1)
        self.assertEqual(maker.cap, 1)             # never zero
        start_session(maker, tick=7, steps=100, max_inventory=100)
        self.assertEqual(maker.tick, 1)            # bad tick falls back

    def test_first_quotes_improve_the_spread_and_follow_the_contract(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        replies = send_step(maker, 0)
        self.assertEqual(replies[-1], {"type": "end_step", "n": 0})
        orders = orders_only(replies)
        self.assertEqual(len(orders), 2)
        for msg in replies:
            check_bot_message(self, msg, 5)
        by_side = {m["side"]: m for m in orders}
        # fair = 10000, half-spread 1 tick -> bid 9995, ask 10005, size 90//20 = 4
        self.assertEqual(by_side["buy"]["price"], 9995)
        self.assertEqual(by_side["sell"]["price"], 10005)
        self.assertEqual(by_side["buy"]["qty"], 4)
        self.assertEqual(by_side["sell"]["qty"], 4)
        self.assertLess(by_side["buy"]["price"], by_side["sell"]["price"])

    def test_same_price_keeps_the_order_and_new_price_replaces_it(self):
        maker = BOT.Maker()
        server = FakeExchange(maker)
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        first = send_step(maker, 0)
        server.apply(first)
        self.assertEqual(len(maker.live), 2)
        # same book: nothing to send except end_step
        second = send_step(maker, 1)
        self.assertEqual(second, [{"type": "end_step", "n": 1}])
        # book moves up 2 ticks: both quotes must be cancelled and replaced
        send_book(maker, [[10000, 20]], [[10020, 20]])
        third = send_step(maker, 2)
        self.assertEqual(len(orders_only(third)), 4)  # 2 cancels + 2 new
        kinds = [m["type"] for m in orders_only(third)]
        self.assertEqual(kinds[:2], ["cancel", "cancel"])  # cancels go first
        for msg in third:
            check_bot_message(self, msg, 5)
        news = [m for m in orders_only(third) if m["type"] == "new_order"]
        self.assertEqual(len(news), 2)
        self.assertEqual(len({m["client_id"] for m in news}), 2)
        self.assertTrue(set(m["client_id"] for m in news).isdisjoint(server.client_ids))

    def test_message_budget_is_never_exceeded(self):
        for budget in (1, 2, 3, 5):
            maker = BOT.Maker()
            server = FakeExchange(maker)
            start_session(maker, tick=5, steps=200, max_inventory=100,
                          max_msgs=budget)
            rng = random.Random(budget)
            mid = 10000
            for n in range(60):
                mid += rng.choice((-5, 0, 5))
                send_book(maker, [[mid - 5, 30]], [[mid + 5, 30]])
                replies = send_step(maker, n, inventory=0)
                self.assertLessEqual(len(orders_only(replies)), budget)
                for msg in replies:
                    check_bot_message(self, msg, 5)
                server.apply(replies)
            self.assertEqual(len(server.client_ids), len(set(server.client_ids)))

    def test_room_stops_the_increasing_side(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        maker.observe()
        cap = maker.cap
        soft = max(maker.cap // BOT.QTY_DIVISOR,
                   int(round(cap * BOT.SOFT_UTIL)))
        # at the cap no bid is sent; above the soft cap no bid is sent either
        for inv in (soft, soft + 1, cap):
            maker.inv = inv
            bid, ask = maker.quote_targets()
            self.assertIsNone(bid, "bid sent with inventory %d" % inv)
            self.assertIsNotNone(ask)
        # at the short soft cap no ask is sent
        maker.inv = -soft
        bid, ask = maker.quote_targets()
        self.assertIsNotNone(bid)
        self.assertIsNone(ask)
        # a tiny position still quotes both sides
        maker.inv = 0
        bid, ask = maker.quote_targets()
        self.assertIsNotNone(bid)
        self.assertIsNotNone(ask)

    def test_open_orders_are_reserved_for_room(self):
        maker = BOT.Maker()
        server = FakeExchange(maker)
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        replies = send_step(maker, 0)
        server.apply(replies)
        maker.inv = 20
        bid, ask = maker.quote_targets()
        # soft room is 23; 20 held + 4 reserved by the live bid -> only 0 left
        self.assertIsNone(bid)
        self.assertIsNotNone(ask)

    def test_inventory_skew_moves_the_quotes(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        maker.inv = 0
        maker.observe()
        flat_bid, flat_ask = maker.quote_targets()
        maker.inv = 20          # long: quotes lean down
        long_bid, long_ask = maker.quote_targets()
        maker.inv = -20         # short: quotes lean up
        short_bid, short_ask = maker.quote_targets()
        self.assertLessEqual(long_ask[0], flat_ask[0])
        self.assertLessEqual(long_bid[0], flat_bid[0])
        self.assertGreaterEqual(short_bid[0], flat_bid[0])
        self.assertGreaterEqual(short_ask[0], flat_ask[0])
        self.assertLess(long_ask[0], flat_ask[0])
        self.assertGreater(short_bid[0], flat_bid[0])

    def test_heavy_inventory_crosses_the_touch_to_cut(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 30]], [[10010, 30]])
        maker.inv = 40          # well above REDUCE_UTIL * cap
        maker.observe()
        bid, ask = maker.quote_targets()
        self.assertIsNone(bid)              # no more buying
        self.assertEqual(ask[0], 9990)      # sell at the best bid (marketable)
        maker.inv = -40
        bid, ask = maker.quote_targets()
        self.assertIsNone(ask)
        self.assertEqual(bid[0], 10010)     # buy at the best ask (marketable)

    def test_volatility_widens_and_then_tightens_the_spread(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=500, max_inventory=100)
        mid = 10000
        send_book(maker, [[mid - 5, 20]], [[mid + 5, 20]])
        maker.observe()
        self.assertEqual(maker.half_spread_ticks(), 1)
        for _ in range(8):
            mid += 10
            send_book(maker, [[mid - 5, 20]], [[mid + 5, 20]])
            maker.observe()
        wide = maker.half_spread_ticks()
        self.assertGreater(wide, 1)
        for _ in range(200):
            send_book(maker, [[mid - 5, 20]], [[mid + 5, 20]])
            maker.observe()
        self.assertLess(maker.half_spread_ticks(), wide)
        self.assertEqual(maker.half_spread_ticks(), 1)

    def test_own_orders_are_removed_from_the_book_we_read(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        # our own bid 10000 qty 4 and ask 10005 qty 4 are inside the raw book
        maker.live[1] = {"side": "buy", "price": 10000, "qty": 4}
        maker.live[2] = {"side": "sell", "price": 10005, "qty": 4}
        send_book(maker, [[10000, 4], [9990, 20]], [[10005, 4], [10010, 20]])
        ext_b, ext_a = maker.external()
        self.assertEqual(ext_b, [[9990, 20]])
        self.assertEqual(ext_a, [[10010, 20]])
        maker.blind = True      # force a fresh observation
        maker.fair = None
        maker.observe()
        self.assertEqual(maker.fair, 10000.0)

    def test_ack_fill_cancel_bookkeeping(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        maker.pending["b1"] = {"side": "buy", "price": 9995, "qty": 4}
        maker.on_ack({"type": "ack", "for": "new_order", "client_id": "b1",
                      "order_id": 7, "status": "accepted"})
        self.assertNotIn("b1", maker.pending)
        self.assertEqual(maker.live[7]["qty"], 4)
        maker.on_fill({"type": "fill", "order_id": 7, "trade_id": 1,
                       "side": "buy", "price": 9995, "qty": 1, "remaining": 3})
        self.assertEqual(maker.live[7]["qty"], 3)
        maker.on_fill({"type": "fill", "order_id": 7, "trade_id": 2,
                       "side": "buy", "price": 9995, "qty": 3, "remaining": 0})
        self.assertNotIn(7, maker.live)
        # cancel of an order we still own
        maker.pending["b2"] = {"side": "sell", "price": 10005, "qty": 4}
        maker.on_ack({"type": "ack", "for": "new_order", "client_id": "b2",
                      "order_id": 8, "status": "accepted"})
        maker.cancelling.add(8)
        maker.on_ack({"type": "ack", "for": "cancel", "order_id": 8,
                      "status": "cancelled", "remaining": 4})
        self.assertNotIn(8, maker.live)
        self.assertNotIn(8, maker.cancelling)
        # rejected new order: the pending entry is dropped and nothing is live
        maker.pending["b3"] = {"side": "sell", "price": 10007, "qty": 4}
        maker.on_ack({"type": "ack", "for": "new_order", "client_id": "b3",
                      "status": "rejected", "reason": "off_tick"})
        self.assertEqual(maker.pending, {})
        self.assertEqual(maker.live, {})
        # messages about unknown orders never crash
        maker.on_fill({"type": "fill", "order_id": 999, "trade_id": 3,
                       "side": "buy", "price": 1, "qty": 1, "remaining": 0})
        maker.on_cancelled({"type": "cancelled", "order_id": 999,
                            "remaining": 1, "reason": "market_unfilled"})

    def test_blind_market_waits_then_probes_with_one_unit(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=200, max_inventory=100)
        send_book(maker, [], [])
        for n in range(BOT.BLIND_WAIT_STEPS - 1):
            self.assertEqual(orders_only(send_step(maker, n)), [])
        self.assertIsNone(maker.fair)
        replies = send_step(maker, BOT.BLIND_WAIT_STEPS - 1)
        self.assertTrue(maker.blind)
        self.assertEqual(maker.fair, float(BOT.BLIND_ANCHOR))
        orders = orders_only(replies)
        self.assertEqual(len(orders), 2)
        for msg in orders:
            check_bot_message(self, msg, 5)
            self.assertEqual(msg["qty"], 1)
        by_side = {m["side"]: m["price"] for m in orders}
        # 10000 +/- 4 ticks
        self.assertEqual(by_side["buy"], 10000 - 4 * 5)
        self.assertEqual(by_side["sell"], 10000 + 4 * 5)
        # a blind long position stops the bid but keeps the reducing ask
        bid, ask = maker.quote_targets()
        self.assertIsNotNone(bid)
        maker.inv = 1
        bid, ask = maker.quote_targets()
        self.assertIsNone(bid)
        self.assertIsNotNone(ask)
        self.assertEqual(ask[1], 1)
        maker.inv = 0
        # the first real book re-anchors the fair value at once
        send_book(maker, [[49995, 10]], [[50005, 10]])
        maker.observe()
        self.assertFalse(maker.blind)
        self.assertEqual(maker.fair, 50000.0)

    def test_flatten_non_crossing_limit_hits_the_touch(self):
        maker = BOT.Maker()
        server = FakeExchange(maker)
        start_session(maker, tick=5, steps=100, max_inventory=100,
                      max_msgs=5)
        self.assertEqual(maker.flatten_steps, 3)   # last steps: 97, 98, 99
        send_book(maker, [[9990, 30]], [[10010, 30]])
        server.apply(send_step(maker, 96, inventory=6))
        self.assertEqual(len(maker.live), 2)
        # step 97: inventory 6 > 0 -> sell 6 at the best bid 9990, no bid
        replies = send_step(maker, 97, inventory=6)
        for msg in replies:
            check_bot_message(self, msg, 5)
        orders = orders_only(replies)
        cancels = [m for m in orders if m["type"] == "cancel"]
        news = [m for m in orders if m["type"] == "new_order"]
        self.assertEqual(len(cancels), 2)
        self.assertEqual(len(news), 1)
        self.assertEqual(news[0]["side"], "sell")
        self.assertEqual(news[0]["price"], 9990)   # best external bid
        self.assertEqual(news[0]["qty"], 6)
        for oid in [m["order_id"] for m in cancels]:
            maker.on_ack({"type": "ack", "for": "cancel", "order_id": oid,
                          "status": "cancelled", "remaining": 1})
        server.apply(news)
        oid = server.live_cids[news[0]["client_id"]]
        # it fills at 9990 and inventory becomes 0; step 98 sends nothing new
        maker.on_fill({"type": "fill", "order_id": oid,
                       "trade_id": 9, "side": "sell", "price": 9990,
                       "qty": 6, "remaining": 0})
        self.assertNotIn(oid, maker.live)
        self.assertEqual(orders_only(send_step(maker, 98, inventory=0)), [])

    def test_flatten_cannot_trade_without_the_other_side(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [], [[10010, 30]])   # no bids to sell into
        server = FakeExchange(maker)
        server.apply(send_step(maker, 50, inventory=0))
        replies = send_step(maker, 98, inventory=5)
        for msg in orders_only(replies):
            check_bot_message(self, msg, 5)
        self.assertEqual([m for m in orders_only(replies)
                          if m["type"] == "new_order"], [])

    def test_malformed_inputs_are_ignored(self):
        maker = BOT.Maker()
        start_session(maker, tick=5, steps=100, max_inventory=100)
        send_book(maker, [[9990, 20]], [[10010, 20]])
        maker.on_book({"type": "book_update", "bids": "oops", "asks": None})
        maker.on_book({"type": "book_update", "bids": [[1]], "asks": []})
        self.assertEqual(maker.bids, [[9990, 20]])   # old book kept
        maker.on_ack({"type": "ack", "for": "new_order", "client_id": "zz",
                      "order_id": 1, "status": "accepted"})
        maker.on_fill({"type": "fill"})
        maker.on_cancelled({"type": "cancelled"})
        replies = send_step(maker, 0)
        self.assertEqual(replies[-1]["type"], "end_step")


# ===========================================================================
# 2. Full sessions against the local simulator
# ===========================================================================

class BotSessionTests(unittest.TestCase):

    def assert_clean(self, result, max_inventory=100):
        self.assertEqual(result["protocol_errors"], [])
        self.assertFalse(result["breached"])
        self.assertEqual(result["inventory"], 0)
        self.assertLessEqual(result["max_abs_inv"], max_inventory)
        self.assertEqual(result["bot_exit"], 0, result["bot_stderr"][-300:])

    def test_calm_makes_profit(self):
        for seed in (1, 2):
            r = run_bot_session(SessionConfig(seed=seed, mode="calm", steps=500))
            self.assert_clean(r)
            self.assertGreater(r["fills"], 0)
            self.assertGreater(r["pnl_rupees"], 0.0)

    def test_random_walk_makes_profit(self):
        for seed in (1, 2):
            r = run_bot_session(SessionConfig(seed=seed, mode="random", steps=500))
            self.assert_clean(r)
            self.assertGreater(r["pnl_rupees"], 0.0)

    def test_mean_reverting_market_makes_profit(self):
        r = run_bot_session(SessionConfig(seed=1, mode="revert", steps=500))
        self.assert_clean(r)
        self.assertGreater(r["pnl_rupees"], 0.0)

    def test_volatile_and_trending_sessions_stay_safe(self):
        for mode in ("volatile", "trend"):
            for seed in (1, 2):
                r = run_bot_session(SessionConfig(seed=seed, mode=mode, steps=500))
                self.assert_clean(r)
                self.assertGreater(r["fills"], 0)
                self.assertGreater(r["pnl_rupees"], -30.0)

    def test_tick_sizes_1_5_and_10(self):
        for tick in (1, 5, 10):
            r = run_bot_session(SessionConfig(seed=2, mode="random", steps=400,
                                              tick=tick))
            self.assert_clean(r)
            self.assertGreater(r["pnl_rupees"], 0.0, "tick %d" % tick)

    def test_small_inventory_and_tight_message_budget(self):
        r = run_bot_session(SessionConfig(seed=2, mode="random", steps=400,
                                          max_inventory=10, max_msgs_per_step=2))
        self.assert_clean(r, max_inventory=10)
        self.assertLessEqual(r["max_abs_inv"], 10)
        self.assertGreater(r["pnl_rupees"], 0.0)
        r = run_bot_session(SessionConfig(seed=2, mode="volatile", steps=400,
                                          max_inventory=20, max_msgs_per_step=2))
        self.assert_clean(r, max_inventory=20)
        self.assertGreater(r["pnl_rupees"], 0.0)

    def test_blind_market_starts_quoting_then_adapts(self):
        r = run_bot_session(SessionConfig(seed=2, mode="calm", steps=300,
                                          blind_steps=30))
        self.assert_clean(r)
        self.assertGreater(r["fills"], 0)
        self.assertGreater(r["pnl_rupees"], 0.0)

    def test_frozen_session_stops_all_orders(self):
        r = run_bot_session(SessionConfig(seed=2, mode="calm", steps=120,
                                          freeze_at=50))
        self.assertEqual(r["protocol_errors"], [])
        self.assertTrue(r["frozen"])
        self.assertEqual(r["orders_after_frozen"], 0)
        self.assertEqual(r["bot_exit"], 0, r["bot_stderr"][-300:])
        self.assertLess(r["max_reply_ms"], 500.0)

    def test_unknown_and_extra_messages_change_nothing(self):
        plain = run_bot_session(SessionConfig(seed=2, mode="calm", steps=200))
        junk = run_bot_session(SessionConfig(seed=2, mode="calm", steps=200,
                                             inject_junk=True))
        self.assertEqual(junk["protocol_errors"], [])
        self.assertEqual(junk["pnl_paise"], plain["pnl_paise"])
        self.assertEqual(junk["fills"], plain["fills"])
        self.assertEqual(junk["inventory"], 0)

    def test_long_session_is_fast_and_clean(self):
        r = run_bot_session(SessionConfig(seed=3, mode="calm", steps=1500,
                                          step_ms=100))
        self.assert_clean(r)
        self.assertGreater(r["pnl_rupees"], 0.0)
        self.assertLess(r["max_reply_ms"], 250.0)


# ===========================================================================
# 3. Integration with our real exchange (exchange/main.py)
# ===========================================================================

def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def wait_for_port(port, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.02)
    return False


class EngineLink:
    """One TCP client of our exchange, with a reader thread and a queue."""

    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.queue = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        try:
            reader = self.sock.makefile("rb")
            for line in reader:
                try:
                    self.queue.put(json.loads(line.decode("utf-8")))
                except (ValueError, UnicodeDecodeError):
                    continue
        except (OSError, ValueError):
            pass

    def send(self, message):
        self.sock.sendall(json.dumps(message, separators=(",", ":")).encode() + b"\n")

    def wait_book_update(self, timeout=5.0):
        got = []
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("no book_update from exchange; got %r" % got)
            msg = self.queue.get(timeout=left)
            got.append(msg)
            if msg.get("type") == "book_update":
                return got

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def run_engine_session(seed=11, steps=90, tick=5, max_inventory=100,
                       max_msgs=5):
    """Bot <-> bridge (test simulator) <-> our exchange over TCP."""
    engine_port = free_port()
    engine = subprocess.Popen(
        [sys.executable, "main.py", "--port", str(engine_port)],
        cwd=EXCHANGE_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proxy = background = bridge = conn = bot_proc = None
    try:
        if not wait_for_port(engine_port):
            raise AssertionError("exchange did not open its port")
        proxy = EngineLink(engine_port)        # used for the bot's orders
        background = EngineLink(engine_port)   # background book and flow
        proxy.send({"type": "reset", "tick": tick})
        proxy.wait_book_update()
        background.wait_book_update()
        # a wide background book (spread 4 ticks) with big size
        background.send({"type": "new_order", "client_id": "bg-bid",
                         "side": "buy", "price": 10000 - tick, "qty": 1000})
        proxy.wait_book_update()
        background.wait_book_update()
        background.send({"type": "new_order", "client_id": "bg-ask",
                         "side": "sell", "price": 10000 + 3 * tick, "qty": 1000})
        latest_book = [m for m in proxy.wait_book_update()
                       if m.get("type") == "book_update"][-1]
        background.wait_book_update()

        bridge = socket.create_server(("127.0.0.1", 0))
        bridge_port = bridge.getsockname()[1]
        bot_proc = subprocess.Popen(
            [sys.executable, BOT_PATH, "--host", "127.0.0.1", "--port", str(bridge_port)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        bridge.settimeout(10)
        conn, _ = bridge.accept()
        conn.settimeout(10)
        reader = conn.makefile("rb")

        def send(messages):
            data = b"".join(json.dumps(m, separators=(",", ":")).encode() + b"\n"
                            for m in messages)
            conn.sendall(data)

        state = {"inv": 0, "cash": 0, "fills": 0, "pending": [], "errors": [],
                 "seen": set(), "orders": 0}

        def collect(messages):
            for msg in messages:
                kind = msg.get("type")
                if kind == "book_update":
                    state["book"] = msg
                elif kind in ("ack", "fill", "cancelled"):
                    state["pending"].append(msg)
                    if kind == "fill":
                        state["fills"] += 1
                        if msg["side"] == "buy":
                            state["inv"] += msg["qty"]
                            state["cash"] -= msg["price"] * msg["qty"]
                        else:
                            state["inv"] -= msg["qty"]
                            state["cash"] += msg["price"] * msg["qty"]

        state["book"] = latest_book
        send([{"type": "session_start", "session": "engine", "tick": tick,
               "steps": steps, "step_ms": 100, "max_inventory": max_inventory,
               "max_msgs_per_step": max_msgs}])
        rng = random.Random(seed)
        fatal = False
        for n in range(steps):
            if rng.random() < 0.65:
                side = rng.choice(("buy", "sell"))
                background.send({"type": "new_order", "client_id": "t%d" % n,
                                 "side": side, "qty": rng.randint(1, 5),
                                 "order_type": "market"})
                collect(proxy.wait_book_update())
                background.wait_book_update()
            send(state["pending"] + [state["book"], {
                "type": "step", "n": n, "t_ms": n * 100,
                "inventory": state["inv"], "cash": state["cash"]}])
            state["pending"] = []
            sent = 0
            while True:
                line = reader.readline()
                if not line:
                    state["errors"].append("step %d: bot closed the connection" % n)
                    fatal = True
                    break
                msg = json.loads(line.decode("utf-8"))
                kind = msg.get("type")
                if kind == "end_step":
                    if set(msg) != {"type", "n"} or msg.get("n") != n:
                        state["errors"].append("step %d: bad end_step %r" % (n, msg))
                    break
                if kind not in ("new_order", "cancel"):
                    state["errors"].append("step %d: unexpected %r" % (n, msg))
                    continue
                sent += 1
                if sent > max_msgs:
                    state["errors"].append("step %d: more than %d messages" % (n, max_msgs))
                if kind == "new_order":
                    cid = msg.get("client_id")
                    ok = (set(msg) <= {"type", "client_id", "side", "price", "qty"}
                          and isinstance(cid, str) and 1 <= len(cid) <= 32
                          and cid not in state["seen"]
                          and msg.get("side") in ("buy", "sell")
                          and isinstance(msg.get("qty"), int) and msg["qty"] >= 1
                          and isinstance(msg.get("price"), int)
                          and msg["price"] >= tick and msg["price"] % tick == 0)
                    if not ok:
                        state["errors"].append("step %d: bad new_order %r" % (n, msg))
                    state["seen"].add(cid)
                else:
                    if set(msg) != {"type", "order_id"} or not isinstance(msg.get("order_id"), int):
                        state["errors"].append("step %d: bad cancel %r" % (n, msg))
                state["orders"] += 1
                proxy.send(msg)
                collect(proxy.wait_book_update())
                background.wait_book_update()
            if fatal:
                break
        fair = 10000
        last = state["book"].get("last_trade")
        if last is not None:
            fair = last
        if state["book"].get("bids") and state["book"].get("asks"):
            fair = (state["book"]["bids"][0][0] + state["book"]["asks"][0][0]) // 2
        pnl = state["cash"] + state["inv"] * fair
        try:
            send([{"type": "session_end", "pnl": pnl,
                   "inventory": state["inv"], "penalty": 0}])
        except OSError:
            pass
        out, err = bot_proc.communicate(timeout=15)
        return {
            "errors": state["errors"], "fills": state["fills"],
            "inventory": state["inv"], "cash": state["cash"], "pnl": pnl,
            "orders": state["orders"], "bot_exit": bot_proc.returncode,
            "bot_stderr": err.decode()[-400:],
        }
    finally:
        for item in (conn, bridge, proxy, background):
            try:
                if item is not None:
                    item.close()
            except OSError:
                pass
        if bot_proc is not None and bot_proc.poll() is None:
            bot_proc.kill()
            bot_proc.wait()
        if engine.poll() is None:
            engine.terminate()
            try:
                engine.wait(timeout=5)
            except subprocess.TimeoutExpired:
                engine.kill()
                engine.wait()
        for pipe in (engine.stdout, engine.stderr):
            try:
                pipe.close()
            except Exception:
                pass


class ExchangeIntegrationTests(unittest.TestCase):

    def test_bot_trades_through_our_exchange(self):
        if not os.path.exists(os.path.join(EXCHANGE_DIR, "main.py")):
            self.skipTest("exchange/main.py not found")
        result = run_engine_session(seed=11, steps=90)
        self.assertEqual(result["errors"], [])
        self.assertGreater(result["fills"], 0)
        self.assertEqual(result["inventory"], 0)
        self.assertEqual(result["bot_exit"], 0, result["bot_stderr"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
