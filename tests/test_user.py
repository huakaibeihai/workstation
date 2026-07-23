from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.model.user import User


def test_database_can_create_and_read_user():
    engine = create_engine("sqlite:///:memory:")
    testing_session_local = sessionmaker(bind=engine)

    Base.metadata.create_all(bind=engine)

    with testing_session_local() as db:
        user = User(
            email="test@example.com",
            hashed_password="hashed-password",
            full_name="Test User",
        )

        db.add(user)
        db.commit()
        db.refresh(user)

        saved_user = db.scalar(
            select(User).where(User.email == "test@example.com")
        )

        assert user.id is not None
        assert saved_user is not None
        assert saved_user.email == "test@example.com"
        assert saved_user.hashed_password == "hashed-password"
        assert saved_user.full_name == "Test User"
        assert saved_user.is_active is True