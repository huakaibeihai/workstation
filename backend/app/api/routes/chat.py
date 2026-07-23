from fastapi import APIRouter, Depends

import json
from fastapi.responses import StreamingResponse
from backend.app.api.dependencies import get_chat_provider
from backend.app.core.exceptions import AppError
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.services.chat_provider import (
    ChatProvider,
    ChatProviderError,
)


router = APIRouter()

def encode_sse_event(
    event: str,
    data: dict[str, object],
) -> str:
    payload = json.dumps(
        data,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"event: {event}\ndata: {payload}\n\n"


def is_valid_chat_stream_chunk(chunk: object) -> bool:
    return isinstance(chunk, str) and chunk != ""


def encode_chat_stream_error_event() -> str:
    return encode_sse_event(
        "error",
        {
            "code": "chat_stream_error",
            "message": "Chat stream failed.",
        },
    )


@router.post("/chat/stream")
async def stream_chat_response(
    chat_request: ChatRequest,
    provider: ChatProvider = Depends(get_chat_provider),
):
    stream = provider.stream_reply(
        chat_request.message
    )

    try:
        first_chunk = await anext(stream)
    except ChatProviderError as error:
        raise AppError(
            message="Chat provider request failed.",
            status_code=502,
            code="chat_provider_error",
        ) from error
    except StopAsyncIteration as error:
        raise AppError(
            message="Chat provider returned an invalid response.",
            status_code=502,
            code="chat_provider_invalid_response",
        ) from error

    if not is_valid_chat_stream_chunk(first_chunk):
        await stream.aclose()
        raise AppError(
            message="Chat provider returned an invalid response.",
            status_code=502,
            code="chat_provider_invalid_response",
        )

    async def event_stream():
        try:
            yield encode_sse_event(
                "delta",
                {"content": first_chunk},
            )

            try:
                async for chunk in stream:
                    if not is_valid_chat_stream_chunk(chunk):
                        yield encode_chat_stream_error_event()
                        return

                    yield encode_sse_event(
                        "delta",
                        {"content": chunk},
                    )
            except ChatProviderError:
                yield encode_chat_stream_error_event()
                return

            yield encode_sse_event("done", {})
        finally:
            await stream.aclose()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
    )

@router.post("/chat", response_model=ChatResponse)
async def create_chat_response(
    chat_request: ChatRequest,
    provider: ChatProvider = Depends(get_chat_provider),
):
    try:
        answer = await provider.generate_reply(chat_request.message)
    except ChatProviderError as error:
        raise AppError(
            message="Chat provider request failed.",
            status_code=502,
            code="chat_provider_error",
        ) from error

    if not isinstance(answer, str) or not answer.strip():
        raise AppError(
            message="Chat provider returned an invalid response.",
            status_code=502,
            code="chat_provider_invalid_response",
        )

    return ChatResponse(answer=answer)
