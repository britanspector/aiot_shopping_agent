from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import urllib.request
from typing import Any, Dict, List, Optional

from models import AgentParseResult


@dataclass
class ToolSpec:
    """
    Lightweight tool schema placeholder for future function-calling agents.
    Keep this file dependency-free so it works without any API keys or SDK installs.
    """

    name: str
    description: str
    json_schema: Dict[str, Any]


def get_tool_specs() -> List[ToolSpec]:
    """
    Future LLM function-calling tools should match these operations.
    The FastAPI layer will map each tool to internal service functions.
    """
    return [
        ToolSpec(
            name="get_current_cart",
            description="Get the user's current cart, aggregated by item.",
            json_schema={"type": "object", "properties": {}},
        ),
        ToolSpec(
            name="add_item",
            description="Add a product to the user's cart.",
            json_schema={
                "type": "object",
                "properties": {"item_name": {"type": "string"}},
                "required": ["item_name"],
            },
        ),
        ToolSpec(
            name="remove_last_item",
            description="Remove the last added item from the user's cart.",
            json_schema={"type": "object", "properties": {}},
        ),
        ToolSpec(
            name="checkout",
            description="Checkout the user's current cart and clear it.",
            json_schema={"type": "object", "properties": {}},
        ),
        ToolSpec(
            name="recommend_items",
            description="Recommend items, optionally filtered by a category like Drink/Snack.",
            json_schema={
                "type": "object",
                "properties": {"category": {"type": "string"}},
            },
        ),
        ToolSpec(
            name="get_customer_summary",
            description="Get spending summary including spend-by-category and spent today.",
            json_schema={"type": "object", "properties": {}},
        ),
    ]


class LLMReadyAgent:
    """
    Stub agent implementation.

    Replace `parse_message()` with a real LLM call later (Gemini/Qwen/DeepSeek/OpenAI),
    ideally using tool/function-calling so the model outputs an intent + parameters
    that match `get_tool_specs()`.
    """

    def __init__(self, model_name: str = "placeholder") -> None:
        self.model_name = model_name

    def parse_message(self, message: str) -> AgentParseResult:
        # Placeholder behavior: always unknown.
        return AgentParseResult(intent="unknown", parameters={"note": "LLM agent not enabled yet."})

    def generate_reply(
        self,
        *,
        message: str,
        intent: str,
        tool_result: Dict[str, Any],
    ) -> str:
        # Placeholder: in a real LLM agent, you'd ask the LLM to verbalize tool_result.
        return (
            "LLM mode is not enabled in this prototype. "
            "Please use the default rule-based agent, or implement an LLM call in llm_agent.py."
        )


def _extract_first_json_object(text: str) -> Optional[dict]:
    """
    Ollama models sometimes wrap JSON in extra text / code fences.
    Extract the first {...} block and parse it as JSON.
    """
    if not text:
        return None
    # Strip common fences
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < 0 or end <= start:
        return None
    snippet = cleaned[start : end + 1]
    try:
        return json.loads(snippet)
    except Exception:
        return None


def ollama_parse_message(message: str) -> AgentParseResult:
    """
    Parse user message using local Ollama (e.g. qwen3:1.7b) into intent+parameters.

    Controlled by env:
    - OLLAMA_BASE_URL (default http://localhost:11434)
    - OLLAMA_MODEL (default qwen3:1.7 b)
    - OLLAMA_TIMEOUT_S (default 10)
    """
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
    timeout_s = float(os.getenv("OLLAMA_TIMEOUT_S", "30"))

    system = (
        "You are a strict JSON intent parser for a smart shopping cart.\n"
        "Return ONLY compact JSON. No reasoning. No markdown. No explanation.\n"
        "/no_think\n\n"

        "Schema: {\"intent\":string,\"parameters\":object}\n\n"

        "Allowed intents:\n"
        "add_item, remove_last_item, checkout, recommend_items, plan_path, get_current_cart, get_customer_summary, unknown.\n\n"

        "Rules:\n"

        "- add_item: use when the user wants to add, buy, put, or scan a known product into the cart.\n"
        "  Params: item_name.\n"
        "  Known product names: milk, orange juice, coffee, bread, chips, chocolate, apple, banana, shampoo, toothpaste.\n"
        "  Map Chinese product names to the English product name when obvious.\n\n"

        "- remove_last_item: use when the user wants to undo/remove/delete the last item.\n"
        "- checkout: use when the user wants to pay, checkout, settle the bill, or finish shopping.\n\n"

        "- recommend_items: use when the user wants shopping suggestions, recommendations, cheap items, discounted items, or asks what to buy.\n"
        "  Params: category, budget_max, prefer_discount.\n"
        "  category must be one of: Drink, Snack, Fruit, DailyNecessities.\n"
        "  Never output any other category value.\n"
        "  If the user does not clearly mention a category, infer the most likely one only if it fits the allowed category list.\n\n"

        "- plan_path: use when the user wants to find an item, asks where an item is, wants to go to an item, or mentions an item together with their current location.\n"
        "  If the user mentions both a desired item and their current zone, treat it as plan_path.\n"
        "  Params: from_zone optional, to_zone optional, to_item_name optional.\n"
        "  Zones must be A, B, C, D, or E, uppercase.\n"
        "  Extract from_zone only when the user states their current zone, such as 'I am in E', 'I'm at C', or 'from B'.\n"
        "  If the destination is an item, extract it as to_item_name.\n"
        "  If the destination is a zone, extract it as to_zone.\n"
        "  Do not invent to_zone for an item. The backend will look up the item's zone.\n"
        "  Do not invent from_zone if the user does not mention it.\n\n"

        "- get_current_cart: use when user asks what is in the cart.\n"
        "- get_customer_summary: use when user asks shopping history/profile/preferences.\n"
        "- If unsure, return {\"intent\":\"unknown\",\"parameters\":{}}.\n"
    )

    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"num_predict": 80, "temperature": 0},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": message},
        ],
    }

    req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)

    # Ollama chat response usually has message.content
    content = ""
    msg = data.get("message") or {}
    if isinstance(msg, dict):
        content = msg.get("content") or ""

    parsed = _extract_first_json_object(content)
    if not isinstance(parsed, dict):
        return AgentParseResult(intent="unknown", parameters={"note": "ollama_parse_failed"})

    intent = str(parsed.get("intent") or "unknown")
    params = parsed.get("parameters") or {}
    if not isinstance(params, dict):
        params = {}
    return AgentParseResult(intent=intent, parameters=params)
