from unittest.mock import Mock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.routes.auth import get_me, login_user, register_user
from backend.app.core.exceptions import AppError
from backend.app.core.security import hash_password
from backend.app.core.token import create_access_token, decode_access_token
from backend.app.model.user import User
from backend.app.schemas.auth import LoginRequest, RegisterRequest


def test_register_user_returns_safe_user_response(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "user@example.com",
            "password": "strong-password",
            "full_name": "Test User",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "email": "user@example.com",
        "full_name": "Test User",
        "is_active": True,
    }


def test_register_user_rejects_invalid_email(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "not-an-email",
            "password": "strong-password",
        },
    )

    assert response.status_code == 422



def test_login_user_returns_token_for_stored_user(client):
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "user@example.com",
            "password": "strong-password",
            "full_name": "Stored User",
        },
    )

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "user@example.com",
            "password": "strong-password",
        },
    )

    payload = login_response.json()
    token_payload = decode_access_token(payload["access_token"])
    registered_user = register_response.json()

    assert register_response.status_code == 200
    assert login_response.status_code == 200
    assert token_payload["sub"] == str(registered_user["id"])
    assert payload["token_type"] == "bearer"
    assert payload["user"] == registered_user


def test_login_user_rejects_short_password(client):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "user@example.com",
            "password": "short",
        },
    )

    assert response.status_code == 422


def test_get_me_returns_stored_user(client):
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

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200
    assert response.json() == register_response.json()


def test_get_me_rejects_invalid_token(client):
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid access token.",
    }


def test_register_user_persists_multiple_users(client):
    first_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "first@example.com",
            "password": "strong-password",
            "full_name": "First User",
        },
    )

    second_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "second@example.com",
            "password": "strong-password",
            "full_name": "Second User",
        },
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert first_response.json()["id"] == 1
    assert second_response.json()["id"] == 2


def test_register_user_rejects_duplicate_email(client):
    request_body = {
        "email": "duplicate@example.com",
        "password": "strong-password",
        "full_name": "Test User",
    }

    first_response = client.post(
        "/api/v1/auth/register",
        json=request_body,
    )
    duplicate_response = client.post(
        "/api/v1/auth/register",
        json=request_body,
    )

    assert first_response.status_code == 200
    assert duplicate_response.status_code == 409
    assert duplicate_response.json() == {
        "error": {
            "code": "email_already_registered",
            "message": "Email is already registered.",
        }
    }


def test_register_user_rolls_back_on_integrity_error():
    db = Mock(spec=Session)
    db.scalar.return_value = None
    db.commit.side_effect = IntegrityError(
        "INSERT INTO users",
        {},
        Exception("constraint violation"),
    )

    register_request = RegisterRequest(
        email="user@example.com",
        password="strong-password",
        full_name="Test User",
    )

    with pytest.raises(AppError) as exc_info:
        register_user(register_request, db)

    db.rollback.assert_called_once()
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "registration_conflict"
    assert (
        exc_info.value.message
        == "Unable to register user due to a data conflict."
    )


def test_login_user_rejects_unknown_email(client):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "missing@example.com",
            "password": "strong-password",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "invalid_credentials",
            "message": "Invalid email or password.",
        }
    }


def test_login_user_rejects_wrong_password(client):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "user@example.com",
            "password": "correct-password",
            "full_name": "Test User",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "user@example.com",
            "password": "wrong-password",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "invalid_credentials",
            "message": "Invalid email or password.",
        }
    }


def test_login_user_rejects_inactive_user():
    db = Mock(spec=Session)
    db.scalar.return_value = User(
        id=1,
        email="inactive@example.com",
        hashed_password=hash_password("strong-password"),
        full_name="Inactive User",
        is_active=False,
    )

    login_request = LoginRequest(
        email="inactive@example.com",
        password="strong-password",
    )

    with pytest.raises(AppError) as exc_info:
        login_user(login_request, db)

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "inactive_user"
    assert exc_info.value.message == "User account is inactive."


def test_get_me_rejects_missing_user(client):
    access_token = create_access_token(subject="999")

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "current_user_not_found",
            "message": "Current user not found.",
        }
    }


def test_get_me_rejects_inactive_user():
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="inactive@example.com",
        hashed_password="stored-hash",
        full_name="Inactive User",
        is_active=False,
    )

    with pytest.raises(AppError) as exc_info:
        get_me(current_user_id=1, db=db)

    db.get.assert_called_once_with(User, 1)
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "inactive_user"
    assert exc_info.value.message == "User account is inactive."