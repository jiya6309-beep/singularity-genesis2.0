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
| W1-C | 50+ NSE stocks, 5 years of daily prices, clean export | Columns `date,ticker,open,high,low,close,volume`; 50 tickers; 5 years; one row per date and ticker; oldest first | `data/prices.csv`: 57,833 rows, 50 tickers, 1,236 dates, 2021-12-24 to 2026-12-24, sorted by date then ticker; sha256 (LF line endings, as git stores it) `011ccb60dbbae3a8c5160ca7b5d0da1bf1628870c189e8ebae9c13b68dc0303a` | Pass |
| W1-D | Splits and bonuses adjusted once; one checked by hand | No price jump at any split/bonus date; hand calculation agrees with the file | 16 split/bonus events in the raw files; close move on each event date is between −5.0% and +7.8% (limit 25%), so the source is already adjusted and we do not adjust again. **WIPRO 1:1 bonus, ex-date 2024-12-03:** real NSE close 2024-12-02 ₹584.55 (Moneycontrol, Business Standard, India Today) → 584.55 / 2 = 292.28; our file 2024-12-02 = 292.27 (1 paisa rounding in the source); next day 291.65 (−0.2%) | Pass |
| W1-E | Every one-day move of 20% or more is logged | No one-day close move of 20% or more unless it is listed as a known real move | 5 moves of 20% or more, all kept as-is and listed in `KNOWN_MOVES` in `data/scripts/build_prices.py`: TMPV 2025-10-14 −40.2% (660.75 → 395.45; demerger of the CV business, 1:1), MOTHERSON 2022-01-14 +28.6% (64.15 → 82.47), PFC 2024-06-04 −23.1% (554.80 → 426.75), APLAPOLLO 2026-11-23 −21.3% (2,121.60 → 1,670.00), PAYTM 2024-02-02 −20.0% (609.00 → 487.20). None is a split or bonus (W1-D split check passes). No other move reaches 20% | Pass |
| W1-F | No bad rows, no duplicate dates, no long gaps | Each stock: dates strictly increasing, `low ≤ open, close ≤ high`, no gap over 10 calendar days | 3 rows with empty values dropped on 2026-01-15 (LINDEINDIA, PAGEIND, RUBICON): 57,836 raw rows → 57,833. All remaining rows pass. 7 stocks start later (new listings, not replaced): RUBICON 2025-10-16, JAINREC 2025-10-06, AEGISVOPAK 2025-06-02, AIIL 2024-04-23, DOMS 2023-12-20, PARADEEP 2022-05-27, CHOICEIN 2022-04-08. LINDEINDIA and PAGEIND start on 2021-12-24 but miss 2026-01-15 (1,235 days each). The other 41 stocks cover all 1,236 dates. Largest gap inside one stock: 5 days (2022-04-13 to 2022-04-18) | Pass |
| W1-G | Rebuild from README gives the same table | Run the 3 scripts from the repo root; all checks pass | Run on 2026-12-24: `python data/scripts/select_stocks.py` → 50 rows; `python data/scripts/fetch_prices.py` → 50 / 50 symbols; `python data/scripts/build_prices.py` → 57,833 rows, 1,236 dates, 2021-12-24 to 2026-12-24, and "All sanity checks passed." Rebuilt from fresh raw files on 2026-12-24: 57,833 rows, 16 splits checked, 3 rows dropped, same rows and same LF sha256 as W1-C | Pass |
| W1-H | Validator check: one bonus worked out by hand | WIPRO 2024-12-02: 584.55 / 2 = 292.28 | `data/prices.csv` shows 292.27 (1 paisa rounding). Checked by Jiaa on 2026-12-25 | Pass |
| W1-I | Validator check: 10 random closes against NSE | Our close equals the NSE close | 10 of 10 agree with the NSE security-wise archive: CUMMINSIND, BANKINDIA, BSE, CESC, BHARTIARTL, DABUR, TMPV, PAYTM, PAGEIND, TATAELXSI (dates from 2026-11-17 to 2026-12-24). The guide suggests 20; we checked 10. Checked by Jiaa on 2026-12-25 | Pass |

### Lab — five-day account replay

The lab evidence is in [`backtester/lab1/my_stock/VALIDATION.md`](./backtester/lab1/my_stock/VALIDATION.md):
our own rule (buy 3 shares at the open on day 1, sell 3 at the open on day 3) gives final equity 1017.27 on the five days of PARADEEP, and tests A–E and E2 pass. Re-checked by Nirav on 2026-12-28 after the rule change in PR #9. The practice starter (`practice/run.py`) still matches `practice/expected.txt`.

## Run record

- Date and reviewer: 2026-12-24; Lab 1 re-checked on 2026-12-28 after the rule change (PR #9). Data pipeline built by Nirav (@maybenirav); reviewer and validator Jiaa (@jiya6309-beep). Lab 1 program in `backtester/lab1/` written by Jiaa (@jiya6309-beep); reviewed and validated by Nirav (@maybenirav). Lab 2 order book in `exchange/lab2/` written by Jiaa (@jiya6309-beep); tests run and validation signed by Nirav (@maybenirav).
- Commit, OS and Python version: `main` at `2bade23` (Week 1 final `cc895dd`, plus PR #9–#11 merged on 2026-12-28: own Lab 1 rule, submission starter files, `.gitattributes`); Python 3.12 for the data pipeline and lab 2, standard library only (no pandas or yfinance); run on Windows PowerShell and Linux. Data and Lab 2 results were first run on `73a8f9d` and PR #7.
- Evidence: command outputs in `data/README.md`, `backtester/lab1/my_stock/VALIDATION.md` and `exchange/lab2/VALIDATION.md`; file hashes above.

## Limits

Week 0 checks cover repository setup only. Week 1 checks cover the 50-stock sample and the daily price table; they do not cover the backtest rules, which come next. The lab covers arithmetic on five days only and says nothing about profit. Yahoo Finance is the only price source; the TMPV demerger is not adjusted; 7 stocks start later and 2 miss 2026-01-15; the data ends on 2026-12-24.
