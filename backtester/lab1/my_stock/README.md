# Five-day account replay — own stock

Owner: Jiaa (@jiya6309-beep) | Validator: Nirav (@maybenirav)

- **Input:** `lab_prices.csv` — PARADEEP (Paradeep Phosphates Ltd.), 5 trading days 2026-12-14 to 2026-12-18. Open and close are copied from `data/prices.csv` (NSE daily prices via Yahoo Finance, downloaded 2026-12-24). The 5 days are consecutive trading days. PARADEEP has no split or bonus in the data.
- **Run:** Python 3, standard library only. Inside this folder: `python my_run.py`
- **Rule:** buy 3 shares at the open on day 1, hold on day 2, sell all 3 at the open on day 3, then stay in cash. Changed on 2026-12-28 from the practice rule (buy 5 on day 2, sell on day 5) to our own rule.
- **Starting cash:** ₹1,000 | **Fee:** 0.1% of each buy and each sale
- **Output:** date, trade (bought +, sold −), shares held, fee, cash, equity, simple %, log %
- **Limits:** one stock, five days, fills at the open, no slippage. Five days check the arithmetic only, not whether the rule makes money.
- **Checks:** see [VALIDATION.md](./VALIDATION.md)

## Own five days — three lines

- Biggest stock daily move: 2026-12-16, close 146.57 → 152.00, **+3.70%**.
- Biggest account daily change: 2026-12-14, 1000.00 → 1030.91, **+30.91 (+3.09%)**. We bought 3 shares at the open (138.01) and the stock closed higher (148.45).
- Total fees: 0.414 (buy) + 0.432 (sell) = **0.85**. Final equity **1017.27** = 1000 + 3 × (144.05 − 138.01) − 0.001 × 3 × (138.01 + 144.05).
