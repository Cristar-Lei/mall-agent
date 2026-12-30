import logging
from contextlib import asynccontextmanager

from agents import Runner
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .agent import build_agent
from .config import get_settings
from .schemas import ChatRequest, ChatResponse, HealthResponse, InfoResponse

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.service_name)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The Agent object can be constructed without a key. A key is only required
    # when a model call is made, so development health checks remain available.
    app.state.shopping_agent = build_agent(settings)
    logger.info(
        "Agent runtime ready; model=%s openai_configured=%s",
        settings.openai_model,
        settings.openai_configured,
    )
    yield


app = FastAPI(
    title="智选 Agent · Agent Service",
    description="Shopping guidance agent powered by the OpenAI Agents SDK.",
    version=settings.version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.service_name,
        version=settings.version,
        environment=settings.app_env,
        checks={
            "api": "ok",
            "agents_sdk": "ok",
            "mall_service_configured": "ok",
        },
        agent_runtime="ready",
        model=settings.openai_model,
        openai_configured=settings.openai_configured,
    )


@app.post("/v1/chat", response_model=ChatResponse, tags=["agent"])
async def chat(payload: ChatRequest) -> ChatResponse:
    if not settings.openai_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OPENAI_API_KEY 未配置；服务已启动，但暂时不能调用模型。",
        )

    try:
        result = await Runner.run(
            app.state.shopping_agent,
            payload.message.strip(),
        )
    except Exception as exc:
        logger.exception("OpenAI Agents SDK run failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="模型调用失败，请检查 OPENAI_API_KEY、模型名称或网络。",
        ) from exc

    answer = str(result.final_output or "").strip()
    return ChatResponse(
        answer=answer,
        agent=app.state.shopping_agent.name,
        model=settings.openai_model,
    )


@app.get("/", response_model=InfoResponse, include_in_schema=False)
async def info() -> InfoResponse:
    return InfoResponse(
        service=settings.service_name,
        version=settings.version,
        docs="/docs",
    )

