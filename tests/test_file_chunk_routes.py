from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.dependencies import get_db
from backend.app.api.routes.file_chunks import create_file_chunks
from backend.app.core.config import settings
from backend.app.core.database import Base
from backend.app.core.exceptions import AppError
from backend.app.core.token import create_access_token
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User


def register_user_and_get_auth_headers(
    client,
    email: str,
) -> dict[str, str]:
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
        },
    )
    user_id = register_response.json()["id"]
    token = create_access_token(subject=str(user_id))
    return {"Authorization": f"Bearer {token}"}


def upload_text_file(client, headers, content: bytes):
    return client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                content,
                "text/plain",
            )
        },
    )


def test_create_file_chunks_persists_deterministic_chunks(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 5)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 1)
    headers = register_user_and_get_auth_headers(
        client,
        "chunk-owner@example.com",
    )
    upload_response = upload_text_file(
        client,
        headers,
        b"abcdefghij",
    )
    file_id = upload_response.json()["id"]

    response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "file_id": file_id,
        "chunk_count": 3,
    }

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.stored_file_id == file_id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
        assert [chunk.content for chunk in chunks] == [
            "abcde",
            "efghi",
            "ij",
        ]
    finally:
        db_generator.close()


def test_create_file_chunks_replaces_existing_chunks(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "replace-chunks@example.com",
    )
    upload_response = upload_text_file(client, headers, b"abcdefghij")
    file_id = upload_response.json()["id"]

    first_response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 6)
    second_response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )

    assert first_response.json()["chunk_count"] == 3
    assert second_response.json()["chunk_count"] == 2

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.stored_file_id == file_id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
        assert [chunk.content for chunk in chunks] == [
            "abcdef",
            "ghij",
        ]
    finally:
        db_generator.close()


def test_create_file_chunks_hides_other_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    owner_headers = register_user_and_get_auth_headers(
        client,
        "chunk-private-owner@example.com",
    )
    other_headers = register_user_and_get_auth_headers(
        client,
        "chunk-private-other@example.com",
    )
    upload_response = upload_text_file(client, owner_headers, b"private")
    file_id = upload_response.json()["id"]

    response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=other_headers,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "file_not_found"


def test_create_file_chunks_requires_authentication(client):
    response = client.post("/api/v1/files/1/chunks")

    assert response.status_code == 401


def test_create_file_chunks_translates_missing_physical_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    headers = register_user_and_get_auth_headers(
        client,
        "chunk-missing-file@example.com",
    )
    upload_response = upload_text_file(client, headers, b"content")
    file_id = upload_response.json()["id"]
    next(tmp_path.iterdir()).unlink()

    response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "file_read_error"


def test_create_file_chunks_rolls_back_persistence_failure(
    client,
    monkeypatch,
    tmp_path: Path,
):
    storage_key = "12345678-1234-1234-1234-123456789abc"
    (tmp_path / storage_key).write_bytes(b"content")
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)

    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="chunk-error@example.com",
        hashed_password="hashed-password",
        is_active=True,
    )
    db.scalar.return_value = StoredFile(
        id=10,
        user_id=1,
        original_filename="notes.txt",
        storage_key=storage_key,
        content_type="text/plain",
        size_bytes=7,
    )
    db.execute.side_effect = OperationalError(
        "DELETE document_chunks",
        {},
        Exception("database unavailable"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db
    token = create_access_token(subject="1")
    response = client.post(
        "/api/v1/files/10/chunks",
        headers={"Authorization": f"Bearer {token}"},
    )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_chunking_error",
            "message": "Unable to persist file chunks.",
        }
    }


def test_create_file_chunks_rollback_preserves_previous_chunks(
    monkeypatch,
    tmp_path: Path,
):
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    storage_key = "12345678-1234-1234-1234-123456789abc"
    (tmp_path / storage_key).write_bytes(b"new content")
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)

    with testing_session_local() as db:
        user = User(
            email="rollback-chunks@example.com",
            hashed_password="hashed-password",
        )
        db.add(user)
        db.flush()
        stored_file = StoredFile(
            user_id=user.id,
            original_filename="notes.txt",
            storage_key=storage_key,
            content_type="text/plain",
            size_bytes=11,
        )
        db.add(stored_file)
        db.flush()
        db.add(
            DocumentChunk(
                stored_file_id=stored_file.id,
                chunk_index=0,
                content="previous chunk",
            )
        )
        db.commit()
        file_id = stored_file.id
        user_id = user.id

        def fail_commit(_session):
            raise OperationalError(
                "COMMIT",
                {},
                Exception("database unavailable"),
            )

        event.listen(db, "before_commit", fail_commit)

        with pytest.raises(AppError) as exc_info:
            create_file_chunks(
                file_id=file_id,
                current_user_id=user_id,
                db=db,
            )

        assert exc_info.value.code == "file_chunking_error"

    with testing_session_local() as verification_db:
        chunks = verification_db.scalars(
            select(DocumentChunk).where(
                DocumentChunk.stored_file_id == file_id
            )
        ).all()
        assert [chunk.content for chunk in chunks] == [
            "previous chunk",
        ]

    engine.dispose()
