"""Pick 50 NIFTY 500 companies by stratified random sampling.

Input : data/nifty500_2026-12-18.csv  (download from niftyindices.com, 500 rows)
Output: data/selected_50.csv           (symbol, company, sector, isin)

Method:
  1. Sector = the "Industry" column in the NIFTY 500 list (NSE sector label).
  2. Quota for each sector = 50 * (sector size / 500). Round with the
     largest-remainder method so the quotas add up to exactly 50.
  3. Sectors are processed in alphabetical order. Inside a sector, symbols are
     sorted alphabetically (A-Z) and drawn with random.Random(SEED).sample().
  4. No company is replaced by hand.

Only the Python standard library is used. Run from the repo root:
    python data/scripts/select_stocks.py
"""

import csv
import random
from collections import defaultdict
from pathlib import Path

SEED = 20261218
TARGET = 50
SRC = Path("data/nifty500_2026-12-18.csv")
OUT = Path("data/selected_50.csv")


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def quotas(sizes, total):
    """Largest-remainder quotas that add up to total."""
    raw = {s: total * n / sum(sizes.values()) for s, n in sizes.items()}
    floor = {s: int(v) for s, v in raw.items()}
    left = total - sum(floor.values())
    order = sorted(
        raw,
        key=lambda s: (-(raw[s] - floor[s]), -sizes[s], s),
    )
    for s in order[:left]:
        floor[s] += 1
    return floor


def main():
    rows = load(SRC)
    if len(rows) != 500:
        raise SystemExit(f"Expected 500 rows, found {len(rows)}")

    by_sector = defaultdict(list)
    for r in rows:
        by_sector[r["Industry"].strip()].append(r)

    sizes = {s: len(v) for s, v in by_sector.items()}
    q = quotas(sizes, TARGET)
    rng = random.Random(SEED)

    picks = []
    print(f"{'sector':38s} {'size':>4s} {'%':>6s} {'quota':>5s}")
    for sector in sorted(by_sector):
        group = sorted(by_sector[sector], key=lambda r: r["Symbol"])
        chosen = rng.sample(group, q[sector])
        picks.extend(chosen)
        print(f"{sector:38s} {sizes[sector]:4d} {100*sizes[sector]/500:5.1f}% {q[sector]:5d}")

    assert len(picks) == TARGET
    assert len({p["Symbol"] for p in picks}) == TARGET

    picks.sort(key=lambda r: (r["Industry"], r["Symbol"]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "company", "sector", "isin"])
        for r in picks:
            w.writerow([r["Symbol"], r["Company Name"], r["Industry"], r["ISIN Code"]])
    print(f"\nWrote {len(picks)} rows to {OUT} (seed {SEED})")


if __name__ == "__main__":
    main()
