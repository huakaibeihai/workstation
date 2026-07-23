import asyncio
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.dependencies import (
    get_db,
    get_embedding_provider,
)
from backend.app.api.routes.file_embeddings import (
    create_file_embeddings,
)
from backend.app.core.config import settings
from backend.app.core.database import Base
from backend.app.core.exceptions import AppError
from backend.app.core.token import create_access_token
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User
from backend.app.services.embedding_provider import (
    EmbeddingBatch,
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
)


class FakeEmbeddingProvider:
    def __init__(self):
        self.received_texts: list[list[str]] = []
        self.vectors = [
            [0.1, 0.2, 0.3],
            [0.4, 0.5, 0.6],
        ]

    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        self.received_texts.append(texts)
        return EmbeddingBatch(
            model="Qwen/Qwen3-VL-Embedding-8B",
            dimensions=3,
            vectors=self.vectors[: len(texts)],
        )


class FailingEmbeddingProvider:
    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        raise EmbeddingProviderError("provider failed")


class InvalidEmbeddingProvider:
    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        raise EmbeddingProviderInvalidResponseError(
            "invalid provider response"
        )


class InvalidBatchEmbeddingProvider:
    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        return EmbeddingBatch(
            model="Qwen/Qwen3-VL-Embedding-8B",
            dimensions=3,
            vectors=[[float("nan"), 0.2, 0.3]],
        )


def register_user_and_get_auth_headers(
    client,
    email: str,
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
        },
    )
    token = create_access_token(subject=str(response.json()["id"]))
    return {"Authorization": f"Bearer {token}"}


def create_chunked_file(
    client,
    headers,
    content: bytes = b"abcdefgh",
) -> int:
    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": ("notes.txt", content, "text/plain"),
        },
    )
    file_id = upload_response.json()["id"]
    chunk_response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )
    assert chunk_response.status_code == 200
    return file_id


def load_embeddings(client, file_id: int) -> list[ChunkEmbedding]:
    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        chunk_ids = select(DocumentChunk.id).where(
            DocumentChunk.stored_file_id == file_id
        )
        return list(
            db.scalars(
                select(ChunkEmbedding)
                .where(
                    ChunkEmbedding.document_chunk_id.in_(chunk_ids)
                )
                .order_by(ChunkEmbedding.document_chunk_id.asc())
            ).all()
        )
    finally:
        db_generator.close()


def test_create_file_embeddings_persists_provider_vectors(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-owner@example.com",
    )
    file_id = create_chunked_file(client, headers)
    provider = FakeEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "file_id": file_id,
        "chunk_count": 2,
        "model": "Qwen/Qwen3-VL-Embedding-8B",
        "dimensions": 3,
    }
    assert provider.received_texts == [["abcd", "efgh"]]
    embeddings = load_embeddings(client, file_id)
    assert [item.embedding for item in embeddings] == provider.vectors
    assert all(item.dimensions == 3 for item in embeddings)
    assert all(item.embedded_at is not None for item in embeddings)


def test_create_file_embeddings_replaces_existing_vectors(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-replace@example.com",
    )
    file_id = create_chunked_file(client, headers)
    provider = FakeEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    first_response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )
    provider.vectors = [
        [0.7, 0.8, 0.9],
        [1.0, 1.1, 1.2],
    ]
    second_response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    embeddings = load_embeddings(client, file_id)
    assert len(embeddings) == 2
    assert [item.embedding for item in embeddings] == provider.vectors


def test_create_file_embeddings_requires_chunks(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-no-chunks@example.com",
    )
    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": ("notes.txt", b"hello", "text/plain"),
        },
    )
    provider = FakeEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{upload_response.json()['id']}/embeddings",
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "file_chunks_missing"
    assert provider.received_texts == []


def test_create_file_embeddings_hides_other_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    owner_headers = register_user_and_get_auth_headers(
        client,
        "embedding-private-owner@example.com",
    )
    other_headers = register_user_and_get_auth_headers(
        client,
        "embedding-private-other@example.com",
    )
    file_id = create_chunked_file(client, owner_headers)
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeEmbeddingProvider()
    )

    response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=other_headers,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "file_not_found"


def test_create_file_embeddings_requires_configured_provider(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "SILICONFLOW_API_KEY", None)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-unconfigured@example.com",
    )
    file_id = create_chunked_file(client, headers, b"hello")

    response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == (
        "embedding_provider_unavailable"
    )


