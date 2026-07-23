from dataclasses import dataclass
import math
from typing import Protocol


@dataclass(frozen=True)
class EmbeddingBatch:
    model: str
    dimensions: int
    vectors: list[list[float]]


class EmbeddingProvider(Protocol):
    async def embed_texts(
        self,
        texts: list[str],
    ) -> EmbeddingBatch:
        ...


class EmbeddingProviderError(Exception):
    pass


class EmbeddingProviderInvalidResponseError(
    EmbeddingProviderError
):
    pass


def is_valid_embedding_batch(
    batch: object,
    *,
    expected_count: int,
) -> bool:
    if not isinstance(batch, EmbeddingBatch):
        return False

    if (
        not batch.model
        or batch.dimensions <= 0
        or len(batch.vectors) != expected_count
    ):
        return False

    for vector in batch.vectors:
        if (
            not isinstance(vector, list)
            or len(vector) != batch.dimensions
        ):
            return False

        for value in vector:
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
            ):
                return False

    return True
