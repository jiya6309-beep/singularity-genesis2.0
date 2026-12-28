# Week 1 data: stock selection and price pipeline

Everything here can be rebuilt from the raw inputs with the three scripts in
`data/scripts/`. No hand edits are made to the data. Run the scripts from the
repo root.

## 1. Sources

| What | Where | Date taken |
|---|---|---|
| NIFTY 500 list with sectors | niftyindices.com `ind_nifty500list.csv` (500 rows) | 2026-12-18 |
| Daily prices, 5 years | Yahoo Finance chart API, `SYMBOL.NS`, 1d, range 5y | 2026-12-24 |

The NIFTY 500 list is saved as `data/nifty500_2026-12-18.csv`.
The `Industry` column is the sector label. There are 20 sectors.
The raw price files are saved untouched as `data/raw/<SYMBOL>.json`
(about 5 MB; do not commit them, add `data/raw/` to `.gitignore`).

## 2. How the 50 stocks were picked (stratified random sampling)

Script: `data/scripts/select_stocks.py` · Seed: **20261218** · Output: `data/selected_50.csv`

1. Sector = `Industry` column of the NIFTY 500 list.
2. Quota of a sector = 50 × (sector size / 500).
3. Rounding: largest-remainder method, so the quotas add up to exactly 50.
   Ties (none occurred) would go to the larger sector, then alphabetically.
4. Sectors are processed in alphabetical order.
5. Inside a sector, symbols are sorted A–Z and drawn with
   `random.Random(20261218).sample(symbols, quota)`.
6. No company was replaced by hand. One `random.Random` object is used for the
   whole run, so the same list is produced every time.

| Sector | Size | Share | Quota |
|---|---:|---:|---:|
| Automobile and Auto Components | 40 | 8.0% | 4 |
| Capital Goods | 69 | 13.8% | 7 |
| Chemicals | 26 | 5.2% | 3 |
| Construction | 13 | 2.6% | 1 |
| Construction Materials | 11 | 2.2% | 1 |
| Consumer Durables | 16 | 3.2% | 2 |
| Consumer Services | 23 | 4.6% | 2 |
| Diversified | 1 | 0.2% | 0 |
| Fast Moving Consumer Goods | 28 | 5.6% | 3 |
| Financial Services | 98 | 19.6% | 10 |
| Healthcare | 44 | 8.8% | 4 |
| Information Technology | 25 | 5.0% | 3 |
| Media Entertainment & Publication | 4 | 0.8% | 0 |
| Metals & Mining | 20 | 4.0% | 2 |
| Oil Gas & Consumable Fuels | 19 | 3.8% | 2 |
| Power | 19 | 3.8% | 2 |
| Realty | 14 | 2.8% | 1 |
| Services | 14 | 2.8% | 1 |
| Telecommunication | 11 | 2.2% | 1 |
| Textiles | 5 | 1.0% | 1 |
| **Total** | **500** | **100%** | **50** |

### Final list (50)

**Automobile and Auto Components (4)**: APOLLOTYRE (Apollo Tyres Ltd.), HEROMOTOCO (Hero MotoCorp Ltd.), MOTHERSON (Samvardhana Motherson International Ltd.), TMPV (Tata Motors Passenger Vehicles Ltd.)

**Capital Goods (7)**: APLAPOLLO (APL Apollo Tubes Ltd.), CUMMINSIND (Cummins India Ltd.), ELGIEQUIP (Elgi Equipments Ltd.), JINDALSAW (Jindal Saw Ltd.), JWL (Jupiter Wagons Ltd.), TARIL (Transformers And Rectifiers (India) Ltd.), TEGA (Tega Industries Ltd.)

**Chemicals (3)**: JUBLINGREA (Jubilant Ingrevia Ltd.), LINDEINDIA (Linde India Ltd.), PARADEEP (Paradeep Phosphates Ltd.)

**Construction (1)**: TECHNOE (Techno Electric & Engineering Company Ltd.)

**Construction Materials (1)**: GRASIM (Grasim Industries Ltd.)

**Consumer Durables (2)**: AMBER (Amber Enterprises India Ltd.), BATAINDIA (Bata India Ltd.)

**Consumer Services (2)**: ETERNAL (Eternal Ltd.), IRCTC (Indian Railway Catering And Tourism Corporation Ltd.)

**Fast Moving Consumer Goods (3)**: DABUR (Dabur India Ltd.), DOMS (DOMS Industries Ltd.), GILLETTE (Gillette India Ltd.)

**Financial Services (10)**: AIIL (Authum Investment & Infrastructure Ltd.), BANKINDIA (Bank of India), BSE (BSE Ltd.), CHOICEIN (Choice International Ltd.), HOMEFIRST (Home First Finance Company India Ltd.), INDIANB (Indian Bank), KARURVYSYA (Karur Vysya Bank Ltd.), MANAPPURAM (Manappuram Finance Ltd.), PAYTM (One 97 Communications Ltd.), PFC (Power Finance Corporation Ltd.)

**Healthcare (4)**: LALPATHLAB (Dr. Lal Path Labs Ltd.), LUPIN (Lupin Ltd.), RUBICON (Rubicon Research Ltd.), SUNPHARMA (Sun Pharmaceutical Industries Ltd.)

**Information Technology (3)**: INTELLECT (Intellect Design Arena Ltd.), TATAELXSI (Tata Elxsi Ltd.), WIPRO (Wipro Ltd.)

**Metals & Mining (2)**: JAINREC (Jain Resource Recycling Ltd.), NMDC (NMDC Ltd.)

**Oil Gas & Consumable Fuels (2)**: AEGISVOPAK (Aegis Vopak Terminals Ltd.), IOC (Indian Oil Corporation Ltd.)

