import json
from json import JSONDecodeError

import httpx

from backend.app.services.tool_calling_provider import (
    PendingToolCall,
    ToolCallingProviderError,
)


LIST_USER_FILES_TOOL = {
    "type": "function",
    "function": {
        "name": "list_user_files",
        "description": "List text files owned by the authenticated user.",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
}


class DeepSeekToolCallingProvider:
    def __init__(self, client: httpx.AsyncClient, api_key: str, model: str):
        self._client = client
        self._api_key = api_key
        self._model = model

    async def _post(self, payload: dict[str, object]) -> dict[str, object]:
        try:
            response = await self._client.post(
                "/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "thinking": {"type": "disabled"},
                    "stream": False,
                    **payload,
                },
            )
            response.raise_for_status()
            return response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as error:
            raise ToolCallingProviderError(
                "DeepSeek tool request failed."
            ) from error
        except JSONDecodeError as error:
            raise ToolCallingProviderError(
                "DeepSeek returned invalid JSON."
            ) from error

    async def request_tool(self, message: str) -> PendingToolCall:
        payload = await self._post(
            {
                "messages": [{"role": "user", "content": message}],
                "tools": [LIST_USER_FILES_TOOL],
                "tool_choice": "required",
            }
        )
        try:
            choice = payload["choices"][0]
            assistant_message = choice["message"]
            raw_call = assistant_message["tool_calls"][0]
            arguments = json.loads(raw_call["function"]["arguments"])
            call = PendingToolCall(
                id=raw_call["id"],
                name=raw_call["function"]["name"],
                arguments=arguments,
                assistant_message=assistant_message,
            )
        except (
            KeyError,
            IndexError,
            TypeError,
            JSONDecodeError,
        ) as error:
            raise ToolCallingProviderError(
                "DeepSeek returned an invalid tool call."
            ) from error
        if (
            choice.get("finish_reason") != "tool_calls"
            or not call.id
            or not isinstance(call.arguments, dict)
        ):
            raise ToolCallingProviderError(
                "DeepSeek returned an invalid tool call."
            )
        return call

    async def finalize(
        self,
        message: str,
        tool_call: PendingToolCall,
        tool_result: str,
    ) -> str:
        payload = await self._post(
            {
                "messages": [
                    {"role": "user", "content": message},
                    tool_call.assistant_message,
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result,
                    },
                ],
                "tools": [LIST_USER_FILES_TOOL],
                "tool_choice": "none",
            }
        )
        try:
            answer = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ToolCallingProviderError(
                "DeepSeek returned an invalid final answer."
            ) from error
        if not isinstance(answer, str) or not answer.strip():
            raise ToolCallingProviderError(
                "DeepSeek returned an invalid final answer."
            )
        return answer.strip()
