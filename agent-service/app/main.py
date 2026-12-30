import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agent import build_agent, build_welcome_agent
from .agent_loop import AgentLoop
from .api import api_router
from .api.chat_controller import ChatController
from .config import get_settings
from .tools import MallClient

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.service.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.service.name)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mall = MallClient(settings)
    shopping_agent = build_agent(settings, mall)
    welcome_agent = build_welcome_agent(settings)
    agent_loop = AgentLoop(settings)
    app.state.settings = settings
    app.state.shopping_agent = shopping_agent
    app.state.welcome_agent = welcome_agent
    app.state.agent_loop = agent_loop
    app.state.chat_controller = ChatController(
        agent=shopping_agent,
        welcome_agent=welcome_agent,
        agent_loop=agent_loop,
        settings=settings,
    )
    logger.info(
        "Agent runtime ready; provider=%s model=%s configured=%s history_db=%s",
        settings.model.provider,
        settings.model.name,
        settings.model_configured,
        settings.resolve_history_db_path(),
    )
    yield


app = FastAPI(
    title="智选 Agent · Agent Service",
    description="Multi-turn shopping guidance agent powered by the OpenAI Agents SDK.",
    version=settings.service.version,
    lifespan=lifespan,
)
app.state.settings = settings
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(api_router)
