from __future__ import annotations

import os
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Query

import cart_service
import recommendation
from database import (
    RFID_UID_TO_CATEGORY,
    get_latest_reply,
    pick_random_product_name_for_category,
    store_latest_reply,
)
from cart_service import CartError
import store_routing
from models import (
    AddItemRequest,
    ScanRfidRequest,
    AgentChatRequest,
    AgentChatResponse,
    CurrentCartResponse,
    CustomerOnlyRequest,
    CustomerSummaryResponse,
    RecommendResponse,
)
from llm_agent import ollama_parse_message
from rule_agent import detect_language, generate_reply, parse_message as rule_parse_message


app = FastAPI(title="LLM-Agent-Enhanced AIoT Smart Shopping Cart (Prototype)")


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "name": "AIoT Smart Shopping Cart Backend (Prototype)",
        "description": "FastAPI + rule-based agent over an in-memory shopping cart.",
        "docs": "/docs",
        "notes": "This phase uses in-memory storage only (no database).",
    }


@app.get("/products")
def get_products() -> Dict[str, Any]:
    return {"products": cart_service.list_products()}


@app.post("/cart/add")
def cart_add(req: AddItemRequest) -> Dict[str, Any]:
    try:
        return cart_service.add_item(req.customer_id, req.item_name)
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/cart/scan_rfid")
def cart_scan_rfid(req: ScanRfidRequest) -> Dict[str, Any]:
    """
    Device-friendly endpoint: the device sends UID only.
    Phase 2: map UID -> category, then randomly pick a product in that category.
    """
    uid = req.uid.strip().upper()
    category = RFID_UID_TO_CATEGORY.get(uid)
    if not category:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown RFID UID '{req.uid}'.",
        )
    picked = pick_random_product_name_for_category(category)
    if not picked:
        raise HTTPException(
            status_code=400,
            detail=f"No products available for category '{category}'.",
        )
    try:
        add_res = cart_service.add_item(req.customer_id, picked)
        cart_snapshot = cart_service.get_current_cart(req.customer_id)
        return {
            "customer_id": req.customer_id,
            "uid": uid,
            "category": category,
            "picked_item_name": picked,
            "add_result": add_res,
            "cart_snapshot": {
                "total_items": cart_snapshot.get("total_items"),
                "total_price": cart_snapshot.get("total_price"),
            },
        }
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/store/map")
def get_store_map() -> Dict[str, Any]:
    return store_routing.store_map()


@app.get("/store/shortest_path")
def get_shortest_path(
    from_zone: str = Query(..., min_length=1),
    to_zone: str = Query(..., min_length=1),
) -> Dict[str, Any]:
    res = store_routing.shortest_path(from_zone, to_zone)
    if "error" in res:
        raise HTTPException(status_code=400, detail=res["error"])
    return res


@app.get("/cart/current", response_model=CurrentCartResponse)
def cart_current(customer_id: str = Query(default="customer_001", min_length=1)) -> Dict[str, Any]:
    try:
        return cart_service.get_current_cart(customer_id)
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/cart/remove_last")
def cart_remove_last(req: CustomerOnlyRequest) -> Dict[str, Any]:
    try:
        return cart_service.remove_last_item(req.customer_id)
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/cart/checkout")
def cart_checkout(req: CustomerOnlyRequest) -> Dict[str, Any]:
    try:
        return cart_service.checkout(req.customer_id)
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/summary/customer", response_model=CustomerSummaryResponse)
def customer_summary(customer_id: str = Query(default="customer_001", min_length=1)) -> Dict[str, Any]:
    try:
        return cart_service.get_customer_summary(customer_id)
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/recommend", response_model=RecommendResponse)
def recommend(
    customer_id: str = Query(default="customer_001", min_length=1),
    category: Optional[str] = Query(default=None),
    budget_max: Optional[float] = Query(default=None),
    prefer_discount: Optional[bool] = Query(default=None),
) -> Dict[str, Any]:
    try:
        return recommendation.recommend(
            customer_id=customer_id,
            category=category,
            budget_max=budget_max,
            prefer_discount=prefer_discount,
        )
    except CartError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/agent_chat", response_model=AgentChatResponse)
