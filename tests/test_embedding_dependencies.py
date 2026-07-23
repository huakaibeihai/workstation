import asyncio

from backend.app.api.dependencies import get_embedding_provider
from backend.app.core.config import settings
from backend.app.services.siliconflow_embedding_provider import (
    SiliconFlowEmbeddingProvider,
)


def test_get_embedding_provider_builds_and_closes_provider(
    monkeypatch,
):
    monkeypatch.setattr(settings, "SILICONFLOW_API_KEY", "test-key")
    monkeypatch.setattr(
        settings,
        "SILICONFLOW_EMBEDDING_DIMENSIONS",
        3,
    )

    async def run_dependency():
        dependency = get_embedding_provider()
        provider = await anext(dependency)
        client_was_open = not provider._client.is_closed
        await dependency.aclose()
        return provider, client_was_open

    provider, client_was_open = asyncio.run(run_dependency())

    assert isinstance(provider, SiliconFlowEmbeddingProvider)
    assert provider._api_key == "test-key"
    assert provider._model == settings.SILICONFLOW_EMBEDDING_MODEL
    assert provider._dimensions == 3
    assert client_was_open is True
    assert provider._client.is_closed is True
