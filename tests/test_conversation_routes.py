from backend.app.core.token import create_access_token
from unittest.mock import Mock
from sqlalchemy.exc import IntegrityError, OperationalError
import pytest
from sqlalchemy.orm import Session
from datetime import datetime, timezone
created_at = datetime.now(timezone.utc)
from datetime import datetime, timezone
from backend.app.api.dependencies import get_db
from backend.app.model.message import Message
from backend.app.api.routes.conversations import (
    create_conversation,
    get_conversation,
    list_conversations,
    rename_conversation,
    delete_conversation,
)
from backend.app.core.exceptions import AppError
from backend.app.model.user import User
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationRenameRequest,
)
from backend.app.model.conversation import Conversation


def test_create_conversation_returns_conversation_and_first_message(
    client,
):
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "user@example.com",
            "password": "strong-password",
            "full_name": "Test User",
        },
    )

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "user@example.com",
            "password": "strong-password",
        },
    )

    access_token = login_response.json()["access_token"]
    user_id = register_response.json()["id"]
    original_message = "  Explain dependency injection.  "

    response = client.post(
        "/api/v1/conversations",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
        json={
            "message": original_message,
        },
    )

    assert response.status_code == 201

    payload = response.json()

    assert payload["conversation"]["id"] is not None
    assert payload["conversation"]["title"] == (
        "Explain dependency injection."
    )
    assert payload["conversation"]["created_at"] is not None
    assert payload["conversation"]["updated_at"] is not None
    assert "user_id" not in payload["conversation"]

    assert payload["message"]["id"] is not None
    assert payload["message"]["conversation_id"] == (
        payload["conversation"]["id"]
    )
    assert payload["message"]["role"] == "user"
    assert payload["message"]["content"] == original_message
    assert payload["message"]["created_at"] is not None

    assert user_id == 1

def test_create_conversation_requires_authentication(client):
    response = client.post(
        "/api/v1/conversations",
        json={"message": "Hello"},
    )

    assert response.status_code == 401


def test_create_conversation_rejects_missing_current_user(client):
    access_token = create_access_token(subject="999")

    response = client.post(
        "/api/v1/conversations",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
        json={"message": "Hello"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "current_user_not_found",
            "message": "Current user not found.",
        }
    }


def test_create_conversation_rejects_inactive_current_user():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="inactive@example.com",
        hashed_password="stored-hash",
        full_name="Inactive User",
        is_active=False,
    )

    request = ConversationCreateRequest(
        message="Hello",
    )

    with pytest.raises(AppError) as exc_info:
        create_conversation(
            request=request,
            current_user_id=1,
            db=db,
        )

    db.get.assert_called_once_with(User, 1)
    db.add.assert_not_called()

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "inactive_user"
    assert (
        exc_info.value.message
        == "User account is inactive."
    )


def test_create_conversation_rolls_back_database_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="user@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )
    db.commit.side_effect = IntegrityError(
        "INSERT INTO messages",
        {},
        Exception("constraint violation"),
    )

    request = ConversationCreateRequest(
        message="Hello",
    )

    with pytest.raises(AppError) as exc_info:
        create_conversation(
            request=request,
            current_user_id=1,
            db=db,
        )

    db.rollback.assert_called_once()
    db.refresh.assert_not_called()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_persistence_error"
    assert (
        exc_info.value.message
        == "Unable to create conversation."
    )


def register_user_and_get_auth_headers(
    client,
    email="validation@example.com",
):
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
            "full_name": "Test User",
        },
    )

    user_id = register_response.json()["id"]
    access_token = create_access_token(subject=str(user_id))

    return {
        "Authorization": f"Bearer {access_token}",
    }

def test_create_conversation_rejects_invalid_token(client):
    response = client.post(
        "/api/v1/conversations",
        headers={
            "Authorization": "Bearer invalid-token",
        },
        json={"message": "Hello"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid access token.",
    }

@pytest.mark.parametrize(
    "message",
    [
        "   \n",
        "x" * 4001,
    ],
)
def test_create_conversation_rejects_invalid_message(
    client,
    message,
):
    headers = register_user_and_get_auth_headers(client)

    response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"message": message},
    )

    assert response.status_code == 422


def test_list_conversations_returns_empty_list(client):
    headers = register_user_and_get_auth_headers(client)

    response = client.get(
        "/api/v1/conversations",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "limit": 20,
        "offset": 0,
    }


