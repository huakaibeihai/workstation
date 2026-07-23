import math

import numpy as np
import pytest

from backend.app.services.vector_similarity import (
    VectorCandidate,
    VectorSimilarityError,
    cosine_similarity,
    rank_candidates,
)


def test_cosine_similarity_accepts_pgvector_numpy_values():
    assert cosine_similarity(
        np.array([1.0, 0.0], dtype=np.float32),
        [1.0, 0.0],
    ) == pytest.approx(1.0)


def test_cosine_similarity_handles_common_vector_relationships():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == -1.0


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ([], []),
        ([1.0], [1.0, 2.0]),
        ([0.0, 0.0], [1.0, 0.0]),
        ([1.0, float("nan")], [1.0, 0.0]),
        ([1.0, True], [1.0, 0.0]),
    ],
)
def test_cosine_similarity_rejects_invalid_vectors(left, right):
    with pytest.raises(VectorSimilarityError):
        cosine_similarity(left, right)


def test_rank_candidates_returns_deterministic_top_k():
    candidates = [
        VectorCandidate(
            chunk_id=30,
            chunk_index=2,
            content="third",
            vector=[1.0, 1.0],
        ),
        VectorCandidate(
            chunk_id=20,
            chunk_index=1,
            content="second",
            vector=[0.0, 1.0],
        ),
        VectorCandidate(
            chunk_id=10,
            chunk_index=0,
            content="first",
            vector=[1.0, 0.0],
        ),
    ]

    ranked = rank_candidates(
        [1.0, 0.0],
        candidates,
        top_k=2,
    )

    assert [item.chunk_id for item in ranked] == [10, 30]
    assert ranked[0].score == 1.0
    assert ranked[1].score == pytest.approx(1 / math.sqrt(2))


def test_rank_candidates_breaks_score_ties_by_chunk_order():
    candidates = [
        VectorCandidate(
            chunk_id=30,
            chunk_index=2,
            content="third",
            vector=[1.0, 0.0],
        ),
        VectorCandidate(
            chunk_id=10,
            chunk_index=0,
            content="first",
            vector=[1.0, 0.0],
        ),
    ]

    ranked = rank_candidates(
        [1.0, 0.0],
        candidates,
        top_k=5,
    )

    assert [item.chunk_index for item in ranked] == [0, 2]


def test_rank_candidates_rejects_non_positive_top_k():
    with pytest.raises(VectorSimilarityError):
        rank_candidates([1.0], [], top_k=0)
