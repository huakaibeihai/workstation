import json

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    get_current_user_id,
    get_db,
    get_tool_calling_provider,
    require_active_user,
)
from backend.app.core.exceptions import AppError
from backend.app.model.stored_file import StoredFile
from backend.app.schemas.tool_calling import (
    ToolAskRequest,
    ToolAskResponse,
    ToolExecutionResponse,
)
from backend.app.services.tool_calling_provider import (
    ToolCallingProvider,
    ToolCallingProviderError,
)


router = APIRouter(prefix="/tools")


@router.post("/ask", response_model=ToolAskResponse)
async def ask_with_tool(
    request: ToolAskRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    provider: ToolCallingProvider = Depends(get_tool_calling_provider),
):
    require_active_user(db, current_user_id)
    try:
        tool_call = await provider.request_tool(request.message)
    except ToolCallingProviderError as error:
        raise AppError(
            message="Tool calling provider request failed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="tool_provider_error",
        ) from error

    if tool_call.name != "list_user_files" or tool_call.arguments != {}:
        raise AppError(
            message="Tool calling provider returned an invalid tool call.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="tool_call_invalid",
        )

    try:
        files = db.scalars(
            select(StoredFile)
            .where(StoredFile.user_id == current_user_id)
            .order_by(StoredFile.created_at.desc(), StoredFile.id.desc())
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to execute tool.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="tool_execution_error",
        ) from error

    result = [
        {
            "id": stored_file.id,
            "filename": stored_file.original_filename,
            "size_bytes": stored_file.size_bytes,
        }
        for stored_file in files
    ]
    try:
        answer = await provider.finalize(
            request.message,
            tool_call,
            json.dumps(result, ensure_ascii=False),
        )
    except ToolCallingProviderError as error:
        raise AppError(
            message="Tool calling provider request failed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="tool_provider_error",
        ) from error

    return ToolAskResponse(
        answer=answer,
        tool=ToolExecutionResponse(
            name=tool_call.name,
            result=result,
        ),
    )