def test_list_conversations_returns_only_current_user_items(
    client,
):
    current_user_headers = register_user_and_get_auth_headers(
        client,
        email="current@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="other@example.com",
    )

    first_response = client.post(
        "/api/v1/conversations",
        headers=current_user_headers,
        json={"message": "First conversation"},
    )
    second_response = client.post(
        "/api/v1/conversations",
        headers=current_user_headers,
        json={"message": "Second conversation"},
    )
    other_response = client.post(
        "/api/v1/conversations",
        headers=other_user_headers,
        json={"message": "Other user's conversation"},
    )

    response = client.get(
        "/api/v1/conversations",
        headers=current_user_headers,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert other_response.status_code == 201
    assert response.status_code == 200

    payload = response.json()
    item_ids = [item["id"] for item in payload["items"]]

    assert item_ids == [
        second_response.json()["conversation"]["id"],
        first_response.json()["conversation"]["id"],
    ]
    assert (
        other_response.json()["conversation"]["id"]
        not in item_ids
    )
    assert payload["limit"] == 20
    assert payload["offset"] == 0


def test_list_conversations_applies_limit_and_offset(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="pagination@example.com",
    )

    created_conversations = []

    for message in [
        "First conversation",
        "Second conversation",
        "Third conversation",
    ]:
        create_response = client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"message": message},
        )

        assert create_response.status_code == 201

        created_conversations.append(
            create_response.json()["conversation"]
        )
    response = client.get(
        "/api/v1/conversations?limit=1&offset=1",
        headers=headers,
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["items"] == [
        created_conversations[1]
    ]
    assert payload["limit"] == 1
    assert payload["offset"] == 1


@pytest.mark.parametrize(
    "query_string",
    [
        "limit=0",
        "limit=101",
        "offset=-1",
    ],
)
def test_list_conversations_rejects_invalid_pagination(
    client,
    query_string,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="query-validation@example.com",
    )

    response = client.get(
        f"/api/v1/conversations?{query_string}",
        headers=headers,
    )

    assert response.status_code == 422


def test_list_conversations_requires_authentication(client):
    response = client.get(
        "/api/v1/conversations",
    )

    assert response.status_code == 401


def test_list_conversations_rejects_missing_current_user(client):
    access_token = create_access_token(subject="999")

    response = client.get(
        "/api/v1/conversations",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "current_user_not_found",
            "message": "Current user not found.",
        }
    }


def test_list_conversations_rejects_inactive_current_user():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="inactive@example.com",
        hashed_password="stored-hash",
        full_name="Inactive User",
        is_active=False,
    )

    with pytest.raises(AppError) as exc_info:
        list_conversations(
            current_user_id=1,
            db=db,
            limit=20,
            offset=0,
        )

    db.get.assert_called_once_with(User, 1)
    db.scalars.assert_not_called()

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "inactive_user"
    assert (
        exc_info.value.message
        == "User account is inactive."
    )


def test_list_conversations_rolls_back_database_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="user@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )
    db.scalars.side_effect = OperationalError(
        "SELECT conversations",
        {},
        Exception("database unavailable"),
    )

    with pytest.raises(AppError) as exc_info:
        list_conversations(
            current_user_id=1,
            db=db,
            limit=20,
            offset=0,
        )

    db.rollback.assert_called_once()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_list_error"
    assert (
        exc_info.value.message
        == "Unable to list conversations."
    )


def test_get_conversation_returns_owned_conversation_with_messages(
    client,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="conversation-detail@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"message": "Explain dependency injection."},
    )

    assert create_response.status_code == 201

    created = create_response.json()
    conversation_id = created["conversation"]["id"]

    response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "conversation": created["conversation"],
        "messages": [created["message"]],
    }


def test_get_conversation_hides_other_user_conversation(client):
    owner_headers = register_user_and_get_auth_headers(
        client,
        email="detail-owner@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="detail-other@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=owner_headers,
        json={"message": "Private conversation"},
    )

    assert create_response.status_code == 201

    conversation_id = create_response.json()["conversation"]["id"]

    response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=other_user_headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "conversation_not_found",
            "message": "Conversation not found.",
        }
    }


def test_get_conversation_returns_not_found_for_unknown_id(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="unknown-conversation@example.com",
    )

    response = client.get(
        "/api/v1/conversations/999",
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "conversation_not_found",
            "message": "Conversation not found.",
        }
    }


