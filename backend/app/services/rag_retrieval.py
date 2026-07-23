from dataclasses import dataclass

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Select, bindparam, select
from sqlalchemy.orm import Session

from backend.app.model.chunk_embedding import (
    EMBEDDING_VECTOR_DIMENSIONS,
    ChunkEmbedding,
)
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.services.vector_similarity import cosine_similarity


@dataclass(frozen=True)
class RetrievedSource:
    file_id: int
    filename: str
    chunk_id: int
    chunk_index: int
    content: str
    score: float


def build_postgresql_retrieval_statement(
    *,
    user_id: int,
    query_vector: list[float],
    model: str,
    dimensions: int,
    top_k: int,
) -> Select:
    query_parameter = bindparam(
        "rag_query_vector",
        value=query_vector,
        type_=VECTOR(EMBEDDING_VECTOR_DIMENSIONS),
    )
    distance = ChunkEmbedding.embedding.op("<=>")(
        query_parameter
    ).label("distance")
    return (
        select(
            StoredFile,
            DocumentChunk,
            distance,
        )
        .join(
            DocumentChunk,
            DocumentChunk.stored_file_id == StoredFile.id,
        )
        .join(
            ChunkEmbedding,
            ChunkEmbedding.document_chunk_id
            == DocumentChunk.id,
        )
        .where(
            StoredFile.user_id == user_id,
            ChunkEmbedding.model == model,
            ChunkEmbedding.dimensions == dimensions,
        )
        .order_by(
            distance.asc(),
            StoredFile.id.asc(),
            DocumentChunk.chunk_index.asc(),
            DocumentChunk.id.asc(),
        )
        .limit(top_k)
    )


def retrieve_user_sources(
    db: Session,
    *,
    user_id: int,
    query_vector: list[float],
    model: str,
    dimensions: int,
    top_k: int,
) -> list[RetrievedSource]:
    if db.get_bind().dialect.name == "postgresql":
        rows = db.execute(
            build_postgresql_retrieval_statement(
                user_id=user_id,
                query_vector=query_vector,
                model=model,
                dimensions=dimensions,
                top_k=top_k,
            )
        ).all()
        return [
            RetrievedSource(
                file_id=stored_file.id,
                filename=stored_file.original_filename,
                chunk_id=chunk.id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                score=max(-1.0, min(1.0, 1.0 - float(distance))),
            )
            for stored_file, chunk, distance in rows
        ]

    rows = db.execute(
        select(
            StoredFile,
            DocumentChunk,
            ChunkEmbedding,
        )
        .join(
            DocumentChunk,
            DocumentChunk.stored_file_id == StoredFile.id,
        )
        .join(
            ChunkEmbedding,
            ChunkEmbedding.document_chunk_id
            == DocumentChunk.id,
        )
        .where(
            StoredFile.user_id == user_id,
            ChunkEmbedding.model == model,
            ChunkEmbedding.dimensions == dimensions,
        )
    ).all()
    sources = [
        RetrievedSource(
            file_id=stored_file.id,
            filename=stored_file.original_filename,
            chunk_id=chunk.id,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            score=cosine_similarity(
                query_vector,
                embedding.embedding,
            ),
        )
        for stored_file, chunk, embedding in rows
    ]
    sources.sort(
        key=lambda source: (
            -source.score,
            source.file_id,
            source.chunk_index,
            source.chunk_id,
        )
    )
    return sources[:top_k]


def build_rag_prompt(
    query: str,
    sources: list[RetrievedSource],
) -> str:
    context = "\n\n".join(
        (
            f"[{index}] File: {source.filename}; "
            f"chunk_index: {source.chunk_index}\n"
            f"{source.content}"
        )
        for index, source in enumerate(sources, start=1)
    )
    return (
        "Answer the user's question using only the provided sources. "
        "Cite supporting sources with [1], [2], and so on. "
        "If the sources do not contain the answer, say that clearly.\n\n"
        f"Question:\n{query}\n\n"
        f"Sources:\n{context}"
    )
