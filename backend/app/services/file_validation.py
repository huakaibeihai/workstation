from dataclasses import dataclass
from pathlib import Path


class FileValidationError(Exception):
    def __init__(
        self,
        *,
        message: str,
        code: str,
    ) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ValidatedFile:
    original_filename: str
    content_type: str
    content: bytes

    @property
    def size_bytes(self) -> int:
        return len(self.content)


def validate_text_file(
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
    max_size_bytes: int,
) -> ValidatedFile:
    normalized_filename = (
        filename.strip()
        if isinstance(filename, str)
        else ""
    )

    if (
        not normalized_filename
        or len(normalized_filename) > 255
        or "/" in normalized_filename
        or "\\" in normalized_filename
        or "\x00" in normalized_filename
    ):
        raise FileValidationError(
            message="Filename is invalid.",
            code="invalid_filename",
        )

    if (
        Path(normalized_filename).suffix.lower()
        != ".txt"
    ):
        raise FileValidationError(
            message="Only .txt files are supported.",
            code="unsupported_file_type",
        )

    normalized_content_type = (
        content_type.strip().lower()
        if isinstance(content_type, str)
        else ""
    )

    if normalized_content_type != "text/plain":
        raise FileValidationError(
            message="Only text/plain files are supported.",
            code="unsupported_file_type",
        )

    if not content:
        raise FileValidationError(
            message="File must not be empty.",
            code="file_empty",
        )

    if len(content) > max_size_bytes:
        raise FileValidationError(
            message="File exceeds the maximum allowed size.",
            code="file_too_large",
        )

    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FileValidationError(
            message="File must contain valid UTF-8 text.",
            code="unsupported_file_encoding",
        ) from error

    return ValidatedFile(
        original_filename=normalized_filename,
        content_type=normalized_content_type,
        content=content,
    )