import logging

from fastapi import (
    APIRouter,
    Depends,
    File,
    Path,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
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
from backend.app.schemas.stored_file import (
    StoredFileContentResponse,
    StoredFileListResponse,
    StoredFileResponse,
)
from backend.app.services.file_storage import (
    FileStorageError,
    LocalFileStorage,
)
from backend.app.services.file_validation import (
    FileValidationError,
    validate_text_file,
)
from backend.app.services.text_parser import (
    TextParsingError,
    parse_utf8_text,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/files")


def validation_status_code(error: FileValidationError) -> int:
    if error.code == "file_too_large":
        return status.HTTP_413_CONTENT_TOO_LARGE

    if error.code in {
        "unsupported_file_type",
        "unsupported_file_encoding",
    }:
        return status.HTTP_415_UNSUPPORTED_MEDIA_TYPE

    return status.HTTP_400_BAD_REQUEST


@router.post(
    "",
    response_model=StoredFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_text_file(
    file: UploadFile = File(...),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)

    content = await file.read(
        settings.MAX_UPLOAD_SIZE_BYTES + 1
    )

    try:
        validated = validate_text_file(
            filename=file.filename,
            content_type=file.content_type,
            content=content,
            max_size_bytes=settings.MAX_UPLOAD_SIZE_BYTES,
        )
    except FileValidationError as error:
        raise AppError(
            message=str(error),
            status_code=validation_status_code(error),
            code=error.code,
        ) from error

    storage = LocalFileStorage(settings.UPLOAD_DIRECTORY)

    try:
        storage_key = storage.save(validated.content)
    except FileStorageError as error:
        raise AppError(
            message="Unable to store file.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_storage_error",
        ) from error

    stored_file = StoredFile(
        user_id=current_user_id,
        original_filename=validated.original_filename,
        storage_key=storage_key,
        content_type=validated.content_type,
        size_bytes=validated.size_bytes,
    )

    try:
        db.add(stored_file)
        db.flush()
        db.refresh(stored_file)
        response = StoredFileResponse.model_validate(
            stored_file
        )
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()

        try:
            storage.delete(storage_key)
        except FileStorageError:
            logger.exception(
                "Unable to remove file after database failure."
            )

        raise AppError(
            message="Unable to persist file metadata.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_persistence_error",
        ) from error

    return response


@router.get(
    "/{file_id}/content",
    response_model=StoredFileContentResponse,
)
def get_stored_text_content(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    file_id: int = Path(gt=0),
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
        content = parse_utf8_text(stored_content)
    except TextParsingError as error:
        raise AppError(
            message="Stored file content is invalid.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_content_invalid",
        ) from error

    return StoredFileContentResponse.model_validate(
        {
            "file": stored_file,
            "content": content,
        }
    )


@router.get("", response_model=StoredFileListResponse)
def list_stored_files(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    require_active_user(db, current_user_id)

    try:
        stored_files = db.scalars(
            select(StoredFile)
            .where(
                StoredFile.user_id == current_user_id,
            )
            .order_by(
                StoredFile.created_at.desc(),
                StoredFile.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to list files.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_list_error",
        ) from error

    return StoredFileListResponse.model_validate(
        {
            "items": stored_files,
            "limit": limit,
            "offset": offset,
        }
    )


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_stored_file(
    file_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    require_active_user(db, current_user_id)

    try:
        stored_file = db.scalar(
            select(StoredFile)
            .where(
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

        storage_key = stored_file.storage_key

        chunk_ids = select(DocumentChunk.id).where(
            DocumentChunk.stored_file_id == stored_file.id
        )
        db.execute(
            delete(ChunkEmbedding).where(
                ChunkEmbedding.document_chunk_id.in_(chunk_ids)
            )
        )
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.stored_file_id == stored_file.id
            )
        )
        db.delete(stored_file)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise AppError(
            message="Unable to delete file.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_delete_error",
        ) from error

    storage = LocalFileStorage(settings.UPLOAD_DIRECTORY)

    try:
        storage.delete(storage_key)
    except FileStorageError:
        logger.exception(
            "Unable to remove physical file after metadata deletion. "
            "file_id=%s storage_key=%s",
            file_id,
            storage_key,
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.get(
    "/{file_id}/download",
    response_class=FileResponse,
)
def download_stored_file(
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
        stored_path = storage.get_file_path(
            stored_file.storage_key
        )
    except FileStorageError as error:
        raise AppError(
            message="Unable to read stored file.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="file_read_error",
        ) from error

    return FileResponse(
        path=stored_path,
        media_type=stored_file.content_type,
        filename=stored_file.original_filename,
    )
