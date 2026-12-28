# Market-making bot

Owner: Nirav (@maybenirav)
Validator: Jiaa (@jiya6309-beep)

## What it does

`bots/main.py` is a two-sided market-making bot for Contract 2 (the exchange
protocol, `docs/contract2_v1.md`). It connects to the market simulator, reads
the book and its own fills, and on every `step` sends up to
`max_msgs_per_step` messages (new limit orders or cancels), then `end_step`
with the same `n`.

The bot aims to earn the bid-ask spread while keeping inventory small:

- **Fair value** from the book mid, with our own orders removed first so our
  quotes cannot push our own estimate. A main book with one side only uses the
  missing touch one tick away; no book uses the last trade.
- **Half-spread** starts at 1 tick and grows with (a) the average size of the
  recent mid moves, (b) the largest recent jump, and (c) the size of the
  recent drift, all in ticks. A jumpy or trending market gets wider quotes.
- **Reservation price** = fair value shifted against inventory: long lowers
  both quotes, short raises them. The shift grows with inventory use and with
  the half-spread.
- **Quotes**: one limit bid and one limit ask at reservation −/+ half-spread,
  rounded to the tick. They join or improve the book. They become marketable
  (capped at the opposite touch) only when the skew says so; above
  `REDUCE_UTIL` of the capacity the reducing quote hits the touch on purpose.
- **Size and risk**: quote size = capacity // 20, capped so that inventory plus
  all live and pending orders on the increasing side never pass
  `SOFT_UTIL` of the capacity; the capacity itself keeps 10% (at least one
  unit) of `max_inventory` free. A fill therefore cannot breach the limit.
- **End game**: in the last steps (at most 30) the bot cancels its quotes and
  sends one marketable limit order at the opposite touch per step until
  inventory is zero. It uses a limit order, not a market order.
- **Blind market**: if the book and the trade tape stay empty for 20 steps,
  the bot probes around 10000 paise (the price in the spec examples), one unit
  per side, 4 ticks wide, and never holds more than one unit until real prices
  appear. The first real book re-anchors the fair value at once.

## Inputs and outputs

| Direction | Message | Use |
|---|---|---|
| reads | `session_start` | tick, steps, step_ms, max_inventory, max_msgs_per_step |
| reads | `book_update` | top 5 bids/asks, last trade; own quantities are subtracted |
| reads | `ack`, `fill`, `cancelled` | order lifecycle (id, remaining quantity) |
| reads | `step` | authoritative inventory and cash, step number `n` |
| reads | `frozen`, `session_end` | stop trading; finish the process |
| writes | `new_order` | limit orders only: `client_id`, `side`, `price`, `qty` |
| writes | `cancel` | `order_id` |
| writes | `end_step` | same `n` as the step |

Messages the bot sends never carry a field outside the contract. Client ids
are `b1`, `b2`, ... and are never reused in a session. Unknown message types
and malformed fields are ignored; the bot never misses `end_step`.

## How to run it

From the repo root:

    python bots/main.py --host 127.0.0.1 --port 9100

`horizon.yaml` runs it the same way (`bot:` line). The bot is silent on
stdout and exits when the simulator sends `session_end` or closes the
connection.

Test it by hand with the local simulator (`bots/tests/simulator.py`), which
plays a seeded market on the same protocol. Run the simulator first, then the
bot in a second terminal:

    python bots/tests/simulator.py --port 9100 --mode calm --steps 600
    python bots/main.py --host 127.0.0.1 --port 9100

Modes: `calm`, `random`, `revert`, `volatile`, `trend`; options for tick,
inventory limit, message limit, spread, blind start and more are in
`--help`.

## How to test it

From the repo root:

    python -m unittest discover -s bots/tests -v

26 tests, standard library only, about 8 seconds:

- **Unit tests (15)** drive `Maker` with no sockets: session limits and cap,
  first quotes (tick-aligned, inside the spread, right sizes), keeping an
  order at the same price and cancel-replace when the price moves, the
  message budget for 1/2/3/5 messages per step, room stops the increasing
  side, open orders are reserved, inventory skew moves quotes both ways,
  heavy inventory crosses the touch to cut, volatility widens then tightens
  the spread, own orders removed from the book we read, ack/fill/cancel
  bookkeeping, blind market probe, flatten quotes and the missing-side case,
  malformed input.
