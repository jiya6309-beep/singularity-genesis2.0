"""Build data/prices.csv from the untouched raw files in data/raw/.

- Reads the 50 raw Yahoo Finance JSON files (5 years, daily).
- Does NOT apply split/bonus factors again: the source's open/high/low/close are
  already split- and bonus-adjusted (the price level does not jump at any of the
  16 split dates in the raw data). The script VERIFIES this for every split.
- Drops rows with empty values and fake rows: volume 0 with
  open = high = low = close (a copy of the last close on a day the stock did not
  trade). 106 fake rows were found and removed on 2026-12-28.
- Writes one tidy file: date,ticker,open,high,low,close,volume
- Runs sanity checks and prints a report. Fails loudly if a check fails.
- Logs every one-day close move of 20% or more. Five real price moves are kept
  as-is and listed in KNOWN_MOVES (including the TMPV demerger 2025-10-14).

Run from the repo root:
    python data/scripts/build_prices.py
"""

import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAW = Path("data/raw")
SEL = Path("data/selected_50.csv")
OUT = Path("data/prices.csv")
IST = timezone(timedelta(hours=5, minutes=30))

# Every one-day close move of 20% or more in the table, kept as-is.
# None of these is a split or bonus (the split check passes). The TMPV move is
# a demerger: Yahoo gives no split event for it, so the price drop stays in.
KNOWN_MOVES = {
    ("TMPV", "2025-10-14"): "demerger: CV business spun off (1:1)",
    ("MOTHERSON", "2022-01-14"): "real one-day rise, not a split/bonus",
    ("PFC", "2024-06-04"): "real one-day fall, not a split/bonus",
    ("APLAPOLLO", "2026-11-23"): "real one-day fall, not a split/bonus",
    ("PAYTM", "2024-02-02"): "real one-day fall, not a split/bonus",
}


def day(ts):
    return datetime.fromtimestamp(ts, IST).date().isoformat()


def is_fake(o, h, l, c, v):
    """Placeholder row: volume 0 and a flat price equal to the last close."""
    return v == 0 and o == h == l == c


