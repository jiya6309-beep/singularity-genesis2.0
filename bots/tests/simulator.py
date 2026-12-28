#!/usr/bin/env python3
"""Local market simulator for the Contract 2 bot (test and demo tool).

This is NOT the organisers' simulator. It speaks the same protocol so our
bot can be tested offline: it sends ``session_start``, then for every step
the order messages, one ``book_update`` and ``step``; it reads the bot's
``new_order`` / ``cancel`` messages up to ``end_step``; it finishes with
``session_end`` (and ``frozen`` if the bot breaks the inventory limit).

The market it plays:
  * a fair value that moves in ticks (modes: calm, volatile, trend);
  * background makers who quote around the fair value (spread =
    bg_spread_ticks) with a size around bg_size;
  * background takers (noise) who send market orders;
  * informed takers who trade in the direction of the last price move,
    so stale quotes get picked off.

Run it alone and point a bot at it:

    python bots/tests/simulator.py --port 9100 --mode calm --steps 600
    python bots/main.py --host 127.0.0.1 --port 9100

Tests import SessionConfig, MarketSim and SimSession from here.
"""

import argparse
import json
import random
import socket
import threading
import time


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


class SessionConfig:
    """All knobs of one simulated session."""

    def __init__(self, **kw):
        self.seed = kw.get("seed", 1)
        self.name = kw.get("name", "sim-%s" % self.seed)
        self.mode = kw.get("mode", "calm")          # calm, volatile, trend
        self.steps = kw.get("steps", 400)
        self.step_ms = kw.get("step_ms", 100)
        self.tick = kw.get("tick", 5)
        self.max_inventory = kw.get("max_inventory", 100)
        self.max_msgs_per_step = kw.get("max_msgs_per_step", 5)
        self.start_fair = kw.get("start_fair", 10000)
        self.blind_steps = kw.get("blind_steps", 0)  # empty market at the start
        self.bg_spread_ticks = kw.get("bg_spread_ticks", 2)
        self.bg_size = kw.get("bg_size", 20)
        self.noise_slots = kw.get("noise_slots", 2)
        self.taker_prob = kw.get("taker_prob", 0.5)
        self.taker_qty = kw.get("taker_qty", (1, 8))
        self.informed_prob = kw.get("informed_prob", 0.15)
        self.informed_qty = kw.get("informed_qty", (1, 5))
        self.freeze_at = kw.get("freeze_at", None)   # force a frozen session at this step
        self.inject_junk = kw.get("inject_junk", False)  # send harmless unknown messages
        self.count_late = kw.get("count_late", False)
        self.timeout = kw.get("timeout", 10.0)


class Book:
    """Price-time priority limit order book with market orders."""

    def __init__(self):
        self.orders = {}        # order_id -> {"id","owner","side","price","qty","seq"}
        self.next_id = 1
        self.seq = 0
        self.trade_id = 0
        self.last_trade_price = None
        self.on_bot_fill = None      # callback(side, price, qty)
        self.on_bot_order_done = None  # callback(order_id) when a resting bot order fills

    def new_id(self):
        oid = self.next_id
        self.next_id += 1
        return oid

    def _best(self, side):
        pick = None
        pick_key = None
        for order in self.orders.values():
            if order["side"] != side:
                continue
            if side == "buy":
                key = (order["price"], -order["seq"])
            else:
                key = (-order["price"], -order["seq"])
            if pick_key is None or key > pick_key:
                pick_key = key
                pick = order
        return pick

    def submit(self, oid, owner, side, price, qty, kind="limit", out=None):
        self.seq += 1
        order = {"id": oid, "owner": owner, "side": side, "price": price,
                 "qty": qty, "seq": self.seq}
        other = "sell" if side == "buy" else "buy"
        while order["qty"] > 0:
            rest = self._best(other)
            if rest is None:
                break
            if kind == "limit":
                if side == "buy" and rest["price"] > price:
                    break
                if side == "sell" and rest["price"] < price:
                    break
            trade_price = rest["price"]
            q = min(order["qty"], rest["qty"])
            order["qty"] -= q
            rest["qty"] -= q
            self.trade_id += 1
            self.last_trade_price = trade_price
            if out is not None:
                for o in (order, rest):
                    if o["owner"] == "bot":
                        out.append({"type": "fill", "order_id": o["id"],
                                    "trade_id": self.trade_id, "side": o["side"],
                                    "price": trade_price, "qty": q,
                                    "remaining": o["qty"]})
            for o in (order, rest):
                if o["owner"] == "bot" and self.on_bot_fill is not None:
                    self.on_bot_fill(o["side"], trade_price, q)
            if rest["qty"] == 0:
                del self.orders[rest["id"]]
                if rest["owner"] == "bot" and self.on_bot_order_done is not None:
                    self.on_bot_order_done(rest["id"])
        if order["qty"] > 0:
            if kind == "limit":
                self.orders[oid] = order
            elif out is not None and owner == "bot":
                out.append({"type": "cancelled", "order_id": oid,
                            "remaining": order["qty"], "reason": "market_unfilled"})
        return order["qty"]

    def cancel(self, oid):
        return self.orders.pop(oid, None) is not None

    def levels(self, side):
        total = {}
        for order in self.orders.values():
            if order["side"] == side:
                total[order["price"]] = total.get(order["price"], 0) + order["qty"]
        prices = sorted(total, reverse=(side == "buy"))
        return [[p, total[p]] for p in prices[:5]]

    def book_update(self, seq, last_trade):
        return {"type": "book_update", "seq": seq, "bids": self.levels("buy"),
                "asks": self.levels("sell"), "last_trade": last_trade}


