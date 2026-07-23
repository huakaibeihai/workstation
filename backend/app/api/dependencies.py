from collections.abc import AsyncGenerator, Generator

import httpx

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import SessionLocal
from backend.app.core.exceptions import AppError
from backend.app.core.token import decode_access_token
from backend.app.model.user import User
from backend.app.services.chat_provider import ChatProvider
from backend.app.services.deepseek_provider import DeepSeekChatProvider
from backend.app.services.embedding_provider import EmbeddingProvider
from backend.app.services.siliconflow_embedding_provider import (
    SiliconFlowEmbeddingProvider,
)
from backend.app.services.deepseek_tool_calling_provider import (
    DeepSeekToolCallingProvider,
)
from backend.app.services.tool_calling_provider import ToolCallingProvider

bearer_scheme = HTTPBearer()


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> int:
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        ) from error

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        ) from error

    return user_id


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def require_active_user(
    db: Session,
    current_user_id: int,
) -> User:
    current_user = db.get(User, current_user_id)

    if current_user is None:
        raise AppError(
            message="Current user not found.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="current_user_not_found",
        )

    if not current_user.is_active:
        raise AppError(
            message="User account is inactive.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="inactive_user",
        )

    return current_user


async def get_chat_provider() -> AsyncGenerator[
    ChatProvider,
    None,
]:
    if not settings.DEEPSEEK_API_KEY:
        raise AppError(
            message="Chat provider is not configured.",
            status_code=503,
            code="chat_provider_unavailable",
        )
    async with httpx.AsyncClient(
        base_url=settings.DEEPSEEK_BASE_URL,
        timeout=settings.DEEPSEEK_TIMEOUT_SECONDS,
    ) as client:
        yield DeepSeekChatProvider(
            client=client,
            api_key=settings.DEEPSEEK_API_KEY,
            model=settings.DEEPSEEK_MODEL,
        )


async def get_embedding_provider() -> AsyncGenerator[
    EmbeddingProvider,
    None,
]:
    if not settings.SILICONFLOW_API_KEY:
        raise AppError(
            message="Embedding provider is not configured.",
            status_code=503,
            code="embedding_provider_unavailable",
        )

    async with httpx.AsyncClient(
        base_url=settings.SILICONFLOW_BASE_URL,
        timeout=settings.SILICONFLOW_TIMEOUT_SECONDS,
    ) as client:
        yield SiliconFlowEmbeddingProvider(
            client=client,
            api_key=settings.SILICONFLOW_API_KEY,
            model=settings.SILICONFLOW_EMBEDDING_MODEL,
            dimensions=settings.SILICONFLOW_EMBEDDING_DIMENSIONS,
        )


async def get_tool_calling_provider() -> AsyncGenerator[
    ToolCallingProvider,
    None,
]:
    if not settings.DEEPSEEK_API_KEY:
        raise AppError(
            message="Tool calling provider is not configured.",
            status_code=503,
            code="tool_provider_unavailable",
        )
    async with httpx.AsyncClient(
        base_url=settings.DEEPSEEK_BASE_URL,
        timeout=settings.DEEPSEEK_TIMEOUT_SECONDS,
    ) as client:
        yield DeepSeekToolCallingProvider(
            client=client,
            api_key=settings.DEEPSEEK_API_KEY,
            model=settings.DEEPSEEK_MODEL,
        )
