import pytest

from backend.app.services.file_validation import (
    FileValidationError,
    validate_text_file,
)


def test_validate_text_file_returns_validated_content():
    content = "你好，workspace".encode("utf-8")

    validated = validate_text_file(
        filename="notes.txt",
        content_type="text/plain",
        content=content,
        max_size_bytes=len(content),
    )

    assert validated.original_filename == "notes.txt"
    assert validated.content_type == "text/plain"
    assert validated.content == content
    assert validated.size_bytes == len(content)


@pytest.mark.parametrize(
    ("overrides", "expected_code"),
    [
        (
            {"filename": "../notes.txt"},
            "invalid_filename",
        ),
        (
            {"filename": "notes.pdf"},
            "unsupported_file_type",
        ),
        (
            {"content_type": "application/pdf"},
            "unsupported_file_type",
        ),
        (
            {"content": b""},
            "file_empty",
        ),
        (
            {
                "content": b"1234",
                "max_size_bytes": 3,
            },
            "file_too_large",
        ),
        (
            {"content": b"\xff"},
            "unsupported_file_encoding",
        ),
    ],
)
def test_validate_text_file_rejects_invalid_input(
    overrides,
    expected_code,
):
    arguments = {
        "filename": "notes.txt",
        "content_type": "text/plain",
        "content": b"hello",
        "max_size_bytes": 1024,
    }
    arguments.update(overrides)

    with pytest.raises(FileValidationError) as exc_info:
        validate_text_file(**arguments)

    assert exc_info.value.code == expected_code