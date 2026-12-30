from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    database: str
    database_version: str | None = None
    latency_ms: float
    checks: dict[str, str]
    detail: str | None = None


class ProductImageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    alt_text: str
    sort_order: int
    is_primary: bool


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    sku: str
    name: str
    brand: str
    summary: str | None
    price: Decimal
    currency: str
    cpu: str | None
    gpu: str | None
    memory_gb: int | None
    storage_gb: int | None
    screen_description: str | None
    recommendation_label: str | None
    recommendation_reason: str | None
    status: str
    images: list[ProductImageRead] = Field(default_factory=list)


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    sku: str
    product_name: str
    unit_price: Decimal
    quantity: int
    currency: str


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    customer_id: int
    status: str
    currency: str
    total_amount: Decimal
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemRead] = Field(default_factory=list)


class CreateOrderRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=99)
    customer_id: int = Field(default=1, gt=0)


class FavoriteToggleResponse(BaseModel):
    product_id: int
    customer_id: int
    favorited: bool


class MessageResponse(BaseModel):
    message: str