- **Session tests (10)** run `bots/main.py` as a separate process against
  `SimSession` (localhost TCP): calm, random and mean-reverting markets
  end in profit; volatile and trending markets stay inside a small loss and
  never breach or freeze; tick 1, 5 and 10; a small inventory limit (10) with
  2 messages per step; a blind start; a forced `frozen` session (no orders
  after `frozen`); unknown/junk messages change nothing; a 1500-step session
  replies under 250 ms per step and ends flat.
- **Integration test (1)** starts our real exchange (`exchange/main.py`), puts
  a bridge in front of it that speaks the bot protocol, and checks that the
  bot's orders match, fill, cancel and flatten through the real engine with
  no protocol error.

Every session test also checks: no protocol error, no inventory breach, flat
inventory at the end, exit code 0, and at most `max_msgs_per_step` messages
before each `end_step`.

## Design decisions

- **Standard library only** (`argparse`, `json`, `math`, `socket`), Python
  3.11+. The Docker image needs no extra packages.
- **The strategy is a class (`Maker`) with no sockets.** The network loop
  only parses JSON and dispatches, so unit tests are fast and deterministic.
- **Own orders are subtracted from the book.** Without this, a skewed quote
  that becomes the best bid or ask would move the mid and feed back into the
  fair value. The bot reads only the other participants' book.
- **Fair value follows the mid quickly (`FAIR_ALPHA = 1.0`)** with a snap for
  moves over 1.5 ticks. A lagging fair value is how market makers lose in a
  trend, so the smoothed value is only a fallback if the alpha is lowered.
- **Trend and volatility widen the spread instead of predicting direction.**
  An earlier version leaned the fair value along the drift; it helped our
  trending test and hurt the random and reverting ones, so it was removed.
- **Inventory control in three layers**: the reservation skew moves both
  quotes; above `SOFT_UTIL` (25%) of capacity the increasing side gets no
  room; above `REDUCE_UTIL` (15%, at least one unit) the reducing quote turns
  marketable at the touch. Open and pending orders count as room used, which
  is what makes a breach impossible even if a cancel and a replacement race.
- **Cancel and replace in one batch, cancels first.** The engine processes
  messages in order, so the old order is gone before the new one arrives and
  the quote keeps up with the book. A new order on a side waits if an older
  cancel on that side is still unanswered.
- **Keep the order if the price is unchanged.** Message budget is spent only
  on real changes, and the resting order keeps its queue position.
- **Marketable orders never rest through the touch.** The price is capped at
  the opposite best quote, so a remainder can only rest at the touch.
- **Flatten with a limit order at the touch, sized to the visible quantity
  there.** No market orders are needed (some engines treat them differently)
  and a remainder cannot rest far from the market.
- **Blind probe is small and bounded**: one unit per side, at most one unit
  held, 4 ticks wide. If the hidden market is empty at the start but trades
  at a very different price, the worst case is one unit of loss; if the
  market never shows prices, the bot sends no orders.

## Known limitations

- The simulator in `bots/tests/simulator.py` is our own test tool, not the
  organisers' simulator; the hidden 10-session bot test was not run here.
- The bot is tuned on `max_inventory = 100` and sizes around 1–20 units. With
  a much larger limit the quote size stays `capacity // 20`, which may be
  smaller than the flow; with a very small limit (≤ 10) inventory is capped
  at one or two units and profit is tiny.
- In strongly trending markets the bot widens its spread and keeps inventory
  near zero; in our simulator those sessions end between a small loss and a
  small gain, not a sure profit.
- The blind anchor is 10000 paise, taken from the spec examples. It is only
  used when the simulator sends no book and no trades at all.
- The bot assumes one market per session and one bot process per session: it
  exits on `session_end`, like the starter bot.
- No knowledge of the organisers' scoring; `penalty` in our simulator is
  always 0, and the bot flattens only because ending flat is the safe choice.
