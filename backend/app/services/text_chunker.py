from dataclasses import dataclass


class TextChunkingError(Exception):
    pass


@dataclass(frozen=True)
class TextChunk:
    index: int
    content: str


def chunk_text(
    text: str,
    *,
    chunk_size_chars: int,
    chunk_overlap_chars: int,
) -> list[TextChunk]:
    if chunk_size_chars <= 0:
        raise TextChunkingError(
            "Chunk size must be positive."
        )

    if not 0 <= chunk_overlap_chars < chunk_size_chars:
        raise TextChunkingError(
            "Chunk overlap must be non-negative and smaller "
            "than chunk size."
        )

    if text == "":
        return []

    chunks: list[TextChunk] = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size_chars, len(text))
        chunks.append(
            TextChunk(
                index=len(chunks),
                content=text[start:end],
            )
        )

        if end == len(text):
            break

        start = end - chunk_overlap_chars

    return chunks
