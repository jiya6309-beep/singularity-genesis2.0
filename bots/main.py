#!/usr/bin/env python3
"""Market-making bot for Contract 2 (exchange protocol v1).

Run:
    python bots/main.py --host 127.0.0.1 --port 9100

The bot connects to the market simulator. It reads ``session_start``, the
order messages (``ack``, ``fill``, ``cancelled``, ``book_update``),
``frozen``, ``step`` and ``session_end``. On every ``step`` it sends up to
``max_msgs_per_step`` messages (``new_order`` or ``cancel``), then
``end_step`` with the same ``n``.

Strategy
--------
One market, one inventory. The bot is a passive market maker.

* Fair value: the book mid, with our own orders removed from the book first
  so our quotes do not push our own estimate. A main book with one side only
  uses the missing touch one tick away; no book uses the last trade. A
  one-sided or empty external book keeps the last fair value. If the market
  stays empty for BLIND_WAIT_STEPS, the bot probes tiny size around
  BLIND_ANCHOR so it can start a dead book.
* Volatility and drift: moving averages of the mid move per step (paise)
  plus a decaying shock term. They widen the half-spread when the price is
  jumpy or trending; the bot never predicts the direction.
* Reservation price: fair value minus a skew that grows with inventory use
  and with the half-spread (long -> lower, short -> higher).
* Quotes: one limit bid and one limit ask at reservation -/+ half-spread,
  rounded to the tick. They join or improve the book and stop at the
  opposite touch (never through it). Above REDUCE_UTIL of the capacity the
  reducing quote becomes marketable at the touch to cut inventory.
* Size: capacity // 20 per side, cut to the room left under a soft cap
  (SOFT_UTIL of the capacity). Open and pending orders count as room used.
  The capacity keeps 10% (at least one unit) of max_inventory free, so a
  fill cannot breach the limit.
* End game: in the last steps the bot cancels its quotes and sends one
  marketable limit order at the opposite touch per step until inventory is
  zero.

Only the standard library is used.
"""

import argparse
import json
import math
import socket

# ----- strategy tuning (see bots/README.md) --------------------------------

FAIR_ALPHA = 1.0          # weight of the new mid in the fair value
SNAP_TICKS = 1.5          # mid further than this from fair snaps fair to mid
DRIFT_ALPHA = 0.15        # weight of the new signed move in the drift estimate
VOL_ALPHA = 0.2           # weight of the new move in the volatility estimate
SHOCK_DECAY = 0.8         # decay per step of the largest recent move
HS_MIN_TICKS = 1          # smallest half-spread, in ticks
HS_VOL_WEIGHT = 1.5       # extra half-spread ticks per tick of average move
HS_SHOCK_WEIGHT = 1.0     # extra half-spread ticks per tick of recent shock
HS_TREND_WEIGHT = 3.0     # extra half-spread ticks per tick of drift
HS_MAX_TICKS = 25         # largest half-spread, in ticks
SKEW_HS_MULT = 1.0        # skew grows with the half-spread ...
SKEW_EXTRA_TICKS = 1.5    # ... plus this many ticks, at full inventory use
REDUCE_UTIL = 0.15        # above this inventory share, hit the touch to cut
SOFT_UTIL = 0.25          # stop growing inventory past this share of the cap
QTY_DIVISOR = 20          # quote size = cap // QTY_DIVISOR
FLATTEN_MAX = 30          # most steps used to get flat near the end
BLIND_WAIT_STEPS = 20     # empty-book steps before the blind anchor is used
BLIND_ANCHOR = 10000      # paise: 100.00, the price used in the spec examples
BLIND_QTY = 1             # quote size while the market is blind
BLIND_MAX_INV = 1         # largest position taken while the market is blind
BLIND_HS_TICKS = 4        # half-spread while the market is blind
MAX_MSGS_DEFAULT = 5      # used only if session_start omits the field


