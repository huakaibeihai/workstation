import json

import httpx
import pytest

from scripts.chat_client import (
    ChatClientError,
    complete_chat,
    stream_chat,
)


def test_complete_chat_returns_answer_and_sends_message():
    captured_request = {}

    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        captured_request["path"] = request.url.path
        captured_request["payload"] = json.loads(
            request.content.decode("utf-8")
        )
        return httpx.Response(
            status_code=200,
            request=request,
            json={"answer": "Complete answer."},
        )

    with httpx.Client(
        base_url="http://testserver/api/v1/",
        transport=httpx.MockTransport(handle_request),
    ) as client:
        answer = complete_chat(client, "Hello")

    assert answer == "Complete answer."
    assert captured_request == {
        "path": "/api/v1/chat",
        "payload": {"message": "Hello"},
    }


def test_stream_chat_yields_delta_content_until_done():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={"Content-Type": "text/event-stream"},
            text=(
                "event: delta\n"
                'data: {"content":"Hello"}\n\n'
                "event: delta\n"
                'data: {"content":" world"}\n\n'
                "event: done\n"
                "data: {}\n\n"
            ),
        )

    with httpx.Client(
        base_url="http://testserver/api/v1/",
        transport=httpx.MockTransport(handle_request),
    ) as client:
        chunks = list(stream_chat(client, "Hello"))

    assert chunks == ["Hello", " world"]


def test_stream_chat_raises_project_error_event():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={"Content-Type": "text/event-stream"},
            text=(
                "event: error\n"
                'data: {"code":"chat_stream_error",'
                '"message":"Chat stream failed."}\n\n'
            ),
        )

    with httpx.Client(
        base_url="http://testserver/api/v1/",
        transport=httpx.MockTransport(handle_request),
    ) as client:
        with pytest.raises(
            ChatClientError,
            match="Chat stream failed.*chat_stream_error",
        ):
            list(stream_chat(client, "Hello"))


def test_complete_chat_raises_structured_api_error():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=503,
            request=request,
            json={
                "error": {
                    "code": "chat_provider_unavailable",
                    "message": "Chat provider is not configured.",
                }
            },
        )

    with httpx.Client(
        base_url="http://testserver/api/v1/",
        transport=httpx.MockTransport(handle_request),
    ) as client:
        with pytest.raises(
            ChatClientError,
            match=(
                "Chat provider is not configured.*"
                "chat_provider_unavailable"
            ),
        ):
            complete_chat(client, "Hello")
