# Singularity — Genesis 2.0 (Fintech Track)

CEV x ACM SVNIT event. "Build the market. Then beat it."

This repository holds our team's work for the fintech track: data pipeline, backtester,
exchange, bots and research. Week 0 sets up the repo. Week 1 builds the data pipeline.

## Team

See [TEAM.md](./TEAM.md).

## Repository layout

| Folder | What it holds | Validator |
| ------ | ------------- | --------- |
| `data/` | NSE price pipeline, raw files, clean table | see `.github/CODEOWNERS` |
| `backtester/` | Backtesting engine | see `.github/CODEOWNERS` |
| `exchange/` | Exchange and matching engine | see `.github/CODEOWNERS` |
| `bots/` | Market-making bot and other bots | see `.github/CODEOWNERS` |
| `research/` | Alphas, strategy notes, research | see `.github/CODEOWNERS` |

Evidence for every component is recorded in [VALIDATION.md](./VALIDATION.md).

## Data pipeline (Week 1)

50 NSE stocks, 5 years of daily prices. Full notes, quota table and rebuild steps:
[`data/README.md`](./data/README.md).

### Stock selection — stratified random sampling

- **Source:** NIFTY 500 list with sectors from niftyindices.com, taken on 2026-12-18,
  saved unchanged as `data/nifty500_2026-12-18.csv` (500 rows, 20 sectors, `Industry` column).
- **Quota:** for each sector, `50 × sector size / 500`. Quotas are rounded with the
  largest-remainder method so they add up to exactly 50. (A tie would go to the larger
  sector, then alphabetically. No tie occurred.)
- **Draw:** sectors in alphabetical order; symbols inside a sector sorted A–Z. One
  `random.Random(20261218)` draws `sample(symbols, quota)` for the whole run.
- **Fixed seed: `20261218`** (date of the run).
- **Script:** `python data/scripts/select_stocks.py` → `data/selected_50.csv`.
  The same seed gives the same 50 stocks every time.
- **No company was replaced by hand** — not for popularity, past performance or personal
  preference. Seven picks have a shorter history because they listed recently; they stay in.

| Sector | Size | Quota | | Sector | Size | Quota |
|---|---:|---:|---|---|---:|---:|
| Automobile and Auto Components | 40 | 4 | | Media Entertainment & Publication | 4 | 0 |
| Capital Goods | 69 | 7 | | Metals & Mining | 20 | 2 |
| Chemicals | 26 | 3 | | Oil Gas & Consumable Fuels | 19 | 2 |
| Construction | 13 | 1 | | Power | 19 | 2 |
| Construction Materials | 11 | 1 | | Realty | 14 | 1 |
| Consumer Durables | 16 | 2 | | Services | 14 | 1 |
| Consumer Services | 23 | 2 | | Telecommunication | 11 | 1 |
| Diversified | 1 | 0 | | Textiles | 5 | 1 |
| Fast Moving Consumer Goods | 28 | 3 | | **Total** | **500** | **50** |
| Financial Services | 98 | 10 | | | | |
| Healthcare | 44 | 4 | | | | |
| Information Technology | 25 | 3 | | | | |

### Final list (50 stocks)

| Sector | Stocks (NSE symbol) |
|---|---|
| Automobile and Auto Components (4) | APOLLOTYRE, HEROMOTOCO, MOTHERSON, TMPV |
| Capital Goods (7) | APLAPOLLO, CUMMINSIND, ELGIEQUIP, JINDALSAW, JWL, TARIL, TEGA |
| Chemicals (3) | JUBLINGREA, LINDEINDIA, PARADEEP |
| Construction (1) | TECHNOE |
| Construction Materials (1) | GRASIM |
| Consumer Durables (2) | AMBER, BATAINDIA |
| Consumer Services (2) | ETERNAL, IRCTC |
| Fast Moving Consumer Goods (3) | DABUR, DOMS, GILLETTE |
| Financial Services (10) | AIIL, BANKINDIA, BSE, CHOICEIN, HOMEFIRST, INDIANB, KARURVYSYA, MANAPPURAM, PAYTM, PFC |
| Healthcare (4) | LALPATHLAB, LUPIN, RUBICON, SUNPHARMA |
| Information Technology (3) | INTELLECT, TATAELXSI, WIPRO |
| Metals & Mining (2) | JAINREC, NMDC |
| Oil Gas & Consumable Fuels (2) | AEGISVOPAK, IOC |
| Power (2) | CESC, TATAPOWER |
| Realty (1) | ANANTRAJ |
| Services (1) | INDIGO |
| Telecommunication (1) | BHARTIARTL |
| Textiles (1) | PAGEIND |

