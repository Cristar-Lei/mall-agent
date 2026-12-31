import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import (
    APIRouter,
    HTTPException,
    Path,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import StreamingResponse

from ..chat.errors import ChatServiceError
from ..schemas import (
    ChatRequest,
    ChatResponse,
    ConversationRead,
    ConversationMetadataRead,
    ConversationMetadataUpdate,
    ConversationFolderCreate,
    ConversationFolderRead,
    ConversationSummaryRead,
    WelcomeRequest,
    WelcomeResponse,
)

router = APIRouter(prefix="/v1", tags=["agent"])


def _encode_sse(event: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {data}\n\n"


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    service = request.app.state.chat_service
    try:
        return await service.handle(payload)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
) -> StreamingResponse:
    service = request.app.state.chat_service
    try:
        service.ensure_model_configured()
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc

    async def event_stream() -> AsyncIterator[str]:
        async for event, data in service.stream(payload):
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
    service = request.app.state.chat_service
    try:
        return await service.generate_welcome(payload)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.get(
    "/conversations",
    response_model=list[ConversationSummaryRead],
)
async def list_conversations(
    request: Request,
    customer_id: int = Query(default=1, gt=0),
) -> list[ConversationSummaryRead]:
    service = request.app.state.chat_service
    try:
        return await service.list_conversations(customer_id)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationRead,
)
async def get_conversation(
    request: Request,
    conversation_id: str = Path(
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
    customer_id: int = Query(default=1, gt=0),
) -> ConversationRead:
    service = request.app.state.chat_service
    try:
        return await service.get_conversation(
            conversation_id,
            customer_id=customer_id,
        )
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationMetadataRead,
)
async def update_conversation(
    payload: ConversationMetadataUpdate,
    request: Request,
    conversation_id: str = Path(
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
    customer_id: int = Query(default=1, gt=0),
) -> ConversationMetadataRead:
    service = request.app.state.chat_service
    try:
        return await service.update_conversation_metadata(
            conversation_id,
            customer_id=customer_id,
            payload=payload,
        )
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.put(
    "/conversations/{conversation_id}",
    response_model=ConversationMetadataRead,
)
async def ensure_conversation(
    payload: ConversationMetadataUpdate,
    request: Request,
    conversation_id: str = Path(
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
    customer_id: int = Query(default=1, gt=0),
) -> ConversationMetadataRead:
    service = request.app.state.chat_service
    try:
        return await service.ensure_conversation(
            conversation_id,
            customer_id=customer_id,
            payload=payload,
        )
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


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
    service = request.app.state.chat_service
    try:
        await service.delete_conversation(conversation_id)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/conversation-folders",
    response_model=list[str],
)
async def list_conversation_folders(
    request: Request,
    customer_id: int = Query(default=1, gt=0),
) -> list[str]:
    service = request.app.state.chat_service
    try:
        return await service.list_conversation_folders(customer_id)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.post(
    "/conversation-folders",
    response_model=ConversationFolderRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation_folder(
    payload: ConversationFolderCreate,
    request: Request,
    customer_id: int = Query(default=1, gt=0),
) -> ConversationFolderRead:
    service = request.app.state.chat_service
    try:
        name = await service.create_conversation_folder(
            customer_id,
            payload,
        )
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc
    return ConversationFolderRead(name=name)


@router.delete(
    "/conversation-folders",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_conversation_folder(
    request: Request,
    name: str = Query(min_length=1, max_length=100),
    customer_id: int = Query(default=1, gt=0),
) -> Response:
    service = request.app.state.chat_service
    try:
        await service.delete_conversation_folder(customer_id, name)
    except ChatServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
