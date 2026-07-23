from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User


def test_database_can_persist_stored_file_metadata():
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)

    Base.metadata.create_all(bind=engine)

    with testing_session_local() as db:
        user = User(
            email="file-owner@example.com",
            hashed_password="hashed-password",
            full_name="File Owner",
        )
        db.add(user)
        db.flush()

        stored_file = StoredFile(
            user_id=user.id,
            original_filename="notes.txt",
            storage_key=(
                "12345678-1234-1234-1234-123456789abc"
            ),
            content_type="text/plain",
            size_bytes=12,
        )

        db.add(stored_file)
        db.commit()
        db.refresh(stored_file)

        saved_file = db.scalar(
            select(StoredFile).where(
                StoredFile.storage_key
                == stored_file.storage_key
            )
        )

        assert saved_file is not None
        assert saved_file.id is not None
        assert saved_file.user_id == user.id
        assert saved_file.original_filename == "notes.txt"
        assert saved_file.content_type == "text/plain"
        assert saved_file.size_bytes == 12
        assert saved_file.created_at is not None