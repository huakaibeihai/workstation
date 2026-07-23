from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    get_current_user_id,
    get_db,
    get_embedding_provider,
    require_active_user,
)
from backend.app.core.exceptions import AppError
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.schemas.retrieval import (
    FileSearchItem,
    FileSearchRequest,
    FileSearchResponse,
)
from backend.app.services.embedding_provider import (
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
    is_valid_embedding_batch,
)
from backend.app.services.vector_similarity import (
    VectorCandidate,
    VectorSimilarityError,
    rank_candidates,
    vector_norm,
)


router = APIRouter(prefix="/files")


@router.post(
    "/{file_id}/search",
    response_model=FileSearchResponse,
)
async def search_file_chunks(
    request: FileSearchRequest,
    file_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    provider: EmbeddingProvider = Depends(get_embedding_provider),
):
    require_active_user(db, current_user_id)

    try:
        stored_file = db.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.user_id == current_user_id,
            )
        )

        if stored_file is None:
            raise AppError(
                message="File not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="file_not_found",
            )

        rows = db.execute(
            select(DocumentChunk, ChunkEmbedding)
            .outerjoin(
                ChunkEmbedding,
                ChunkEmbedding.document_chunk_id
                == DocumentChunk.id,
            )
            .where(
                DocumentChunk.stored_file_id == stored_file.id
            )
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to load file embeddings.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_retrieval_load_error",
        ) from error

    if not rows or any(embedding is None for _, embedding in rows):
        raise AppError(
            message="File embeddings must be created first.",
            status_code=status.HTTP_409_CONFLICT,
            code="file_embeddings_missing",
        )

    try:
        batch = await provider.embed_texts([request.query])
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
    except VectorSimilarityError as error:
        raise AppError(
            message="Embedding provider returned an invalid response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="embedding_provider_invalid_response",
        ) from error

    embeddings = [embedding for _, embedding in rows]
    if any(
        embedding.model != batch.model
        or embedding.dimensions != batch.dimensions
        for embedding in embeddings
    ):
        raise AppError(
            message="File embeddings must be regenerated.",
            status_code=status.HTTP_409_CONFLICT,
            code="file_embeddings_incompatible",
        )

    candidates = [
        VectorCandidate(
            chunk_id=chunk.id,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            vector=embedding.embedding,
        )
        for chunk, embedding in rows
    ]

    try:
        ranked = rank_candidates(
            query_vector,
            candidates,
            top_k=request.top_k,
        )
    except VectorSimilarityError as error:
        raise AppError(
            message="Stored embeddings are invalid.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_embeddings_invalid",
        ) from error

    return FileSearchResponse(
        file_id=stored_file.id,
        items=[
            FileSearchItem(
                chunk_id=item.chunk_id,
                chunk_index=item.chunk_index,
                content=item.content,
                score=item.score,
            )
            for item in ranked
        ],
    )
