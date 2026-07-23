from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PendingToolCall:
    id: str
    name: str
    arguments: dict[str, object]
    assistant_message: dict[str, object]


class ToolCallingProvider(Protocol):
    async def request_tool(self, message: str) -> PendingToolCall:
        ...

    async def finalize(
        self,
        message: str,
        tool_call: PendingToolCall,
        tool_result: str,
    ) -> str:
        ...


class ToolCallingProviderError(Exception):
    pass
