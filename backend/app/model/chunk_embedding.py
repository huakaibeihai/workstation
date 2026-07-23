from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    func,
)
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base

EMBEDDING_VECTOR_DIMENSIONS = 768
embedding_column_type = JSON().with_variant(
    VECTOR(EMBEDDING_VECTOR_DIMENSIONS),
    "postgresql",
)


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"
    __table_args__ = (
        Index(
            "ix_chunk_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={
                "embedding": "vector_cosine_ops",
            },
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    document_chunk_id: Mapped[int] = mapped_column(
        ForeignKey("document_chunks.id"),
        unique=True,
        index=True,
        nullable=False,
    )

    embedding: Mapped[list[float]] = mapped_column(
        embedding_column_type,
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    dimensions: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    embedded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