Company names and ISINs are in `data/selected_50.csv`.

### Prices

- **Source:** Yahoo Finance chart API (`SYMBOL.NS`, daily, 5 years), downloaded on
  2026-12-24. Raw JSON files are kept untouched in `data/raw/` and are not committed
  (gitignored).
- **Output:** `data/prices.csv` — `date,ticker,open,high,low,close,volume`, 57,727 rows,
  1,234 dates, 2021-12-24 to 2026-12-24, sorted by date then ticker.
  sha256 (LF line endings, as stored in git) `3ba311331fe589517a76c628dd4739586c94373013525d512da64e8e8314e7e7`.
  106 fake rows (volume 0, price flat at the previous close) were removed on
  2026-12-28; see [`data/README.md`](./data/README.md).
- **Splits and bonuses:** the source open/high/low/close are already adjusted for splits
  and bonuses, so we do not apply the factor again. Checked on all 16 split/bonus events
  (no jump above 25% on the event date) and by hand on WIPRO's 1:1 bonus (ex-date
  2024-12-03): real NSE close on 2024-12-02 was ₹584.55, half is ₹292.28, our file has
  ₹292.27.
- **Large one-day moves (20% or more):** five moves in the table are real price moves
  and are kept as-is: TMPV 2025-10-14 −40.2% (demerger of the commercial vehicle
  business), MOTHERSON 2022-01-14 +28.6%, PFC 2024-06-04 −23.1%, APLAPOLLO 2026-11-23
  −21.3%, PAYTM 2024-02-02 −20.0%. All five are listed in `KNOWN_MOVES` in
  `data/scripts/build_prices.py`; the script fails on any other move of 20% or more.
- **Rebuild** (from the repo root):
  `python data/scripts/select_stocks.py`, then `python data/scripts/fetch_prices.py`
  (needs internet), then `python data/scripts/build_prices.py`.
  Sanity checks run in `build_prices.py` and are logged in [VALIDATION.md](./VALIDATION.md).

## Backtester (Week 2)

`backtester/main.py` follows Backtester spec v1: it replays target weights over
`data/prices.csv` and writes `date,equity` for every trading date, marked at the
close. Notes and design decisions: [`backtester/README.md`](./backtester/README.md).

    python backtester/main.py --prices data/prices.csv --weights weights.csv --cash 1000000 --cost 0.001 --out equity.csv

A `./backtest` wrapper at the repo root runs the same program. Tests (21 cases,
standard library only): `python -m unittest discover -s backtester/tests -v`.

### Lab — multi-stock replay (Week 2, Guide 01)

[`backtester/lab2/`](./backtester/lab2/) holds our hand-in for the Week 2 Guide 01
lab ("one account, two stocks"): our own replay engine `engine.py` (whole shares,
sells first, A–Z order, fee and slippage), the six-day `worksheet.csv` filled by
hand (final equity ₹1,063.93), `DESIGN.md`, `VALIDATION.md` and saved outputs.
It passes every `verify.py` check (11 guide tests, our own test, look-ahead check):

    cd backtester/lab2
    python verify.py python engine.py

Details and exact commands: [`backtester/lab2/README.md`](./backtester/lab2/README.md).

## Bot (Contract 2)

`bots/main.py` is the market-making bot for Contract 2. It connects to the
market simulator, quotes one limit bid and one limit ask around a fair value
that follows the book mid (with our own orders removed), shifts its quotes
against inventory, widens the spread when the mid moves or drifts, sends at
most `max_msgs_per_step` messages per step before `end_step`, and flattens
inventory at the end. Notes and design decisions:
[`bots/README.md`](./bots/README.md).

    python bots/main.py --host 127.0.0.1 --port 9100

`horizon.yaml` uses the same command. Tests (26 cases, standard library only):
`python -m unittest discover -s bots/tests -v`. A local test simulator is in
`bots/tests/simulator.py`; it is our own tool, not the organisers' simulator.

## How we work

- Nobody commits to `main` directly. Every change goes through a branch and a pull request.
- The validator named in `.github/CODEOWNERS` reviews the pull request.
- Commit small and often, from your own account.
