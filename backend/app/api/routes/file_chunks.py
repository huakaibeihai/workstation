from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    get_current_user_id,
    get_db,
    require_active_user,
)
from backend.app.core.config import settings
from backend.app.core.exceptions import AppError
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.schemas.document_chunk import FileChunkingResponse
from backend.app.services.file_storage import (
    FileStorageError,
    LocalFileStorage,
)
from backend.app.services.text_chunker import (
    TextChunkingError,
    chunk_text,
)
from backend.app.services.text_parser import (
    TextParsingError,
    parse_utf8_text,
)


router = APIRouter(prefix="/files")


@router.post(
    "/{file_id}/chunks",
    response_model=FileChunkingResponse,
)
def create_file_chunks(
    file_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)

    try:
        stored_file = db.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.user_id == current_user_id,
            )
        )
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to load file metadata.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_load_error",
        ) from error

    if stored_file is None:
        raise AppError(
            message="File not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="file_not_found",
        )

    storage = LocalFileStorage(settings.UPLOAD_DIRECTORY)

    try:
        stored_content = storage.read(stored_file.storage_key)
    except FileStorageError as error:
        raise AppError(
            message="Unable to read stored file.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_read_error",
        ) from error

    try:
        text = parse_utf8_text(stored_content)
    except TextParsingError as error:
        raise AppError(
            message="Stored file content is invalid.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_content_invalid",
        ) from error

    try:
        chunks = chunk_text(
            text,
            chunk_size_chars=settings.CHUNK_SIZE_CHARS,
            chunk_overlap_chars=settings.CHUNK_OVERLAP_CHARS,
        )
    except TextChunkingError as error:
        raise AppError(
            message="Unable to chunk stored file.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_chunking_error",
        ) from error

    if not chunks:
        raise AppError(
            message="Stored file content is invalid.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_content_invalid",
        )

    try:
        old_chunk_ids = select(DocumentChunk.id).where(
            DocumentChunk.stored_file_id == stored_file.id
        )
        db.execute(
            delete(ChunkEmbedding).where(
                ChunkEmbedding.document_chunk_id.in_(old_chunk_ids)
            )
        )
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.stored_file_id == stored_file.id
            )
        )
        db.add_all(
            [
                DocumentChunk(
                    stored_file_id=stored_file.id,
                    chunk_index=chunk.index,
                    content=chunk.content,
                )
                for chunk in chunks
            ]
        )
        db.flush()
        response = FileChunkingResponse(
            file_id=stored_file.id,
            chunk_count=len(chunks),
        )
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to persist file chunks.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_chunking_error",
        ) from error

    return response
