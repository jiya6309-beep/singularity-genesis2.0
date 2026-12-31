#!/usr/bin/env python3
"""Multi-stock daily replay engine (Week 2, Guide 01 lab).

Usage:
    python engine.py prices.csv weights.csv [fee_rate [slippage_rate]]

Rules:
  - One account, one cash pile, whole shares only.
  - A decision dated d (target weights) fills at the open of the next day
    that has prices. The last day's decision never fills.
  - At each open: sells first, then buys, tickers in A-Z order.
  - Buy price = open * (1 + slippage), sell price = open * (1 - slippage).
  - Fee = |shares| * price * fee_rate, on buys and sells.
  - A buy is cut to what the cash can pay for, fee included. No retry later.
  - target shares = floor(equity * weight / today's close), all from the same
    closing equity. Equity = cash + sum(shares * today's close).
"""
import csv
import math
import sys

START_CASH = 1000.0


def fail(message):
    sys.exit("Error: " + message)


def load_rows(path):
    """Read a CSV into {date: {ticker: row}}; refuse a repeated date+ticker."""
    days = {}
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                day = (row["date"] or "").strip()
                ticker = (row["ticker"] or "").strip()
                group = days.setdefault(day, {})
                if ticker in group:
                    fail(f"duplicate row in {path}: {day} {ticker}")
                group[ticker] = row
    except FileNotFoundError:
        fail(f"cannot open {path}")
    except (KeyError, TypeError):
        fail(f"{path} is missing a required column")
    return days


def number(row, key, day, ticker, path):
    try:
        value = float(row[key])
    except (KeyError, TypeError, ValueError):
        fail(f"bad {key} on {day} for {ticker} in {path}")
    if not (math.isfinite(value) and value > 0):
        fail(f"bad {key} on {day} for {ticker} in {path}")
    return value


def main(argv):
    if len(argv) not in (3, 5):
        fail("usage: engine.py prices.csv weights.csv [fee_rate slippage_rate]")
    price_file, weight_file = argv[1], argv[2]
    if len(argv) == 5:
        try:
            fee_rate, slip = float(argv[3]), float(argv[4])
        except ValueError:
            fail("fee and slippage must be numbers")
    else:
        fee_rate, slip = 0.001, 0.0
    if not (0 <= fee_rate < 1 and 0 <= slip < 1):
        fail("fee and slippage must be between 0 and 1")

    prices = load_rows(price_file)
    weights = load_rows(weight_file)
    if not prices:
        fail(f"no rows in {price_file}")
    for day in weights:
        if day not in prices:
            fail(f"weights.csv has a date with no prices: {day}")

    dates = sorted(prices)
    names = sorted(prices[dates[0]])

    cash = START_CASH
    held = {t: 0 for t in names}
    pending = None  # target shares set by the last decision, filled at next open

    for day in dates:
        rows = prices[day]
        if sorted(rows) != names:
            fail(f"{day} should have exactly one price row for each of {', '.join(names)}")
        for ticker in names:
            number(rows[ticker], "open", day, ticker, price_file)
            number(rows[ticker], "close", day, ticker, price_file)

        if pending is not None:
            # Pass 1: sells (cash comes in). Pass 2: buys (cash goes out).
            for side in (-1, 1):
                for ticker in names:
                    want = pending[ticker] - held[ticker]
                    if side * want <= 0:
                        continue
                    fill = number(rows[ticker], "open", day, ticker, price_file) * (1 + side * slip)
                    qty = want
                    if side > 0:
                        # Largest whole number of shares the cash can pay for, fee included.
                        qty = min(qty, math.floor(cash / (fill * (1 + fee_rate)) + 1e-10))
                    if qty == 0:
                        continue
                    fee = abs(qty) * fill * fee_rate
                    cash -= qty * fill + fee
                    held[ticker] += qty
                    print(f"FILL {day} {ticker} {qty} {fill:.4f} {fee:.4f}")

        equity = cash + sum(held[t] * float(rows[t]["close"]) for t in names)
        print(f"DAY {day} {cash:.4f} {equity:.4f}")

        pending = None
        if day in weights:
            rows_w = weights[day]
            if sorted(rows_w) != names:
                fail(f"weights on {day} must list every ticker exactly once")
            target = {}
            for ticker in names:
                try:
                    w = float(rows_w[ticker]["target_weight"])
                except (KeyError, TypeError, ValueError):
                    fail(f"bad target_weight on {day} for {ticker}")
                if not math.isfinite(w) or w < 0:
                    fail(f"negative weight on {day}")
                target[ticker] = w
            if sum(target.values()) > 1 + 1e-10:
                fail(f"weights on {day} add up to more than 1")
            # Every target uses the same closing equity of the whole account.
            pending = {
                t: math.floor(equity * target[t] / float(rows[t]["close"]) + 1e-10)
                for t in names
            }


if __name__ == "__main__":
    main(sys.argv)
