import json
import math

import httpx

from backend.app.services.embedding_provider import (
    EmbeddingBatch,
    EmbeddingProviderError,
    EmbeddingProviderInvalidResponseError,
)


class SiliconFlowEmbeddingProvider:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        api_key: str,
        model: str,
        dimensions: int,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions

    async def embed_texts(
        self,
        texts: list[str],
    ) -> EmbeddingBatch:
        if not texts or any(text == "" for text in texts):
            raise EmbeddingProviderError(
                "Embedding input must contain non-empty text."
            )

        try:
            response = await self._client.post(
                "embeddings",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                },
                json={
                    "model": self._model,
                    "input": texts,
                    "encoding_format": "float",
                    "dimensions": self._dimensions,
                    "truncate": "right",
                },
            )
        except httpx.RequestError as error:
            raise EmbeddingProviderError(
                "SiliconFlow embedding request failed."
            ) from error

        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise EmbeddingProviderError(
                f"SiliconFlow returned HTTP {response.status_code}."
            ) from error

        try:
            payload = response.json()
        except json.JSONDecodeError as error:
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned invalid embedding JSON."
            ) from error

        return self._parse_embedding_response(
            payload,
            expected_count=len(texts),
        )

    def _parse_embedding_response(
        self,
        payload: object,
        *,
        expected_count: int,
    ) -> EmbeddingBatch:
        if not isinstance(payload, dict):
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned an invalid embedding response."
            )

        if payload.get("object") != "list":
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned an invalid embedding response."
            )

        response_model = payload.get("model")
        data = payload.get("data")

        if response_model != self._model or not isinstance(data, list):
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned an invalid embedding response."
            )

        if len(data) != expected_count:
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned an invalid embedding count."
            )

        ordered_vectors: list[list[float] | None] = [
            None
        ] * expected_count

        for item in data:
            if not isinstance(item, dict):
                raise EmbeddingProviderInvalidResponseError(
                    "SiliconFlow returned an invalid embedding item."
                )

            index = item.get("index")
            embedding = item.get("embedding")

            if (
                not isinstance(index, int)
                or isinstance(index, bool)
                or not 0 <= index < expected_count
                or ordered_vectors[index] is not None
                or not isinstance(embedding, list)
                or len(embedding) != self._dimensions
            ):
                raise EmbeddingProviderInvalidResponseError(
                    "SiliconFlow returned an invalid embedding item."
                )

            vector: list[float] = []
            for value in embedding:
                if (
                    not isinstance(value, (int, float))
                    or isinstance(value, bool)
                    or not math.isfinite(value)
                ):
                    raise EmbeddingProviderInvalidResponseError(
                        "SiliconFlow returned an invalid embedding value."
                    )
                vector.append(float(value))

            ordered_vectors[index] = vector

        if any(vector is None for vector in ordered_vectors):
            raise EmbeddingProviderInvalidResponseError(
                "SiliconFlow returned incomplete embeddings."
            )

        return EmbeddingBatch(
            model=response_model,
            dimensions=self._dimensions,
            vectors=[
                vector
                for vector in ordered_vectors
                if vector is not None
            ],
        )
