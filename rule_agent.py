from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from database import PRODUCTS
from models import AgentParseResult


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


PRODUCT_ALIASES: Dict[str, str] = {
    "milk": "milk",
    "牛奶": "milk",
    "orange juice": "orange juice",
    "orange": "orange juice",
    "juice": "orange juice",
    "橙汁": "orange juice",
    "果汁": "orange juice",
    "coffee": "coffee",
    "咖啡": "coffee",
    "bread": "bread",
    "面包": "bread",
    "chips": "chips",
    "薯片": "chips",
    "chocolate": "chocolate",
    "巧克力": "chocolate",
    "apple": "apple",
    "苹果": "apple",
    "banana": "banana",
    "香蕉": "banana",
    "shampoo": "shampoo",
    "洗发水": "shampoo",
    "toothpaste": "toothpaste",
    "牙膏": "toothpaste",
}


def detect_language(text: str) -> str:
    if re.search(r"[\u4e00-\u9fff]", text or ""):
        return "zh"
    return "en"


def _extract_product_name(message_norm: str) -> Optional[str]:
    """
    Try to match a known product name from the catalog inside the message.
    Returns the normalized catalog key (lowercase) if found.
    """
    # Prefer longer aliases first (e.g., "orange juice" before "juice").
    aliases = sorted(PRODUCT_ALIASES.keys(), key=len, reverse=True)
    for alias in aliases:
        if re.search(r"[\u4e00-\u9fff]", alias):
            if alias in message_norm:
                return PRODUCT_ALIASES[alias]
        else:
            pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
            if re.search(pattern, message_norm):
                return PRODUCT_ALIASES[alias]
    return None


def _extract_category(message_norm: str) -> Optional[str]:
    # Keep categories aligned with database.py
    if "drink" in message_norm or "饮料" in message_norm or "喝" in message_norm:
        return "Drink"
    if "snack" in message_norm or "零食" in message_norm:
        return "Snack"
    if "fruit" in message_norm or "水果" in message_norm:
        return "Fruit"
    if (
        "daily" in message_norm
        or "toiletr" in message_norm
        or "necessit" in message_norm
        or "日用品" in message_norm
        or "生活用品" in message_norm
    ):
        return "DailyNecessities"
    return None


def _extract_budget_max(message_norm: str) -> Optional[float]:
    # Examples: "under $5", "under 5", "below 10"
    m = re.search(
        r"(?:under|below|less than|不超过|低于|少于|以内|预算)\s*\$?\s*(\d+(?:\.\d+)?)",
        message_norm,
    )
    if not m:
        return None
    try:
        return float(m.group(1))
    except Exception:
        return None


def _extract_zones(message_norm: str) -> Tuple[Optional[str], Optional[str]]:
    # Look for "zone A" / "in A" and "to B" / "go to zone B"
    from_zone = None
    to_zone = None
    m_from = re.search(r"(?:in|from)\s+(?:zone\s*)?([a-e])\b", message_norm)
    if m_from:
        from_zone = m_from.group(1).upper()
    m_from_zh = re.search(r"(?:我在|当前位置|从)\s*(?:区域|区)?\s*([a-e])\s*(?:区|区域)?", message_norm)
    if m_from_zh:
        from_zone = m_from_zh.group(1).upper()
    m_to = re.search(r"(?:to|towards|go to|get to)\s+(?:zone\s*)?([a-e])\b", message_norm)
    if m_to:
        to_zone = m_to.group(1).upper()
    m_to_zh = re.search(r"(?:到|去|前往)\s*(?:区域|区)?\s*([a-e])\s*(?:区|区域)?", message_norm)
    if m_to_zh:
        to_zone = m_to_zh.group(1).upper()
    return from_zone, to_zone


