from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    get_db,
    get_embedding_provider,
)
from backend.app.core.config import settings
from backend.app.core.token import create_access_token
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User
from backend.app.services.embedding_provider import (
    EmbeddingBatch,
    EmbeddingProviderError,
)


class FakeQueryEmbeddingProvider:
    def __init__(
        self,
        *,
        vector: list[float] | None = None,
        model: str = "test-model",
    ):
        self.vector = vector or [1.0, 0.0]
        self.model = model
        self.received_texts: list[list[str]] = []

    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        self.received_texts.append(texts)
        return EmbeddingBatch(
            model=self.model,
            dimensions=len(self.vector),
            vectors=[self.vector],
        )


class FailingQueryEmbeddingProvider:
    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        raise EmbeddingProviderError("provider failed")


class InvalidBatchQueryEmbeddingProvider:
    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        return EmbeddingBatch(
            model="test-model",
            dimensions=2,
            vectors=[[float("nan"), 0.0]],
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
    content: bytes = b"abcdefghijkl",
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


def seed_embeddings(
    client,
    file_id: int,
    vectors: list[list[float]],
    *,
    model: str = "test-model",
) -> list[int]:
    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.stored_file_id == file_id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
        assert len(vectors) <= len(chunks)
        chunk_ids = [chunk.id for chunk in chunks]
        db.add_all(
            [
                ChunkEmbedding(
                    document_chunk_id=chunk.id,
                    embedding=vector,
                    model=model,
                    dimensions=len(vector),
                )
                for chunk, vector in zip(
                    chunks[: len(vectors)],
                    vectors,
                    strict=True,
                )
            ]
        )
        db.commit()
        return chunk_ids
    finally:
        db_generator.close()


def test_search_file_returns_ranked_top_k_chunks(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "retrieval-owner@example.com",
    )
    file_id = create_chunked_file(client, headers)
    chunk_ids = seed_embeddings(
        client,
        file_id,
        [
            [1.0, 0.0],
            [0.0, 1.0],
            [1.0, 1.0],
        ],
    )
    provider = FakeQueryEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={
            "query": "  transaction rollback  ",
            "top_k": 2,
        },
    )

    assert response.status_code == 200
    assert provider.received_texts == [["transaction rollback"]]
    payload = response.json()
    assert payload["file_id"] == file_id
    assert [item["chunk_id"] for item in payload["items"]] == [
        chunk_ids[0],
        chunk_ids[2],
    ]
    assert [item["chunk_index"] for item in payload["items"]] == [
        0,
        2,
    ]
    assert [item["content"] for item in payload["items"]] == [
        "abcd",
        "ijkl",
    ]
    assert payload["items"][0]["score"] == 1.0
    assert payload["items"][1]["score"] == pytest.approx(
        2 ** -0.5
    )


def test_search_file_requires_complete_embeddings(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "retrieval-missing@example.com",
    )
    file_id = create_chunked_file(client, headers, b"abcdefgh")
    provider = FakeQueryEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={"query": "hello"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == (
        "file_embeddings_missing"
    )
    assert provider.received_texts == []


def test_search_file_rejects_partially_embedded_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "retrieval-partial@example.com",
    )
    file_id = create_chunked_file(client, headers, b"abcdefgh")
    seed_embeddings(client, file_id, [[1.0, 0.0]])
    provider = FakeQueryEmbeddingProvider()
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={"query": "hello"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == (
        "file_embeddings_missing"
    )
    assert provider.received_texts == []


def test_search_file_hides_other_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    owner_headers = register_user_and_get_auth_headers(
        client,
        "retrieval-private-owner@example.com",
    )
    other_headers = register_user_and_get_auth_headers(
        client,
        "retrieval-private-other@example.com",
    )
    file_id = create_chunked_file(client, owner_headers)
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeQueryEmbeddingProvider()
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=other_headers,
        json={"query": "private"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "file_not_found"


def test_search_file_rejects_incompatible_embedding_metadata(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "retrieval-incompatible@example.com",
    )
    file_id = create_chunked_file(client, headers, b"abcdefgh")
    seed_embeddings(
        client,
        file_id,
        [[1.0, 0.0], [0.0, 1.0]],
        model="old-model",
    )
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeQueryEmbeddingProvider(model="new-model")
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={"query": "hello"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == (
        "file_embeddings_incompatible"
    )


@pytest.mark.parametrize(
    ("provider", "expected_code"),
    [
        (
            FailingQueryEmbeddingProvider(),
            "embedding_provider_error",
        ),
        (
            InvalidBatchQueryEmbeddingProvider(),
            "embedding_provider_invalid_response",
        ),
        (
            FakeQueryEmbeddingProvider(vector=[0.0, 0.0]),
            "embedding_provider_invalid_response",
        ),
    ],
)
def test_search_file_translates_query_embedding_failure(
    client,
    monkeypatch,
    tmp_path: Path,
    provider,
    expected_code,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        f"{expected_code}@example.com",
    )
    file_id = create_chunked_file(client, headers, b"abcdefgh")
    seed_embeddings(
        client,
        file_id,
        [[1.0, 0.0], [0.0, 1.0]],
    )
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: provider
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={"query": "hello"},
    )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == expected_code


def test_search_file_rejects_invalid_stored_vector(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 4)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user_and_get_auth_headers(
        client,
        "retrieval-invalid-data@example.com",
    )
    file_id = create_chunked_file(client, headers, b"abcd")
    seed_embeddings(client, file_id, [[0.0, 0.0]])
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeQueryEmbeddingProvider()
    )

    response = client.post(
        f"/api/v1/files/{file_id}/search",
        headers=headers,
        json={"query": "hello"},
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == (
        "file_embeddings_invalid"
    )


@pytest.mark.parametrize(
    "body",
    [
        {"query": "   "},
        {"query": "hello", "top_k": 0},
        {"query": "hello", "top_k": 21},
    ],
)
def test_search_file_validates_request(
    client,
    body,
):
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeQueryEmbeddingProvider()
    )
    token = create_access_token(subject="1")

    response = client.post(
        "/api/v1/files/1/search",
        headers={"Authorization": f"Bearer {token}"},
        json=body,
    )

    assert response.status_code == 422


def test_search_file_rolls_back_database_load_failure(client):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="retrieval-db-error@example.com",
        hashed_password="hashed-password",
        is_active=True,
    )
    db.scalar.return_value = StoredFile(
        id=10,
        user_id=1,
        original_filename="notes.txt",
        storage_key="12345678-1234-1234-1234-123456789abc",
        content_type="text/plain",
        size_bytes=5,
    )
    db.execute.side_effect = OperationalError(
        "SELECT document_chunks",
        {},
        Exception("database unavailable"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: FakeQueryEmbeddingProvider()
    )
    token = create_access_token(subject="1")

    response = client.post(
        "/api/v1/files/10/search",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": "hello"},
    )

    db.rollback.assert_called_once()
    assert response.status_code == 500
    assert response.json()["error"]["code"] == (
        "file_retrieval_load_error"
    )


def test_search_file_requires_authentication(client):
    response = client.post(
        "/api/v1/files/1/search",
        json={"query": "hello"},
    )

    assert response.status_code == 401
