"""Run the full Level 1 Canteen Food Waste pipeline end-to-end.

    python run_demo.py
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from canteen.analysis import (
    busiest_hour,
    clean,
    load_menu,
    load_orders,
    revenue_by_day,
    top_items,
    total_revenue,
)
from canteen.forecast import cooking_plan, forecast, mae
from sql.load_db import build
from sql.run_queries import read_queries

ROOT = Path(__file__).resolve().parent


def _naive_last_week(orders: list[dict], days: int = 7) -> dict[str, dict[str, int]]:
    """Baseline forecast: next weekday = most recent observed same weekday."""
    items = sorted({o["item"] for o in orders})
    last_day = max(o["ts"].date() for o in orders)
    counts: dict[str, dict[str, int]] = {}
    for o in orders:
        d = o["ts"].strftime("%Y-%m-%d")
        counts.setdefault(d, {i: 0 for i in items})
        counts[d][o["item"]] += o["qty"]

    by_weekday: dict[int, str] = {}
    for d in sorted(counts):
        by_weekday[datetime.strptime(d, "%Y-%m-%d").weekday()] = d

    out: dict[str, dict[str, int]] = {}
    for k in range(1, days + 1):
        target = last_day + timedelta(days=k)
        src = by_weekday.get(target.weekday())
        out[target.strftime("%Y-%m-%d")] = {
            item: (counts[src].get(item, 0) if src else 0) for item in items
        }
    return out


def main() -> None:
    menu_path = ROOT / "data" / "menu.csv"
    orders_path = ROOT / "data" / "orders.csv"
    if not menu_path.exists() or not orders_path.exists():
        raise SystemExit(
            "Missing data/menu.csv or data/orders.csv. "
            "Run: python data/generate.py --me your.email@example.com"
        )

    menu = load_menu(menu_path)
    raw = load_orders(orders_path)
    orders = clean(raw, menu)
    daily_rev = revenue_by_day(orders)

    print("=== Part A: Data Cleaning & Summary ===")
    print(f"Raw rows:       {len(raw)}")
    print(f"Clean rows:     {len(orders)}")
    print(f"Dropped rows:   {len(raw) - len(orders)}")
    print(f"Date span:      {min(daily_rev)} to {max(daily_rev)} ({len(daily_rev)} days)")
    print(f"Total revenue:  Rs {total_revenue(orders):,.2f}")
    print(f"Busiest hour:   {busiest_hour(orders)}:00")
    print(f"Top 3 items:    {top_items(orders, 3)}")

    print("\n=== Part B: SQLite Database & Queries ===")
    import sqlite3

    db_path = build(ROOT / "canteen.db", menu, orders)
    con = sqlite3.connect(db_path)
    queries = read_queries(ROOT / "sql" / "queries.sql")
    for q_num in (1, 2, 3, 5):
        print(f"Q{q_num}: {list(con.execute(queries[q_num]))}")
    q4_rows = list(con.execute(queries[4]))
    print(f"Q4: {len(q4_rows)} daily winners (last 3: {q4_rows[-3:]})")
    con.close()

    print("\n=== Part D: Holdout Check (Last 7 Days) ===")
    last_day = max(o["ts"].date() for o in orders)
    cutoff = last_day - timedelta(days=7)
    train = [o for o in orders if o["ts"].date() <= cutoff]
    items = sorted({o["item"] for o in orders})
    actual = {
        (cutoff + timedelta(days=k)).strftime("%Y-%m-%d"): {item: 0 for item in items}
        for k in range(1, 8)
    }
    for o in orders:
        if o["ts"].date() > cutoff:
            actual[o["ts"].strftime("%Y-%m-%d")][o["item"]] += o["qty"]

    naive_err = mae(_naive_last_week(train, 7), actual)
    model_err = mae(forecast(train, 7), actual)
    improvement = 100.0 * (naive_err - model_err) / naive_err if naive_err > 0 else 0.0
    print(f"Naive baseline MAE: {naive_err:.4f}")
    print(f"Our model MAE:      {model_err:.4f} ({improvement:.1f}% lower)")

    print("\n=== Next 7-Day Cooking Plan ===")
    fc = forecast(orders, days=7)
    for line in cooking_plan(fc):
        print(" ", line)


if __name__ == "__main__":
    main()
