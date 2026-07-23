from datetime import datetime, timezone

from backend.app.model.stored_file import StoredFile
from backend.app.schemas.stored_file import (
    StoredFileResponse,
    StoredFileContentResponse,
    StoredFileListResponse,
)


def test_stored_file_response_reads_safe_orm_attributes():
    created_at = datetime.now(timezone.utc)

    stored_file = StoredFile(
        id=1,
        user_id=10,
        original_filename="notes.txt",
        storage_key=(
            "12345678-1234-1234-1234-123456789abc"
        ),
        content_type="text/plain",
        size_bytes=12,
        created_at=created_at,
    )

    response = StoredFileResponse.model_validate(
        stored_file
    )
    payload = response.model_dump()

    assert payload == {
        "id": 1,
        "original_filename": "notes.txt",
        "content_type": "text/plain",
        "size_bytes": 12,
        "created_at": created_at,
    }

    assert "user_id" not in payload
    assert "storage_key" not in payload


def test_stored_file_content_response_excludes_internal_fields():
    stored_file = StoredFile(
        id=1,
        user_id=7,
        original_filename="notes.txt",
        storage_key="253b510d-46de-4995-b4cb-e22695cc76a7",
        content_type="text/plain",
        size_bytes=5,
        created_at=datetime.now(timezone.utc),
    )

    response = StoredFileContentResponse.model_validate(
        {
            "file": stored_file,
            "content": "hello",
        }
    )

    payload = response.model_dump()

    assert payload["file"]["id"] == 1
    assert payload["file"]["original_filename"] == "notes.txt"
    assert payload["content"] == "hello"
    assert "user_id" not in payload["file"]
    assert "storage_key" not in payload["file"]


def test_stored_file_list_response_excludes_internal_fields():
    stored_file = StoredFile(
        id=1,
        user_id=7,
        original_filename="notes.txt",
        storage_key="253b510d-46de-4995-b4cb-e22695cc76a7",
        content_type="text/plain",
        size_bytes=5,
        created_at=datetime.now(timezone.utc),
    )
    stored_file_list = StoredFileListResponse.model_validate(
        {
            "items": [stored_file],
            "limit": 1,
            "offset": 0,
        }
    )
    payload = stored_file_list.model_dump()
    assert payload["limit"] == 1
    assert payload["offset"] == 0
    assert payload["items"][0]["id"] == 1
    assert "storage_key" not in payload["items"][0]
    assert "user_id" not in payload["items"][0]