def agent_chat(req: AgentChatRequest) -> Dict[str, Any]:
    """
    Default agent mode: rule.
    Parses English message -> intent -> calls internal tools -> returns English reply.
    """
    agent_mode = (os.getenv("AGENT_MODE", "rule") or "rule").strip().lower()
    print(f"[agent_chat] AGENT_MODE={agent_mode}")
    language = detect_language(req.message)

    parsed = None
    if agent_mode == "ollama":
        try:
            parsed = ollama_parse_message(req.message)
        except Exception as e:
            print(f"[agent_chat] ollama_parse failed: {e}")
            parsed = None
    if parsed is None or not getattr(parsed, "intent", None) or parsed.intent == "unknown":
        parsed = rule_parse_message(req.message)

    intent = parsed.intent
    params = parsed.parameters or {}

    tool_result: Dict[str, Any] = {}

    try:
        if intent == "get_current_cart":
            tool_result = cart_service.get_current_cart(req.customer_id)
        elif intent == "add_item":
            item_name = (params.get("item_name") or "").strip()
            if not item_name:
                raise CartError(
                    "I couldn't find a product name in your message. "
                    "Try: \"Add milk to my cart.\" or check GET /products."
                )
            tool_result = cart_service.add_item(req.customer_id, item_name)
        elif intent == "remove_last_item":
            tool_result = cart_service.remove_last_item(req.customer_id)
        elif intent == "checkout":
            tool_result = cart_service.checkout(req.customer_id)
        elif intent == "recommend_items":
            tool_result = recommendation.recommend(
                customer_id=req.customer_id,
                category=params.get("category"),
                budget_max=params.get("budget_max"),
                prefer_discount=params.get("prefer_discount"),
            )
        elif intent == "plan_path":
            from_zone = params.get("from_zone")
            to_zone = params.get("to_zone")
            to_item_name = params.get("to_item_name")
            if not from_zone:
                tool_result = {
                    "error": "Missing from_zone. Please include your current zone (A-E)."
                }
            else:
                if not to_zone and to_item_name:
                    to_zone = store_routing.item_to_zone(to_item_name)
                    if not to_zone:
                        tool_result = {
                            "error": f"Unknown target item '{to_item_name}'."
                        }
                    else:
                        tool_result = store_routing.shortest_path(from_zone, to_zone)
                        tool_result["to_item_name"] = to_item_name
                elif to_zone:
                    tool_result = store_routing.shortest_path(from_zone, to_zone)
                else:
                    tool_result = {
                        "error": "Missing destination. Provide to_zone (A-E) or a known product name."
                    }
        elif intent == "get_customer_summary":
            summary = cart_service.get_customer_summary(req.customer_id)
            tool_result = summary
            if params.get("include_snack_analysis"):
                tool_result = {
                    "summary": summary,
                    "snack_analysis": cart_service.snack_analysis_today(req.customer_id),
                }
        else:
            intent = "unknown"
            tool_result = {"message": "Unknown intent"}

    except CartError as e:
        # For agent_chat we return 200 with a friendly English reply rather than raising.
        tool_result = {"error": str(e)}

    reply = generate_reply(intent, tool_result, language=language)
    store_latest_reply(req.customer_id, reply)
    return {"intent": intent, "tool_result": tool_result, "reply": reply}


@app.get("/agent/latest_reply")
def agent_latest_reply(
    customer_id: str = Query(default="customer_001", min_length=1),
    since_id: int = Query(default=0, ge=0),
) -> Dict[str, Any]:
    rec = get_latest_reply(customer_id)
    if not rec or rec["reply_id"] <= since_id:
        return {"customer_id": customer_id, "has_new": False}
    return {
        "customer_id": customer_id,
        "has_new": True,
        "reply_id": rec["reply_id"],
        "reply": rec["reply"],
    }
