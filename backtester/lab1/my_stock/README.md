# Five-day account replay — own stock

Owner: Jiaa (@jiya6309-beep) | Validator: Nirav (@maybenirav)

- **Input:** `lab_prices.csv` — PARADEEP (Paradeep Phosphates Ltd.), 5 trading days 2026-12-14 to 2026-12-18. Open and close are copied from `data/prices.csv` (NSE daily prices via Yahoo Finance, downloaded 2026-12-24). The 5 days are consecutive trading days. PARADEEP has no split or bonus in the data.
- **Run:** Python 3 (standard library only, 3.12 used by the validator). Inside this folder: `python my_run.py`
- **Rule:** start with ₹1,000 cash and 0 shares. Day 1 do nothing. Day 2 buy 5 shares at the open. Days 3–4 hold. Day 5 sell 5 shares at the open. Fee 0.1% of the traded value on each buy and each sale.
- **Starting cash:** 1000.00 | **Fee:** 0.1% of each buy and each sale
- **Output:** date, trade (shares bought +, sold −), shares held, fee that day, cash, equity, simple %, log %
- **Limits:** one stock, five days, fills at the open, no slippage, no intraday prices, no other fees
- **Checks:** see [VALIDATION.md](./VALIDATION.md)

## Own five days — three lines

- Biggest stock daily move: 2026-12-16, close 146.57 → 152.00, **+3.70%**.
- Biggest account daily change: 2026-12-16, equity 997.11 → 1024.26, **+27.15 (+2.72%)**. We hold 5 shares, and the stock rose 3.70% that day, so equity rose with it.
- Total fees: 0.73 (buy) + 0.77 (sell) = **1.50** in printed rupees. Final equity **1032.75** = 1000 + 5 × (153.85 − 147.00) − 0.001 × 5 × (147.00 + 153.85) = 1032.74575. It matches the program output.