@pytest.mark.parametrize(
    ("provider", "expected_code"),
    [
        (FailingEmbeddingProvider(), "embedding_provider_error"),
        (
            InvalidEmbeddingProvider(),
            "embedding_provider_invalid_response",
        ),
        (
            InvalidBatchEmbeddingProvider(),
            "embedding_provider_invalid_response",
        ),
    ],
)
def test_create_file_embeddings_translates_provider_failure(
    client,
    monkeypatch,
    tmp_path: Path,
    provider,
    expected_code,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    headers = register_user_and_get_auth_headers(
        client,
        f"{expected_code}@example.com",
    )
    file_id = create_chunked_file(client, headers, b"hello")
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == expected_code
    assert load_embeddings(client, file_id) == []


def test_create_file_embeddings_rolls_back_database_failure(
    client,
    monkeypatch,
):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="embedding-db-error@example.com",
        hashed_password="hashed-password",
        is_active=True,
    )
    stored_file = StoredFile(
        id=10,
        user_id=1,
        original_filename="notes.txt",
        storage_key="12345678-1234-1234-1234-123456789abc",
        content_type="text/plain",
        size_bytes=5,
    )
    chunks = [
        DocumentChunk(
            id=20,
            stored_file_id=10,
            chunk_index=0,
            content="hello",
        )
    ]
    db.scalar.return_value = stored_file
    db.scalars.return_value.all.return_value = chunks
    db.execute.side_effect = OperationalError(
        "DELETE chunk_embeddings",
        {},
        Exception("database unavailable"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeEmbeddingProvider()
    )
    token = create_access_token(subject="1")

    response = client.post(
        "/api/v1/files/10/embeddings",
        headers={"Authorization": f"Bearer {token}"},
    )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()
    assert response.status_code == 500
    assert response.json()["error"]["code"] == (
        "embedding_persistence_error"
    )


def test_create_file_embeddings_rollback_preserves_previous_vectors():
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with testing_session_local() as db:
        user = User(
            email="embedding-rollback@example.com",
            hashed_password="hashed-password",
        )
        db.add(user)
        db.flush()
        stored_file = StoredFile(
            user_id=user.id,
            original_filename="notes.txt",
            storage_key="12345678-1234-1234-1234-123456789abc",
            content_type="text/plain",
            size_bytes=5,
        )
        db.add(stored_file)
        db.flush()
        chunk = DocumentChunk(
            stored_file_id=stored_file.id,
            chunk_index=0,
            content="hello",
        )
        db.add(chunk)
        db.flush()
        db.add(
            ChunkEmbedding(
                document_chunk_id=chunk.id,
                embedding=[9.0, 9.0, 9.0],
                model="previous-model",
                dimensions=3,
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
            asyncio.run(
                create_file_embeddings(
                    file_id=file_id,
                    current_user_id=user_id,
                    db=db,
                    provider=FakeEmbeddingProvider(),
                )
            )

        assert exc_info.value.code == "embedding_persistence_error"

    with testing_session_local() as verification_db:
        embedding = verification_db.scalar(
            select(ChunkEmbedding).join(DocumentChunk).where(
                DocumentChunk.stored_file_id == file_id
            )
        )
        assert embedding is not None
        assert embedding.embedding == [9.0, 9.0, 9.0]
        assert embedding.model == "previous-model"

    engine.dispose()


def test_rechunking_removes_stale_embeddings(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-rechunk@example.com",
    )
    file_id = create_chunked_file(client, headers)
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeEmbeddingProvider()
    )
    embedding_response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 8)
    rechunk_response = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )

    assert embedding_response.status_code == 200
    assert rechunk_response.status_code == 200
    assert load_embeddings(client, file_id) == []


def test_deleting_file_removes_chunks_and_embeddings(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "embedding-delete@example.com",
    )
    file_id = create_chunked_file(client, headers)
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeEmbeddingProvider()
    )
    embedding_response = client.post(
        f"/api/v1/files/{file_id}/embeddings",
        headers=headers,
    )

    delete_response = client.delete(
        f"/api/v1/files/{file_id}",
        headers=headers,
    )

    assert embedding_response.status_code == 200
    assert delete_response.status_code == 204
    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        assert db.scalars(select(DocumentChunk)).all() == []
        assert db.scalars(select(ChunkEmbedding)).all() == []
    finally:
        db_generator.close()
