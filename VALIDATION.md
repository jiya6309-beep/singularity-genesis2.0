# Validation log

This file records evidence that our work really runs and produces the claimed results.
Each case has a stable ID, an expected result calculated independently, an observed result,
and a status. Keep `Not run` until there is real evidence.

## Week 0 — Repository setup

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W0-A | Shared repo exists with collaborators added | Repo with both members | - | Not run |
| W0-B | `main` is protected by a ruleset | PR required, 1 approval, no force push | - | Not run |
| W0-C | `.gitignore`, `CODEOWNERS`, PR template present | All three files on `main` | - | Not run |
| W0-D | Nirav merges one pull request | Merged PR by Nirav | - | Not run |
| W0-E | Jiaa merges one pull request | Merged PR by Jiaa | - | Not run |

## Week 1 — Data pipeline (Contract 1)

### Stock selection

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W1-A | 50 NIFTY 500 stocks picked by stratified random sampling, no hand picks | 50 unique symbols; quota = 50 × sector size / 500, rounded so the total is exactly 50; seed 20261218; same output on every run | `data/selected_50.csv`: 50 unique symbols, 20 sectors (10 Financial Services, 7 Capital Goods, 4 Auto, 4 Healthcare, 3 FMCG, 3 Chemicals, 3 IT, rest 1–2). Quota table and final list in `README.md`. Re-run on 2026-12-24 with seed 20261218 gave the same file (sha256 `832883ac75a01819dad72241462c0413b70cf9a093ff87ead2fc646623c15602`) | Pass |
| W1-B | Raw files kept untouched, not committed | One raw file per selected stock in `data/raw/`, ignored by git | 50 raw JSON files in `data/raw/`; `data/raw/` is in `.gitignore` and not in the repo | Pass |

### Price table

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W1-C | 50+ NSE stocks, 5 years of daily prices, clean export | Columns `date,ticker,open,high,low,close,volume`; 50 tickers; 5 years; one row per date and ticker; oldest first | `data/prices.csv`: 57,805 rows, 50 tickers, 1,236 dates, 2021-12-20 to 2026-12-18, sorted by date then ticker; sha256 `0aa96ec71d6524d1cd94671926cc35b84540b609cd59d5ef8b6af5acf1b850d9` | Pass |
| W1-D | Splits and bonuses adjusted once; one checked by hand | No price jump at any split/bonus date; hand calculation agrees with the file | 16 split/bonus events in the raw files; close move on each event date is between −5.0% and +7.8% (limit 25%), so the source is already adjusted and we do not adjust again. **WIPRO 1:1 bonus, ex-date 2024-12-03:** real NSE close 2024-12-02 ₹584.55 (Moneycontrol, Business Standard, India Today) → 584.55 / 2 = 292.28; our file 2024-12-02 = 292.27 (1 paisa rounding in the source); next day 291.65 (−0.2%) | Pass |
| W1-E | No unexplained huge one-day move | No one-day close move beyond ±35%, unless it is a recorded real event | Only TMPV 2025-10-14 (−40.2%), demerger of the CV business; kept as-is and listed in `KNOWN_MOVES` in `data/scripts/build_prices.py` | Pass |
| W1-F | No bad rows, no duplicate dates, no long gaps | Each stock: dates strictly increasing, `low ≤ open, close ≤ high`, no gap over 10 calendar days | 3 rows with empty values dropped (57,808 → 57,805). All remaining rows pass. 7 stocks start later (new listings, not replaced): RUBICON 2025-10-16, JAINREC 2025-10-06, AEGISVOPAK 2025-06-02, AIIL 2024-04-23, DOMS 2023-12-20, PARADEEP 2022-05-27, CHOICEIN 2022-04-08. The other 43 cover all 1,236 dates | Pass |
| W1-G | Rebuild from README gives the same table | Run the 3 scripts from the repo root; all checks pass | Run on 2026-12-24: `python data/scripts/select_stocks.py` → 50 rows; `python data/scripts/fetch_prices.py` → 50 / 50 symbols; `python data/scripts/build_prices.py` → "All sanity checks passed." | Pass |

### Lab — five-day account replay

The lab evidence is in [`backtester/lab1/my_stock/VALIDATION.md`](./backtester/lab1/my_stock/VALIDATION.md):
practice output matches `expected.txt`, own five days on PARADEEP end at 1032.75, and tests A–E pass.

## Run record

- Date and reviewer: 2026-12-24. Data pipeline built by Nirav (@maybenirav); reviewer and validator Jiaa (@jiya6309-beep). Lab program in `backtester/lab1/` written by Jiaa (@jiya6309-beep); reviewed and validated by Nirav (@maybenirav).
- Commit, OS and Python version: commit `data/week1-pipeline` merged to `main` on 2026-12-24; Python 3.12, standard library only (no pandas or yfinance); run on Windows PowerShell and Linux.
- Evidence: PR link and command outputs in `data/README.md`; file hashes above.

## Limits

Week 0 checks cover repository setup only. Week 1 checks cover the 50-stock sample and the daily price table; they do not cover the backtest rules, which come next. The lab covers arithmetic on five days only and says nothing about profit. Yahoo Finance is the only price source; the TMPV demerger is not adjusted; 7 stocks have a shorter history; the data ends on 2026-12-18.
