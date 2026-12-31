# Backtester design (Week 2, Guide 01 lab)

Owner: Nirav (@maybenirav) | Validator: Jiaa (@jiya6309-beep)

Engine: [`engine.py`](./engine.py), Python 3 standard library only.

## The path from data to equity

    prices.csv ──┐
                 ├─> prices[date][ticker] = row        (one row per date and ticker)
    weights.csv ─┘        │
                          v
    After the close of a decision day:
        equity   = cash + Σ (held[ticker] × close[ticker])
        target   = floor(equity × weight / close)      (whole shares, same equity for all)
        pending  = target                              (orders = target − held)
                          │
                          v
    Next day's open (sells first, tickers A–Z):
        sell: fill = open × (1 − slippage); cash += qty × fill − fee
        buy : fill = open × (1 + slippage); qty cut to what cash can pay for;
              cash −= qty × fill + fee
        fee = |qty| × fill × fee_rate
                          │
                          v
    At the close:
        equity = cash + Σ (held[ticker] × close[ticker])   -> DAY line

## What the engine remembers between days

- `cash`: one pile of cash for the whole account. Changes only on a fill.
- `held[ticker]`: whole shares owned. Starts at 0. Changes only on a fill.
- `pending[ticker]`: target shares set after the last close with a decision.
  It is used once, at the next open, and then cleared. A day with no decision
  clears nothing and sets nothing, so holdings just drift with prices.

All three are set at a known time: cash and held after the open trades, pending
after the close. Nothing uses a price from a later day.

## Sizing and rounding

- Target shares = `floor(equity × weight / today's close + 1e-10)`. The tiny
  1e-10 stops a value like 11.9999999 from rounding down to 11.
- The order is `target − held`, so a sale is a negative order. If target equals
  held, nothing trades and no fee is charged.
- Every target uses the same equity (cash + all holdings at today's close),
  worked out once before any target. Row order in the files does not matter:
  days are sorted, tickers are sorted.
- When cash runs short: a buy is cut to
  `floor(cash / (fill × (1 + fee_rate)) + 1e-10)` shares, fee included. The
  rest of the order is dropped and never retried. Leftover cash stays in cash.
- Sells run before buys, so sale money is in the cash pile before any buy.
  Two buys that both want the last rupees are filled in A–Z order; this is
  fixed so two runs always match.

## Costs

- Fee rate (default 0.001, or the third argument) is charged on every buy and
  every sale: `fee = |shares| × fill price × fee_rate`.
- Slippage (default 0, or the fourth argument) changes the fill price, not the
  fee rate: buys pay `open × (1 + slippage)`, sales get `open × (1 − slippage)`.
  The fee is then charged on that adjusted price.
- Both are charged at the open, when the fill happens. No trade, no cost.
- Order of trades on one day: all sells in A–Z order, then all buys in A–Z order.

## Edge cases

| Case | What the engine does |
| ---- | -------------------- |
| Exit (weight 0) | Target is 0 shares, so the whole holding is sold at the next open |
| Day with no decision | No trade; holdings drift; cash stays |
| Last day's decision | Targets are computed after the close but never fill (no next day). No invented sale |
| Missing price row on a day | Stop with an error (`should have exactly one price row…`) |
| Repeated date + ticker row | Stop with an error (`duplicate row…`) |
| Non-positive or non-numeric open/close | Stop with an error (`bad open/close…`) |
| Decision date with no prices | Stop with an error |
| Decision that misses a stock, or lists it twice | Stop with an error |
| Negative weight, or weights adding up to more than 1 (tolerance 1e-10) | Stop with an error |
| New or removed stock | Not supported in the lab: the stock list is fixed from the first day, and any day with a different list stops the run |
| Fee or slippage outside 0…1 | Stop with an error |

## Rules for the real 50-stock NSE data

The lab data is tidy. Before running the same loop on `data/prices.csv`, decide:

- **Trading days:** list the real NSE trading days, including special weekend
  sessions. Check exactly one row per stock per day. Flag duplicates, high below
  low, negative volume, and gaps before running.
- **Not listed yet:** mark the stock as not listed. Wait until it has enough
  history before giving it a signal. Do not fill a missing price with a later one.
- **Row missing:** check the source. If the gap cannot be explained, stop the run.
- **Suspended or no volume:** do not trade it. Waiting orders for it are dropped
  and it is valued at its last known close.
- **Split or dividend:** keep prices and share counts on the same basis; do not
  adjust the same event twice. Our `data/prices.csv` is already split/bonus
  adjusted from the source, so we do not adjust again.
- **Delisted:** keep the holding in the history and record what it was actually
  sold or settled for.
- **Look-ahead:** moving averages are computed per stock from closes up to the
  decision date only.
- **Survivorship:** today's 50-stock list is used as it stands; we say so.
  The list date, pick rule, seed and tickers are in the root `README.md`.

Our real-data backtester [`../main.py`](../main.py) follows Backtester spec v1,
which has its own rules R1–R12 for these cases (fractional shares, tolerance for
costs).

## Changes from the guide

- None in the rules. The engine follows the guide's loop: sells then buys,
  A–Z order, floor targets from one closing equity, 1e-10 before floor, buy cut
  by available cash, no retry, last day's decision never fills.
- Small additions: fee and slippage default to 0.001 and 0 when only two
  arguments are given; bad input stops with a clear error line; comments in the
  code explain each step.