class MarketSim:
    """Plays one session with one bot connection."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        self.book = Book()
        self.book.on_bot_fill = self._bot_fill
        self.book.on_bot_order_done = self._bot_order_done
        self.trend_dir = self.rng.choice((-1, 1))

    # ----- state -----------------------------------------------------------

    def _reset_state(self):
        cfg = self.cfg
        tick = cfg.tick
        self.fair = cfg.start_fair - (cfg.start_fair % tick)
        self.last_move = 0
        self.inv = 0
        self.cash = 0
        self.fills = 0
        self.filled_qty = 0
        self.buy_qty = 0
        self.sell_qty = 0
        self.buy_value = 0
        self.sell_value = 0
        self.inv_abs_sum = 0
        self.max_abs_inv = 0
        self.pending = []          # messages to the bot for the next bundle
        self.seq = 0
        self.frozen = False
        self.breached = False
        self.orders_after_frozen = 0
        self.junk_steps = set()
        self.protocol_errors = []
        self.late_steps = 0
        self.max_reply_s = 0.0
        self.bot_state = {}        # order_id -> "open" / "filled" / "cancelled"
        self.bot_seen_cids = set()
        self.orders_sent = 0
        self.cancels_sent = 0
        self.bg_ids = []
        self.bg_fair = None

    def _bot_fill(self, side, price, qty):
        if side == "buy":
            self.inv += qty
            self.cash -= price * qty
            self.buy_qty += qty
            self.buy_value += price * qty
        else:
            self.inv -= qty
            self.cash += price * qty
            self.sell_qty += qty
            self.sell_value += price * qty
        self.fills += 1
        self.filled_qty += qty
        if abs(self.inv) > self.max_abs_inv:
            self.max_abs_inv = abs(self.inv)

    def _bot_order_done(self, oid):
        self.bot_state[oid] = "filled"

    # ----- market moves ----------------------------------------------------

    def _move_fair(self):
        cfg = self.cfg
        tick = cfg.tick
        move = 0
        r = self.rng.random()
        if cfg.mode == "calm":
            if r < 0.20:
                move = self.rng.choice((-1, 1))
        elif cfg.mode == "volatile":
            if r < 0.03:
                move = self.rng.choice((-1, 1)) * self.rng.randint(4, 9)
            elif r < 0.65:
                move = self.rng.choice((-1, 1)) * self.rng.randint(1, 3)
        elif cfg.mode == "trend":
            if self.rng.random() < 0.08:
                self.trend_dir = -self.trend_dir
            if r < 0.55:
                move = self.trend_dir * self.rng.randint(1, 2)
        elif cfg.mode == "random":
            if r < 0.35:
                move = self.rng.choice((-1, 1))
            elif r < 0.40:
                move = self.rng.choice((-1, 1)) * 2
        elif cfg.mode == "revert":
            center = cfg.start_fair - (cfg.start_fair % tick)
            if r < 0.40:
                direction = -1 if self.fair > center else 1
                if self.fair == center:
                    direction = self.rng.choice((-1, 1))
                move = direction
        if move != 0:
            self.fair = max(tick * 4, self.fair + move * tick)
            self.last_move = 1 if move > 0 else -1
        else:
            self.last_move = 0

    def _requote_bg(self):
        cfg = self.cfg
        tick = cfg.tick
        alive = [oid for oid in self.bg_ids if oid in self.book.orders]
        if alive and self.bg_fair == self.fair and len(alive) == 2:
            return
        for oid in self.bg_ids:
            self.book.cancel(oid)
        self.bg_ids = []
        self.bg_fair = self.fair
        bid_price = self.fair - (cfg.bg_spread_ticks // 2) * tick
        ask_price = bid_price + cfg.bg_spread_ticks * tick
        if bid_price < tick:
            bid_price = tick
        low = max(1, cfg.bg_size // 2)
        high = max(low, cfg.bg_size * 3 // 2)
        for side, price in (("buy", bid_price), ("sell", ask_price)):
            oid = self.book.new_id()
            self.book.submit(oid, "bg", side, price, self.rng.randint(low, high),
                             kind="limit", out=self.pending)
            self.bg_ids.append(oid)

    def _takers(self):
        cfg = self.cfg
        for _ in range(cfg.noise_slots):
            if self.rng.random() < cfg.taker_prob:
                side = self.rng.choice(("buy", "sell"))
                qty = self.rng.randint(*cfg.taker_qty)
                oid = self.book.new_id()
                self.book.submit(oid, "bg", side, None, qty, kind="market",
                                 out=self.pending)
        if self.last_move != 0 and self.rng.random() < cfg.informed_prob:
            side = "buy" if self.last_move > 0 else "sell"
            qty = self.rng.randint(*cfg.informed_qty)
            oid = self.book.new_id()
            self.book.submit(oid, "bg", side, None, qty, kind="market",
                             out=self.pending)

    # ----- bot messages ----------------------------------------------------

    def _apply_bot_message(self, msg, n):
        cfg = self.cfg
        kind = msg.get("type")
        if kind == "new_order":
            if set(msg) - {"type", "client_id", "side", "price", "qty", "order_type"}:
                self.protocol_errors.append("step %d: extra field in %r" % (n, msg))
            cid = msg.get("client_id")
            side = msg.get("side")
            qty = msg.get("qty")
            price = msg.get("price")
            otype = msg.get("order_type", "limit")
            err = None
            if not isinstance(cid, str) or not (1 <= len(cid) <= 32):
                err = "bad_client_id"
            elif cid in self.bot_seen_cids:
                err = "duplicate_client_id"
            elif side not in ("buy", "sell"):
                err = "bad_side"
            elif not is_int(qty) or qty < 1:
                err = "bad_qty"
            elif otype not in ("limit", "market"):
                err = "bad_order_type"
            elif otype == "limit" and (not is_int(price) or price <= 0
                                       or price % cfg.tick != 0):
                err = "bad_price"
            if isinstance(cid, str):
                self.bot_seen_cids.add(cid)
            if err is not None:
                self.protocol_errors.append("step %d: %s in %r" % (n, err, msg))
                self.pending.append({"type": "ack", "for": "new_order",
                                     "client_id": cid, "status": "rejected",
                                     "reason": err})
                return
            oid = self.book.new_id()
            self.pending.append({"type": "ack", "for": "new_order",
                                 "client_id": cid, "order_id": oid,
                                 "status": "accepted"})
            left = self.book.submit(oid, "bot", side, price, qty, kind=otype,
                                    out=self.pending)
            if otype == "limit":
                self.bot_state[oid] = "open" if left > 0 else "filled"
            else:
                self.bot_state[oid] = "filled" if left == 0 else "cancelled"
            self.orders_sent += 1

        elif kind == "cancel":
            if set(msg) != {"type", "order_id"}:
                self.protocol_errors.append("step %d: bad cancel %r" % (n, msg))
            oid = msg.get("order_id")
            self.cancels_sent += 1
            if not is_int(oid):
                self.protocol_errors.append("step %d: bad cancel id %r" % (n, msg))
                return
            order = self.book.orders.get(oid)
            if order is not None and order["owner"] == "bot":
                del self.book.orders[oid]
                self.bot_state[oid] = "cancelled"
                self.pending.append({"type": "ack", "for": "cancel",
                                     "order_id": oid, "status": "cancelled",
                                     "remaining": order["qty"]})
            else:
                state = self.bot_state.get(oid)
                if order is not None:
                    reason = "not_owner"
                elif state == "filled":
                    reason = "already_filled"
                elif state == "cancelled":
                    reason = "already_cancelled"
                else:
                    reason = "unknown_order"
                self.pending.append({"type": "ack", "for": "cancel",
                                     "order_id": oid, "status": "rejected",
                                     "reason": reason})
        else:
            self.protocol_errors.append("step %d: message before end_step %r" % (n, msg))

    # ----- transport -------------------------------------------------------

    def _send(self, conn, messages):
        if not messages:
            return
        data = b"".join(json.dumps(m, separators=(",", ":")).encode() + b"\n"
                        for m in messages)
        conn.sendall(data)

    def _read_line(self, reader):
        try:
            raw = reader.readline()
        except (OSError, socket.timeout):
            return None
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            self.protocol_errors.append("bot sent malformed line: %r" % raw[:120])
            return {}

    def _read_bot_step(self, conn, reader, n):
        cfg = self.cfg
        start = time.monotonic()
        sent = 0
        while True:
            msg = self._read_line(reader)
            if msg is None:
                self.protocol_errors.append("step %d: no end_step (closed or timeout)" % n)
                return False
            if not isinstance(msg, dict):
                self.protocol_errors.append("step %d: message is not an object" % n)
                continue
            kind = msg.get("type")
            if kind == "end_step":
                if set(msg) != {"type", "n"}:
                    self.protocol_errors.append("step %d: bad end_step %r" % (n, msg))
                elif msg.get("n") != n:
                    self.protocol_errors.append("step %d: end_step n=%r" % (n, msg.get("n")))
                break
            if kind in ("new_order", "cancel"):
                sent += 1
                if sent > cfg.max_msgs_per_step:
                    self.protocol_errors.append(
                        "step %d: more than %d messages" % (n, cfg.max_msgs_per_step))
                if self.frozen:
                    self.orders_after_frozen += 1
                else:
                    self._apply_bot_message(msg, n)
            else:
                self.protocol_errors.append("step %d: unexpected message %r" % (n, msg))
        elapsed = time.monotonic() - start
        if elapsed > self.max_reply_s:
            self.max_reply_s = elapsed
        if cfg.count_late and elapsed > cfg.step_ms / 1000.0:
            self.late_steps += 1
        return True

    # ----- a full session --------------------------------------------------

    def run_session(self, conn, cfg):
        self.cfg = cfg
        self._reset_state()
        conn.settimeout(cfg.timeout)
        reader = conn.makefile("rb")
        self._send(conn, [{
            "type": "session_start", "session": cfg.name, "tick": cfg.tick,
            "steps": cfg.steps, "step_ms": cfg.step_ms,
            "max_inventory": cfg.max_inventory,
            "max_msgs_per_step": cfg.max_msgs_per_step,
        }])
        aborted = False
        for n in range(cfg.steps):
            if not self.frozen and n >= cfg.blind_steps:
                self._move_fair()
                self._requote_bg()
                self._takers()
            self.inv_abs_sum += abs(self.inv)
            if (cfg.freeze_at is not None and n == cfg.freeze_at
                    and not self.frozen):
                self.frozen = True
                self.pending.append({"type": "frozen",
                                     "reason": "inventory_breach", "step": n})
            if not self.frozen and abs(self.inv) > cfg.max_inventory:
                self.frozen = True
                self.breached = True
                self.pending.append({"type": "frozen",
                                     "reason": "inventory_breach", "step": n})
            if cfg.inject_junk and n in (2, 5, 9):
                self.pending.extend([
                    {"type": "error", "reason": "malformed"},
                    {"type": "heartbeat", "note": "ignore me"},
                    {"type": "ack", "for": "new_order", "client_id": "ghost",
                     "order_id": 999999, "status": "accepted"},
                    {"type": "fill", "order_id": 999999, "trade_id": 1,
                     "side": "buy", "price": 1, "qty": 1, "remaining": 0},
                    {"type": "cancelled", "order_id": 999999, "remaining": 1,
                     "reason": "market_unfilled"},
                ])
            self.seq += 1
            self.pending.append(self.book.book_update(self.seq, self.book.last_trade_price))
            self.pending.append({"type": "step", "n": n, "t_ms": n * cfg.step_ms,
                                 "inventory": self.inv, "cash": self.cash})
            try:
                self._send(conn, self.pending)
            except OSError:
                aborted = True
                break
            self.pending = []
            if not self._read_bot_step(conn, reader, n):
                break
            if self.frozen and self.breached:
                break
            if not self.frozen and abs(self.inv) > cfg.max_inventory:
                self.frozen = True
                self.breached = True
                self.pending.append({"type": "frozen",
                                     "reason": "inventory_breach", "step": n})
                break
        end = {"type": "session_end", "pnl": self.cash + self.inv * self.fair,
               "inventory": self.inv, "penalty": 0}
        try:
            self._send(conn, self.pending + [end])
        except OSError:
            aborted = True
        self.pending = []
        return self.result(aborted)

    def result(self, aborted=False):
        pnl = self.cash + self.inv * self.fair
        return {
            "session": self.cfg.name,
            "mode": self.cfg.mode,
            "steps": self.cfg.steps,
            "pnl_paise": pnl,
            "pnl_rupees": round(pnl / 100.0, 2),
            "inventory": self.inv,
            "fills": self.fills,
            "filled_qty": self.filled_qty,
            "buy_qty": self.buy_qty,
            "sell_qty": self.sell_qty,
            "buy_vwap": round(self.buy_value / self.buy_qty, 2) if self.buy_qty else None,
            "sell_vwap": round(self.sell_value / self.sell_qty, 2) if self.sell_qty else None,
            "avg_abs_inv": round(self.inv_abs_sum / max(1, self.cfg.steps), 2),
            "orders_sent": self.orders_sent,
            "cancels_sent": self.cancels_sent,
            "max_abs_inv": self.max_abs_inv,
            "frozen": self.frozen,
            "breached": self.breached,
            "orders_after_frozen": self.orders_after_frozen,
            "protocol_errors": list(self.protocol_errors),
            "late_steps": self.late_steps,
            "max_reply_ms": round(self.max_reply_s * 1000.0, 2),
            "final_fair": self.fair,
            "aborted": aborted,
        }


class SimSession:
    """Runs one MarketSim session on a background thread for tests."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.result_data = None
        self.error = None
        self._server = socket.create_server(("127.0.0.1", 0))
        self.port = self._server.getsockname()[1]
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def _run(self):
        try:
            self._server.settimeout(self.cfg.timeout)
            conn, _ = self._server.accept()
            with conn:
                self.result_data = MarketSim(self.cfg).run_session(conn, self.cfg)
        except Exception as exc:  # keep the error for the test to show
            self.error = repr(exc)
        finally:
            try:
                self._server.close()
            except OSError:
                pass

    def join(self, timeout=None):
        self._thread.join(timeout)
        return self.result_data


