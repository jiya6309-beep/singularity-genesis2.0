# Backtester

Owner: Nirav (@maybenirav)
Validator: Jiaa (@jiya6309-beep)

## What it does

Replays a target-weight portfolio over daily prices and writes the equity curve
for every trading date. It follows Backtester spec v1 (`docs/backtester_spec_v1.md`),
rules R1–R12.

## Inputs and outputs

| File | Columns | Notes |
|---|---|---|
| `prices.csv` | `date,ticker,open,high,low,close,volume` | Dates `YYYY-MM-DD`; UTF-8 BOM and Windows line endings accepted |
| `weights.csv` | `date,ticker,weight` | Weights decided after the close of `date`; a header-only file is valid |
| `equity.csv` | `date,equity` | One row per trading date in `prices.csv`, oldest first, marked at the close |

## How to run it

From the repo root:

    python backtester/main.py --prices prices.csv --weights weights.csv --cash 1000000 --cost 0.001 --out equity.csv

or with the spec command (`./backtest` wrapper at the repo root):

    ./backtest --prices prices.csv --weights weights.csv --cash 1000000 --cost 0.001 --out equity.csv

`horizon.yaml` uses the first form in its `backtest:` line.

## How to test it

From the repo root:

    python -m unittest discover -s backtester/tests -v

The 21 tests in `backtester/tests/test_backtester.py` cover every rule with
hand-calculated numbers: basic share/cash accounting, next-open execution with
no look-ahead (R1), full target replacement (R2), drift between rebalances (R3),
target size from the drifted value at the open (R4), two-sided costs (R5), no
trade when target equals holding (R6), halted or missing tickers and the
last-close mark (R7, R10), weights dated on the last date (R8), weights on a
non-trading date or before the first price date, latest weights date before one
open, residual cash, fractional shares, cash dipping only by costs (R12),
zero weights, BOM, CRLF and unsorted rows (R11).

## Design decisions

- **Standard library only** (`csv`, `bisect`, `argparse`). No pandas or numpy,
  so the Docker image needs no extra packages.
- **One schedule pass.** Each weights date is mapped once to the first trading
  date strictly after it (`bisect_right`). Several weights dates that map to the
  same open overwrite in date order, so the latest one executes (R1 + R9).
- **Dicts keyed by date and ticker.** Lookups by date and ticker make input row
  order irrelevant (R11) and make "no row on this date" a single check (R7, R10).
- **Held tickers with no row on the execution date are left out of V** (R4 + R7
  clarified) and skipped in the trade loop: their shares stay and the target lapses.
- **No rescaling, no cash floor** (R12): full weights can leave cash at minus the
  rebalance's costs. A rebalance only trades tickers that are held or targeted.
- **Rounding:** shares and cash are full-precision floats; equity is printed with
  10 decimal places, far inside the 1e-6 relative tolerance of the tests.

## Known limitations

- Weights are assumed valid per R12 (at least 0, sum at most 1 per date); invalid
  weights are not rejected.
- A ticker without a close on a date is marked at its last known close; a held
  ticker with no earlier close at all would be marked at 0.
- If the same `(date, ticker)` appears twice in `weights.csv`, the last row read wins.
