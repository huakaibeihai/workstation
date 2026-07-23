from json import JSONDecodeError

import json
from collections.abc import AsyncGenerator

import httpx

from backend.app.services.chat_provider import ChatProviderError


class DeepSeekChatProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        model: str,
    ):
        self._client = client
        self._api_key = api_key
        self._model = model

    async def generate_reply(self, message: str) -> str:
        try:
            response = await self._client.post(
                "/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                },
                json={
                    "model": self._model,
                    "messages": [
                        {
                            "role": "user",
                            "content": message,
                        }
                    ],
                    "thinking": {
                        "type": "disabled",
                    },
                    "stream": False,
                },
            )
        except httpx.RequestError as error:
            raise ChatProviderError(
                "DeepSeek request failed."
            ) from error

        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise ChatProviderError(
                f"DeepSeek returned HTTP {response.status_code}."
            ) from error

        try:
            payload = response.json()
        except JSONDecodeError as error:
            raise ChatProviderError(
                "DeepSeek returned an invalid response."
            ) from error
        try:
            answer = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ChatProviderError(
                "DeepSeek returned an invalid response."
            ) from error
        if not isinstance(answer, str) or not answer.strip():
            raise ChatProviderError(
                "DeepSeek returned an invalid response."
            )

        return answer


    async def stream_reply(
        self,
        message: str,
    ) -> AsyncGenerator[str, None]:
        try:
            async with self._client.stream(
                "POST",
                "/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                },
                json={
                    "model": self._model,
                    "messages": [
                        {
                            "role": "user",
                            "content": message,
                        }
                    ],
                    "thinking": {
                        "type": "disabled",
                    },
                    "stream": True,
                },
            ) as response:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as error:
                    raise ChatProviderError(
                        f"DeepSeek returned HTTP "
                        f"{response.status_code}."
                    ) from error

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue

                    data = line.removeprefix("data:").strip()

                    if not data:
                        continue

                    if data == "[DONE]":
                        return

                    try:
                        payload = json.loads(data)
                        content = payload[
                            "choices"
                        ][0]["delta"]["content"]
                    except (
                        json.JSONDecodeError,
                        KeyError,
                        IndexError,
                        TypeError,
                    ) as error:
                        raise ChatProviderError(
                            "DeepSeek returned an invalid stream."
                        ) from error

                    if content is None or content == "":
                        continue

                    if not isinstance(content, str):
                        raise ChatProviderError(
                            "DeepSeek returned an invalid stream."
                        )

                    yield content

                raise ChatProviderError(
                    "DeepSeek stream ended unexpectedly."
                )

        except httpx.RequestError as error:
            raise ChatProviderError(
                "DeepSeek request failed."
            ) from error
