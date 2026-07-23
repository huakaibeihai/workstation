import asyncio
import json
from json import JSONDecodeError

import httpx
import pytest

from backend.app.services.embedding_provider import (
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
)
from backend.app.services.siliconflow_embedding_provider import (
    SiliconFlowEmbeddingProvider,
)


def run_provider_with_handler(handler):
    async def run():
        async with httpx.AsyncClient(
            base_url="https://api.siliconflow.cn/v1/",
            transport=httpx.MockTransport(handler),
            timeout=60.0,
        ) as client:
            provider = SiliconFlowEmbeddingProvider(
                client=client,
                api_key="test-siliconflow-key",
                model="Qwen/Qwen3-VL-Embedding-8B",
                dimensions=3,
            )
            return await provider.embed_texts(["first", "second"])

    return asyncio.run(run())


def test_siliconflow_provider_sends_batch_and_reorders_vectors():
    captured = {}

    def handle_request(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get(
            "Authorization"
        )
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            request=request,
            json={
                "object": "list",
                "model": "Qwen/Qwen3-VL-Embedding-8B",
                "data": [
                    {
                        "object": "embedding",
                        "index": 1,
                        "embedding": [4, 5, 6],
                    },
                    {
                        "object": "embedding",
                        "index": 0,
                        "embedding": [1, 2, 3],
                    },
                ],
                "usage": {"total_tokens": 2},
            },
        )

    batch = run_provider_with_handler(handle_request)

    assert captured == {
        "path": "/v1/embeddings",
        "authorization": "Bearer test-siliconflow-key",
        "payload": {
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "input": ["first", "second"],
            "encoding_format": "float",
            "dimensions": 3,
            "truncate": "right",
        },
    }
    assert batch.model == "Qwen/Qwen3-VL-Embedding-8B"
    assert batch.dimensions == 3
    assert batch.vectors == [
        [1.0, 2.0, 3.0],
        [4.0, 5.0, 6.0],
    ]


def test_siliconflow_provider_wraps_timeout():
    def handle_request(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(EmbeddingProviderError) as exc_info:
        run_provider_with_handler(handle_request)

    assert isinstance(exc_info.value.__cause__, httpx.ReadTimeout)


def test_siliconflow_provider_wraps_http_failure():
    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, request=request)

    with pytest.raises(EmbeddingProviderError) as exc_info:
        run_provider_with_handler(handle_request)

    assert isinstance(exc_info.value.__cause__, httpx.HTTPStatusError)


def test_siliconflow_provider_rejects_invalid_json():
    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, request=request, text="not-json")

    with pytest.raises(
        EmbeddingProviderInvalidResponseError
    ) as exc_info:
        run_provider_with_handler(handle_request)

    assert isinstance(exc_info.value.__cause__, JSONDecodeError)


@pytest.mark.parametrize(
    "payload",
    [
        {
            "object": "invalid",
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "data": [],
        },
        {
            "object": "list",
            "model": "wrong-model",
            "data": [],
        },
        {
            "object": "list",
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "data": [
                {"index": 0, "embedding": [1, 2, 3]},
            ],
        },
        {
            "object": "list",
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "data": [
                {"index": 0, "embedding": [1, 2, 3]},
                {"index": 0, "embedding": [4, 5, 6]},
            ],
        },
        {
            "object": "list",
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "data": [
                {"index": 0, "embedding": [1, 2]},
                {"index": 1, "embedding": [4, 5, 6]},
            ],
        },
        {
            "object": "list",
            "model": "Qwen/Qwen3-VL-Embedding-8B",
            "data": [
                {"index": 0, "embedding": [1, 2, float("nan")]},
                {"index": 1, "embedding": [4, 5, 6]},
            ],
        },
    ],
)
def test_siliconflow_provider_rejects_invalid_response(payload):
    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            content=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

    with pytest.raises(EmbeddingProviderInvalidResponseError):
        run_provider_with_handler(handle_request)


def test_siliconflow_provider_rejects_empty_input_before_request():
    async def run():
        async with httpx.AsyncClient() as client:
            provider = SiliconFlowEmbeddingProvider(
                client=client,
                api_key="test-key",
                model="Qwen/Qwen3-VL-Embedding-8B",
                dimensions=3,
            )
            await provider.embed_texts([])

    with pytest.raises(EmbeddingProviderError):
        asyncio.run(run())
