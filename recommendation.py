from __future__ import annotations

from dataclasses import asdict
from statistics import median
from typing import Dict, List, Optional, Tuple

from database import PRODUCTS, carts, ensure_customer


def _normalize_category(category: Optional[str]) -> Optional[str]:
    if not category:
        return None
    c = category.strip().lower()
    if not c:
        return None

    mapping = {
        "drink": "Drink",
        "drinks": "Drink",
        "snack": "Snack",
        "snacks": "Snack",
        "fruit": "Fruit",
        "fruits": "Fruit",
        "dailynecessities": "DailyNecessities",
        "daily necessities": "DailyNecessities",
        "necessities": "DailyNecessities",
        "toiletries": "DailyNecessities",
    }
    return mapping.get(c, category.strip())


def _popular_items() -> List[str]:
    # Simple static “popular” list for demo purposes.
    return ["milk", "bread", "chips", "apple", "coffee"]


def recommend(
    customer_id: str,
    category: Optional[str] = None,
    budget_max: Optional[float] = None,
    prefer_discount: Optional[bool] = None,
) -> dict:
    """
    Return recommended products based on optional category and current cart.
    Output is a plain dict so it can be used both by FastAPI and agent tool_result.
    """
    ensure_customer(customer_id)
    normalized_category = _normalize_category(category)

    cart_items = [name for name in carts.get(customer_id, []) if name in PRODUCTS]
    cart_categories = {PRODUCTS[n].category for n in cart_items}

    rationale_parts: List[str] = []

    if normalized_category:
        rationale_parts.append(f"You asked for {normalized_category} items.")
        preferred_categories = [normalized_category]
    elif cart_categories:
        # Heuristic: recommend from a category the user already buys.
        preferred_categories = sorted(cart_categories)
        rationale_parts.append(
            "Based on your current cart, I prioritized categories you are already buying."
        )
    else:
        preferred_categories = []
        rationale_parts.append("Your cart is empty, so I’m recommending popular items.")

    # Candidate pool: all products (filtered by preferred categories if specified)
    def in_preferred(prod_category: str) -> bool:
        if not preferred_categories:
            return True
        return prod_category in preferred_categories

    cart_set = set(cart_items)
    candidates: List[str] = []
    for name, prod in PRODUCTS.items():
        if not in_preferred(prod.category):
            continue
        if name in cart_set:
            # Try not to recommend what is already in the cart.
            continue
        if budget_max is not None and prod.price > float(budget_max):
            continue
        candidates.append(name)

    # Score candidates (simple + explainable)
    # Higher is better.
    def score(name: str) -> float:
        p = PRODUCTS[name]
        pop = float(p.popularity) / 100.0  # 0..1
        disc = float(p.discount_pct)  # 0..0.5

        # Price moderation: closer to category median is better
        cat_prices = [pp.price for pp in PRODUCTS.values() if pp.category == p.category]
        med = float(median(cat_prices)) if cat_prices else float(p.price)
        price_penalty = abs(float(p.price) - med)
        price_score = max(0.0, 1.0 - (price_penalty / max(1.0, med)))

        disc_weight = 0.35 if prefer_discount else 0.15
        return 0.55 * pop + disc_weight * disc + 0.30 * price_score

    # Fallback: if filtering removed everything (e.g., cart already has all items in that category)
    if not candidates:
        for name in _popular_items():
            if name in PRODUCTS and name not in cart_set:
                if budget_max is None or PRODUCTS[name].price <= float(budget_max):
                    candidates.append(name)
        if candidates:
            rationale_parts.append("I couldn’t find new items in that category, so I used popular picks.")

    candidates.sort(key=lambda n: (-score(n), PRODUCTS[n].price, n))
    top_names = candidates[:2]
    recs = [
        {
            "name": PRODUCTS[n].name,
            "category": PRODUCTS[n].category,
            "price": PRODUCTS[n].price,
        }
        for n in top_names
        if n in PRODUCTS
    ]

    if prefer_discount:
        rationale_parts.append("I prioritized discounted items.")
    if budget_max is not None:
        rationale_parts.append(f"Budget max: ${float(budget_max):.2f}.")

    return {
        "customer_id": customer_id,
        "category": normalized_category,
        "budget_max": budget_max,
        "prefer_discount": prefer_discount,
        "recommendations": recs,
        "rationale": " ".join(rationale_parts).strip(),
    }

