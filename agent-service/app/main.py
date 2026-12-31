import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agent import build_agent, build_welcome_agent
from .agent_loop import AgentLoop
from .api import api_router
from .chat import ChatService
from .config import get_settings
from .storage import (
    LegacyMigrationError,
    MongoConversationArchive,
    RedisSessionCache,
    SessionArchiveUnavailable,
    migrate_legacy_sqlite,
)
from .tools import MallClient

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.service.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.service.name)


def build_session_cache(settings) -> RedisSessionCache:
    return RedisSessionCache(
        settings.session_cache.redis_url,
        timeout_seconds=settings.session_cache.timeout_seconds,
    )


def build_session_archive(settings) -> MongoConversationArchive:
    return MongoConversationArchive(
        settings.session_archive.mongodb_url,
        settings.session_archive.database,
        timeout_seconds=settings.session_archive.timeout_seconds,
        replica_set_name=settings.session_archive.replica_set_name,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    mall = MallClient(settings)
    shopping_agent = build_agent(settings, mall)
    welcome_agent = build_welcome_agent(settings)
    agent_loop = AgentLoop(settings)
    cache = build_session_cache(settings)
    archive = build_session_archive(settings)
    archive_ready = False
    try:
        await archive.ensure_schema()
        archive_ready = True
    except SessionArchiveUnavailable:
        logger.warning(
            "MongoDB schema check failed; Agent remains available for health "
            "checks and will retry archive operations when used"
        )
    if archive_ready:
        try:
            interrupted_turns = await archive.mark_interrupted_turns()
        except SessionArchiveUnavailable:
            logger.warning(
                "Interrupted turn recovery failed; Agent remains available"
            )
        else:
            if interrupted_turns:
                logger.info(
                    "Marked interrupted conversation turns failed count=%s",
                    interrupted_turns,
                )
        legacy_path = settings.resolve_legacy_sqlite_path()
        if legacy_path is not None:
            try:
                migration = await migrate_legacy_sqlite(
                    legacy_path,
                    archive,
                    metadata={
                        "agent": settings.agent.name,
                        "provider": settings.model.provider,
                        "model": settings.model.name,
                    },
                )
            except (LegacyMigrationError, SessionArchiveUnavailable):
                logger.exception(
                    "Legacy SQLite migration failed; the source file was kept"
                )
            else:
                if migration.imported_conversations:
                    logger.info(
                        "Legacy SQLite migration complete; conversations=%s "
                        "items=%s skipped=%s invalid=%s",
                        migration.imported_conversations,
                        migration.imported_items,
                        migration.skipped_conversations,
                        migration.invalid_items,
                    )
    app.state.settings = settings
    app.state.shopping_agent = shopping_agent
    app.state.welcome_agent = welcome_agent
    app.state.agent_loop = agent_loop
    app.state.session_cache = cache
    app.state.session_archive = archive
    app.state.chat_service = ChatService(
        agent=shopping_agent,
        welcome_agent=welcome_agent,
        agent_loop=agent_loop,
        settings=settings,
        cache=cache,
        archive=archive,
    )
    logger.info(
        "Agent runtime ready; provider=%s model=%s configured=%s "
        "session_cache=redis session_archive=mongodb",
        settings.model.provider,
        settings.model.name,
        settings.model_configured,
    )
    try:
        yield
    finally:
        await cache.close()
        await archive.close()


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
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(api_router)