def parse_message(message: str) -> AgentParseResult:
    """
    Rule-based intent parser for English natural language.
    """
    m = _normalize_text(message)
    if not m:
        return AgentParseResult(intent="unknown", parameters={})

    # 1) Add item (check early to avoid false matches like "Add milk to my cart.")
    if any(kw in m for kw in ["add ", "put ", "i want to buy", "buy ", "i need ", "get ", "加入", "添加", "放入", "再加", "加一个", "加一", "买", "要一"]):
        item = _extract_product_name(m)
        if item:
            return AgentParseResult(intent="add_item", parameters={"item_name": item})
        # If user says add but we can't find the product, keep it unknown with hint.
        if "add" in m or "put" in m or "buy" in m or "加入" in m or "添加" in m or "再加" in m or "加一个" in m or "买" in m:
            return AgentParseResult(intent="add_item", parameters={"item_name": ""})

    # 2) Cart query (avoid matching generic "my cart" inside other intents)
    if any(
        kw in m
        for kw in [
            "what is in my cart",
            "what's in my cart",
            "show my cart",
            "show me my cart",
            "what do i have now",
            "what do i have",
            "购物车里有什么",
            "购物车有什么",
            "看看购物车",
            "显示购物车",
            "我的购物车",
        ]
    ):
        return AgentParseResult(intent="get_current_cart", parameters={})

    # 3) Remove last item
    if any(kw in m for kw in ["remove the last", "undo", "wrong item", "remove last", "delete the last", "撤销", "删掉最后", "移除最后"]):
        return AgentParseResult(intent="remove_last_item", parameters={})

    # 4) Checkout
    if any(kw in m for kw in ["checkout", "check out", "pay", "settle", "bill", "结账", "买单", "付款"]):
        return AgentParseResult(intent="checkout", parameters={})

    # 5) Recommend
    if any(kw in m for kw in ["recommend", "suggest", "what should i buy next", "what should i buy", "推荐", "建议", "买什么"]):
        cat = _extract_category(m)
        params: Dict[str, Any] = {}
        if cat:
            params["category"] = cat
        budget_max = _extract_budget_max(m)
        if budget_max is not None:
            params["budget_max"] = budget_max
        if any(kw in m for kw in ["discount", "on sale", "cheapest deal", "best deal", "打折", "优惠", "便宜"]):
            params["prefer_discount"] = True
        return AgentParseResult(intent="recommend_items", parameters=params)

    # 5b) Path planning
    if any(kw in m for kw in ["path", "route", "way", "how do i get", "directions", "navigate", "路线", "怎么走", "导航", "在哪里", "在哪"]):
        from_zone, to_zone = _extract_zones(m)
        item = _extract_product_name(m)
        params: Dict[str, Any] = {}
        if from_zone:
            params["from_zone"] = from_zone
        if to_zone:
            params["to_zone"] = to_zone
        if item:
            params["to_item_name"] = item
        return AgentParseResult(intent="plan_path", parameters=params)

    # 6) Summary / spending
    if any(kw in m for kw in ["how much have i spent", "spending summary", "summary", "how much did i spend", "花了多少钱", "消费总结", "消费记录", "今日消费"]):
        return AgentParseResult(intent="get_customer_summary", parameters={})

    # 7) Snack overbuy heuristic (keep within summary intent for spec compliance)
    if "too many snacks" in m or "buy too many snacks" in m or "零食太多" in m or "买太多零食" in m:
        return AgentParseResult(
            intent="get_customer_summary",
            parameters={"include_snack_analysis": True},
        )

    return AgentParseResult(intent="unknown", parameters={})


def _format_money(amount: Any) -> str:
    try:
        return f"${float(amount):.2f}"
    except Exception:
        return "$0.00"


