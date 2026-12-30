from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    checks: dict[str, str]
    agent_runtime: str
    model: str
    openai_configured: bool


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    user_id: str = Field(default="demo-user", min_length=1, max_length=80)


class ChatResponse(BaseModel):
    answer: str
    agent: str
    model: str


class InfoResponse(BaseModel):
    service: str
    version: str
    docs: str

