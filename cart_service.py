from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from database import PRODUCTS, carts, checkout_history, ensure_customer, new_checkout_id, utcnow


class CartError(ValueError):
    pass


def list_products() -> List[dict]:
    return [
        {"name": p.name, "category": p.category, "price": p.price}
        for p in sorted(PRODUCTS.values(), key=lambda x: (x.category, x.name))
    ]


def _build_cart_lines(item_names_in_order: List[str]) -> Tuple[List[dict], int, float]:
    counts = Counter(item_names_in_order)
    lines: List[dict] = []
    total_items = 0
    total_price = 0.0

    for name in sorted(counts.keys()):
        if name not in PRODUCTS:
            # Shouldn't happen, but keep the service resilient
            continue
        qty = counts[name]
        prod = PRODUCTS[name]
        line_total = round(prod.price * qty, 2)
        lines.append(
            {
                "item_name": name,
                "quantity": qty,
                "unit_price": prod.price,
                "line_total": line_total,
                "category": prod.category,
            }
        )
        total_items += qty
        total_price += prod.price * qty

    return lines, total_items, round(total_price, 2)


def add_item(customer_id: str, item_name: str) -> dict:
    ensure_customer(customer_id)
    normalized = item_name.strip().lower()
    if normalized not in PRODUCTS:
        raise CartError(
            f"Unknown product '{item_name}'. Use GET /products to see available items."
        )

    carts[customer_id].append(normalized)
    prod = PRODUCTS[normalized]
    return {
        "customer_id": customer_id,
        "added": {"name": prod.name, "category": prod.category, "price": prod.price},
        "cart_size": len(carts[customer_id]),
    }


def get_current_cart(customer_id: str) -> dict:
    ensure_customer(customer_id)
    lines, total_items, total_price = _build_cart_lines(carts[customer_id])
    return {
        "customer_id": customer_id,
        "items": lines,
        "total_items": total_items,
        "total_price": total_price,
        "raw_order": list(carts[customer_id]),
    }


def remove_last_item(customer_id: str) -> dict:
    ensure_customer(customer_id)
    if not carts[customer_id]:
        raise CartError("Your cart is empty. Nothing to remove.")

    last = carts[customer_id].pop()
    prod = PRODUCTS.get(last)
    return {
        "customer_id": customer_id,
        "removed": (
            {"name": prod.name, "category": prod.category, "price": prod.price}
            if prod
            else {"name": last}
        ),
        "cart_size": len(carts[customer_id]),
    }


def checkout(customer_id: str) -> dict:
    ensure_customer(customer_id)
    if not carts[customer_id]:
        raise CartError("Your cart is empty. Add items before checkout.")

    lines, total_items, total_price = _build_cart_lines(carts[customer_id])
    by_category: Dict[str, float] = defaultdict(float)
    for line in lines:
        by_category[line["category"]] += float(line["line_total"])
    by_category = {k: round(v, 2) for k, v in sorted(by_category.items())}

    ts = utcnow()
    record = {
        "checkout_id": new_checkout_id(),
        "customer_id": customer_id,
        "timestamp_iso": ts.isoformat(),
        "items": lines,
        "total_items": total_items,
        "total_price": total_price,
        "spend_by_category": by_category,
    }

    checkout_history[customer_id].append(record)
    carts[customer_id].clear()

    return {"message": "Checkout completed.", "record": record}


def get_customer_summary(customer_id: str) -> dict:
    ensure_customer(customer_id)
    records = checkout_history[customer_id]

    total_spent = 0.0
    by_category: Dict[str, float] = defaultdict(float)
    total_spent_today = 0.0

    today = datetime.now(timezone.utc).date()

    for r in records:
        total_spent += float(r.get("total_price", 0.0))
        for cat, amt in (r.get("spend_by_category") or {}).items():
            by_category[cat] += float(amt)
        ts_iso = r.get("timestamp_iso")
        if ts_iso:
            try:
                ts = datetime.fromisoformat(ts_iso)
                if ts.date() == today:
                    total_spent_today += float(r.get("total_price", 0.0))
            except Exception:
                pass

    by_category_out = {k: round(v, 2) for k, v in sorted(by_category.items())}

    return {
        "customer_id": customer_id,
        "checkout_count": len(records),
        "total_spent": round(total_spent, 2),
        "total_spent_today": round(total_spent_today, 2),
        "spend_by_category": by_category_out,
    }


def snack_analysis_today(customer_id: str) -> dict:
    """
    Heuristic helper for questions like: 'Did I buy too many snacks?'
    We treat 'today' in UTC for consistency in this prototype.
    """
    ensure_customer(customer_id)
    records = checkout_history[customer_id]
    today = datetime.now(timezone.utc).date()

    snack_spent = 0.0
    snack_items = 0

    for r in records:
        ts_iso = r.get("timestamp_iso")
        if not ts_iso:
            continue
        try:
            ts = datetime.fromisoformat(ts_iso)
        except Exception:
            continue
        if ts.date() != today:
            continue
        for line in r.get("items") or []:
            if (line.get("category") or "").lower() == "snack":
                snack_items += int(line.get("quantity") or 0)
                snack_spent += float(line.get("line_total") or 0.0)

    status = "ok"
    if snack_items >= 6 or snack_spent >= 15:
        status = "high"
    elif snack_items >= 3:
        status = "moderate"

    return {
        "customer_id": customer_id,
        "snack_items_today": snack_items,
        "snack_spent_today": round(snack_spent, 2),
        "status": status,
    }

