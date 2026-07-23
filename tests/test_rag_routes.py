from pathlib import Path

from sqlalchemy import select

from backend.app.api.dependencies import (
    get_chat_provider,
    get_db,
    get_embedding_provider,
)
from backend.app.core.config import settings
from backend.app.core.token import create_access_token
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.services.chat_provider import ChatProviderError
from backend.app.services.embedding_provider import EmbeddingBatch


class FakeEmbeddingProvider:
    def __init__(self, vector: list[float] | None = None):
        self.vector = vector or [1.0, 0.0]
        self.received_texts: list[list[str]] = []

    async def embed_texts(self, texts: list[str]) -> EmbeddingBatch:
        self.received_texts.append(texts)
        return EmbeddingBatch(
            model="test-model",
            dimensions=len(self.vector),
            vectors=[self.vector],
        )


class FakeChatProvider:
    def __init__(self, answer: str = "Answer from [1]."):
        self.answer = answer
        self.received_messages: list[str] = []

    async def generate_reply(self, message: str) -> str:
        self.received_messages.append(message)
        return self.answer


class FailingChatProvider(FakeChatProvider):
    async def generate_reply(self, message: str) -> str:
        self.received_messages.append(message)
        raise ChatProviderError("chat failed")


def register_user(client, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
        },
    )
    token = create_access_token(subject=str(response.json()["id"]))
    return {"Authorization": f"Bearer {token}"}


def create_embedded_file(
    client,
    headers: dict[str, str],
    *,
    filename: str,
    content: bytes,
    vector: list[float],
) -> int:
    upload = client.post(
        "/api/v1/files",
        headers=headers,
        files={"file": (filename, content, "text/plain")},
    )
    assert upload.status_code == 201
    file_id = upload.json()["id"]
    chunking = client.post(
        f"/api/v1/files/{file_id}/chunks",
        headers=headers,
    )
    assert chunking.status_code == 200

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)
    try:
        chunk = db.scalar(
            select(DocumentChunk).where(
                DocumentChunk.stored_file_id == file_id
            )
        )
        db.add(
            ChunkEmbedding(
                document_chunk_id=chunk.id,
                embedding=vector,
                model="test-model",
                dimensions=len(vector),
            )
        )
        db.commit()
    finally:
        db_generator.close()

    return file_id


def configure_rag_providers(client, embedding_provider, chat_provider):
    client.app.dependency_overrides[get_embedding_provider] = (
        lambda: embedding_provider
    )
    client.app.dependency_overrides[get_chat_provider] = (
        lambda: chat_provider
    )


def test_rag_ask_searches_across_files_and_persists_history(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 100)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user(client, "rag-owner@example.com")
    first_file_id = create_embedded_file(
        client,
        headers,
        filename="refund.txt",
        content=b"Refunds are available within 30 days.",
        vector=[1.0, 0.0],
    )
    second_file_id = create_embedded_file(
        client,
        headers,
        filename="shipping.txt",
        content=b"Shipping usually takes three business days.",
        vector=[0.8, 0.2],
    )
    embedding_provider = FakeEmbeddingProvider()
    chat_provider = FakeChatProvider(
        "Refunds are available within 30 days [1]."
    )
    configure_rag_providers(
        client,
        embedding_provider,
        chat_provider,
    )

    response = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"query": " What is the refund window? ", "top_k": 2},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"].endswith("[1].")
    assert [item["file_id"] for item in payload["citations"]] == [
        first_file_id,
        second_file_id,
    ]
    assert [item["citation_id"] for item in payload["citations"]] == [
        1,
        2,
    ]
    assert embedding_provider.received_texts == [
        ["What is the refund window?"]
    ]
    prompt = chat_provider.received_messages[0]
    assert "[1] File: refund.txt" in prompt
    assert "[2] File: shipping.txt" in prompt

    history = client.get(
        f"/api/v1/conversations/{payload['conversation_id']}",
        headers=headers,
    )
    assert history.status_code == 200
    messages = history.json()["messages"]
    assert [message["role"] for message in messages] == [
        "user",
        "assistant",
    ]
    assert messages[0]["content"] == "What is the refund window?"
    assert messages[1]["content"] == payload["answer"]


def test_rag_ask_appends_to_owned_conversation(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 100)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user(client, "rag-followup@example.com")
    create_embedded_file(
        client,
        headers,
        filename="guide.txt",
        content=b"The service supports follow-up questions.",
        vector=[1.0, 0.0],
    )
    configure_rag_providers(
        client,
        FakeEmbeddingProvider(),
        FakeChatProvider(),
    )
    first = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"query": "First question"},
    )
    conversation_id = first.json()["conversation_id"]

    second = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={
            "query": "Follow-up question",
            "conversation_id": conversation_id,
        },
    )

    assert second.status_code == 200
    assert second.json()["conversation_id"] == conversation_id
    history = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    ).json()
    assert [message["role"] for message in history["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_rag_ask_rejects_missing_embeddings_before_provider_calls(
    client,
):
    headers = register_user(client, "rag-empty@example.com")
    embedding_provider = FakeEmbeddingProvider()
    chat_provider = FakeChatProvider()
    configure_rag_providers(
        client,
        embedding_provider,
        chat_provider,
    )

    response = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"query": "Question"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "rag_embeddings_missing"
    assert embedding_provider.received_texts == []
    assert chat_provider.received_messages == []


def test_rag_ask_does_not_persist_failed_chat(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 100)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    headers = register_user(client, "rag-failure@example.com")
    create_embedded_file(
        client,
        headers,
        filename="notes.txt",
        content=b"Context",
        vector=[1.0, 0.0],
    )
    configure_rag_providers(
        client,
        FakeEmbeddingProvider(),
        FailingChatProvider(),
    )

    response = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"query": "Question"},
    )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "chat_provider_error"
    conversations = client.get(
        "/api/v1/conversations",
        headers=headers,
    )
    assert conversations.json()["items"] == []


def test_rag_ask_does_not_reveal_another_users_conversation(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "CHUNK_SIZE_CHARS", 100)
    monkeypatch.setattr(settings, "CHUNK_OVERLAP_CHARS", 0)
    owner_headers = register_user(client, "rag-first@example.com")
    other_headers = register_user(client, "rag-second@example.com")
    create_embedded_file(
        client,
        other_headers,
        filename="other.txt",
        content=b"Other user context",
        vector=[1.0, 0.0],
    )
    configure_rag_providers(
        client,
        FakeEmbeddingProvider(),
        FakeChatProvider(),
    )
    owner_conversation = client.post(
        "/api/v1/conversations",
        headers=owner_headers,
        json={"message": "Private conversation"},
    )
    conversation_id = owner_conversation.json()["conversation"]["id"]

    response = client.post(
        "/api/v1/rag/ask",
        headers=other_headers,
        json={
            "query": "Question",
            "conversation_id": conversation_id,
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "conversation_not_found"
