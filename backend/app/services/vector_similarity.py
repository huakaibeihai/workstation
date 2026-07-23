from dataclasses import dataclass
import math
from numbers import Real
from typing import Sequence


class VectorSimilarityError(Exception):
    pass


@dataclass(frozen=True)
class VectorCandidate:
    chunk_id: int
    chunk_index: int
    content: str
    vector: Sequence[Real]


@dataclass(frozen=True)
class RankedChunk:
    chunk_id: int
    chunk_index: int
    content: str
    score: float


def vector_norm(vector: Sequence[Real]) -> float:
    if len(vector) == 0:
        raise VectorSimilarityError("Vector must not be empty.")

    squared_sum = 0.0
    for value in vector:
        if (
            not isinstance(value, Real)
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise VectorSimilarityError(
                "Vector values must be finite numbers."
            )
        squared_sum += float(value) ** 2

    norm = math.sqrt(squared_sum)
    if norm == 0.0:
        raise VectorSimilarityError(
            "Vector norm must be greater than zero."
        )

    return norm


def cosine_similarity(
    left: Sequence[Real],
    right: Sequence[Real],
) -> float:
    if len(left) != len(right):
        raise VectorSimilarityError(
            "Vectors must have matching dimensions."
        )

    left_norm = vector_norm(left)
    right_norm = vector_norm(right)
    dot_product = sum(
        float(left_value) * float(right_value)
        for left_value, right_value in zip(
            left,
            right,
            strict=True,
        )
    )
    score = dot_product / (left_norm * right_norm)
    return max(-1.0, min(1.0, score))


def rank_candidates(
    query_vector: Sequence[Real],
    candidates: list[VectorCandidate],
    *,
    top_k: int,
) -> list[RankedChunk]:
    if top_k <= 0:
        raise VectorSimilarityError(
            "top_k must be greater than zero."
        )

    ranked = [
        RankedChunk(
            chunk_id=candidate.chunk_id,
            chunk_index=candidate.chunk_index,
            content=candidate.content,
            score=cosine_similarity(
                query_vector,
                candidate.vector,
            ),
        )
        for candidate in candidates
    ]
    ranked.sort(
        key=lambda item: (
            -item.score,
            item.chunk_index,
            item.chunk_id,
        )
    )
    return ranked[:top_k]
