from fastapi import APIRouter, Request

from ..schemas import (
    ChatRequest,
    ChatResponse,
    WelcomeRequest,
    WelcomeResponse,
)

router = APIRouter(prefix="/v1", tags=["agent"])


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    controller = request.app.state.chat_controller
    return await controller.handle(payload)


@router.post("/welcome", response_model=WelcomeResponse)
async def welcome(payload: WelcomeRequest, request: Request) -> WelcomeResponse:
    controller = request.app.state.chat_controller
    return await controller.generate_welcome(payload)
