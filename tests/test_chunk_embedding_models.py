import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User


def test_database_persists_one_embedding_per_chunk():
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with testing_session_local() as db:
        user = User(
            email="embedding-model@example.com",
            hashed_password="hashed-password",
        )
        db.add(user)
        db.flush()
        stored_file = StoredFile(
            user_id=user.id,
            original_filename="notes.txt",
            storage_key="12345678-1234-1234-1234-123456789abc",
            content_type="text/plain",
            size_bytes=5,
        )
        db.add(stored_file)
        db.flush()
        chunk = DocumentChunk(
            stored_file_id=stored_file.id,
            chunk_index=0,
            content="hello",
        )
        db.add(chunk)
        db.flush()
        embedding = ChunkEmbedding(
            document_chunk_id=chunk.id,
            embedding=[0.1, 0.2, 0.3],
            model="Qwen/Qwen3-VL-Embedding-8B",
            dimensions=3,
        )
        db.add(embedding)
        db.commit()

        saved = db.scalar(
            select(ChunkEmbedding).where(
                ChunkEmbedding.document_chunk_id == chunk.id
            )
        )
        assert saved is not None
        assert saved.embedding == [0.1, 0.2, 0.3]
        assert saved.dimensions == 3
        assert saved.embedded_at is not None

        db.add(
            ChunkEmbedding(
                document_chunk_id=chunk.id,
                embedding=[0.4, 0.5, 0.6],
                model="Qwen/Qwen3-VL-Embedding-8B",
                dimensions=3,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    engine.dispose()
