"""Part D: forecast how much of each item the canteen will sell, and turn it into a cooking plan.

Write `forecast` and `cooking_plan` so they do exactly what their docstrings say. `mae` is done for you: use it in
RESEARCH.md to compare your methods on a held-back last week of your own data.
You may use the standard library, numpy or pandas (add what you use to requirements.txt).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta


def _build_daily_series(orders: list[dict]) -> tuple[list[date], list[str], dict[date, dict[str, int]]]:
    """Aggregate clean orders into a contiguous daily matrix with 0s for days with no orders."""
    items = sorted({order["item"] for order in orders})
    first_day = min(order["ts"].date() for order in orders)
    last_day = max(order["ts"].date() for order in orders)
    span = (last_day - first_day).days + 1
    dates = [first_day + timedelta(days=offset) for offset in range(span)]

    counts: dict[date, dict[str, int]] = {d: {item: 0 for item in items} for d in dates}
    for order in orders:
        counts[order["ts"].date()][order["item"]] += order["qty"]

    return dates, items, counts


def _weekday_factors(dates: list[date], daily_totals: dict[date, int]) -> dict[int, float]:
    """Compute relative demand factor for each observed weekday (overall daily mean = 1.0)."""
    overall_mean = sum(daily_totals.values()) / len(dates)
    if overall_mean <= 0:
        return {}

    by_weekday: dict[int, list[int]] = defaultdict(list)
    for d in dates:
        by_weekday[d.weekday()].append(daily_totals[d])

    return {
        weekday: (sum(vals) / len(vals)) / overall_mean
        for weekday, vals in by_weekday.items()
    }


def _recent_level(
    dates: list[date],
    daily_totals: dict[date, int],
    factors: dict[int, float],
    window: int = 14,
) -> float:
    """Estimate current underlying daily demand by de-seasonalizing the most recent `window` days."""
    recent_dates = dates[-window:]
    adjusted: list[float] = []
    for d in recent_dates:
        factor = factors.get(d.weekday(), 1.0)
        if factor > 0:
            adjusted.append(daily_totals[d] / factor)
        else:
            # If a weekday historically sold 0 every time, skip dividing by zero.
            adjusted.append(0.0)
    return sum(adjusted) / len(adjusted) if adjusted else 0.0


def _item_shares(
    dates: list[date],
    items: list[str],
    counts: dict[date, dict[str, int]],
    grand_total: int,
) -> dict[str, float]:
    """Compute each item's historical share of total units sold."""
    if grand_total <= 0:
        return {item: 0.0 for item in items}
    return {
        item: sum(counts[d][item] for d in dates) / grand_total
        for item in items
    }


def forecast(orders: list[dict], days: int = 7) -> dict[str, dict[str, int]]:
    """Predict how many of each item will be sold on each of the `days` days after the last order date.

    `orders` are clean orders (what Part A's clean() returns). Return
    {"YYYY-MM-DD": {item: quantity, ...}, ...} with:

    - exactly `days` dates: the day after the last order date, the day after that, and so on, in date order;
    - every item that appears in `orders`, on every date;
    - each quantity a whole number (int), 0 or more.

    A day between the first and last order date with no orders counts as 0 sold.

    Method: 14-day de-seasonalized moving average x weekday factor x item share.
    Pooling daily totals reduces noise from low per-item counts, de-seasonalizing the
    last 14 days tracks growth or slowdowns, and item shares allocate total volume
    consistently across the menu.
    """
    if not orders or days <= 0:
        return {}

    dates, items, counts = _build_daily_series(orders)
    daily_totals = {d: sum(counts[d].values()) for d in dates}
    grand_total = sum(daily_totals.values())

    factors = _weekday_factors(dates, daily_totals)
    level = _recent_level(dates, daily_totals, factors, window=14)
    shares = _item_shares(dates, items, counts, grand_total)

    last_day = dates[-1]
    result: dict[str, dict[str, int]] = {}
    for offset in range(1, days + 1):
        target_day = last_day + timedelta(days=offset)
        day_key = target_day.strftime("%Y-%m-%d")
        predicted_total = level * factors.get(target_day.weekday(), 1.0)
        result[day_key] = {
            item: max(0, int(round(predicted_total * shares[item])))
            for item in items
        }

    return result


def cooking_plan(fc: dict[str, dict[str, int]]) -> list[str]:
    """One line per item for the cook, items in alphabetical order.

    `fc` is what forecast() returns. Each line starts with "<item>: cook <total> over the next <n> days", where
    <total> is the sum of that item's forecast and <n> is the number of dates in `fc`. After that, add anything that
    helps the cook, for example the busiest day:
    "Samosa: cook 84 over the next 7 days, most on Wed 2026-09-16 (16)"
    """
    if not fc:
        return []

    sorted_dates = sorted(fc)
    items = sorted({item for day_map in fc.values() for item in day_map})
    n_days = len(sorted_dates)

    lines: list[str] = []
    for item in items:
        total = sum(fc[d].get(item, 0) for d in sorted_dates)
        # Strict ">" keeps the earliest date in case of a tie.
        peak_date = sorted_dates[0]
        peak_qty = fc[peak_date].get(item, 0)
        for d in sorted_dates[1:]:
            qty = fc[d].get(item, 0)
            if qty > peak_qty:
                peak_qty = qty
                peak_date = d
        peak_label = datetime.strptime(peak_date, "%Y-%m-%d").strftime("%a %Y-%m-%d")
        lines.append(
            f"{item}: cook {total} over the next {n_days} days, "
            f"most on {peak_label} ({peak_qty})"
        )

    return lines


def mae(fc: dict[str, dict[str, int]], actual: dict[str, dict[str, int]]) -> float:
    """Mean absolute error: the average of |forecast - actual| over every (date, item) in `actual`. Done for you.

    A date or item missing from `fc` counts as a forecast of 0. Lower is better.
    """
    errors = [abs(fc.get(d, {}).get(i, 0) - q) for d in actual for i, q in actual[d].items()]
    return sum(errors) / len(errors)
