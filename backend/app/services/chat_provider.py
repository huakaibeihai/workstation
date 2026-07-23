from typing import Protocol
from collections.abc import AsyncGenerator


class ChatProvider(Protocol):
    async def generate_reply(self, message: str) -> str:
        ...

    def stream_reply(self, message: str) -> AsyncGenerator[str, None]:
        ...


class ChatProviderError(Exception):
    pass