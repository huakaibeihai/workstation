from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    get_chat_provider,
    get_current_user_id,
    get_db,
    get_embedding_provider,
    require_active_user,
)
from backend.app.core.exceptions import AppError
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.conversation import Conversation
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.message import Message
from backend.app.model.stored_file import StoredFile
from backend.app.schemas.rag import (
    RagAskRequest,
    RagAskResponse,
    RagCitation,
)
from backend.app.services.chat_provider import (
    ChatProvider,
    ChatProviderError,
)
from backend.app.services.embedding_provider import (
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
    is_valid_embedding_batch,
)
from backend.app.services.rag_retrieval import (
    build_rag_prompt,
    retrieve_user_sources,
)
from backend.app.services.vector_similarity import (
    VectorSimilarityError,
    vector_norm,
)


router = APIRouter(prefix="/rag")


@router.post("/ask", response_model=RagAskResponse)
async def ask_rag_question(
    request: RagAskRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    embedding_provider: EmbeddingProvider = Depends(
        get_embedding_provider
    ),
    chat_provider: ChatProvider = Depends(get_chat_provider),
):
    require_active_user(db, current_user_id)

    try:
        conversation = None
        if request.conversation_id is not None:
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.id == request.conversation_id,
                    Conversation.user_id == current_user_id,
                )
            )
            if conversation is None:
                raise AppError(
                    message="Conversation not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="conversation_not_found",
                )

        embedding_exists = db.scalar(
            select(ChunkEmbedding.id)
            .join(
                DocumentChunk,
                DocumentChunk.id
                == ChunkEmbedding.document_chunk_id,
            )
            .join(
                StoredFile,
                StoredFile.id == DocumentChunk.stored_file_id,
            )
            .where(StoredFile.user_id == current_user_id)
            .limit(1)
        )
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to load RAG context.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="rag_context_load_error",
        ) from error

    if embedding_exists is None:
        raise AppError(
            message="File embeddings must be created first.",
            status_code=status.HTTP_409_CONFLICT,
            code="rag_embeddings_missing",
        )

    try:
        batch = await embedding_provider.embed_texts([request.query])
    except EmbeddingProviderInvalidResponseError as error:
        raise AppError(
            message="Embedding provider returned an invalid response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="embedding_provider_invalid_response",
        ) from error
    except EmbeddingProviderError as error:
        raise AppError(
            message="Embedding provider request failed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="embedding_provider_error",
        ) from error

    if not is_valid_embedding_batch(batch, expected_count=1):
        raise AppError(
            message="Embedding provider returned an invalid response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="embedding_provider_invalid_response",
        )

    query_vector = batch.vectors[0]
    try:
        vector_norm(query_vector)
        sources = retrieve_user_sources(
            db,
            user_id=current_user_id,
            query_vector=query_vector,
            model=batch.model,
            dimensions=batch.dimensions,
            top_k=request.top_k,
        )
    except VectorSimilarityError as error:
        raise AppError(
            message="Stored embeddings are invalid.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="rag_embeddings_invalid",
        ) from error
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to retrieve RAG context.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="rag_retrieval_error",
        ) from error

    if not sources:
        raise AppError(
            message="File embeddings must be regenerated.",
            status_code=status.HTTP_409_CONFLICT,
            code="rag_embeddings_incompatible",
        )

    try:
        answer = await chat_provider.generate_reply(
            build_rag_prompt(request.query, sources)
        )
    except ChatProviderError as error:
        raise AppError(
            message="Chat provider request failed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="chat_provider_error",
        ) from error

    if not isinstance(answer, str) or not answer.strip():
        raise AppError(
            message="Chat provider returned an invalid response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="chat_provider_invalid_response",
        )
    answer = answer.strip()

    try:
        if conversation is None:
            conversation = Conversation(
                user_id=current_user_id,
                title=request.query[:100],
            )
            db.add(conversation)
            db.flush()
        else:
            conversation.updated_at = datetime.now(timezone.utc)

        db.add_all(
            [
                Message(
                    conversation_id=conversation.id,
                    role="user",
                    content=request.query,
                ),
                Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=answer,
                ),
            ]
        )
        conversation_id = conversation.id
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to save RAG conversation.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="rag_conversation_persistence_error",
        ) from error

    return RagAskResponse(
        conversation_id=conversation_id,
        answer=answer,
        citations=[
            RagCitation(
                citation_id=index,
                file_id=source.file_id,
                filename=source.filename,
                chunk_id=source.chunk_id,
                chunk_index=source.chunk_index,
                content=source.content,
                score=source.score,
            )
            for index, source in enumerate(sources, start=1)
        ],
    )