**Power (2)**: CESC (CESC Ltd.), TATAPOWER (Tata Power Co. Ltd.)

**Realty (1)**: ANANTRAJ (Anant Raj Ltd.)

**Services (1)**: INDIGO (InterGlobe Aviation Ltd.)

**Telecommunication (1)**: BHARTIARTL (Bharti Airtel Ltd.)

**Textiles (1)**: PAGEIND (Page Industries Ltd.)

## 3. Price pipeline

Script: `data/scripts/fetch_prices.py` → `data/scripts/build_prices.py`
Output: `data/prices.csv` — `date,ticker,open,high,low,close,volume`, 57,727 rows,
1,234 dates, 2021-12-24 to 2026-12-24.
Dates are the NSE trading day in IST. Rows are sorted by date, then ticker.
sha256 of the file on `main` (LF line endings, as git stores it):
`3ba311331fe589517a76c628dd4739586c94373013525d512da64e8e8314e7e7`.

**Fake rows removed (2026-12-28).** 106 rows had volume 0 and
open = high = low = close, equal to the previous close: 2024-01-15 (10 stocks:
CHOICEIN, DOMS, ETERNAL, HOMEFIRST, JUBLINGREA, JWL, MOTHERSON, PARADEEP, PAYTM,
TEGA), 2025-03-18 (47 stocks), 2025-04-11 (ETERNAL), 2025-04-15 (ETERNAL) and
2026-01-15 (47 stocks). These are placeholder rows, not trades, and are dropped;
`build_prices.py` drops them on every rebuild. 2025-03-18 and 2026-01-15 disappear
completely; the other three dates keep their real rows. 57,833 → 57,727 rows;
1,236 → 1,234 dates. `2025-02-01` is a Saturday, but it has real volume and stays.

**Splits and bonuses.** The source's open/high/low/close are already adjusted
for splits and bonuses. We do not multiply by the split factor again.
How we know: for all 16 split/bonus events in the raw data, the close-to-close
move on the event date is small (between −5.0% and +7.8%), not the ~−50%
that an unadjusted series would show. The script checks this on every run.

**One adjustment checked by hand — WIPRO 1:1 bonus, ex-date 2024-12-03.**
Wipro gave one bonus share for each share held; the record date was 3 Dec 2024.
- Real market close on 2 Dec 2024 (unadjusted, NSE): **₹584.55**
  (Moneycontrol, Business Standard, India Today, 3 Dec 2024).
- After the 1:1 bonus the adjusted close is 584.55 / 2 = **₹292.28**.
- Our file for WIPRO on 2024-12-02: **292.27** (1 paisa rounding in the source).
- Our next day, 2024-12-03: 291.65 → a move of −0.2%, as expected.

**Large one-day moves (20% or more).** The table has five close-to-close moves of
20% or more. They are real price moves, not data errors, and are kept as-is:

| Ticker | Date | Close move | Close before → after | Note |
|---|---|---:|---|---|
| TMPV | 2025-10-14 | −40.2% | 660.75 → 395.45 | demerger: CV business spun off (1:1); Yahoo has no split event, so the drop stays in |
| MOTHERSON | 2022-01-14 | +28.6% | 64.15 → 82.47 | not a split/bonus (split check passes) |
| PFC | 2024-06-04 | −23.1% | 554.80 → 426.75 | not a split/bonus (split check passes) |
| APLAPOLLO | 2026-11-23 | −21.3% | 2,121.60 → 1,670.00 | not a split/bonus (split check passes) |
| PAYTM | 2024-02-02 | −20.0% | 609.00 → 487.20 | not a split/bonus (split check passes) |

All five are listed in `KNOWN_MOVES` in `build_prices.py`. The script fails on any
move of 20% or more that is not listed there. Any backtest that holds a stock across
one of these dates sees the full move (for TMPV, a false loss of about 40%).

**Stocks with shorter history (new listings, kept — not replaced).**

| Ticker | First day | Trading days |
|---|---|---:|
| RUBICON | 2025-10-16 | 293 |
| JAINREC | 2025-10-06 | 301 |
| AEGISVOPAK | 2025-06-02 | 388 |
| AIIL | 2024-04-23 | 661 |
| DOMS | 2023-12-20 | 741 |
| PARADEEP | 2022-05-27 | 1,129 |
| CHOICEIN | 2022-04-08 | 1,161 |

Seven stocks start later (new listings). ETERNAL has 1,231 days (it lost rows on
the fake dates 2024-01-15, 2025-04-11 and 2025-04-15); HOMEFIRST, JUBLINGREA,
JWL, MOTHERSON, PAYTM and TEGA have 1,233 days each (fake row on 2024-01-15).
The other 36 stocks, including LINDEINDIA and PAGEIND, cover all 1,234 dates.

**Checks run by `build_prices.py` (all pass).**
1. 50 tickers in the output.
2. Dates strictly increasing, no duplicate date per ticker.
3. `low ≤ open, close ≤ high` on every row.
4. No price jump above 25% at any of the 16 split/bonus dates.
5. No one-day move of 20% or more except the five moves listed in `KNOWN_MOVES`.
6. No gap longer than 10 calendar days inside any stock's own history.
7. 3 rows with empty values were dropped on 2026-01-15 (LINDEINDIA, PAGEIND,
   RUBICON) and 106 fake rows were dropped: 57,836 raw rows → 57,727 rows.
8. No fake row (volume 0 with open = high = low = close) remains in the table.

## 4. Rebuild from scratch

```
python data/scripts/select_stocks.py   # needs data/nifty500_2026-12-18.csv
python data/scripts/fetch_prices.py    # needs internet; writes data/raw/*.json
python data/scripts/build_prices.py    # writes data/prices.csv, runs the checks
```
