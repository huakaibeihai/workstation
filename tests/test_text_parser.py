import pytest

from backend.app.services.text_parser import (
    TextParsingError,
    parse_utf8_text,
)


def test_parse_utf8_text_returns_text():
    content = "你好，workspace!".encode("utf-8")

    parsed = parse_utf8_text(content)

    assert parsed == "你好，workspace!"


def test_parse_utf8_text_rejects_invalid_encoding():
    with pytest.raises(TextParsingError) as exc_info:
        parse_utf8_text(b"\xff")

    assert isinstance(
        exc_info.value.__cause__,
        UnicodeDecodeError,
    )