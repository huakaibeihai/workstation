from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.model.conversation import Conversation
from backend.app.model.message import Message
from backend.app.model.user import User


def test_database_can_persist_conversation_with_first_message():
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
        db.flush()

        conversation = Conversation(
            user_id=user.id,
            title="Explain dependency injection.",
        )
        db.add(conversation)
        db.flush()

        message = Message(
            conversation_id=conversation.id,
            role="user",
            content="Explain dependency injection.",
        )
        db.add(message)

        db.commit()

        saved_conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation.id
            )
        )
        saved_message = db.scalar(
            select(Message).where(
                Message.conversation_id == conversation.id
            )
        )

        assert saved_conversation is not None
        assert saved_message is not None
        assert saved_conversation.user_id == user.id
        assert saved_message.conversation_id == saved_conversation.id
        assert saved_message.role == "user"
        assert saved_message.content == "Explain dependency injection."
        assert saved_conversation.created_at is not None
        assert saved_message.created_at is not None

    engine.dispose()