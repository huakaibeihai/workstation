import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User


def test_database_persists_ordered_document_chunks():
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with testing_session_local() as db:
        user = User(
            email="chunks@example.com",
            hashed_password="hashed-password",
        )
        db.add(user)
        db.flush()

        stored_file = StoredFile(
            user_id=user.id,
            original_filename="notes.txt",
            storage_key="12345678-1234-1234-1234-123456789abc",
            content_type="text/plain",
            size_bytes=10,
        )
        db.add(stored_file)
        db.flush()

        db.add_all(
            [
                DocumentChunk(
                    stored_file_id=stored_file.id,
                    chunk_index=0,
                    content="abcde",
                ),
                DocumentChunk(
                    stored_file_id=stored_file.id,
                    chunk_index=1,
                    content="efghi",
                ),
            ]
        )
        db.commit()

        chunks = db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.stored_file_id == stored_file.id
            )
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()

        assert [chunk.content for chunk in chunks] == [
            "abcde",
            "efghi",
        ]
        assert all(chunk.created_at is not None for chunk in chunks)

        db.add(
            DocumentChunk(
                stored_file_id=stored_file.id,
                chunk_index=1,
                content="duplicate",
            )
        )

        with pytest.raises(IntegrityError):
            db.commit()

        db.rollback()

    engine.dispose()
