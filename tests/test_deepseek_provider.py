import asyncio
import json
from json import JSONDecodeError

import httpx
import pytest

from backend.app.services.chat_provider import ChatProviderError
from backend.app.services.deepseek_provider import (
    DeepSeekChatProvider,
)



def test_deepseek_provider_sends_request_and_returns_answer():
    captured_request = {}

    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        captured_request["method"] = request.method
        captured_request["path"] = request.url.path
        captured_request["authorization"] = request.headers.get(
            "Authorization"
        )
        captured_request["payload"] = json.loads(
            request.content.decode("utf-8")
        )

        return httpx.Response(
            status_code=200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Hello from DeepSeek.",
                        }
                    }
                ]
            },
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    answer = asyncio.run(run_provider())

    assert answer == "Hello from DeepSeek."
    assert captured_request["method"] == "POST"
    assert captured_request["path"] == "/chat/completions"
    assert (
        captured_request["authorization"]
        == "Bearer test-deepseek-key"
    )
    assert captured_request["payload"] == {
        "model": "deepseek-v4-flash",
        "messages": [
            {
                "role": "user",
                "content": "Hello",
            }
        ],
        "thinking": {
            "type": "disabled",
        },
        "stream": False,
    }


def test_deepseek_provider_wraps_timeout():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        raise httpx.ReadTimeout(
            "DeepSeek timed out.",
            request=request,
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == "DeepSeek request failed."
    assert isinstance(
        exc_info.value.__cause__,
        httpx.ReadTimeout,
    )


def test_deepseek_provider_wraps_http_status_error():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=429,
            request=request,
            json={
                "error": {
                    "message": "Rate limit reached.",
                }
            },
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned HTTP 429."
    )
    assert isinstance(
        exc_info.value.__cause__,
        httpx.HTTPStatusError,
    )


def test_deepseek_provider_wraps_invalid_json():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            text="not-json",
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid response."
    )
    assert isinstance(
        exc_info.value.__cause__,
        JSONDecodeError,
    )


def test_deepseek_provider_wraps_invalid_answer_keyerror():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "choices":{
                    "message":{
                        "content":""
                     }
            }
            }
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid response."
    )
    assert isinstance(
        exc_info.value.__cause__,
        KeyError,
    )


def test_deepseek_provider_wraps_indexerror_answer():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "choices": []
            }
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid response."
    )
    assert isinstance(
        exc_info.value.__cause__,
        IndexError,
    )


def test_deepseek_provider_wraps_invalid_answer_typeerror():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "choices": "abc"
            }
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid response."
    )
    assert isinstance(
        exc_info.value.__cause__,
        TypeError,
    )


def test_deepseek_provider_wraps_empty_answer():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            json={
                "choices":[
                    {"message":{
                        "content":""
                        }
                    }
                ]
            }
        )

    async def run_provider() -> str:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            return await provider.generate_reply("Hello")

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid response."
    )
    assert  exc_info.value.__cause__ is None

def test_deepseek_provider_streams_content_chunks():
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
                'data: {"choices":[{"delta":{"content":""}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":" world"}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    async def run_provider() -> list[str]:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            chunks = []

            async for chunk in provider.stream_reply(
                "Hello"
            ):
                chunks.append(chunk)

            return chunks

    chunks = asyncio.run(run_provider())

    assert chunks == [
        "Hello",
        " world",
    ]
    assert captured_request["payload"]["stream"] is True


def test_deepseek_stream_wraps_timeout():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        raise httpx.ReadTimeout(
            "DeepSeek stream timed out.",
            request=request,
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for _chunk in provider.stream_reply(
                "Hello"
            ):
                pass

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek request failed."
    )
    assert isinstance(
        exc_info.value.__cause__,
        httpx.ReadTimeout,
    )


def test_deepseek_stream_wraps_http_status_error():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=429,
            request=request,
            json={
                "error": {
                    "message": "Rate limit reached.",
                }
            },
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for _chunk in provider.stream_reply(
                "Hello"
            ):
                pass

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned HTTP 429."
    )
    assert isinstance(
        exc_info.value.__cause__,
        httpx.HTTPStatusError,
    )


def test_deepseek_stream_wraps_invalid_json():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": "text/event-stream",
            },
            text=(
                "data: not-json\n\n"
                "data: [DONE]\n\n"
            ),
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for _chunk in provider.stream_reply(
                "Hello"
            ):
                pass

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid stream."
    )
    assert isinstance(
        exc_info.value.__cause__,
        JSONDecodeError,
    )


def test_deepseek_stream_wraps_missing_content():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": "text/event-stream",
            },
            text=(
                'data: {"choices":[{"delta":{}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for _chunk in provider.stream_reply(
                "Hello"
            ):
                pass

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid stream."
    )
    assert isinstance(
        exc_info.value.__cause__,
        KeyError,
    )


def test_deepseek_stream_rejects_non_string_content():
    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": "text/event-stream",
            },
            text=(
                'data: {"choices":[{"delta":{"content":123}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for _chunk in provider.stream_reply(
                "Hello"
            ):
                pass

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert str(exc_info.value) == (
        "DeepSeek returned an invalid stream."
    )
    assert exc_info.value.__cause__ is None


def test_deepseek_stream_rejects_missing_done_event():
    received_chunks: list[str] = []

    def handle_request(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": "text/event-stream",
            },
            text=(
                'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
            ),
        )

    async def run_provider() -> None:
        transport = httpx.MockTransport(handle_request)

        async with httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            transport=transport,
            timeout=60.0,
        ) as client:
            provider = DeepSeekChatProvider(
                client=client,
                api_key="test-deepseek-key",
                model="deepseek-v4-flash",
            )

            async for chunk in provider.stream_reply(
                "Hello"
            ):
                received_chunks.append(chunk)

    with pytest.raises(ChatProviderError) as exc_info:
        asyncio.run(run_provider())

    assert received_chunks == ["Hello"]
    assert str(exc_info.value) == (
        "DeepSeek stream ended unexpectedly."
    )
    assert exc_info.value.__cause__ is None