def generate_reply(intent: str, tool_result: Dict[str, Any], language: str = "en") -> str:
    """
    Turn a tool_result JSON into a friendly English reply.
    """
    intent = (intent or "").strip()
    zh = language == "zh"
    if tool_result.get("error"):
        return f"操作失败：{tool_result['error']}" if zh else f"Action failed: {tool_result['error']}"

    if intent == "get_current_cart":
        total_items = tool_result.get("total_items", 0)
        total_price = tool_result.get("total_price", 0.0)
        items = tool_result.get("items") or []
        if not items:
            return "你的购物车现在是空的。" if zh else "Your cart is currently empty."
        names = ", ".join(
            f"{line.get('item_name')} x{line.get('quantity')}" for line in items
        )
        if zh:
            return f"购物车：{names}。共 {total_items} 件，总价 {_format_money(total_price)}。"
        return f"Cart: {names}. {total_items} item(s), total {_format_money(total_price)}."

    if intent == "add_item":
        added = tool_result.get("added") or {}
        name = added.get("name") or "the item"
        price = added.get("price")
        cart_size = tool_result.get("cart_size")
        price_part = f" ({_format_money(price)})" if price is not None else ""
        size_part = f", cart {cart_size}" if cart_size is not None else ""
        if zh:
            return f"已加入 {name}{price_part}{size_part}。"
        return f"Added {name}{price_part}{size_part}."

    if intent == "remove_last_item":
        removed = tool_result.get("removed") or {}
        name = removed.get("name") or "the last item"
        cart_size = tool_result.get("cart_size")
        size_part = f", cart {cart_size}" if cart_size is not None else ""
        if zh:
            return f"已移除 {name}{size_part}。"
        return f"Removed {name}{size_part}."

    if intent == "checkout":
        record = tool_result.get("record") or {}
        total_items = record.get("total_items", 0)
        total_price = record.get("total_price", 0.0)
        if zh:
            return f"结账完成：共 {total_items} 件，合计 {_format_money(total_price)}。"
        return f"Checkout OK: {total_items} item(s), {_format_money(total_price)}."

    if intent == "recommend_items":
        recs = tool_result.get("recommendations") or []
        category = tool_result.get("category")
        if not recs:
            if zh:
                return "暂时没有推荐。你可以先加一件商品，或指定饮料、零食、水果、日用品。"
            return "I don't have any recommendations right now. Try adding an item first or ask for a category like Drink or Snack."
        names = [r.get("name") for r in recs if r.get("name")]
        joined = ", ".join(names)
        cat_part = f" ({category})" if category else ""
        if zh:
            return f"推荐{cat_part}：{joined}。"
        return f"Recommend{cat_part}: {joined}."

    if intent == "plan_path":
        if tool_result.get("error"):
            return f"路线错误：{tool_result['error']}" if zh else f"Route error: {tool_result['error']}"
        path = tool_result.get("path") or []
        distance = tool_result.get("distance")
        if not path:
            return "需要提供当前位置区域 A-E 和目标商品/区域。" if zh else "Need: from_zone (A-E) + target."
        route = " -> ".join(path)
        if zh:
            return f"路线：{route}，距离 {distance} 步。"
        return f"Route: {route} ({distance})."

    if intent == "get_customer_summary":
        # tool_result may include summary and optional snack_analysis
        summary = tool_result.get("summary") or tool_result
        total_spent = summary.get("total_spent", 0.0)
        total_spent_today = summary.get("total_spent_today", 0.0)
        checkout_count = summary.get("checkout_count", 0)
        if zh:
            msg = f"消费：累计 {_format_money(total_spent)}，今天 {_format_money(total_spent_today)}。"
        else:
            msg = f"Spent: total {_format_money(total_spent)}, today {_format_money(total_spent_today)}."
        snack = tool_result.get("snack_analysis")
        if snack:
            status = snack.get("status")
            snack_items = snack.get("snack_items_today", 0)
            snack_spent = snack.get("snack_spent_today", 0.0)
            if zh:
                msg += f" 零食：{snack_items} 件，{_format_money(snack_spent)}（{status}）。"
            else:
                msg += f" Snacks: {snack_items}, {_format_money(snack_spent)} ({status})."
        return msg

    if intent == "unknown":
        if zh:
            return (
                "抱歉，我还没理解。你可以试试：\n"
                "- “购物车里有什么？”\n"
                "- “帮我加入牛奶。”\n"
                "- “撤销最后一件商品。”\n"
                "- “推荐一个饮料。”\n"
                "- “现在结账。”\n"
                "- “我今天花了多少钱？”"
            )
        return (
            "Sorry, I didn't understand that. Try one of these:\n"
            "- \"What is in my cart?\"\n"
            "- \"Add milk to my cart.\"\n"
            "- \"Remove the last item.\"\n"
            "- \"Can you recommend a drink?\"\n"
            "- \"Checkout now.\"\n"
            "- \"How much have I spent today?\""
        )

    # Fallback
    return "完成。" if zh else "Done."

