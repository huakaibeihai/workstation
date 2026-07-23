import httpx
import json

from collections.abc import AsyncGenerator
from backend.app.api.dependencies import get_chat_provider
from backend.app.services.chat_provider import ChatProviderError
import backend.app.api.dependencies as app_dependencies
from backend.app.core.config import settings

import asyncio

from backend.app.api.routes.chat import stream_chat_response
from backend.app.schemas.chat import ChatRequest


class FakeChatProvider:
    def __init__(self):
        self.received_messages: list[str] = []

    async def generate_reply(self, message: str) -> str:
        self.received_messages.append(message)
        return "Dependency injection supplies a required dependency."


def test_chat_returns_provider_answer(client):
    provider = FakeChatProvider()
    client.app.dependency_overrides[get_chat_provider] = lambda: provider

    response = client.post(
        "/api/v1/chat",
        json={
            "message": "What is dependency injection?",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Dependency injection supplies a required dependency.",
    }
    assert provider.received_messages == [
        "What is dependency injection?"
    ]


def test_chat_returns_503_when_provider_is_not_configured(client):
    response = client.post(
        "/api/v1/chat",
        json={
            "message": "Hello",
        },
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "chat_provider_unavailable",
            "message": "Chat provider is not configured.",
        }
    }


class FailingChatProvider:
    async def generate_reply(self, message: str) -> str:
        raise ChatProviderError("Upstream provider failed.")


def test_chat_returns_502_when_provider_fails(client):
    provider = FailingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = lambda: provider

    response = client.post(
        "/api/v1/chat",
        json={
            "message": "Hello",
        },
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "chat_provider_error",
            "message": "Chat provider request failed.",
        }
    }


class EmptyAnswerChatProvider:
    async def generate_reply(self, message: str) -> str:
        return ""


def test_chat_returns_502_when_provider_returns_empty_answer(client):
    provider = EmptyAnswerChatProvider()
    client.app.dependency_overrides[get_chat_provider] = lambda: provider

    response = client.post(
        "/api/v1/chat",
        json={
            "message": "Hello",
        },
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "chat_provider_invalid_response",
            "message": "Chat provider returned an invalid response.",
        }
    }



def test_chat_rejects_whitespace_message_before_calling_provider(client):
    provider = FakeChatProvider()
    client.app.dependency_overrides[get_chat_provider] = lambda: provider

    response = client.post(
        "/api/v1/chat",
        json={
            "message": "   \n",
        },
    )

    assert response.status_code == 422
    assert provider.received_messages == []


def test_chat_uses_configured_deepseek_provider(
    client,
    monkeypatch,
):
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Integrated response.",
                        }
                    }
                ]
            },
        )

    real_async_client = httpx.AsyncClient

    def create_test_client(*args, **kwargs):
        return real_async_client(
            *args,
            **kwargs,
            transport=httpx.MockTransport(handle_request),
        )

    monkeypatch.setattr(
        settings,
        "DEEPSEEK_API_KEY",
        "test-key",
    )
    monkeypatch.setattr(
        app_dependencies.httpx,
        "AsyncClient",
        create_test_client,
    )

    response = client.post(
        "/api/v1/chat",
        json={"message": "Hello"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Integrated response.",
    }


class FakeStreamingChatProvider(FakeChatProvider):
    async def stream_reply(self, message: str) -> AsyncGenerator[str, None]:
        self.received_messages.append(message)
        yield "Dependency "
        yield "injection."


def test_chat_stream_returns_sse_events(client):
    provider = FakeStreamingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = (lambda: provider)
    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "What is dependency injection?",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "text/event-stream"
    )
    assert response.text == (
        "event: delta\n"
        'data: {"content":"Dependency "}\n\n'
        "event: delta\n"
        'data: {"content":"injection."}\n\n'
        "event: done\n"
        "data: {}\n\n"
    )
    assert provider.received_messages == [
        "What is dependency injection?"
    ]


class FailingStreamingChatProvider(FakeChatProvider):
    async def stream_reply(self, message: str) -> AsyncGenerator[str, None]:
        self.received_messages.append(message)
        yield "Partial response."
        raise ChatProviderError("Upstream stream failed.")


def test_chat_stream_returns_error_event_when_provider_fails(
    client,
):
    provider = FailingStreamingChatProvider()

    client.app.dependency_overrides[get_chat_provider] = (
        lambda: provider
    )

    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "What is dependency injection?",
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "text/event-stream"
    )
    assert response.text == (
        "event: delta\n"
        'data: {"content":"Partial response."}\n\n'
        "event: error\n"
        'data: {"code":"chat_stream_error",'
        '"message":"Chat stream failed."}\n\n'
    )
    assert provider.received_messages == [
        "What is dependency injection?"
    ]


class ImmediatelyFailingStreamingChatProvider(
    FakeChatProvider
):
    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[str, None]:
        self.received_messages.append(message)
        raise ChatProviderError(
            "Upstream stream failed before the first chunk."
        )

        yield ""


