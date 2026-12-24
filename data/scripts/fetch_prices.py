"""Download 5 years of daily prices for the 50 selected stocks (Yahoo Finance).

Raw files are saved untouched in data/raw/<symbol>.json (do not edit them).
Run from the repo root:
    python data/scripts/fetch_prices.py
"""

import csv
import json
import time
import urllib.request
from pathlib import Path

SRC = Path("data/selected_50.csv")
RAW = Path("data/raw")
RANGE = "5y"
URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS"
    "?range={}&interval=1d&events=div%2Csplit"
)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    with open(SRC, newline="", encoding="utf-8") as f:
        symbols = [r["symbol"] for r in csv.DictReader(f)]

    low, high, failed = [], [], []
    for sym in symbols:
        out = RAW / f"{sym}.json"
        if not out.exists():
            req = urllib.request.Request(
                URL.format(sym, RANGE), headers={"User-Agent": "Mozilla/5.0"}
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    out.write_bytes(r.read())
            except Exception as e:  # keep going, report at the end
                failed.append((sym, str(e)))
                continue
            time.sleep(0.4)

        data = json.loads(out.read_text())["chart"]["result"][0]
        ts = data.get("timestamp") or []
        if len(ts) < 1200:
            low.append((sym, len(ts)))
        high.append(len(ts))
        print(f"{sym:12s} {len(ts):5d} rows")

    print(f"\nDownloaded {len(high)} / {len(symbols)} symbols "
          f"(min {min(high) if high else 0}, max {max(high) if high else 0} rows)")
    if low:
        print("Short history:", low)
    if failed:
        print("Failed:", failed)


if __name__ == "__main__":
    main()
