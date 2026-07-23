import asyncio
import json

import httpx

from backend.app.api.dependencies import get_tool_calling_provider
from backend.app.core.token import create_access_token
from backend.app.services.deepseek_tool_calling_provider import (
    DeepSeekToolCallingProvider,
)
from backend.app.services.tool_calling_provider import PendingToolCall


class FakeToolProvider:
    def __init__(self):
        self.finalized_with: tuple[str, PendingToolCall, str] | None = None

    async def request_tool(self, message: str) -> PendingToolCall:
        return PendingToolCall(
            id="call-1",
            name="list_user_files",
            arguments={},
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [],
            },
        )

    async def finalize(
        self,
        message: str,
        tool_call: PendingToolCall,
        tool_result: str,
    ) -> str:
        self.finalized_with = (message, tool_call, tool_result)
        return "你有 1 个文件。"


def register(client, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password"},
    )
    token = create_access_token(subject=str(response.json()["id"]))
    return {"Authorization": f"Bearer {token}"}


def test_tool_route_executes_owned_file_listing(client, tmp_path, monkeypatch):
    from backend.app.core.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", tmp_path)
    headers = register(client, "tool-owner@example.com")
    client.post(
        "/api/v1/files",
        headers=headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    provider = FakeToolProvider()
    client.app.dependency_overrides[get_tool_calling_provider] = (
        lambda: provider
    )

    response = client.post(
        "/api/v1/tools/ask",
        headers=headers,
        json={"message": "列出我的文件"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"] == "你有 1 个文件。"
    assert payload["tool"]["name"] == "list_user_files"
    assert payload["tool"]["result"][0]["filename"] == "notes.txt"
    tool_result = json.loads(provider.finalized_with[2])
    assert tool_result[0]["filename"] == "notes.txt"


def test_tool_route_requires_authentication(client):
    response = client.post(
        "/api/v1/tools/ask",
        json={"message": "列出文件"},
    )

    assert response.status_code == 401


def test_deepseek_provider_completes_two_request_tool_loop():
    asyncio.run(run_deepseek_provider_tool_loop())


async def run_deepseek_provider_tool_loop():
    requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        if payload["tool_choice"] == "required":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call-1",
                                        "type": "function",
                                        "function": {
                                            "name": "list_user_files",
                                            "arguments": "{}",
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "你有一个文件。",
                        },
                    }
                ]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://api.deepseek.test",
    ) as client:
        provider = DeepSeekToolCallingProvider(
            client=client,
            api_key="secret",
            model="deepseek-v4-flash",
        )
        tool_call = await provider.request_tool("列出文件")
        answer = await provider.finalize(
            "列出文件",
            tool_call,
            '[{"filename":"notes.txt"}]',
        )

    assert answer == "你有一个文件。"
    assert len(requests) == 2
    assert requests[1]["messages"][-1] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": '[{"filename":"notes.txt"}]',
    }
