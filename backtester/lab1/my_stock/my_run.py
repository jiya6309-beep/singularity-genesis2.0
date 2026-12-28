import csv
import math

cash = 1000
shares = 0
previous = None
fee_rate = 0.001

with open("lab_prices.csv") as file:
    rows = list(csv.DictReader(file))
    dates = [row["date"] for row in rows]
    if len(dates) != 5:
        raise SystemExit(f"Need exactly 5 days, found {len(dates)}")
    if dates != sorted(set(dates)):
        raise SystemExit("Dates must all be different, oldest first")

    for day, row in enumerate(rows, start=1):
        open_price = float(row["open"])
        close_price = float(row["close"])
        for price in (open_price, close_price):
            if not math.isfinite(price) or price <= 0:
                raise SystemExit(f"Bad price on {row['date']}")
        trade = 0
        if day == 1:
            trade = 3
        if day == 3:
            trade = -3

        fee = abs(trade) * open_price * fee_rate
        cash = cash - trade * open_price - fee
        shares = shares + trade
        equity = cash + shares * close_price

        if previous is None:
            returns = "NA NA"
        else:
            ratio = close_price / previous
            returns = f"{100 * (ratio - 1):.2f} {100 * math.log(ratio):.2f}"

        print(row["date"], trade, shares, f"{fee:.2f}", f"{cash:.2f}", f"{equity:.2f}", returns)
        previous = close_price
