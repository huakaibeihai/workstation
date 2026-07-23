import asyncio
from collections.abc import AsyncGenerator

from backend.app.api.dependencies import get_chat_provider
from backend.app.main import create_app


class DelayedStreamingChatProvider:
    async def generate_reply(
        self,
        message: str,
    ) -> str:
        return "Demo response."

    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[str, None]:
        try:
            yield "First chunk."

            await asyncio.sleep(2)

            yield " Second chunk."
        finally:
            print(
                "Demo provider stream closed.",
                flush=True,
            )


app = create_app()

demo_provider = DelayedStreamingChatProvider()

app.dependency_overrides[get_chat_provider] = (
    lambda: demo_provider
)