@pytest.mark.parametrize(
    "conversation_id",
    [0, -1],
)
def test_get_conversation_rejects_invalid_id(
    client,
    conversation_id,
):
    headers = register_user_and_get_auth_headers(
        client,
        email=f"invalid-id-{conversation_id}@example.com",
    )

    response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert response.status_code == 422


def test_get_conversation_requires_authentication(client):
    response = client.get(
        "/api/v1/conversations/1",
    )

    assert response.status_code == 401



def test_get_conversation_rejects_missing_current_user(client):
    access_token = create_access_token(subject="999")

    response = client.get(
        "/api/v1/conversations/1",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "current_user_not_found",
            "message": "Current user not found.",
        }
    }


def test_get_conversation_rejects_inactive_current_user():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="inactive-detail@example.com",
        hashed_password="stored-hash",
        full_name="Inactive User",
        is_active=False,
    )

    with pytest.raises(AppError) as exc_info:
        get_conversation(
            conversation_id=1,
            current_user_id=1,
            db=db,
        )

    db.get.assert_called_once_with(User, 1)
    db.scalar.assert_not_called()
    db.scalars.assert_not_called()

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "inactive_user"
    assert (
        exc_info.value.message
        == "User account is inactive."
    )


def test_get_conversation_rolls_back_database_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="detail-database-error@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )
    db.scalar.side_effect = OperationalError(
        "SELECT conversations",
        {},
        Exception("database unavailable"),
    )

    with pytest.raises(AppError) as exc_info:
        get_conversation(
            conversation_id=1,
            current_user_id=1,
            db=db,
        )

    db.rollback.assert_called_once()
    db.scalars.assert_not_called()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_load_error"
    assert (
        exc_info.value.message
        == "Unable to load conversation."
    )


def test_get_conversation_rolls_back_message_query_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="message-query-error@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )
    db.scalar.return_value = Conversation(
        id=10,
        user_id=1,
        title="Test conversation",
    )
    db.scalars.side_effect = OperationalError(
        "SELECT messages",
        {},
        Exception("database unavailable"),
    )

    with pytest.raises(AppError) as exc_info:
        get_conversation(
            conversation_id=10,
            current_user_id=1,
            db=db,
        )

    db.rollback.assert_called_once()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_load_error"
    assert (
        exc_info.value.message
        == "Unable to load conversation."
    )


def test_get_conversation_orders_messages_by_created_at_and_id(
    client,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="message-order@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"message": "First message"},
    )

    assert create_response.status_code == 201

    created = create_response.json()
    conversation_id = created["conversation"]["id"]

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        later_message = Message(
            conversation_id=conversation_id,
            role="assistant",
            content="Later message",
            created_at=datetime(
                2031,
                1,
                1,
                tzinfo=timezone.utc,
            ),
        )
        same_time_first = Message(
            conversation_id=conversation_id,
            role="user",
            content="Same time first",
            created_at=datetime(
                2030,
                1,
                1,
                tzinfo=timezone.utc,
            ),
        )
        same_time_second = Message(
            conversation_id=conversation_id,
            role="assistant",
            content="Same time second",
            created_at=datetime(
                2030,
                1,
                1,
                tzinfo=timezone.utc,
            ),
        )

        db.add_all(
            [
                later_message,
                same_time_first,
                same_time_second,
            ]
        )
        db.commit()
    finally:
        db_generator.close()

    response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert response.status_code == 200

    assert [
        message["content"]
        for message in response.json()["messages"]
    ] == [
        "First message",
        "Same time first",
        "Same time second",
        "Later message",
    ]


def test_rename_conversation_updates_owned_conversation(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="rename-conversation@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"message": "Original conversation"},
    )

    assert create_response.status_code == 201

    created = create_response.json()
    conversation_id = created["conversation"]["id"]

    response = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
        json={
            "title": "  Renamed conversation  ",
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["id"] == conversation_id
    assert payload["title"] == "Renamed conversation"
    assert payload["created_at"] == (
        created["conversation"]["created_at"]
    )
    assert payload["updated_at"] is not None
    assert "user_id" not in payload

    detail_response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert detail_response.status_code == 200

    detail = detail_response.json()

    assert detail["conversation"]["title"] == (
        "Renamed conversation"
    )
    assert detail["messages"] == [
        created["message"],
    ]


def test_rename_conversation_hides_and_preserves_other_user_resource(
    client,
):
    owner_headers = register_user_and_get_auth_headers(
        client,
        email="rename-owner@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="rename-other@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=owner_headers,
        json={"message": "Private original title"},
    )

    assert create_response.status_code == 201

    conversation_id = create_response.json()["conversation"]["id"]

    rename_response = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        headers=other_user_headers,
        json={"title": "Unauthorized rename"},
    )

    assert rename_response.status_code == 404
    assert rename_response.json() == {
        "error": {
            "code": "conversation_not_found",
            "message": "Conversation not found.",
        }
    }

    detail_response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=owner_headers,
    )

    assert detail_response.status_code == 200
    assert (
        detail_response.json()["conversation"]["title"]
        == "Private original title"
    )



