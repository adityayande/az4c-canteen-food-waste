"""Part C (stretch): a small API over your cleaned data.

    uvicorn api.app:app --reload      then open http://127.0.0.1:8000/docs
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException

from canteen.analysis import busiest_hour, clean, load_menu, load_orders, top_items, total_revenue

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="Canteen")


def _normalize(name: str) -> str:
    return " ".join(name.split()).lower()


def menu_data() -> dict[str, dict]:
    return load_menu(ROOT / "data" / "menu.csv")


def orders() -> list[dict]:
    menu = menu_data()
    return clean(load_orders(ROOT / "data" / "orders.csv"), menu)


@app.get("/summary")
def summary() -> dict:
    """{"total_revenue": float, "busiest_hour": int, "top_items": [{"item": str, "qty": int}, ...] (the top 3)}"""
    data = orders()
    if not data:
        raise HTTPException(status_code=404, detail="No clean orders found.")
    return {
        "total_revenue": total_revenue(data),
        "busiest_hour": busiest_hour(data),
        "top_items": [{"item": name, "qty": qty} for name, qty in top_items(data, 3)],
    }


@app.get("/items/{name}")
def item(name: str) -> dict:
    """{"item": str, "qty": int, "revenue": float} for one menu item (any capitals); 404 when it isn't on the menu."""
    menu = menu_data()
    lookup = {_normalize(menu_item): menu_item for menu_item in menu}
    canonical = lookup.get(_normalize(name))
    if canonical is None:
        raise HTTPException(status_code=404, detail=f"Item '{name}' is not on the menu.")

    data = orders()
    qty = sum(order["qty"] for order in data if order["item"] == canonical)
    revenue = round(qty * float(menu[canonical]["price"]), 2)
    return {"item": canonical, "qty": qty, "revenue": revenue}
