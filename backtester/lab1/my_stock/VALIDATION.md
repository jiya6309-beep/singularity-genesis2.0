# Validation log — five-day account replay

Validator: Nirav (@maybenirav) | Date: 2026-12-24 | Commit: `73a8f9d` (main after PR #6; `my_run.py` is the same as in `7e7e2d8`)

Command: `python my_run.py` inside `backtester/lab1/my_stock/` (Python 3.12, Windows PowerShell).
Tests 0b and A–E run the practice price file `backtester/lab1/practice/lab_prices.csv` with the same program `my_stock/my_run.py` in a temporary folder; repo files are not changed. Expected values were worked out before running.

| Test | What I changed | Expected (worked out before running) | Got | Pass/Fail |
|------|----------------|--------------------------------------|-----|-----------|
| 0 | Nothing (our own 5 days, PARADEEP) | Final equity 1032.75 | final line `2026-12-18 -5 0 0.77 1032.75 1032.75 1.67 1.66`; all 5 lines equal `actual.txt` | Pass |
| 0b | Practice file, nothing | Matches `expected.txt` | all 5 lines match `expected.txt` (`diff` shows no difference) | Pass |
| A | Fee rate to 0 | Final 1040.00 (40.00 profit, no fees) | `2026-01-09 -5 0 0.00 1040.00 1040.00 0.00 0.00` | Pass |
| B | All prices to 100 | Final 999.00 (buy fee 0.50 + sell fee 0.50) | `2026-01-09 -5 0 0.50 999.00 999.00 0.00 0.00` | Pass |
| C | Last open 110 to 90 | Days 1–4 unchanged; sale 5 × 90 = 450, fee 0.45; final 489.49 + 450 − 0.45 = 939.04 | `2026-01-09 -5 0 0.45 939.04 939.04 0.00 0.00`; days 1–4 same as `expected.txt` | Pass |
| D | Day 3 close to 0 | Must stop with "Bad price on 2026-01-07" | prints day 1 and day 2 only, then stops: `Bad price on 2026-01-07`, exit code 1 | Pass |
| E | Day 2 row copied twice (added at the end, 6 rows) | Must stop: program checks that there are exactly 5 days | no table printed, stops: `Need exactly 5 days, found 6`, exit code 1 | Pass |
| E2 | Day 3 row replaced by a second copy of day 2 (5 rows, one date twice) | Must stop: program checks dates are different and oldest first | no table printed, stops: `Dates must all be different, oldest first`, exit code 1 | Pass |

## Problems found and how they were fixed

- The first practice program (`practice/my_run.py`, branch `backtester/lab1`) counted rows, not days. With the day 2 row copied at the end, it did not stop: it read the copy as a 6th day and printed 6 lines. Fixed in commit `b80cf34` before PR #4 merged: stop unless there are exactly 5 days, all dates different and oldest first. The fixed program is `my_stock/my_run.py`. This PR removes `practice/my_run.py` and `practice/actual.txt`, so `practice/` holds only the starter files again. Tests E and E2 pass on the fixed program.
- Test C confirms that a later price (day 5 open) never changes days 1–4.

## Not checked yet

- Intraday prices, slippage, partial fills, more than one stock.

Signed: Nirav (@maybenirav)
