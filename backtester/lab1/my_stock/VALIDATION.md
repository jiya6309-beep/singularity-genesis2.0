# Validation log — five-day account replay

Validator: Nirav (@maybenirav) | Date: 2026-12-28 | Commit: `2bade23` (main after PR #11; new rule in `my_run.py` from PR #9, commits `2ed16a4`, `aa68016`, `dd97c57`)

Rule checked: buy 3 shares at the open on day 1, hold on day 2, sell all 3 at the open on day 3, then stay in cash. Starting cash ₹1,000. Fee 0.1% of the traded value on each buy and each sale. This replaces the practice rule (buy 5 on day 2, sell 5 on day 5); the earlier log for the practice rule is replaced by this one.

Command: `python my_run.py` inside `backtester/lab1/my_stock/` (Python 3.12, Windows PowerShell).
Tests A–E and E2 run on the practice price file `backtester/lab1/practice/lab_prices.csv` with the same program `my_stock/my_run.py` in a temporary folder; repo files are not changed. Expected values were worked out before running.

| Test | What I changed | Expected (worked out before running) | Got | Pass/Fail |
|------|----------------|--------------------------------------|-----|-----------|
| 0 | Nothing (our own 5 days, PARADEEP) | Final equity 1017.27 = 1000 + 3 × (144.05 − 138.01) − 3 × 0.001 × (138.01 + 144.05) = 1017.27382; printed fees 0.41 + 0.43 | final line `2026-12-18 0 0 0.00 1017.27 1017.27 1.67 1.66`; all 5 lines equal `actual.txt` | Pass |
| A | Fee rate to 0 | Buy 3 × 98 = 294; sell 3 × 109 = 327; final 1000 + 33 = 1033.00 | `2026-01-05 3 3 0.00 706.00 1006.00 NA NA`, `2026-01-06 0 3 0.00 706.00 1036.00 10.00 9.53`, `2026-01-07 -3 0 0.00 1033.00 1033.00 -10.00 -10.54`, `2026-01-08 0 0 0.00 1033.00 1033.00 10.00 9.53`, `2026-01-09 0 0 0.00 1033.00 1033.00 0.00 0.00` | Pass |
| B | All prices to 100 | Buy fee 0.30, sell fee 0.30; final 1000 − 0.60 = 999.40 | `2026-01-05 3 3 0.30 699.70 999.70 NA NA`, `2026-01-06 0 3 0.00 699.70 999.70 0.00 0.00`, `2026-01-07 -3 0 0.30 999.40 999.40 0.00 0.00`, `2026-01-08 0 0 0.00 999.40 999.40 0.00 0.00`, `2026-01-09 0 0 0.00 999.40 999.40 0.00 0.00` | Pass |
| C | Last open 110 to 90 | Day 5 has no trade under our rule, so the output must not change: final 1032.38, same as the base run | all 5 lines equal the base run: `2026-01-05 3 3 0.29 705.71 1005.71 NA NA`, `2026-01-06 0 3 0.00 705.71 1035.71 10.00 9.53`, `2026-01-07 -3 0 0.33 1032.38 1032.38 -10.00 -10.54`, `2026-01-08 0 0 0.00 1032.38 1032.38 10.00 9.53`, `2026-01-09 0 0 0.00 1032.38 1032.38 0.00 0.00` | Pass |
| D | Day 3 close to 0 | Must stop with "Bad price on 2026-01-07" | prints day 1 and day 2 only, then stops: `Bad price on 2026-01-07`, exit code 1 | Pass |
| E | Day 2 row copied at the end (6 rows) | Must stop: program checks that there are exactly 5 days | no table printed, stops: `Need exactly 5 days, found 6`, exit code 1 | Pass |
| E2 | Day 3 row replaced by a second copy of day 2 (5 rows, one date twice) | Must stop: program checks dates are different and oldest first | no table printed, stops: `Dates must all be different, oldest first`, exit code 1 | Pass |

Base run of tests A and C (practice file, no change): `2026-01-05 3 3 0.29 705.71 1005.71 NA NA`, `2026-01-06 0 3 0.00 705.71 1035.71 10.00 9.53`, `2026-01-07 -3 0 0.33 1032.38 1032.38 -10.00 -10.54`, `2026-01-08 0 0 0.00 1032.38 1032.38 10.00 9.53`, `2026-01-09 0 0 0.00 1032.38 1032.38 0.00 0.00`.

## Re-check after the rule change (2026-12-28)

- Jiaa changed the rule in `my_run.py` (PR #9, merged as `b81feb7`) and updated `actual.txt` and `README.md`. Nirav, as validator, re-ran test 0 and tests A–E, E2 on `main` `2bade23`: all pass. `actual.txt` matches the output of `python my_run.py`.
- `practice/run.py` (starter practice rule) still matches `practice/expected.txt`; that file is not our program.

## Problems found and how they were fixed

- The first practice program (`practice/my_run.py`, branch `backtester/lab1`) counted rows, not days. With the day 2 row copied at the end, it did not stop: it read the copy as a 6th day and printed 6 lines. Fixed in commit `b80cf34` before PR #4 merged: stop unless there are exactly 5 days, all dates different and oldest first. The fixed program is `my_stock/my_run.py`. That PR removed `practice/my_run.py` and `practice/actual.txt`, so `practice/` holds only the starter files again. Tests E and E2 pass on the fixed program.
- Test C confirms that day 5 data does not change any line under our rule (we sell on day 3).
- Re-check on 2026-12-28 found no problem in the new rule code.

## Not checked yet

- Intraday prices, slippage, partial fills, more than one stock.

Signed: Nirav (@maybenirav)
