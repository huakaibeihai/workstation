from datetime import datetime

from pydantic import BaseModel, ConfigDict


class StoredFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


class StoredFileContentResponse(BaseModel):
    file: StoredFileResponse
    content: str


class StoredFileListResponse(BaseModel):
    items: list[StoredFileResponse]
    limit: int
    offset: int