@pytest.mark.parametrize(
    ("conversation_id", "title"),
    [
        (1, "   \n"),
        (1, "x" * 101),
        (0, "Valid title"),
        (-1, "Valid title"),
    ],
)
def test_rename_conversation_rejects_invalid_input(
    client,
    conversation_id,
    title,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="rename-validation@example.com",
    )

    response = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
        json={"title": title},
    )

    assert response.status_code == 422


def test_rename_conversation_rolls_back_database_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="rename-database-error@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )
    conversation = Conversation(
        id=10,
        user_id=1,
        title="Original title",
        created_at=created_at,
        updated_at=created_at,
    )
    db.scalar.return_value = conversation
    db.commit.side_effect = OperationalError(
        "UPDATE conversations",
        {},
        Exception("database unavailable"),
    )

    request = ConversationRenameRequest(
        title="Renamed title",
    )

    with pytest.raises(AppError) as exc_info:
        rename_conversation(
            request=request,
            conversation_id=10,
            current_user_id=1,
            db=db,
        )

    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(conversation)
    db.commit.assert_called_once()
    db.rollback.assert_called_once()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_rename_error"
    assert (
        exc_info.value.message
        == "Unable to rename conversation."
    )


def test_delete_conversation_removes_owned_conversation(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="delete-conversation@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"message": "Conversation to delete"},
    )

    assert create_response.status_code == 201

    created = create_response.json()
    conversation_id = created["conversation"]["id"]
    message_id = created["message"]["id"]

    delete_response = client.delete(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204
    assert delete_response.content == b""

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        assert db.get(Message, message_id) is None
    finally:
        db_generator.close()

    detail_response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
    )

    assert detail_response.status_code == 404

    list_response = client.get(
        "/api/v1/conversations",
        headers=headers,
    )

    assert list_response.status_code == 200
    assert list_response.json()["items"] == []


def test_delete_conversation_preserves_other_user_resource(
    client,
):
    owner_headers = register_user_and_get_auth_headers(
        client,
        email="delete-owner@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="delete-other@example.com",
    )

    create_response = client.post(
        "/api/v1/conversations",
        headers=owner_headers,
        json={"message": "Private conversation"},
    )

    assert create_response.status_code == 201

    created = create_response.json()
    conversation_id = created["conversation"]["id"]

    delete_response = client.delete(
        f"/api/v1/conversations/{conversation_id}",
        headers=other_user_headers,
    )

    assert delete_response.status_code == 404
    assert delete_response.json() == {
        "error": {
            "code": "conversation_not_found",
            "message": "Conversation not found.",
        }
    }

    detail_response = client.get(
        f"/api/v1/conversations/{conversation_id}",
        headers=owner_headers,
    )

    assert detail_response.status_code == 200
    assert detail_response.json() == {
        "conversation": created["conversation"],
        "messages": [created["message"]],
    }


def test_delete_conversation_rolls_back_database_failure():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="delete-database-error@example.com",
        hashed_password="stored-hash",
        full_name="Test User",
        is_active=True,
    )

    conversation = Conversation(
        id=10,
        user_id=1,
        title="Conversation to delete",
    )
    db.scalar.return_value = conversation

    db.commit.side_effect = OperationalError(
        "DELETE conversations",
        {},
        Exception("database unavailable"),
    )

    with pytest.raises(AppError) as exc_info:
        delete_conversation(
            conversation_id=10,
            current_user_id=1,
            db=db,
        )

    db.execute.assert_called_once()
    db.delete.assert_called_once_with(conversation)
    db.commit.assert_called_once()
    db.rollback.assert_called_once()

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "conversation_delete_error"
    assert (
        exc_info.value.message
        == "Unable to delete conversation."
    )
