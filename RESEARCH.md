# Research note: forecasting the canteen's demand

## 1. What I noticed in the data

Using the dataset generated for `candidate@example.com` (4,882 raw rows -> 4,283 clean orders after dropping 599 duplicate or broken rows, covering **63 days** from `2026-07-11` to `2026-09-11` across 14 active menu items; `Lassi` and `Veg Thali` were never ordered):

- **Strong weekly seasonality:** Midweek is much busier than the weekend. Average daily units sold:
  - Mon: **130.4**, Tue: **122.0**, Wed: **165.3** (peak), Thu: **128.8**, Fri: **105.0**, Sat: **65.9**, Sun: **35.4** (lowest — nearly 5× slower than Wednesday).
- **Clear upward trend:** Demand grew steadily over the 9 weeks — **88.6 units/day** in the first 7 days vs **126.0 units/day** in the last 7 days (**+42%** growth; first 14 days averaged 85.4 vs last 14 days 127.8).
- **Low, noisy per-item counts:** Individual items sell only a few units per day on average, which makes forecasting each item independently noisy.

*(Note: when re-running with a different invitation email, update these exact figures by running `python run_demo.py`.)*

## 2. The methods I compared

I hid my last 7 days (from `2026-09-05` to `2026-09-11`), forecast them from the 56 days before, and measured the error with `mae()`. To guard against overfitting to one lucky week, I also ran a rolling 3-week backtest on the same dataset and a 25-seed generalization check across synthetic histories generated with `data/generate.py`.

| Method | How it works, in one line | MAE on hidden week | Rolling 3-week MAE | 25-seed avg MAE |
| --- | --- | --- | --- | --- |
| Simple guess: last week's same day | Next Monday = last Monday | 4.4592 | 4.5816 | 4.2237 |
| Same-weekday mean (all past weeks) | Average of all previous Mondays, Tuesdays, etc. per item | 3.5000 | 3.4864 | 3.2853 |
| OLS trend + weekday (per item) | Separate linear trend + weekday dummy model for each item | 3.6020 | 3.6190 | 3.2392 |
| Pooled OLS trend + weekday × item share | Forecast total daily units with OLS, split by each item's share | 3.2755 | 3.2891 | 3.0473 |
| Pooled log-linear trend + weekday × item share | Forecast `log1p(total)` with trend + weekday, split by share | 3.2449 | 3.2959 | 3.0286 |
| **14-day de-seasonalized MA × weekday factor × item share** | Divide last 14 days' total demand by weekday factor, apply next week's factor, split by share | **3.1939** | **3.2313** | **3.0159** |

## 3. What I chose and why

I chose the **14-day de-seasonalized moving average × weekday factor × item share** (`canteen/forecast.py`).

Why it won over every other approach:
1. **Best accuracy across every check:** Lowest MAE on the held-back week (`3.1939`), lowest rolling 3-week MAE (`3.2313`), and lowest average MAE across 25 unseen datasets (`3.0159`).
2. **Handles both seasonality and growth cleanly:** All-history same-weekday mean lags behind the upward growth trend (`3.50` vs `3.19`). De-seasonalizing the **last 14 days** measures the *current* underlying level of demand without losing track of the weekday pattern.
3. **Pooling total demand cuts noise:** Forecasting each item separately with OLS scored *worse* (`3.60`) than simple weekday averages on the holdout week because small daily item counts cause noisy slope estimates. Pooling total daily sales (~100–160 units/day) gives a much cleaner signal, then multiplying by each item's historical share keeps every forecast non-negative and consistent.
4. **Zero extra dependencies and easy to explain:** Uses only the Python standard library, and the canteen manager can understand it in one sentence: *"Take our average daily sales over the last two weeks adjusted for which day of the week each was, scale by next week's day-of-week busyness, and divide across the menu by each item's share."*

## 4. One number that shows it works

My chosen method's error is **28.4% lower** than the simple guess on the hidden week (MAE **3.1939** vs **4.4592**), and **28.6% lower** across 25 unseen synthetic datasets (MAE **3.0159** vs **4.2237**).

## 5. What I would try next

With more time or richer canteen records, I would:
- Track **college calendar events** (exam weeks, holidays, fests, semester breaks), since campus footfall changes sharply around them.
- Add **weather and time-of-day data** (rainy days boost Masala Chai/snacks; hot days boost Cold Coffee/Lassi).
- Test **exponentially weighted item shares** so gradual shifts in menu popularity are captured faster than all-history shares.
- Output **upper/lower cooking ranges** (for example, +15% safety buffer on high-margin or popular items) so the canteen balances waste against stockouts.
