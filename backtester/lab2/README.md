# Week 2, Guide 01 lab: multi-stock daily replay engine

Owner: Nirav (@maybenirav) | Validator: Jiaa (@jiya6309-beep)

This folder is our hand-in for the Week 2 Guide 01 lab ("One account, two stocks").
It has our own replay engine in Python, the six-day worksheet filled by hand, the
design notes, the validation log and the saved run outputs.

This lab is separate from the real 50-stock backtester in [`../main.py`](../main.py).
The lab uses two made-up stocks (A and B) with a price on every day.

## Setup

- Python 3 (3.12 used here). Standard library only. Nothing to install.
- Open a terminal inside this folder: `backtester/lab2`.

## Files

| File | What it is |
| ---- | ---------- |
| `engine.py` | Our replay engine. Whole shares, sells first, A–Z order, slippage and fee |
| `prices.csv` | Lab prices: 2 stocks, 6 days, made-up data from the guide |
| `weights.csv` | The manual plan from the guide (the "base" run) |
| `hold.csv` | Buy-and-hold plan: 40% A, 40% B on day 1, no more decisions |
| `cross.csv` | Moving-average crossover plan (2-day average above 3-day average) |
| `strategy` | The guide's Contract 1 example program that writes `hold.csv` and `cross.csv` |
| `verify.py` | The guide's checker: runs every folder in `tests/` and the look-ahead check |
| `tests/` | Test cases. Each folder has `prices.csv`, `weights.csv`, `rates.txt`, `expected.txt` |
| `tests/sell_all_wait/` | Our own test: buy, then sell everything, then days with no decisions |
| `worksheet.csv` | The six days worked out by hand: shares, cash, fees, equity, next orders |
| `outputs/` | Saved engine outputs, each file name shows its fee and slippage |
| `DESIGN.md` | How the engine works, edge cases, and what we do differently |
| `VALIDATION.md` | Predictions written before each run, results, and the validator sign-off |

## File formats

`prices.csv`: `date,ticker,open,high,low,close,volume`. The engine uses `open` (fill
price) and `close` (valuation). High, low and volume are not used.

`weights.csv`: `date,ticker,target_weight`. A date with rows is a decision made
after that day's close; the rows must list every stock exactly once. A weight of 0
means sell all. A date with no rows means keep what you hold. Weights are 0 or more
and add up to at most 1.

Engine output lines:

    FILL date ticker shares price fee     (shares < 0 means a sale)
    DAY  date cash equity                 (at the close)

## Commands and expected output

Run from `backtester/lab2`. On Windows use `python`; here we used `python3`.

Manual plan (fee 0.001, slippage 0):

    python engine.py prices.csv weights.csv 0.001 0

Last line: `DAY 2026-01-12 1063.9300 1063.9300`.

Buy and hold:

    python engine.py prices.csv hold.csv 0.001 0

Last line: `DAY 2026-01-12 199.2000 1007.2000`.

Crossover:

    python engine.py prices.csv cross.csv 0.001 0

Last line: `DAY 2026-01-12 615.8490 930.8490`.

Stress run (fee 0.001, slippage 0.002) on the manual plan:

    python engine.py prices.csv weights.csv 0.001 0.002

Last line: `DAY 2026-01-12 1059.7901 1059.7901`.

No fees, no slippage:

    python engine.py prices.csv weights.csv 0 0

Last line: `DAY 2026-01-12 1066.0000 1066.0000`.

Run every check (11 guide tests, our own test, look-ahead check):

    python verify.py python engine.py

Expected: 13 `PASS` lines and `All checks passed.`

Re-make `hold.csv` and `cross.csv` with the guide's strategy (write to a new name):

    python strategy --data prices.csv --out myhold.csv
    python strategy --data prices.csv --out mycross.csv --mode cross

## Saved outputs

| File | Fee | Slippage | Final equity |
| ---- | --- | -------- | ------------ |
| `outputs/manual_fee_0.001_slip_0.txt` | 0.001 | 0 | 1063.9300 |
| `outputs/hold_fee_0.001_slip_0.txt` | 0.001 | 0 | 1007.2000 |
| `outputs/cross_fee_0.001_slip_0.txt` | 0.001 | 0 | 930.8490 |
| `outputs/stress_fee_0.001_slip_0.002.txt` | 0.001 | 0.002 | 1059.7901 |
| `outputs/free_fee_0_slip_0.txt` | 0 | 0 | 1066.0000 |

All five outputs match the guide's expected files line for line.

## The six days in one line each

| Date | What happened | Equity |
| ---- | ------------- | ------ |
| 05 Jan | No order from yesterday. Evening: 40% A, 30% B → target 4 A, 6 B | 1000.000 |
| 06 Jan | Buy 4 A at 102 and 6 B at 49, fee 0.702. Evening: 0% A, 60% B → sell 4 A, buy 6 B | 1025.298 |
| 07 Jan | Sell 4 A at 108 first, then buy 6 B at 50, fee 0.732. No decision | 1052.566 |
| 08 Jan | No trade. B goes 52 → 55, so 12 shares gain ₹36. Evening: 0% A, 0% B | 1088.566 |
| 09 Jan | Sell 12 B at 53, fee 0.636. No decision | 1063.930 |
| 12 Jan | Last day: no trade. Evening's 50% A never fills | 1063.930 |

Gain before fees: 4 × (108 − 102) + 6 × (53 − 49) + 6 × (53 − 50) = 24 + 24 + 18 = 66.
Fees: 0.702 + 0.732 + 0.636 = 2.070. Net gain 63.930, return 6.393%.

## Real 50-stock data

The lab data is two made-up stocks with a price on every day. The rules for real
NSE data (missing rows, late listings, suspensions, splits, delistings) are in
`DESIGN.md`. Our 50-stock backtester for real data is [`../main.py`](../main.py).
