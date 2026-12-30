from fastapi import APIRouter, Request

from ..schemas import HealthResponse, InfoResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    configured = settings.model_configured
    return HealthResponse(
        status="ok",
        service=settings.service.name,
        version=settings.service.version,
        environment=settings.service.app_env,
        checks={
            "api": "ok",
            "agents_sdk": "ok",
            "mall_service_configured": "ok",
        },
        agent_runtime="ready",
        provider=settings.model.provider,
        model=settings.model.name,
        model_configured=configured,
        openai_configured=configured,
    )


@router.get("/", response_model=InfoResponse, include_in_schema=False)
async def info(request: Request) -> InfoResponse:
    settings = request.app.state.settings
    return InfoResponse(
        service=settings.service.name,
        version=settings.service.version,
        docs="/docs",
    )
