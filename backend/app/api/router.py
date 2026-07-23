from fastapi import APIRouter
from backend.app.core.config import settings
from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.metadata import router as metadata_router
from backend.app.api.routes.debug import router as debug_router
from backend.app.api.routes.echo import router as echo_router
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.chat import router as chat_router
from backend.app.api.routes.conversations import (
    router as conversations_router,
)
from backend.app.api.routes.files import router as files_router
from backend.app.api.routes.file_chunks import router as file_chunks_router
from backend.app.api.routes.file_embeddings import (
    router as file_embeddings_router,
)
from backend.app.api.routes.file_search import (
    router as file_search_router,
)
from backend.app.api.routes.rag import router as rag_router
from backend.app.api.routes.tools import router as tools_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(metadata_router)
api_router.include_router(echo_router)
api_router.include_router(auth_router)
api_router.include_router(chat_router)
api_router.include_router(conversations_router)
api_router.include_router(files_router)
api_router.include_router(file_chunks_router)
api_router.include_router(file_embeddings_router)
api_router.include_router(file_search_router)
api_router.include_router(rag_router)
api_router.include_router(tools_router)


if settings.ENABLE_DEBUG_ROUTES:
    api_router.include_router(debug_router)