class Maker:
    """The whole strategy, with no network code, so tests can drive it."""

    def __init__(self):
        self.reset_session()

    # ----- session state ---------------------------------------------------

    def reset_session(self):
        self.tick = 1
        self.steps = 0
        self.max_msgs = MAX_MSGS_DEFAULT
        self.max_inv = 1
        self.cap = 1
        self.flatten_steps = 0
        # latest book from the simulator
        self.bids = []
        self.asks = []
        self.last_trade = None
        # estimates
        self.fair = None
        self.prev_obs = None
        self.vol = 0.0
        self.shock = 0.0
        self.drift = 0.0
        self.blind = False
        self.empty_steps = 0
        # account, as reported by the last step
        self.inv = 0
        self.cash = 0
        self.frozen = False
        # orders we own: live = accepted and open, pending = sent, no ack yet
        self.live = {}          # order_id -> {"side", "price", "qty"} (qty left)
        self.pending = {}       # client_id -> {"side", "price", "qty"}
        self.cancelling = set()  # order_ids with a cancel in flight
        self.next_cid = 1

    def start_session(self, msg):
        self.reset_session()
        try:
            self.tick = int(msg["tick"])
            self.steps = int(msg["steps"])
            self.max_msgs = max(1, int(msg["max_msgs_per_step"]))
            self.max_inv = max(1, int(msg["max_inventory"]))
        except (KeyError, TypeError, ValueError):
            pass
        if self.tick not in (1, 5, 10):
            self.tick = 1
        # keep 10% of the limit free (at least one unit) as a safety margin
        if self.max_inv <= 1:
            self.cap = self.max_inv
        else:
            self.cap = self.max_inv - max(1, self.max_inv // 10)
        self.flatten_steps = min(FLATTEN_MAX, max(3, self.steps // 200))

    # ----- messages from the simulator ------------------------------------

    def on_book(self, msg):
        bids = msg.get("bids")
        asks = msg.get("asks")
        if not isinstance(bids, list) or not isinstance(asks, list):
            return
        try:
            clean_bids = [[int(lvl[0]), int(lvl[1])] for lvl in bids[:5]]
            clean_asks = [[int(lvl[0]), int(lvl[1])] for lvl in asks[:5]]
        except (TypeError, ValueError, IndexError):
            return
        self.bids = clean_bids
        self.asks = clean_asks
        last = msg.get("last_trade")
        if isinstance(last, int) and not isinstance(last, bool):
            self.last_trade = last

    def on_ack(self, msg):
        if msg.get("for") == "new_order":
            cid = msg.get("client_id")
            info = self.pending.pop(cid, None)
            if msg.get("status") == "accepted" and info is not None:
                oid = msg.get("order_id")
                if isinstance(oid, int) and not isinstance(oid, bool):
                    self.live[oid] = {
                        "side": info["side"],
                        "price": info["price"],
                        "qty": info["qty"],
                    }
        elif msg.get("for") == "cancel":
            oid = msg.get("order_id")
            self.cancelling.discard(oid)
            # cancelled, or rejected because the order already filled or was
            # cancelled: either way we no longer own a resting order there
            self.live.pop(oid, None)

    def on_fill(self, msg):
        oid = msg.get("order_id")
        order = self.live.get(oid)
        if order is None:
            return
        try:
            qty = int(msg.get("qty", 0))
        except (TypeError, ValueError):
            qty = 0
        order["qty"] -= qty
        remaining = msg.get("remaining")
        if order["qty"] <= 0 or remaining == 0:
            self.live.pop(oid, None)

    def on_cancelled(self, msg):
        oid = msg.get("order_id")
        self.cancelling.discard(oid)
        self.live.pop(oid, None)

    # ----- market view -----------------------------------------------------

    def external(self):
        """The book with our own live orders taken out, best level first."""
        own_bid = {}
        own_ask = {}
        for order in self.live.values():
            table = own_bid if order["side"] == "buy" else own_ask
            table[order["price"]] = table.get(order["price"], 0) + order["qty"]
        ext_bids = []
        for price, qty in self.bids:
            left = qty - own_bid.get(price, 0)
            if left > 0:
                ext_bids.append([price, left])
        ext_asks = []
        for price, qty in self.asks:
            left = qty - own_ask.get(price, 0)
            if left > 0:
                ext_asks.append([price, left])
        return ext_bids, ext_asks

    def observe(self):
        """Update fair value, volatility, shock and drift from the book."""
        tick = self.tick
        ext_bids, ext_asks = self.external()
        bb = ext_bids[0][0] if ext_bids else None
        ba = ext_asks[0][0] if ext_asks else None
        if bb is not None and ba is not None:
            obs = (bb + ba) / 2.0
        elif bb is not None:
            obs = float(bb + tick)
        elif ba is not None:
            obs = float(ba - tick)
        elif self.last_trade is not None:
            obs = float(self.last_trade)
        else:
            obs = None

        if obs is None:
            if self.fair is None:
                self.empty_steps += 1
                if self.empty_steps >= BLIND_WAIT_STEPS:
                    self.fair = float(BLIND_ANCHOR)
                    self.blind = True
            return

        if self.fair is None or self.blind:
            self.fair = obs
            self.prev_obs = obs
            self.blind = False
            self.empty_steps = 0
            self.vol = 0.0
            self.shock = 0.0
            self.drift = 0.0
            return

        signed = obs - self.prev_obs
        move = abs(signed)
        self.drift += DRIFT_ALPHA * (signed - self.drift)
        self.vol += VOL_ALPHA * (move - self.vol)
        self.shock = max(move, self.shock * SHOCK_DECAY)
        self.prev_obs = obs
        diff = obs - self.fair
        if abs(diff) > SNAP_TICKS * tick:
            self.fair = obs
        else:
            self.fair += FAIR_ALPHA * diff

    def half_spread_ticks(self):
        tick = self.tick
        extra = (HS_VOL_WEIGHT * (self.vol / tick)
                 + HS_SHOCK_WEIGHT * (self.shock / tick)
                 + HS_TREND_WEIGHT * (abs(self.drift) / tick))
        ticks = int(math.floor(HS_MIN_TICKS + extra + 0.5))
        if ticks < HS_MIN_TICKS:
            ticks = HS_MIN_TICKS
        elif ticks > HS_MAX_TICKS:
            ticks = HS_MAX_TICKS
        if self.blind and ticks < BLIND_HS_TICKS:
            ticks = BLIND_HS_TICKS
        return ticks

    # ----- quote prices and sizes -----------------------------------------

    def quote_targets(self):
        """Return ((bid price, qty) or None, (ask price, qty) or None)."""
        tick = self.tick
        ext_bids, ext_asks = self.external()
        bb = ext_bids[0][0] if ext_bids else None
        ba = ext_asks[0][0] if ext_asks else None
        if bb is not None and ba is not None and bb >= ba:
            # crossed or locked external book: ignore its touch
            bb = None
            ba = None

        hs_ticks = self.half_spread_ticks()
        hs = hs_ticks * tick
        util = self.inv / self.cap if self.cap > 0 else 0.0
        util = max(-1.0, min(1.0, util))
        shift = util * (SKEW_HS_MULT * hs_ticks + SKEW_EXTRA_TICKS) * tick
        reserve = self.fair - shift
        bid_limit = tick * math.ceil((reserve - hs) / tick - 1e-9)
        ask_limit = tick * math.floor((reserve + hs) / tick + 1e-9)
        # marketable orders stop at the opposite touch, so a remainder can
        # only rest at the touch, never through the book
        if ba is not None:
            bid_limit = min(bid_limit, ba)
        if bb is not None:
            ask_limit = max(ask_limit, bb)
        # heavy inventory: cut it at the touch on the reducing side
        reduce_level = max(1, int(math.floor(self.cap * REDUCE_UTIL)))
        if self.inv > reduce_level and bb is not None:
            ask_limit = min(ask_limit, bb)
        elif self.inv < -reduce_level and ba is not None:
            bid_limit = max(bid_limit, ba)
        if bid_limit < tick:
            bid_limit = tick
        if ask_limit < tick:
            ask_limit = tick

        base_qty = max(1, self.cap // QTY_DIVISOR)
        open_buy = sum(o["qty"] for o in self.live.values() if o["side"] == "buy")
        open_buy += sum(o["qty"] for o in self.pending.values() if o["side"] == "buy")
        open_sell = sum(o["qty"] for o in self.live.values() if o["side"] == "sell")
        open_sell += sum(o["qty"] for o in self.pending.values() if o["side"] == "sell")
        soft_cap = max(base_qty, int(round(self.cap * SOFT_UTIL)))
        buy_cap = soft_cap if self.inv >= 0 else self.cap
        sell_cap = soft_cap if self.inv <= 0 else self.cap
        buy_room = buy_cap - self.inv - open_buy
        sell_room = sell_cap + self.inv - open_sell
        qty_bid = min(base_qty, buy_room)
        qty_ask = min(base_qty, sell_room)
        if self.blind:
            # no price information yet: tiny size, and never build a position
            qty_bid = min(qty_bid, BLIND_QTY)
            qty_ask = min(qty_ask, BLIND_QTY)
            if self.inv >= BLIND_MAX_INV:
                qty_bid = 0
            if self.inv <= -BLIND_MAX_INV:
                qty_ask = 0

        bid = (bid_limit, qty_bid) if qty_bid >= 1 and bid_limit % tick == 0 else None
        ask = (ask_limit, qty_ask) if qty_ask >= 1 and ask_limit % tick == 0 else None
        return bid, ask

    def reduce_order(self):
        """A marketable limit order that cuts inventory at the touch."""
        tick = self.tick
        if self.inv == 0:
            return None
        ext_bids, ext_asks = self.external()
        if self.inv > 0:
            if not ext_bids:
                return None
            price, size = ext_bids[0]
            qty = min(self.inv, size)
            side = "sell"
        else:
            if not ext_asks:
                return None
            price, size = ext_asks[0]
            qty = min(-self.inv, size)
            side = "buy"
        if qty >= 1 and price >= tick and price % tick == 0:
            return (side, price, qty)
        return None

    # ----- one step --------------------------------------------------------

    def on_step(self, msg):
        try:
            self.inv = int(msg["inventory"])
            self.cash = int(msg["cash"])
            n = int(msg["n"])
        except (KeyError, TypeError, ValueError):
            n = 0
        self.observe()
        replies = self.plan(n)
        replies.append({"type": "end_step", "n": n})
        return replies

    def plan(self, n):
        if self.frozen:
            return []
        remaining = self.steps - 1 - n
        flatten = 0 <= remaining < self.flatten_steps

        cancel_ids = []
        order_specs = []  # (side, price, qty)

        if flatten:
            # cancel everything we own, then hit the touch to get flat
            cancel_ids = [oid for oid in self.live if oid not in self.cancelling]
            reduce = self.reduce_order()
            if reduce is not None:
                side = reduce[0]
                busy = any(o["side"] == side and oid in self.cancelling
                           for oid, o in self.live.items())
                if not busy:
                    order_specs.append(reduce)
        elif self.fair is not None:
            target_bid, target_ask = self.quote_targets()
            cancel_ids, order_specs = self._quote_actions(target_bid, target_ask)

        return self._emit(n, cancel_ids, order_specs)

    def _quote_actions(self, target_bid, target_ask):
        desired = {"buy": target_bid, "sell": target_ask}
        lives = {"buy": [], "sell": []}
        for oid, order in self.live.items():
            lives[order["side"]].append((oid, order))
        pending_sides = {o["side"] for o in self.pending.values()}
        cancel_ids = []
        order_specs = []

        for side in ("buy", "sell"):
            target = desired[side]
            side_lives = lives[side]
            has_pending = side in pending_sides
            if not side_lives:
                if target is not None and not has_pending:
                    order_specs.append((side, target[0], target[1]))
                continue

            chosen = None
            if target is not None:
                for oid, order in side_lives:
                    if order["price"] == target[0] and oid not in self.cancelling:
                        chosen = oid
                        break
            if chosen is not None:
                for oid, _ in side_lives:
                    if oid != chosen and oid not in self.cancelling:
                        cancel_ids.append(oid)
                continue

            in_flight = any(oid in self.cancelling for oid, _ in side_lives)
            for oid, _ in side_lives:
                if oid not in self.cancelling:
                    cancel_ids.append(oid)
            # a new order rides in the same batch after the cancel, but only
            # when no older cancel or order on this side is still unanswered
            if target is not None and not in_flight and not has_pending:
                order_specs.append((side, target[0], target[1]))

        return cancel_ids, order_specs

    def _emit(self, n, cancel_ids, order_specs):
        budget = self.max_msgs
        actions = []

        # cancels first: they free room and stop unwanted fills
        for oid in cancel_ids:
            if len(actions) >= budget:
                break
            actions.append({"type": "cancel", "order_id": oid})
            self.cancelling.add(oid)

        # then new orders; cut inventory first when it is offside
        if self.inv > 0:
            order_specs.sort(key=lambda s: 0 if s[0] == "sell" else 1)
        elif self.inv < 0:
            order_specs.sort(key=lambda s: 0 if s[0] == "buy" else 1)
        elif n % 2:
            order_specs.sort(key=lambda s: 0 if s[0] == "sell" else 1)

        for side, price, qty in order_specs:
            if len(actions) >= budget:
                break
            cid = "b%d" % self.next_cid
            self.next_cid += 1
            self.pending[cid] = {"side": side, "price": price, "qty": qty}
            actions.append({
                "type": "new_order",
                "client_id": cid,
                "side": side,
                "price": price,
                "qty": qty,
            })
        return actions


# ----- network loop --------------------------------------------------------

def run(host, port):
    with socket.create_connection((host, port)) as conn:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        reader = conn.makefile("rb")
        bot = Maker()
        for line in reader:
            try:
                msg = json.loads(line.decode("utf-8"))
            except (ValueError, UnicodeDecodeError, RecursionError):
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            if kind == "session_end":
                break
            if kind == "step":
                try:
                    replies = bot.on_step(msg)
                except Exception:
                    # never miss end_step, even on a message we cannot read
                    n = msg.get("n", 0)
                    replies = [{"type": "end_step", "n": n if isinstance(n, int) else 0}]
                data = b"".join(
                    json.dumps(m, separators=(",", ":")).encode() + b"\n"
                    for m in replies
                )
                try:
                    conn.sendall(data)
                except OSError:
                    break
                continue
            try:
                if kind == "session_start":
                    bot.start_session(msg)
                elif kind == "book_update":
                    bot.on_book(msg)
                elif kind == "ack":
                    bot.on_ack(msg)
                elif kind == "fill":
                    bot.on_fill(msg)
                elif kind == "cancelled":
                    bot.on_cancelled(msg)
                elif kind == "frozen":
                    bot.frozen = True
                # unknown message types are ignored on purpose
            except Exception:
                continue


def main():
    parser = argparse.ArgumentParser(description="Market-making bot (Contract 2).")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    run(args.host, args.port)


if __name__ == "__main__":
    main()
