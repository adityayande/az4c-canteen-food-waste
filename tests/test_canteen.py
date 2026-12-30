"""Additional unit and integration tests for Parts A, B, C, and D."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from canteen.analysis import (
    busiest_hour,
    clean,
    load_orders,
    revenue_by_day,
    top_items,
    total_revenue,
)
from canteen.forecast import cooking_plan, forecast, mae
from sql.load_db import build
from sql.run_queries import read_queries

MENU = {
    "Samosa": {"category": "Snacks", "price": 15.0},
    "Vada Pav": {"category": "Snacks", "price": 20.0},
    "Masala Chai": {"category": "Drinks", "price": 12.0},
    "Lassi": {"category": "Drinks", "price": 35.0},
}


def make_row(order_id, ts, item, qty="1", payment="UPI", student_id="S001", price="₹999"):
    return {
        "order_id": order_id,
        "timestamp": ts,
        "student_id": student_id,
        "item": item,
        "qty": qty,
        "price": price,
        "payment": payment,
        "feedback": "",
    }


def make_order(order_id, ts, item, qty=1, payment="upi", student_id="S001"):
    return {
        "order_id": order_id,
        "ts": ts,
        "student_id": student_id,
        "item": item,
        "qty": qty,
        "payment": payment,
        "price": MENU[item]["price"],
    }


# --- Part A tests ---

def test_load_orders_preserves_order_and_strings(tmp_path: Path):
    csv_file = tmp_path / "orders.csv"
    csv_file.write_text(
        "order_id,timestamp,student_id,item,qty,price,payment,feedback\n"
        "ORD001,2026-08-14 12:05,S001,Samosa,2,₹15,UPI,tasty\n"
        "ORD002,14/08/2026 13:10,S002,vada  pav,1,20.00,cash,\n",
        encoding="utf-8",
    )
    rows = load_orders(csv_file)
    assert len(rows) == 2
    assert [r["order_id"] for r in rows] == ["ORD001", "ORD002"]
    assert rows[0]["qty"] == "2"


def test_clean_rejects_bad_dates_qty_items_and_payments():
    rows = [
        make_row("O1", "2026-08-14 12:05", "  vada   pav  ", qty="2", payment=" Cash "),
        make_row("O1", "2026-08-14 12:05", "Samosa"),  # duplicate ID
        make_row("O2", "32/13/2026 25:61", "Samosa"),  # invalid calendar date
        make_row("O3", "29/02/2026 12:00", "Samosa"),  # non-leap year Feb 29
        make_row("O4", "2026-08-14 12:05:00", "Samosa"),  # seconds not allowed
        make_row("O5", "2026-08-14 12:05", "Samosa", qty="-1"),
        make_row("O6", "2026-08-14 12:05", "Samosa", qty="1.5"),
        make_row("O7", "2026-08-14 12:05", "Samosa", qty="1_0"),
        make_row("O8", "2026-08-14 12:05", "Samosa", qty="²"),
        make_row("O9", "2026-08-14 12:05", "Momos"),  # off menu
        make_row("O10", "2026-08-14 12:05", "Samosa", payment="wallet"),
        make_row("O11", "14/08/2026 15:30", "MASALA chai", qty="3", payment="CARD"),
    ]
    out = clean(rows, MENU)
    assert [o["order_id"] for o in out] == ["O1", "O11"]
    assert set(out[0].keys()) == {"order_id", "ts", "student_id", "item", "qty", "payment", "price"}
    assert out[0]["item"] == "Vada Pav"
    assert out[0]["payment"] == "cash"
    assert out[0]["price"] == 20.0
    assert out[1]["ts"] == datetime(2026, 8, 14, 15, 30)


def test_clean_duplicate_broken_first_does_not_keep_second():
    rows = [
        make_row("O1", "not recorded", "Samosa"),
        make_row("O1", "2026-08-14 12:05", "Samosa"),
    ]
    assert clean(rows, MENU) == []


def test_top_items_and_busiest_hour_tie_breakers():
    orders = [
        make_order("O1", datetime(2026, 8, 14, 14, 10), "Samosa", qty=5),
        make_order("O2", datetime(2026, 8, 14, 11, 5), "Vada Pav", qty=2),
        make_order("O3", datetime(2026, 8, 14, 11, 20), "Masala Chai", qty=2),
        make_order("O4", datetime(2026, 8, 14, 14, 30), "Lassi", qty=1),
    ]
    # Hour 11 has 2 orders (qty 4); Hour 14 has 2 orders (qty 6). Tie -> earlier hour 11.
    assert busiest_hour(orders) == 11
    # Samosa=5, Masala Chai=2, Vada Pav=2 -> alphabetical tie-break.
    assert top_items(orders, 3) == [("Samosa", 5), ("Masala Chai", 2), ("Vada Pav", 2)]
    assert top_items(orders, 0) == []


def test_empty_orders_metrics():
    assert total_revenue([]) == 0.0
    assert top_items([], 3) == []
    assert revenue_by_day([]) == {}
    with pytest.raises(ValueError):
        busiest_hour([])


# --- Part B SQL tests ---

def test_sql_queries_including_ties(tmp_path: Path):
    orders = [
        # Day 1: tie between Samosa (2) and Masala Chai (2) -> Masala Chai first alphabetically
        make_order("O1", datetime(2026, 8, 14, 12, 0), "Samosa", qty=2, payment="upi", student_id="S002"),
        make_order("O2", datetime(2026, 8, 14, 13, 0), "Masala Chai", qty=2, payment="cash", student_id="S001"),
        # Day 2: S001 spends 30 (total 54), S002 spends 24 (total 54) -> tie broken by student_id
        make_order("O3", datetime(2026, 8, 15, 12, 0), "Samosa", qty=2, payment="upi", student_id="S001"),
        make_order("O4", datetime(2026, 8, 15, 13, 0), "Masala Chai", qty=2, payment="cash", student_id="S002"),
    ]
    db = build(tmp_path / "canteen.db", MENU, orders)
    queries = read_queries()
    con = sqlite3.connect(db)
    try:
        assert list(con.execute(queries[1])) == [("Snacks", 60.0), ("Drinks", 48.0)]
        assert list(con.execute(queries[2])) == [("S001", 54.0), ("S002", 54.0)]
        assert list(con.execute(queries[3])) == [("Lassi",), ("Vada Pav",)]
        assert list(con.execute(queries[4])) == [
            ("2026-08-14", "Masala Chai", 2),
            ("2026-08-15", "Masala Chai", 2),
        ]
        # 2 cash, 2 upi -> tie broken alphabetically by payment
        assert list(con.execute(queries[5])) == [("cash", 50.0), ("upi", 50.0)]
    finally:
        con.close()


# --- Part C API tests ---

def test_api_endpoints(monkeypatch):
    fastapi = pytest.importorskip("fastapi")
    testclient_mod = pytest.importorskip("fastapi.testclient")
    from api import app as api_module

    _ = fastapi
    sample_orders = [
        make_order("O1", datetime(2026, 8, 14, 12, 0), "Samosa", qty=2),
        make_order("O2", datetime(2026, 8, 14, 12, 15), "Masala Chai", qty=1),
    ]
    monkeypatch.setattr(api_module, "menu_data", lambda: MENU)
    monkeypatch.setattr(api_module, "orders", lambda: sample_orders)
    client = testclient_mod.TestClient(api_module.app)

    res = client.get("/summary")
    assert res.status_code == 200
    assert res.json() == {
        "total_revenue": 42.0,
        "busiest_hour": 12,
        "top_items": [
            {"item": "Samosa", "qty": 2},
            {"item": "Masala Chai", "qty": 1},
        ],
    }

    assert client.get("/items/  SAMOSA ").json() == {"item": "Samosa", "qty": 2, "revenue": 30.0}
    assert client.get("/items/lassi").json() == {"item": "Lassi", "qty": 0, "revenue": 0.0}
    assert client.get("/items/pizza").status_code == 404


# --- Part D forecast tests ---

def test_forecast_handles_empty_and_zero_days():
    assert forecast([], days=7) == {}
    orders = [make_order("O1", datetime(2026, 8, 3, 12, 0), "Samosa", qty=2)]
    assert forecast(orders, days=0) == {}


def test_forecast_counts_gap_days_as_zero():
    # Day 0 has 10 Samosas, days 1-6 are completely empty, day 7 has 10 Samosas.
    # Daily average across the 8 days is 20/8 = 2.5 (not 10).
    start = datetime(2026, 8, 3, 12, 0)  # Monday
    orders = [
        make_order("O1", start, "Samosa", qty=10),
        make_order("O2", start + timedelta(days=7), "Samosa", qty=10),
    ]
    fc = forecast(orders, days=7)
    assert len(fc) == 7
    assert all(isinstance(v["Samosa"], int) and v["Samosa"] >= 0 for v in fc.values())
    # Average daily prediction must stay below 10 since gap days counted as 0.
    avg_pred = sum(v["Samosa"] for v in fc.values()) / 7
    assert avg_pred < 10


def test_forecast_handles_short_history_unseen_weekdays():
    start = datetime(2026, 8, 3, 12, 0)  # Mon, Tue, Wed only
    orders = [
        make_order(f"O{k}", start + timedelta(days=k), "Samosa", qty=6)
        for k in range(3)
    ]
    fc = forecast(orders, days=7)
    assert len(fc) == 7
    # Unseen weekdays (Thu-Sun) should use factor 1.0 instead of predicting 0.
    assert all(v["Samosa"] > 0 for v in fc.values())


def test_forecast_captures_weekday_pattern_and_beats_naive():
    start = datetime(2026, 7, 6, 12, 0)  # Monday
    pattern = [10, 10, 24, 10, 8, 4, 2]
    orders = []
    oid = 1
    for day_idx in range(49):
        qty = pattern[day_idx % 7]
        orders.append(make_order(f"O{oid}", start + timedelta(days=day_idx), "Samosa", qty=qty))
        oid += 1

    fc = forecast(orders, days=7)
    # Next Monday..Sunday: 2026-08-24 .. 2026-08-30
    wed_qty = fc["2026-08-26"]["Samosa"]
    sun_qty = fc["2026-08-30"]["Samosa"]
    assert wed_qty > sun_qty
    actual = {
        (start + timedelta(days=49 + k)).strftime("%Y-%m-%d"): {"Samosa": pattern[k]}
        for k in range(7)
    }
    assert mae(fc, actual) == 0.0


def test_cooking_plan_tie_breaks_earliest_day():
    fc = {
        "2026-08-25": {"Samosa": 10},
        "2026-08-24": {"Samosa": 10},
    }
    lines = cooking_plan(fc)
    assert lines == ["Samosa: cook 20 over the next 2 days, most on Mon 2026-08-24 (10)"]
    assert cooking_plan({}) == []
