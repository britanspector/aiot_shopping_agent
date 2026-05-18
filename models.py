from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AddItemRequest(BaseModel):
    customer_id: str = Field(default="customer_001", min_length=1)
    item_name: str = Field(..., min_length=1, description="Product name, e.g. 'milk'")


class ScanRfidRequest(BaseModel):
    customer_id: str = Field(default="customer_001", min_length=1)
    uid: str = Field(..., min_length=1, description="RFID UID, e.g. '11 22 33 44'")


class CustomerOnlyRequest(BaseModel):
    customer_id: str = Field(default="customer_001", min_length=1)


class AgentChatRequest(BaseModel):
    customer_id: str = Field(default="customer_001", min_length=1)
    message: str = Field(..., min_length=1)


class AgentParseResult(BaseModel):
    intent: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class Product(BaseModel):
    name: str
    category: str
    price: float


class CartItemLine(BaseModel):
    item_name: str
    quantity: int
    unit_price: float
    line_total: float
    category: str


class CurrentCartResponse(BaseModel):
    customer_id: str
    items: List[CartItemLine]
    total_items: int
    total_price: float
    raw_order: Optional[List[str]] = None


class CheckoutRecord(BaseModel):
    checkout_id: str
    customer_id: str
    timestamp_iso: str
    items: List[CartItemLine]
    total_items: int
    total_price: float
    spend_by_category: Dict[str, float]


class CheckoutResponse(BaseModel):
    message: str
    record: CheckoutRecord


class CustomerSummaryResponse(BaseModel):
    customer_id: str
    checkout_count: int
    total_spent: float
    total_spent_today: float
    spend_by_category: Dict[str, float]


class RecommendResponse(BaseModel):
    customer_id: str
    category: Optional[str] = None
    recommendations: List[Product]
    rationale: str


class AgentChatResponse(BaseModel):
    intent: str
    tool_result: Dict[str, Any]
    reply: str
