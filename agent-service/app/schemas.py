from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    checks: dict[str, str]
    agent_runtime: str
    provider: str
    model: str
    model_configured: bool
    # Kept for /status compatibility; it now represents the configured model key.
    openai_configured: bool


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    turn_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    conversation_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    customer_id: int = Field(default=1, gt=0)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=40)


class WelcomeRequest(BaseModel):
    conversation_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    variation: str = Field(default="", max_length=80)


class WelcomeResponse(BaseModel):
    greeting: str
    cold_start_questions: list[str] = Field(default_factory=list, max_length=3)
    agent: str
    provider: str
    model: str


class ProductImageRead(BaseModel):
    id: int
    url: str
    alt_text: str
    sort_order: int
    is_primary: bool


class ProductRead(BaseModel):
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


class ConversationTurnRead(BaseModel):
    id: str
    question: str
    analysis: str
    answer: str
    products: list[ProductRead] = Field(default_factory=list)
    next_questions: list[str] = Field(default_factory=list, max_length=3)
    status: Literal[
        "pending",
        "streaming",
        "completed",
        "failed",
        "cancelled",
    ] = "completed"
    error_detail: str | None = None


class ConversationSummaryRead(BaseModel):
    conversation_id: str
    customer_id: int
    first_message: str
    turn_count: int
    updated_at: str
    title: str = ""
    folder: str | None = None
    pinned: bool = False
    archived: bool = False


class ConversationRead(BaseModel):
    conversation_id: str
    customer_id: int
    turns: list[ConversationTurnRead] = Field(default_factory=list)


class ConversationMetadataUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=4000)
    folder: str | None = Field(default=None, max_length=100)
    pinned: bool | None = None
    archived: bool | None = None


class ConversationMetadataRead(BaseModel):
    conversation_id: str
    customer_id: int
    title: str
    folder: str | None
    pinned: bool
    archived: bool


class ConversationFolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ConversationFolderRead(BaseModel):
    name: str


class ChatResponse(BaseModel):
    analysis: str
    answer: str
    conversation_id: str
    agent: str
    provider: str
    model: str
    products: list[ProductRead] = Field(default_factory=list)
    next_questions: list[str] = Field(default_factory=list, max_length=3)
    tool_calls: list[str] = Field(default_factory=list)
    turn_id: str


class InfoResponse(BaseModel):
    service: str
    version: str
    docs: str

