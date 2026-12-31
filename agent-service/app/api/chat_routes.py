import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Path, Request, Response, status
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


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_conversation(
    request: Request,
    conversation_id: str = Path(
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
) -> Response:
    """Explicitly delete user data from the archive and hot cache."""
    controller = request.app.state.chat_controller
    await controller.delete_conversation(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
