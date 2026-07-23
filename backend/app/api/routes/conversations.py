from fastapi import APIRouter, Depends, status, Query, Path, Response
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from backend.app.api.dependencies import (
    get_current_user_id,
    get_db,
    require_active_user,
)
from backend.app.core.exceptions import AppError
from backend.app.model.conversation import Conversation
from backend.app.model.message import Message
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationCreateResponse,
    ConversationResponse,
    MessageResponse,
    ConversationListResponse,
    ConversationDetailResponse,
    ConversationRenameRequest,
)


router = APIRouter(prefix="/conversations")

@router.post(
    "",
    response_model=ConversationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: ConversationCreateRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)
    try:
        conversation = Conversation(
            user_id=current_user_id,
            title=request.message.strip()[:100],
        )

        db.add(conversation)
        db.flush()

        message = Message(
            conversation_id=conversation.id,
            role="user",
            content=request.message,
        )
        db.add(message)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to create conversation.",
            status_code=500,
            code="conversation_persistence_error",
        ) from error

    db.refresh(conversation)
    db.refresh(message)

    return ConversationCreateResponse(
        conversation=ConversationResponse.model_validate(
            conversation
        ),
        message=MessageResponse.model_validate(message),
    )


@router.get(
    "",
    response_model=ConversationListResponse,
)
def list_conversations(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    require_active_user(db, current_user_id)
    try:
        conversations = db.scalars(
            select(Conversation)
            .where(
                Conversation.user_id == current_user_id
            )
            .order_by(
                Conversation.updated_at.desc(),
                Conversation.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to list conversations.",
            status_code=500,
            code="conversation_list_error",
        ) from error
    return ConversationListResponse.model_validate(
        {
            "items": conversations,
            "limit": limit,
            "offset": offset,
        }
    )

@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
)
def get_conversation(
    conversation_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    require_active_user(db, current_user_id)
    try:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == current_user_id,
            )
        )

        if conversation is None:
            raise AppError(
                message="Conversation not found.",
                status_code=404,
                code="conversation_not_found",
            )

        messages = db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(
                Message.created_at.asc(),
                Message.id.asc(),
            )
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to load conversation.",
            status_code=500,
            code="conversation_load_error",
        ) from error

    return ConversationDetailResponse.model_validate(
        {
            "conversation": conversation,
            "messages": messages,
        }
    )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse
)
def rename_conversation(
    request: ConversationRenameRequest,
    conversation_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)
    try:
        conversation = db.scalar(
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == current_user_id,
            )
        )

        if conversation is None:
            raise AppError(
                message="Conversation not found.",
                status_code=404,
                code="conversation_not_found",
            )

        conversation.title = request.title
        db.flush()
        db.refresh(conversation)
        response = ConversationResponse.model_validate(
            conversation
        )
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to rename conversation.",
            status_code=500,
            code="conversation_rename_error",
        ) from error

    return response


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_conversation(
    conversation_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)
    try:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == current_user_id,
            )
        )

        if conversation is None:
            raise AppError(
                message="Conversation not found.",
                status_code=404,
                code="conversation_not_found",
            )

        db.execute(
            delete(Message).where(
                Message.conversation_id == conversation.id
            )
        )
        db.delete(conversation)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to delete conversation.",
            status_code=500,
            code="conversation_delete_error",
        ) from error

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