def main():
    parser = argparse.ArgumentParser(description="Local Contract 2 market simulator.")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--mode", default="calm",
                        choices=("calm", "volatile", "trend", "random", "revert"))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument("--step-ms", type=int, default=100)
    parser.add_argument("--tick", type=int, default=5)
    parser.add_argument("--max-inventory", type=int, default=100)
    parser.add_argument("--max-msgs", type=int, default=5)
    parser.add_argument("--start-fair", type=int, default=10000)
    parser.add_argument("--blind-steps", type=int, default=0)
    parser.add_argument("--bg-spread-ticks", type=int, default=2)
    parser.add_argument("--bg-size", type=int, default=20)
    parser.add_argument("--taker-prob", type=float, default=0.5)
    parser.add_argument("--informed-prob", type=float, default=0.15)
    parser.add_argument("--session", default="demo")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    cfg = SessionConfig(
        seed=args.seed, name=args.session, mode=args.mode, steps=args.steps,
        step_ms=args.step_ms, tick=args.tick, max_inventory=args.max_inventory,
        max_msgs_per_step=args.max_msgs, start_fair=args.start_fair,
        blind_steps=args.blind_steps, bg_spread_ticks=args.bg_spread_ticks,
        bg_size=args.bg_size, taker_prob=args.taker_prob,
        informed_prob=args.informed_prob,
    )
    server = socket.create_server(("127.0.0.1", args.port))
    if not args.quiet:
        print("simulator listening on 127.0.0.1:%d (%s, %d steps)" % (
            args.port, cfg.mode, cfg.steps), flush=True)
    server.settimeout(60)
    try:
        conn, _ = server.accept()
    finally:
        server.close()
    with conn:
        result = MarketSim(cfg).run_session(conn, cfg)
    print("session %s: %s, P&L %.2f rupees, inventory %d, %d fills (%d units), "
          "largest position %d, orders %d, cancels %d, max reply %.1f ms" % (
              cfg.name, "frozen" if result["frozen"] else "finished",
              result["pnl_rupees"], result["inventory"], result["fills"],
              result["filled_qty"], result["max_abs_inv"], result["orders_sent"],
              result["cancels_sent"], result["max_reply_ms"]), flush=True)
    if result["protocol_errors"]:
        print("protocol errors (%d):" % len(result["protocol_errors"]))
        for err in result["protocol_errors"][:10]:
            print("  ", err)
    if result["late_steps"]:
        print("late steps:", result["late_steps"])
    return 0 if not result["protocol_errors"] and not result["frozen"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
