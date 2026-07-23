from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import delete, select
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
from backend.app.schemas.embedding import FileEmbeddingResponse
from backend.app.services.embedding_provider import (
    EmbeddingBatch,
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
    is_valid_embedding_batch,
)


router = APIRouter(prefix="/files")


@router.post(
    "/{file_id}/embeddings",
    response_model=FileEmbeddingResponse,
)
async def create_file_embeddings(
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

        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.stored_file_id == stored_file.id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to load file chunks.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="embedding_load_error",
        ) from error

    if not chunks:
        raise AppError(
            message="File chunks must be created first.",
            status_code=status.HTTP_409_CONFLICT,
            code="file_chunks_missing",
        )

    try:
        batch = await provider.embed_texts(
            [chunk.content for chunk in chunks]
        )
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

    if not is_valid_embedding_batch(
        batch,
        expected_count=len(chunks),
    ):
        raise AppError(
            message="Embedding provider returned an invalid response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="embedding_provider_invalid_response",
        )

    try:
        chunk_ids = [chunk.id for chunk in chunks]
        db.execute(
            delete(ChunkEmbedding).where(
                ChunkEmbedding.document_chunk_id.in_(chunk_ids)
            )
        )
        db.add_all(
            [
                ChunkEmbedding(
                    document_chunk_id=chunk.id,
                    embedding=vector,
                    model=batch.model,
                    dimensions=batch.dimensions,
                )
                for chunk, vector in zip(
                    chunks,
                    batch.vectors,
                    strict=True,
                )
            ]
        )

        db.flush()
        response = FileEmbeddingResponse(
            file_id=stored_file.id,
            chunk_count=len(chunks),
            model=batch.model,
            dimensions=batch.dimensions,
        )
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to persist file embeddings.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="embedding_persistence_error",
        ) from error

    return response
