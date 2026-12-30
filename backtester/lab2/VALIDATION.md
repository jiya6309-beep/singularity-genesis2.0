# Validation log (Week 2, Guide 01 lab)

Validator: Jiaa (@jiya6309-beep) | Date: 2026-12-30 | Commit: this pull request
Language and version: Python 3.12 (standard library only) | Run command: `python engine.py prices.csv weights.csv 0.001 0`

Each prediction in the second column was written from the guide's expected list
and from hand arithmetic before the engine was run.

| Case | My prediction | What the engine printed | Pass/Fail |
|------|---------------|-------------------------|-----------|
| Six days by hand (worksheet.csv) | Final equity 1063.93. Cash 1000 → 297.298 (06) → 428.566 (07) → 1063.930 (09). Fees 0.702 + 0.732 + 0.636 = 2.070 | 05: 1000.0000; 06: 297.2980 / 1025.2980; 07: 428.5660 / 1052.5660; 08: 1088.5660; 09: 1063.9300; 12: 1063.9300. Total fees 2.0700 | Pass |
| tests/base, hold, cross | base 1063.9300, hold 1007.2000, cross 930.8490 | base 1063.9300; hold 1007.2000; cross 930.8490 | Pass |
| tests/free, stress | free 1066.0000 (no fees); stress 1059.7901 (fee 0.001, slippage 0.002) | free 1066.0000; stress 1059.7901 | Pass |
| tests/shuffle | Rows in reverse order give the same ledger as base: 1063.9300 | Identical to base, 1063.9300 | Pass |
| tests/cap | Buys 9 A at 102, not 10. Cash 81.0820, final 1089.0820 | FILL 9 A 102.0000 0.9180; DAY 2026-01-12 81.0820 1089.0820 | Pass |
| tests/future | A's last close changed while we hold nothing → same ledger as base | 1063.9300, same lines as base | Pass |
| tests/duplicate, missing, overweight | Stop with an error | All three exit non-zero with an error message | Pass |
| Changed close, unchanged past (verify.py) | Signals change from 8 Jan on; nothing before 8 Jan changes and the 8 Jan open fill stays the same | PASS | Pass |
| Our own test (`tests/sell_all_wait`) | Buy 4 A + 8 B at 6 Jan open (cash 199.2000). Sell all at 8 Jan open: +396 − 0.396 + 432 − 0.432 → cash 1026.3720. 9 Jan and 12 Jan: no decisions, no trade, same 1026.3720 | DAY 06 199.2000 / 1023.2000; DAY 07 199.2000 / 1015.2000; FILL 08 A −4 99.0000 0.3960; FILL 08 B −8 54.0000 0.4320; DAY 08 1026.3720; DAY 09 1026.3720; DAY 12 1026.3720 | Pass |

Full checker output (`python verify.py python engine.py`): 13 PASS lines
(base, cap, cross, duplicate, free, future, hold, missing, overweight,
sell_all_wait, shuffle, stress, changed close, unchanged past), then
`All checks passed.`

Repeat run: the same command twice gave identical output (diff empty).

Problems found, the fix commit, and the rerun:
None found. The engine matched all 11 guide tests, our own test and the look-ahead
check on the first full run (2026-12-30). While testing we confirmed `python` vs
`python3` only changes the command name, not the numbers.

Not checked yet:
- The validator's own independent run and sign-off.
- Real 50-stock NSE data (missing rows, late listings, splits). This lab covers
  only the two made-up stocks with a price every day; the real-data engine is
  [`../main.py`](../main.py) with its own tests.

Signed: ______________________ (validator: Jiaa @jiya6309-beep)
