class TextParsingError(Exception):
    pass


def parse_utf8_text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TextParsingError(
            "Stored file does not contain valid UTF-8 text."
        ) from error