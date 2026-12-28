"""Backtester: replays a target-weight portfolio over daily prices.

Implements Backtester spec v1 (docs/backtester_spec_v1.md), rules R1-R12.

    python backtester/main.py --prices prices.csv --weights weights.csv \
        --cash 1000000 --cost 0.001 --out equity.csv

Inputs
    prices.csv   date,ticker,open,high,low,close,volume
    weights.csv  date,ticker,weight
Output
    equity.csv   date,equity -- one row per trading date in prices.csv, marked at
                 the close (oldest first).

Both input files may start with a UTF-8 byte-order mark and use Windows line
endings. A weights.csv with only a header is valid: equity stays at the cash.
A trading date is any date that appears in prices.csv.

Rules (see the spec for the exact wording)
    R1   Weights dated d execute at the open of the next trading date after d.
    R2   The rows for a weights date are the full target; a held ticker absent
         from them has target 0 and is sold.
    R3   No rebalance date, no trade: holdings drift with prices.
    R4   At the execution open V = cash + sum(shares x open, over held tickers
         that have a row that date); target shares = w_i x V / open_i.
         Fractional shares are allowed.
    R5   Cost = cost x |shares traded x open|, on buys and sells alike, from cash.
    R6   Target shares equal to the current holding -> no trade, no cost.
    R7   A ticker with no row on the execution date is not traded; it keeps its
         shares and its target lapses.
    R8   A weights date on or after the last price date never executes.
    R9   A weights date that is not a trading date executes at the next open;
         weights dated before the first price date execute at the first open.
    R10  Equity = cash + sum(shares x close); a ticker without a close that date
         is marked at its last known close.
    R11  Input row order does not matter; rows are grouped by date, then ticker.
    R12  Weights are >= 0 and sum to <= 1 per date; cash is never rescaled, so it
         can dip below 0 only by that rebalance's costs.

Clarified in the spec and followed here: a held ticker with no row on the
execution date is left out of V (R4 with R7); if several weights dates fall
before the same open, only the latest one executes (R1 with R9).
"""

from __future__ import annotations

import argparse
import bisect
import csv
import os


def read_csv(path):
    """Return the rows of a CSV file as dicts.

    ``utf-8-sig`` drops the byte-order mark some tools add; ``newline=""`` lets
    the csv module handle both LF and Windows CRLF line endings.
    """
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def load_prices(path):
    """Return (opens, closes): date -> {ticker: price}."""
    opens = {}
    closes = {}
    for row in read_csv(path):
        date = row["date"].strip()
        ticker = row["ticker"].strip()
        opens.setdefault(date, {})[ticker] = float(row["open"])
        closes.setdefault(date, {})[ticker] = float(row["close"])
    return opens, closes


def load_weights(path):
    """Return date -> {ticker: weight} for every date that has a weights row."""
    by_date = {}
    for row in read_csv(path):
        date = row["date"].strip()
        ticker = row["ticker"].strip()
        by_date.setdefault(date, {})[ticker] = float(row["weight"])
    return by_date


def build_schedule(trading_dates, weights_by_date):
    """Map each execution date (a trading date) to the target weights for its open.

    R1/R9: a weights date d executes at the first trading date strictly after d.
    R8: weights dates on or after the last price date have no such date and are
    dropped. When several weights dates map to the same open, the loop runs in
    date order and the latest date wins.
    """
    schedule = {}
    for date in sorted(weights_by_date):
        index = bisect.bisect_right(trading_dates, date)
        if index == len(trading_dates):
            continue  # R8: no trading date after this weights date
        schedule[trading_dates[index]] = weights_by_date[date]
    return schedule


def run_backtest(opens, closes, weights_by_date, cash, cost):
    """Simulate the portfolio and return [(date, equity), ...], oldest first."""
    cash = float(cash)
    cost = float(cost)
    trading_dates = sorted(set(opens) | set(closes))
    schedule = build_schedule(trading_dates, weights_by_date)

    shares = {}      # ticker -> shares held (only non-zero entries)
    last_close = {}  # ticker -> last close seen, for R10
    equity_rows = []

    for date in trading_dates:
        day_open = opens.get(date, {})
        day_close = closes.get(date, {})

        target = schedule.get(date)
        if target is not None:
            # R4: portfolio value at this open. A held ticker with no row today
            # cannot be traded and is left out of V (R4 with R7 clarified).
            value = cash
            for ticker, held in shares.items():
                price = day_open.get(ticker)
                if price is not None:
                    value += held * price

            # Trade every ticker that is held or targeted and has a price today.
            for ticker in sorted(set(shares) | set(target)):
                price = day_open.get(ticker)
                if price is None:
                    continue  # R7: not traded; shares stay; target lapses

                held = shares.get(ticker, 0.0)
                weight = target.get(ticker, 0.0)
                wanted = weight * value / price          # R4
                trade = wanted - held
                if trade != 0.0:                         # R6
                    fee = cost * abs(trade) * price      # R5
                    cash -= trade * price + fee
                if wanted == 0.0:
                    shares.pop(ticker, None)             # R2: absent or zero -> sold
                else:
                    shares[ticker] = wanted

        # R10: mark to market at the close; a ticker with no close today keeps
        # its last known close.
        last_close.update(day_close)
        equity = cash
        for ticker, held in shares.items():
            equity += held * last_close.get(ticker, 0.0)
        equity_rows.append((date, equity))

    return equity_rows


def write_equity(path, rows):
    """Write equity.csv as date,equity with LF line endings."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["date", "equity"])
        for date, equity in rows:
            writer.writerow([date, f"{equity:.10f}"])


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Backtester (spec v1)")
    parser.add_argument("--prices", required=True, help="prices.csv")
    parser.add_argument("--weights", required=True, help="weights.csv")
    parser.add_argument("--cash", required=True, type=float, help="starting cash")
    parser.add_argument("--cost", required=True, type=float, help="cost per rupee traded")
    parser.add_argument("--out", required=True, help="equity.csv to write")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    opens, closes = load_prices(args.prices)
    weights_by_date = load_weights(args.weights)
    rows = run_backtest(opens, closes, weights_by_date, args.cash, args.cost)
    write_equity(args.out, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
