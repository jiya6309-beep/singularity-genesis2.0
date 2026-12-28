# Validation log

This file records evidence that our work really runs and produces the claimed results.
Each case has a stable ID, an expected result calculated independently, an observed result,
and a status. Keep `Not run` until there is real evidence.

## Week 0 — Repository setup

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W0-A | Shared repo exists with collaborators added | Repo with both members | Public repo `jiya6309-beep/singularity-genesis2.0`; Jiaa is owner, `@maybenirav` is collaborator | Pass |
| W0-B | `main` is protected by a ruleset | PR required, 1 approval, no force push | Ruleset `protect-main` active on `main`: pull request with 1 approval, block force push, block deletion. PR #1 was merged before the ruleset became active and has no recorded approval; PR #2 was merged after it with an approval | Pass |
| W0-C | `.gitignore`, `CODEOWNERS`, PR template present | All three files on `main` | All three files on `main` (PR #1, merge commit `cd3f6d0`) | Pass |
| W0-D | Nirav merges one pull request | Merged PR by Nirav | PR #2 merged by `@maybenirav` (merge commit `fb55b35`) | Pass |
| W0-E | Jiaa merges one pull request | Merged PR by Jiaa | PR #1 merged by `@jiya6309-beep` (merge commit `cd3f6d0`) | Pass |
## Week 1 — Data pipeline (Contract 1)

### Stock selection

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W1-A | 50 NIFTY 500 stocks picked by stratified random sampling, no hand picks | 50 unique symbols; quota = 50 × sector size / 500, rounded so the total is exactly 50; seed 20261218; same output on every run | `data/selected_50.csv`: 50 unique symbols, 20 sectors (10 Financial Services, 7 Capital Goods, 4 Auto, 4 Healthcare, 3 FMCG, 3 Chemicals, 3 IT, rest 1–2). Quota table and final list in `README.md`. Re-run on 2026-12-24 with seed 20261218 gave the same 50 stocks (sha256 of the file on `main`, LF line endings: `b32e2cc08f4397e92020982d0c84c359f85c1026a717f7fc53ab8a309c85ae58`) | Pass |
| W1-B | Raw files kept untouched, not committed | One raw file per selected stock in `data/raw/`, ignored by git | 50 raw JSON files in `data/raw/`; `data/raw/` is in `.gitignore` and not in the repo | Pass |

### Price table

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W1-C | 50+ NSE stocks, 5 years of daily prices, clean export | Columns `date,ticker,open,high,low,close,volume`; 50 tickers; 5 years; one row per date and ticker; oldest first | `data/prices.csv`: 57,727 rows, 50 tickers, 1,234 dates, 2021-12-24 to 2026-12-24, sorted by date then ticker; sha256 (LF line endings, as git stores it) `3ba311331fe589517a76c628dd4739586c94373013525d512da64e8e8314e7e7`. 106 fake rows removed on 2026-12-28 (see W1-F) | Pass |
| W1-D | Splits and bonuses adjusted once; one checked by hand | No price jump at any split/bonus date; hand calculation agrees with the file | 16 split/bonus events in the raw files; close move on each event date is between −5.0% and +7.8% (limit 25%), so the source is already adjusted and we do not adjust again. **WIPRO 1:1 bonus, ex-date 2024-12-03:** real NSE close 2024-12-02 ₹584.55 (Moneycontrol, Business Standard, India Today) → 584.55 / 2 = 292.28; our file 2024-12-02 = 292.27 (1 paisa rounding in the source); next day 291.65 (−0.2%) | Pass |
| W1-E | Every one-day move of 20% or more is logged | No one-day close move of 20% or more unless it is listed as a known real move | 5 moves of 20% or more, all kept as-is and listed in `KNOWN_MOVES` in `data/scripts/build_prices.py`: TMPV 2025-10-14 −40.2% (660.75 → 395.45; demerger of the CV business, 1:1), MOTHERSON 2022-01-14 +28.6% (64.15 → 82.47), PFC 2024-06-04 −23.1% (554.80 → 426.75), APLAPOLLO 2026-11-23 −21.3% (2,121.60 → 1,670.00), PAYTM 2024-02-02 −20.0% (609.00 → 487.20). None is a split or bonus (W1-D split check passes). No other move reaches 20% | Pass |
| W1-F | No bad rows, no duplicate dates, no long gaps | Each stock: dates strictly increasing, `low ≤ open, close ≤ high`, no gap over 10 calendar days | Removed on 2026-12-28: 106 fake rows with volume 0 and open = high = low = close = previous close — 2024-01-15 (10 stocks), 2025-03-18 (47), 2025-04-11 (1, ETERNAL), 2025-04-15 (1, ETERNAL), 2026-01-15 (47); 2025-03-18 and 2026-01-15 disappear as dates. With the 3 empty rows dropped on 2026-01-15 (LINDEINDIA, PAGEIND, RUBICON): 57,836 raw rows → 57,727 rows, 1,234 dates. All remaining rows pass (no zero-volume flat row; `low ≤ open, close ≤ high`; no duplicate date). 7 stocks start later (new listings, not replaced): RUBICON 2025-10-16 (293 days), JAINREC 2025-10-06 (301), AEGISVOPAK 2025-06-02 (388), AIIL 2024-04-23 (661), DOMS 2023-12-20 (741), PARADEEP 2022-05-27 (1,129), CHOICEIN 2022-04-08 (1,161). ETERNAL 1,231 days; HOMEFIRST, JUBLINGREA, JWL, MOTHERSON, PAYTM, TEGA 1,233 days each. The other 36 stocks, including LINDEINDIA and PAGEIND, cover all 1,234 dates. Largest gap inside one stock: 7 days (ETERNAL, 2025-04-09 to 2025-04-16) | Pass |
| W1-G | Rebuild from README gives the same table | Run the 3 scripts from the repo root; all checks pass | Run on 2026-12-24: `python data/scripts/select_stocks.py` → 50 rows; `python data/scripts/fetch_prices.py` → 50 / 50 symbols; `python data/scripts/build_prices.py` → 57,833 rows, 1,236 dates, 2021-12-24 to 2026-12-24, and "All sanity checks passed." Rebuilt from fresh raw files on 2026-12-24: 16 splits checked, 3 empty rows dropped, sha256 `011ccb…`. On 2026-12-28 `build_prices.py` was changed to drop the 106 fake rows too and `data/prices.csv` was filtered to 57,727 rows, 1,234 dates, sha256 `3ba311331fe589517a76c628dd4739586c94373013525d512da64e8e8314e7e7`; the filter was checked on the stored table (106 rows removed, none left). A full raw rebuild was not re-run on 2026-12-28 | Pass |
| W1-H | Validator check: one bonus worked out by hand | WIPRO 2024-12-02: 584.55 / 2 = 292.28 | `data/prices.csv` shows 292.27 (1 paisa rounding). Checked by Jiaa on 2026-12-25 | Pass |
| W1-I | Validator check: 10 random closes against NSE | Our close equals the NSE close | 10 of 10 agree with the NSE security-wise archive: CUMMINSIND, BANKINDIA, BSE, CESC, BHARTIARTL, DABUR, TMPV, PAYTM, PAGEIND, TATAELXSI (dates from 2026-11-17 to 2026-12-24). The guide suggests 20; we checked 10. Checked by Jiaa on 2026-12-25 | Pass |

### Lab — five-day account replay

The lab evidence is in [`backtester/lab1/my_stock/VALIDATION.md`](./backtester/lab1/my_stock/VALIDATION.md):
our own rule (buy 3 shares at the open on day 1, sell 3 at the open on day 3) gives final equity 1017.27 on the five days of PARADEEP, and tests A–E and E2 pass. Re-checked by Nirav on 2026-12-28 after the rule change in PR #9. The practice starter (`practice/run.py`) still matches `practice/expected.txt`.

## Week 2 — Backtester (spec v1)

Component: `backtester/main.py` (built by Nirav `@maybenirav` on 2026-12-28; validator Jiaa `@jiya6309-beep`).
Local tests: `python -m unittest discover -s backtester/tests -v` → 21 / 21 pass on 2026-12-28.
Each number below is calculated by hand in the test comment.

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W2-A | Single stock, weight 1, no cost: cash, shares and value accounting | Cash 1000, day 1 open 100, close 110, day 2 close 130 → 10 shares; equity 1100, 1300 | `test_01`: 1100.0, 1300.0 | Pass |
| W2-B | Header-only weights keeps equity at the starting cash | 1234.56 on every trading date | `test_02`: 1234.56, 1234.56 | Pass |
| W2-C | Cost is charged on buys and sells (R5) | Buy 5 @100, cost 0.001 → equity 999.5; sell 5 @100 → 999.0 | `test_03`: 999.5, 999.0 | Pass |
| W2-D | Trade fills at the next open, no look-ahead (R1) | Weights dated day 1 execute at day 2 open 155; day 1 equity 1000; day 2 = 1000 / 155 × 160 = 1032.258… | `test_04`: 1000.0, 1032.258064516129 | Pass |
| W2-E | Weights before the first price date buy at the first open (R9) | Open 100, close 150 → 10 shares; equity 1500 | `test_05`: 1500.0 | Pass |
| W2-F | Weights on or after the last price date never execute (R8) | Equity stays 1000.0 | `test_06`: 1000.0, 1000.0 | Pass |
| W2-G | A held ticker absent from a rebalance is sold (R2) | 5 A + 10 B, next weights only A → 10 A; close 110 → 1100 | `test_07`: 1100.0 | Pass |
| W2-H | No trade between rebalances; holdings drift (R3) | 5 A + 10 B; day 2 closes 200 / 25 → 1250; day 3 unchanged → 1250 | `test_08`: 1000.0, 1250.0, 1250.0 | Pass |
| W2-I | Target sizes use the drifted value at the open (R4) | Day 2 open V = 5×200 + 5×100 = 1500 → 3.75 A, 7.5 B; closes 180 / 120 → 1575 | `test_09`: 1575.0 | Pass |
| W2-J | Held ticker with no row on the execution date is left out of V, not traded, target lapses; missing close marked at last close (R7, R10) | V = 5×200 = 1000 → A 2.5 shares, cash 500, B keeps 5; close 150: 500 + 2.5×150 + 5×100 = 1375; day 3 still 1375 | `test_10`: 1375.0, 1375.0 (day 3) | Pass |
| W2-K | Missing row is marked at the last known close (R10) | Day 2 B has no row, last close 100: 5×120 + 5×100 = 1100 | `test_11`: 1100.0 | Pass |
| W2-L | Weights on a non-trading date execute at the next open (R9) | Weights 5 Jan, next trading date 6 Jan open 120, close 130 → 1000 / 120 × 130 = 1083.333… | `test_12`: 1083.333333333333 (approx.) | Pass |
| W2-M | Weights before the first price date / several dates before one open (R9, R1+R9) | Open 50, close 60 → 1200; A=0.25 then A=1 before the first open → 10 shares → 1100 | `test_13`: 1200.0; `test_14`: 1100.0 | Pass |
| W2-N | Residual cash is kept; fractional shares allowed (R4, R12) | Weight 0.25: 2.5 shares + 750 cash, close 110 → 1025; open 300, close 330 → 1100 | `test_15`: 1025.0; `test_16`: 1100.0 | Pass |
| W2-O | Target ticker with no price row is not traded (R7) | A 0.5 and ZZZ 0.5 with no ZZZ row → 5 A + 500 cash; close 110 → 1050 | `test_17`: 1050.0 | Pass |
| W2-P | Cash dips below 0 only by costs; a zero weight buys nothing (R12, R6) | 10 shares @100, cost 0.001 → cash −1.0, equity 999.0; weight 0 → 1000.0 | `test_18`: 999.0; `test_19`: 1000.0 | Pass |
| W2-Q | Target equal to the current holding trades nothing (R6) | Flat prices, same weights twice → 1000.0, 1000.0 | `test_20`: 1000.0, 1000.0 | Pass |
| W2-R | BOM, CRLF and unsorted rows give the same answer (R11) | Same as W2-A: 1100.0, 1300.0 | `test_21`: 1100.0, 1300.0 | Pass |

## Run record

- Date and reviewer: 2026-12-24; Lab 1 re-checked on 2026-12-28 after the rule change (PR #9) and merged in PR #12. Data pipeline built by Nirav (@maybenirav); reviewer and validator Jiaa (@jiya6309-beep). Lab 1 program in `backtester/lab1/` written by Jiaa (@jiya6309-beep); reviewed and validated by Nirav (@maybenirav). Lab 2 order book in `exchange/lab2/` written by Jiaa (@jiya6309-beep); tests run and validation signed by Nirav (@maybenirav). On 2026-12-28 the 106 fake rows were removed from `data/prices.csv` and the Week 2 backtester was written by Nirav (@maybenirav); validator Jiaa (@jiya6309-beep).
- Commit, OS and Python version: `main` at `02c6ea9` (Week 1 final `cc895dd`; PR #9–#12 merged on 2026-12-28: own Lab 1 rule, submission starter files, `.gitattributes`, Lab 1 re-check); Python 3.12 for the data pipeline, lab 2 and the backtester, standard library only (no pandas or yfinance); run on Windows PowerShell and Linux. Data and Lab 2 results were first run on `73a8f9d` and PR #7.
- Evidence: command outputs in `data/README.md`, `backtester/lab1/my_stock/VALIDATION.md` and `exchange/lab2/VALIDATION.md`; backtester unit tests in `backtester/tests/test_backtester.py`; file hashes above.

## Limits

Week 0 checks cover repository setup only. Week 1 checks cover the 50-stock sample and the daily price table. The Week 2 backtester checks cover rules R1–R12 and the clarified cases on small hand-made tables; the mentor's hidden 19 cases were not run here. The lab covers arithmetic on five days only and says nothing about profit. Yahoo Finance is the only price source; the TMPV demerger is not adjusted; 7 stocks start later; the data ends on 2026-12-24. The 106 zero-volume flat rows are treated as fake and removed; a full raw rebuild from `data/raw` was not re-run on 2026-12-28.
