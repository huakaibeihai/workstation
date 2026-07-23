import asyncio

from backend.app.api.dependencies import get_chat_provider
from backend.app.core.config import settings
from backend.app.services.deepseek_provider import DeepSeekChatProvider


def test_get_chat_provider_builds_and_closes_provider(monkeypatch):
    monkeypatch.setattr(
        settings,
        "DEEPSEEK_API_KEY",
        "test-key",
    )

    async def run_dependency():
        dependency = get_chat_provider()

        provider = await anext(dependency)
        client_was_open = not provider._client.is_closed

        await dependency.aclose()

        return provider, client_was_open

    provider, client_was_open = asyncio.run(run_dependency())

    assert isinstance(provider, DeepSeekChatProvider)
    assert provider._api_key == "test-key"
    assert provider._model == settings.DEEPSEEK_MODEL
    assert client_was_open is True
    assert provider._client.is_closed is True