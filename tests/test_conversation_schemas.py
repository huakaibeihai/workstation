from datetime import datetime, timezone
from backend.app.model.conversation import Conversation
from backend.app.model.message import Message
import pytest
from pydantic import ValidationError
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    MessageResponse,
    ConversationResponse,
    ConversationCreateResponse,
    ConversationListResponse,
    ConversationDetailResponse,
    ConversationRenameRequest,
    )


created_at = datetime.now(timezone.utc)

def test_conversation_create_request_preserves_valid_message():
    request = ConversationCreateRequest(
        message="  Explain dependency injection.  "
    )
    assert request.message == "  Explain dependency injection.  "

def test_conversation_create_request_rejects_whitespace_only_message():
    with pytest.raises(ValidationError):
        ConversationCreateRequest(message="   \n")

def test_conversation_create_response_reads_orm_attributes():
    conversation = Conversation(
        id=1,
        user_id=10,
        title="Explain dependency injection.",
        created_at=created_at,
        updated_at=created_at,
    )

    message = Message(
        id=2,
        conversation_id=1,
        role="user",
        content="Explain dependency injection.",
        created_at=created_at,
    )

    response = ConversationCreateResponse.model_validate(
        {
            "conversation": conversation,
            "message": message,
        }
    )


    assert response.conversation.id == 1
    assert response.conversation.title == "Explain dependency injection."
    assert response.message.id == 2
    assert response.message.conversation_id == 1
    assert response.message.role == "user"
    assert response.message.content == "Explain dependency injection."


def test_conversation_list_response_reads_orm_items():
    first = Conversation(
        id=1,
        user_id=10,
        title="First conversation",
        created_at=created_at,
        updated_at=created_at,
    )
    second = Conversation(
        id=2,
        user_id=10,
        title="Second conversation",
        created_at=created_at,
        updated_at=created_at,
    )

    response = ConversationListResponse.model_validate(
        {
            "items": [first, second],
            "limit": 20,
            "offset": 0,
        }
    )

    assert [item.id for item in response.items] == [1, 2]
    assert response.items[0].title == "First conversation"
    assert response.items[1].title == "Second conversation"
    assert response.limit == 20
    assert response.offset == 0


def test_conversation_detail_response():
    conversation = Conversation(
        id=1,
        user_id=10,
        title="First conversation",
        created_at=created_at,
        updated_at=created_at,
    )

    first_message = Message(
        id=1,
        conversation_id=1,
        role="user",
        content="First Message.",
        created_at=created_at,
    )
    second_message = Message(
        id=2,
        conversation_id=1,
        role="user",
        content="Second Message.",
        created_at=created_at,
    )

    response = ConversationDetailResponse.model_validate(
        {
            "conversation": conversation,
            "messages": [first_message, second_message],
        }
    )
    assert response.conversation.id == conversation.id
    assert len(response.messages) == 2
    assert response.messages[0].content == first_message.content
    assert response.messages[1].content == second_message.content


def test_conversation_rename_request_strips_title():
    request = ConversationRenameRequest(
        title="  Python dependency injection  "
    )

    assert request.title == "Python dependency injection"


def test_conversation_rename_request_accepts_trimmed_max_length():
    request = ConversationRenameRequest(
        title=f"  {'x' * 100}  "
    )

    assert request.title == "x" * 100


@pytest.mark.parametrize(
    "title",
    [
        "   \n",
        "x" * 101,
    ],
)
def test_conversation_rename_request_rejects_invalid_title(
    title,
):
    with pytest.raises(ValidationError):
        ConversationRenameRequest(title=title)
