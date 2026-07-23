from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.app.model.chunk_embedding import ChunkEmbedding


def test_embedding_column_uses_json_on_sqlite() -> None:
    sql = str(
        CreateTable(ChunkEmbedding.__table__).compile(
            dialect=sqlite.dialect(),
        )
    )

    assert "embedding JSON NOT NULL" in sql


def test_embedding_column_uses_fixed_vector_on_postgresql() -> None:
    embedding_type = ChunkEmbedding.__table__.c.embedding.type
    sql = str(
        CreateTable(ChunkEmbedding.__table__).compile(
            dialect=postgresql.dialect(),
        )
    )

    assert isinstance(
        embedding_type.dialect_impl(postgresql.dialect()),
        VECTOR,
    )
    assert "embedding VECTOR(768) NOT NULL" in sql


def test_postgresql_hnsw_index_uses_cosine_operations() -> None:
    index = next(
        item
        for item in ChunkEmbedding.__table__.indexes
        if item.name == "ix_chunk_embeddings_embedding_hnsw"
    )
    sql = str(
        CreateIndex(index).compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "USING hnsw" in sql
    assert "vector_cosine_ops" in sql