def test_chat_stream_returns_502_when_provider_fails_before_first_chunk(client):
    provider = ImmediatelyFailingStreamingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = (
        lambda: provider
    )
    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "What is dependency injection?",
        },
    )

    assert response.status_code == 502
    assert response.json() == {
    "error": {
        "code": "chat_provider_error",
        "message": "Chat provider request failed.",
    }
}


class EmptyStreamingChatProvider(FakeChatProvider):
    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[str, None]:
        self.received_messages.append(message)

        chunks: list[str] = []
        for chunk in chunks:
            yield chunk


def test_chat_stream_returns_502_when_provider_returns_no_chunks(client):
    provider = EmptyStreamingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = (
        lambda: provider
    )
    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "What is dependency injection?",
        },
    )

    assert response.status_code == 502
    assert response.json() == {
    "error": {
        "code": "chat_provider_invalid_response",
        "message": "Chat provider returned an invalid response.",
    }
}


def test_chat_stream_uses_configured_deepseek_provider(
    client,
    monkeypatch,
):
    captured_request = {}

    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        captured_request["payload"] = json.loads(
            request.content.decode("utf-8")
        )

        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": "text/event-stream",
            },
            text=(
                'data: {"choices":[{"delta":{"content":"Integrated "}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"stream."}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    real_async_client = httpx.AsyncClient

    def create_test_client(*args, **kwargs):
        return real_async_client(
            *args,
            **kwargs,
            transport=httpx.MockTransport(handle_request),
        )

    monkeypatch.setattr(
        settings,
        "DEEPSEEK_API_KEY",
        "test-key",
    )
    monkeypatch.setattr(
        app_dependencies.httpx,
        "AsyncClient",
        create_test_client,
    )

    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "Hello",
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "text/event-stream"
    )
    assert response.text == (
        "event: delta\n"
        'data: {"content":"Integrated "}\n\n'
        "event: delta\n"
        'data: {"content":"stream."}\n\n'
        "event: done\n"
        "data: {}\n\n"
    )
    assert captured_request["payload"]["stream"] is True

def test_chat_stream_returns_503_when_provider_is_not_configured(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "DEEPSEEK_API_KEY",
        "",
    )

    response = client.post(
        "/api/v1/chat/stream",
        json={
            "message": "Hello",
        },
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "chat_provider_unavailable",
            "message": "Chat provider is not configured.",
        }
    }


class CloseTrackingStreamingChatProvider(FakeChatProvider):
    def __init__(self):
        super().__init__()
        self.stream_closed = False

    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[str, None]:
        self.received_messages.append(message)

        try:
            yield "First chunk."
            yield "Second chunk."
        finally:
            self.stream_closed = True


def test_chat_stream_closes_provider_stream_when_client_stops_reading():
    provider = CloseTrackingStreamingChatProvider()

    async def run_stream() -> tuple[str, bool]:
        response = await stream_chat_response(
            ChatRequest(message="Hello"),
            provider,
        )

        first_event = await anext(
            response.body_iterator
        )

        await response.body_iterator.aclose()

        return first_event, provider.stream_closed

    first_event, stream_closed_immediately = asyncio.run(
        run_stream()
    )

    assert first_event == (
        "event: delta\n"
        'data: {"content":"First chunk."}\n\n'
    )
    assert stream_closed_immediately is True


class InvalidFirstChunkStreamingChatProvider(FakeChatProvider):
    def __init__(self):
        super().__init__()
        self.stream_closed = False

    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[object, None]:
        self.received_messages.append(message)

        try:
            yield 123
        finally:
            self.stream_closed = True


def test_chat_stream_returns_502_for_invalid_first_chunk(client):
    provider = InvalidFirstChunkStreamingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = (
        lambda: provider
    )

    response = client.post(
        "/api/v1/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "chat_provider_invalid_response",
            "message": "Chat provider returned an invalid response.",
        }
    }
    assert provider.stream_closed is True


class InvalidLaterChunkStreamingChatProvider(FakeChatProvider):
    def __init__(self):
        super().__init__()
        self.stream_closed = False

    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[object, None]:
        self.received_messages.append(message)

        try:
            yield "Valid chunk."
            yield 123
        finally:
            self.stream_closed = True


def test_chat_stream_returns_error_event_for_invalid_later_chunk(
    client,
):
    provider = InvalidLaterChunkStreamingChatProvider()
    client.app.dependency_overrides[get_chat_provider] = (
        lambda: provider
    )

    response = client.post(
        "/api/v1/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 200
    assert response.text == (
        "event: delta\n"
        'data: {"content":"Valid chunk."}\n\n'
        "event: error\n"
        'data: {"code":"chat_stream_error",'
        '"message":"Chat stream failed."}\n\n'
    )
    assert provider.stream_closed is True
