from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, TypedDict
from uuid import uuid4
import random


@dataclass(frozen=True)
class ProductRow:
    name: str
    category: str
    price: float
    zone: str
    popularity: int
    discount_pct: float


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_checkout_id() -> str:
    return f"chk_{uuid4().hex[:12]}"


# -----------------------------
# Mock product catalog (in-memory)
# -----------------------------

PRODUCTS: Dict[str, ProductRow] = {
    "milk": ProductRow(name="milk", category="Drink", price=3.5, zone="A", popularity=92, discount_pct=0.10),
    "orange juice": ProductRow(name="orange juice", category="Drink", price=4.0, zone="A", popularity=75, discount_pct=0.05),
    "coffee": ProductRow(name="coffee", category="Drink", price=5.0, zone="A", popularity=88, discount_pct=0.00),
    "bread": ProductRow(name="bread", category="Snack", price=2.5, zone="B", popularity=80, discount_pct=0.15),
    "chips": ProductRow(name="chips", category="Snack", price=3.0, zone="B", popularity=90, discount_pct=0.20),
    "chocolate": ProductRow(name="chocolate", category="Snack", price=2.8, zone="B", popularity=78, discount_pct=0.00),
    "apple": ProductRow(name="apple", category="Fruit", price=1.5, zone="C", popularity=70, discount_pct=0.05),
    "banana": ProductRow(name="banana", category="Fruit", price=1.2, zone="C", popularity=85, discount_pct=0.00),
    "shampoo": ProductRow(name="shampoo", category="DailyNecessities", price=6.5, zone="D", popularity=60, discount_pct=0.10),
    "toothpaste": ProductRow(name="toothpaste", category="DailyNecessities", price=4.5, zone="D", popularity=65, discount_pct=0.00),
}

# -----------------------------
# Mock RFID catalog mapping (in-memory)
# -----------------------------
#
# Keep the product catalog as the single source of truth (PRODUCTS),
# and map RFID UIDs to product *names* here so the device doesn't need
# to carry duplicate item metadata.
#
RFID_UID_TO_CATEGORY: Dict[str, str] = {
    "11 22 33 44": "Drink",
    "55 66 77 88": "Fruit",
    "C0 FF EE 99": "Snack",
    "AA BB CC DD": "DailyNecessities",
}


PRODUCTS_BY_CATEGORY: Dict[str, List[ProductRow]] = {}
for _name, _prod in PRODUCTS.items():
    PRODUCTS_BY_CATEGORY.setdefault(_prod.category, []).append(_prod)


def pick_random_product_name_for_category(category: str) -> str | None:
    """
    Given a category (e.g. Snack), return a random product name from that category.
    Returns None if the category has no products.
    """
    items = PRODUCTS_BY_CATEGORY.get(category) or []
    if not items:
        return None
    return random.choice(items).name


# -----------------------------
# Mock user state (in-memory)
# -----------------------------

# carts[customer_id] = list of product names in scan/add order
carts: Dict[str, List[str]] = {}

# checkout_history[customer_id] = list of checkout records dicts
checkout_history: Dict[str, List[dict]] = {}


# -----------------------------
# Agent reply "mailbox" (in-memory)
# -----------------------------
# This enables a web client to call /agent_chat, and the device to poll the latest reply.

class LatestReply(TypedDict):
    reply_id: int
    reply: str


latest_reply_by_customer: Dict[str, LatestReply] = {}
_latest_reply_id_counter: int = 0


def store_latest_reply(customer_id: str, reply: str) -> LatestReply:
    global _latest_reply_id_counter
    _latest_reply_id_counter += 1
    rec: LatestReply = {"reply_id": _latest_reply_id_counter, "reply": reply}
    latest_reply_by_customer[customer_id] = rec
    return rec


def get_latest_reply(customer_id: str) -> Optional[LatestReply]:
    return latest_reply_by_customer.get(customer_id)


def ensure_customer(customer_id: str) -> None:
    carts.setdefault(customer_id, [])
    checkout_history.setdefault(customer_id, [])

