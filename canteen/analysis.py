"""Part A: clean the canteen's orders and answer the manager's questions.

Write each function so it does exactly what its docstring says. `load_menu` is done for you.
You may use the standard library, or pandas if you prefer (add it to requirements.txt).
"""
from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

PAYMENTS = ("cash", "upi", "card")

_TIMESTAMP_PATTERNS = (
    (re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$"), "%Y-%m-%d %H:%M"),
    (re.compile(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$"), "%d/%m/%Y %H:%M"),
)


def load_menu(path: str | Path) -> dict[str, dict]:
    """The menu as {item: {"category": str, "price": float}}. Done for you."""
    with open(path, newline="", encoding="utf-8") as f:
        return {r["item"]: {"category": r["category"], "price": float(r["price"])} for r in csv.DictReader(f)}


def load_orders(path: str | Path) -> list[dict]:
    """Every row of the raw orders CSV as a dict of strings (keys = the CSV's header), in file order."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _normalize_item_name(raw_name: str) -> str:
    """Collapse internal/surrounding whitespace and lower-case for menu lookup."""
    return " ".join(raw_name.split()).lower()


def _parse_timestamp(raw_ts: str) -> datetime | None:
    """Parse 'YYYY-MM-DD HH:MM' or 'DD/MM/YYYY HH:MM'; return None for anything else."""
    for pattern, fmt in _TIMESTAMP_PATTERNS:
        if pattern.match(raw_ts):
            try:
                return datetime.strptime(raw_ts, fmt)
            except ValueError:
                return None
    return None


def _parse_qty(raw_qty: str) -> int | None:
    """Parse a positive whole-number quantity; return None otherwise."""
    cleaned = raw_qty.strip()
    if not (cleaned.isascii() and cleaned.isdigit()):
        return None
    qty = int(cleaned)
    return qty if qty > 0 else None


def clean(rows: list[dict], menu: dict[str, dict]) -> list[dict]:
    """The orders you can trust, in file order. For each raw row:

    - an order_id seen before is a duplicate: keep only the first;
    - the timestamp is "YYYY-MM-DD HH:MM" or "DD/MM/YYYY HH:MM"; anything else: drop the row;
    - qty must be a whole number above 0, else drop the row;
    - the item name may have extra spaces or odd capitals ("  SAMOSA", "vada  pav"): tidy it to the menu's name
      (single spaces, Title Case); an item not on the menu: drop the row;
    - payment is cash, upi or card in any case, with spaces around it: store it lower case; anything else: drop;
    - ignore the raw price column: the price is the menu's.

    Each clean order is a dict with exactly these keys:
    {"order_id": str, "ts": datetime, "student_id": str, "item": str, "qty": int, "payment": str, "price": float}
    """
    menu_lookup = {_normalize_item_name(name): name for name in menu}
    seen_ids: set[str] = set()
    cleaned: list[dict] = []

    for row in rows:
        order_id = (row.get("order_id") or "").strip()
        if not order_id or order_id in seen_ids:
            continue
        seen_ids.add(order_id)

        ts = _parse_timestamp((row.get("timestamp") or "").strip())
        if ts is None:
            continue

        qty = _parse_qty(row.get("qty") or "")
        if qty is None:
            continue

        item = menu_lookup.get(_normalize_item_name(row.get("item") or ""))
        if item is None:
            continue

        payment = (row.get("payment") or "").strip().lower()
        if payment not in PAYMENTS:
            continue

        cleaned.append(
            {
                "order_id": order_id,
                "ts": ts,
                "student_id": (row.get("student_id") or "").strip(),
                "item": item,
                "qty": qty,
                "payment": payment,
                "price": float(menu[item]["price"]),
            }
        )

    return cleaned


def total_revenue(orders: list[dict]) -> float:
    """The money taken: the sum of qty * price, rounded to 2 decimals."""
    return round(sum(o["qty"] * o["price"] for o in orders), 2)


def top_items(orders: list[dict], n: int = 3) -> list[tuple[str, int]]:
    """The n items sold most, as (item, total quantity), most first; a tie goes in alphabetical order."""
    if n <= 0:
        return []
    totals: dict[str, int] = defaultdict(int)
    for order in orders:
        totals[order["item"]] += order["qty"]
    return sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))[:n]


def busiest_hour(orders: list[dict]) -> int:
    """The hour of the day (0-23) with the most orders (count orders, not quantity); a tie gives the earlier hour."""
    if not orders:
        raise ValueError("Cannot compute busiest hour from an empty list of orders.")
    counts = Counter(order["ts"].hour for order in orders)
    return min(counts, key=lambda hour: (-counts[hour], hour))


def revenue_by_day(orders: list[dict]) -> dict[str, float]:
    """Money taken per day as {"YYYY-MM-DD": revenue rounded to 2 decimals}, in date order."""
    totals: dict[str, float] = defaultdict(float)
    for order in orders:
        day = order["ts"].strftime("%Y-%m-%d")
        totals[day] += order["qty"] * order["price"]
    return {day: round(totals[day], 2) for day in sorted(totals)}
