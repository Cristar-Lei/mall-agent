from fastapi import APIRouter, Request

from ..schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/v1", tags=["agent"])


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    controller = request.app.state.chat_controller
    return await controller.handle(payload)
