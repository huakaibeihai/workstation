import argparse
import json
import os
import sys
from collections.abc import Iterator

import httpx


DEFAULT_BASE_URL = "http://127.0.0.1:8000/api/v1"
MAX_MESSAGE_LENGTH = 4000


class ChatClientError(Exception):
    pass


def validate_message(message: str) -> str:
    if not message.strip():
        raise ChatClientError(
            "Message must contain non-whitespace text."
        )

    if len(message) > MAX_MESSAGE_LENGTH:
        raise ChatClientError(
            f"Message must contain at most {MAX_MESSAGE_LENGTH} characters."
        )

    return message


def _read_json_object(response: httpx.Response) -> dict[str, object]:
    try:
        payload = response.json()
    except ValueError as error:
        raise ChatClientError(
            "API returned invalid JSON."
        ) from error

    if not isinstance(payload, dict):
        raise ChatClientError(
            "API returned an invalid response."
        )

    return payload


def _raise_for_api_error(response: httpx.Response) -> None:
    if response.is_success:
        return

    if not response.is_closed:
        response.read()

    try:
        payload = _read_json_object(response)
    except ChatClientError:
        raise ChatClientError(
            f"API returned HTTP {response.status_code}."
        ) from None

    error_payload = payload.get("error")
    if not isinstance(error_payload, dict):
        raise ChatClientError(
            f"API returned HTTP {response.status_code}."
        )

    code = error_payload.get("code")
    message = error_payload.get("message")
    if isinstance(code, str) and isinstance(message, str):
        raise ChatClientError(f"{message} ({code})")

    raise ChatClientError(
        f"API returned HTTP {response.status_code}."
    )


def complete_chat(
    client: httpx.Client,
    message: str,
) -> str:
    response = client.post(
        "chat",
        json={"message": validate_message(message)},
    )
    _raise_for_api_error(response)

    payload = _read_json_object(response)
    answer = payload.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise ChatClientError(
            "API returned an invalid chat answer."
        )

    return answer


def _decode_sse_event(
    event_name: str | None,
    data_lines: list[str],
) -> tuple[str, dict[str, object]]:
    data = "\n".join(data_lines)

    try:
        payload = json.loads(data)
    except json.JSONDecodeError as error:
        raise ChatClientError(
            "API returned invalid SSE JSON."
        ) from error

    if not isinstance(payload, dict):
        raise ChatClientError(
            "API returned an invalid SSE event."
        )

    return event_name or "message", payload


def iter_sse_events(
    response: httpx.Response,
) -> Iterator[tuple[str, dict[str, object]]]:
    event_name: str | None = None
    data_lines: list[str] = []

    for line in response.iter_lines():
        if line == "":
            if event_name is not None or data_lines:
                yield _decode_sse_event(
                    event_name,
                    data_lines,
                )
            event_name = None
            data_lines = []
            continue

        if line.startswith(":"):
            continue

        if line.startswith("event:"):
            event_name = line.removeprefix("event:").strip()
            continue

        if line.startswith("data:"):
            data_lines.append(
                line.removeprefix("data:").lstrip()
            )

    if event_name is not None or data_lines:
        yield _decode_sse_event(event_name, data_lines)


def stream_chat(
    client: httpx.Client,
    message: str,
) -> Iterator[str]:
    with client.stream(
        "POST",
        "chat/stream",
        json={"message": validate_message(message)},
    ) as response:
        _raise_for_api_error(response)

        for event_name, payload in iter_sse_events(response):
            if event_name == "delta":
                content = payload.get("content")
                if not isinstance(content, str) or content == "":
                    raise ChatClientError(
                        "API returned an invalid delta event."
                    )
                yield content
                continue

            if event_name == "done":
                return

            if event_name == "error":
                code = payload.get("code")
                error_message = payload.get("message")
                if isinstance(code, str) and isinstance(
                    error_message,
                    str,
                ):
                    raise ChatClientError(
                        f"{error_message} ({code})"
                    )
                raise ChatClientError(
                    "API returned an invalid error event."
                )

            raise ChatClientError(
                f"API returned unsupported SSE event: {event_name}."
            )

    raise ChatClientError(
        "Chat stream ended without a done event."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Call the local chat API from the command line.",
    )
    parser.add_argument(
        "message",
        nargs="?",
        help="Message to send. If omitted, the client prompts once.",
    )
    parser.add_argument(
        "--mode",
        choices=("stream", "complete"),
        default="stream",
        help="Use the streaming or complete chat endpoint.",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("CHAT_API_BASE_URL", DEFAULT_BASE_URL),
        help="API base URL. Defaults to the local /api/v1 endpoint.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP timeout in seconds.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if args.timeout <= 0:
        print("Error: timeout must be positive.", file=sys.stderr)
        return 2

    try:
        message = args.message
        if message is None:
            message = input("You: ")
        message = validate_message(message)

        timeout = httpx.Timeout(
            args.timeout,
            connect=min(args.timeout, 10.0),
        )
        base_url = args.base_url.rstrip("/") + "/"

        with httpx.Client(
            base_url=base_url,
            timeout=timeout,
        ) as client:
            print("Assistant: ", end="", flush=True)

            if args.mode == "complete":
                print(complete_chat(client, message))
                return 0

            for chunk in stream_chat(client, message):
                print(chunk, end="", flush=True)
            print()
            return 0
    except (ChatClientError, httpx.RequestError) as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
