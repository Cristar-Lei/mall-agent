import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ..schemas import (
    ChatRequest,
    ChatResponse,
    WelcomeRequest,
    WelcomeResponse,
)

router = APIRouter(prefix="/v1", tags=["agent"])


def _encode_sse(event: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {data}\n\n"


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    controller = request.app.state.chat_controller
    return await controller.handle(payload)


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
) -> StreamingResponse:
    controller = request.app.state.chat_controller
    controller.ensure_model_configured()

    async def event_stream() -> AsyncIterator[str]:
        async for event, data in controller.stream(payload):
            yield _encode_sse(event, data)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/welcome", response_model=WelcomeResponse)
async def welcome(payload: WelcomeRequest, request: Request) -> WelcomeResponse:
    controller = request.app.state.chat_controller
    return await controller.generate_welcome(payload)