def load_symbol(sym):
    """Return (rows, splits, dropped_empty, dropped_fake). rows: oldest first, as-is."""
    d = json.loads((RAW / f"{sym}.json").read_text())["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    ts = d["timestamp"]
    splits = [
        (day(v["date"]), float(v["numerator"]) / float(v["denominator"]))
        for v in (d.get("events", {}).get("splits") or {}).values()
    ]
    rows, dropped_empty, dropped_fake = [], 0, 0
    for i, t in enumerate(ts):
        o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if None in (o, h, l, c, v) or min(o, h, l, c) <= 0:
            dropped_empty += 1
            continue
        if is_fake(o, h, l, c, v):
            dropped_fake += 1
            continue
        rows.append({"date": day(t), "open": o, "high": h, "low": l,
                     "close": c, "volume": v})
    rows.sort(key=lambda r: r["date"])
    return rows, splits, dropped_empty, dropped_fake


def main():
    with open(SEL, newline="", encoding="utf-8") as f:
        symbols = [r["symbol"] for r in csv.DictReader(f)]

    out, all_dates, split_log, dropped_total, fake_total = [], set(), [], 0, 0
    first_date, raw = {}, {}
    for sym in symbols:
        rows, splits, dropped, fake = load_symbol(sym)
        dropped_total += dropped
        fake_total += fake
        if not rows:
            raise SystemExit(f"No rows for {sym}")
        raw[sym] = rows
        first_date[sym] = rows[0]["date"]
        for sdate, ratio in splits:
            split_log.append((sym, sdate, ratio))
        for r in rows:
            all_dates.add(r["date"])
            out.append((r["date"], sym, round(r["open"], 2), round(r["high"], 2),
                        round(r["low"], 2), round(r["close"], 2), int(round(r["volume"]))))

    out.sort(key=lambda x: (x[0], x[1]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
        w.writerows(out)

    # ---------- sanity checks ----------
    fails = []
    by_sym = defaultdict(list)
    for row in out:
        by_sym[row[1]].append(row)

    if len(by_sym) != 50:
        fails.append(f"symbol count {len(by_sym)} != 50")

    fake_rows = [(r[0], r[1]) for r in out if is_fake(r[2], r[3], r[4], r[5], r[6])]
    if fake_rows:
        fails.append(f"{len(fake_rows)} fake rows remain (volume 0, flat price)")

    for sym, rows in by_sym.items():
        dates = [r[0] for r in rows]
        if dates != sorted(set(dates)):
            fails.append(f"{sym}: dates not strictly increasing / duplicates")
        for d, s, o, h, l, c, v in rows:
            if h < max(o, c, l) or l > min(o, c, h):
                fails.append(f"{sym} {d}: high/low out of range")
                break

    # split check: the source must already be adjusted, so no mechanical jump
    # at any split date in either direction
    split_moves = []
    for sym, sdate, ratio in split_log:
        rows = by_sym[sym]
        i = next(k for k, r in enumerate(rows) if r[0] >= sdate)
        if i == 0:
            continue
        move = rows[i][5] / rows[i - 1][5] - 1
        split_moves.append((sym, sdate, ratio, move))
        if abs(move) > 0.25:
            fails.append(f"{sym} {sdate}: price move {move:+.1%} at split date "
                         f"(source not adjusted?)")

    # every day move of 20% or more must be a listed known move
    big = []
    for sym, rows in by_sym.items():
        for i in range(1, len(rows)):
            move = rows[i][5] / rows[i - 1][5] - 1
            if abs(move) >= 0.20:
                if (sym, rows[i][0]) in KNOWN_MOVES:
                    continue
                big.append((move, sym, rows[i][0]))
    for move, sym, d in big:
        fails.append(f"{sym} {d}: unlisted one-day move {move:+.1%} (20% or more)")

    print("rows:", len(out), "| dates:", len(all_dates),
          "| range:", min(all_dates), "to", max(all_dates))
    print("splits checked:", len(split_log), "| dropped empty rows:", dropped_total,
          "| dropped fake rows:", fake_total)
    print("\nsplit/bonus dates (source already adjusted -> small move, no jump):")
    for sym, d, r, mv in sorted(split_moves, key=lambda x: (x[1], x[0])):
        print(f"  {sym:10s} {d}  ratio {r:<5g} move {mv:+.1%}")
    print("\nlarge one-day moves kept as-is (20% or more, listed in KNOWN_MOVES):")
    for (s, d), v in sorted(KNOWN_MOVES.items(), key=lambda x: (x[0][1], x[0][0])):
        rows = by_sym.get(s, [])
        i = next((k for k, r in enumerate(rows) if r[0] >= d), None)
        if not i:
            continue  # outside this data window
        mv = rows[i][5] / rows[i - 1][5] - 1
        print(f"  {s:10s} {d}  move {mv:+.1%}  {v}")

    short = sorted((s, d) for s, d in first_date.items()
                   if d > sorted(first_date.values())[0])
    print("\nstocks that start later than the common start:")
    for s, d in short:
        print(f"  {s:10s} first day {d}  ({len(by_sym[s])} rows)")

    gaps = []
    for sym, rows in by_sym.items():
        ds = [r[0] for r in rows]
        for a, b in zip(ds, ds[1:]):
            gap = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days
            if gap > 10:
                gaps.append((gap, sym, a, b))
    print("\nlargest gaps inside a stock's own history:")
    if gaps:
        for gap, sym, a, b in sorted(gaps, reverse=True)[:5]:
            print(f"  {sym:10s} {a} -> {b} ({gap} days)")
    else:
        print("  none over 10 days")

    if fails:
        print("\nFAILED CHECKS:")
        for x in fails:
            print("  -", x)
        raise SystemExit(1)
    print("\nAll sanity checks passed.")


if __name__ == "__main__":
    main()
