import pytest

from backend.app.services.text_chunker import (
    TextChunkingError,
    chunk_text,
)


def test_chunk_text_returns_short_text_as_one_chunk():
    chunks = chunk_text(
        "你好，workspace",
        chunk_size_chars=100,
        chunk_overlap_chars=10,
    )

    assert [(chunk.index, chunk.content) for chunk in chunks] == [
        (0, "你好，workspace"),
    ]


def test_chunk_text_creates_deterministic_overlap():
    chunks = chunk_text(
        "abcdefghij",
        chunk_size_chars=5,
        chunk_overlap_chars=1,
    )

    assert [(chunk.index, chunk.content) for chunk in chunks] == [
        (0, "abcde"),
        (1, "efghi"),
        (2, "ij"),
    ]


def test_chunk_text_returns_no_chunks_for_empty_text():
    assert chunk_text(
        "",
        chunk_size_chars=5,
        chunk_overlap_chars=1,
    ) == []


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (5, -1),
        (5, 5),
        (5, 6),
    ],
)
def test_chunk_text_rejects_invalid_configuration(
    chunk_size,
    chunk_overlap,
):
    with pytest.raises(TextChunkingError):
        chunk_text(
            "hello",
            chunk_size_chars=chunk_size,
            chunk_overlap_chars=chunk_overlap,
        )
