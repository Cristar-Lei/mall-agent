from fastapi import APIRouter

from .chat_routes import router as chat_router
from .system_routes import router as system_router

api_router = APIRouter()
api_router.include_router(system_router)
api_router.include_router(chat_router)
