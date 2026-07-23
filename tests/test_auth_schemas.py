import pytest
from pydantic import ValidationError

from backend.app.schemas.auth import (
    AuthTokenResponse,
    AuthUserResponse,
    RegisterRequest,
    LoginRequest,
)


def test_register_request_accepts_valid_payload():
    payload = RegisterRequest(
        email="user@example.com",
        password="strong-password",
        full_name="Test User",
    )

    assert payload.email == "user@example.com"
    assert payload.password == "strong-password"
    assert payload.full_name == "Test User"


def test_register_request_rejects_invalid_email():
    with pytest.raises(ValidationError):
        RegisterRequest(
            email="not-an-email",
            password="strong-password",
        )


def test_register_request_rejects_short_password():
    with pytest.raises(ValidationError):
        RegisterRequest(
            email="user@example.com",
            password="short",
        )


def test_auth_token_response_does_not_include_password():
    user = AuthUserResponse(
        id=1,
        email="user@example.com",
        full_name="Test User",
        is_active=True,
    )
    response = AuthTokenResponse(access_token="test-token", user=user)

    payload = response.model_dump()

    assert payload["access_token"] == "test-token"
    assert payload["token_type"] == "bearer"
    assert payload["user"]["email"] == "user@example.com"
    assert "password" not in payload["user"]


def test_register_request_rejects_password_over_72_bytes():
    password = "密" * 25

    assert len(password) == 25
    assert len(password.encode("utf-8")) == 75

    with pytest.raises(ValidationError):
        RegisterRequest(
            email="user@example.com",
            password=password,
        )


def test_login_request_rejects_password_over_72_bytes():
    password = "密" * 25

    with pytest.raises(ValidationError):
        LoginRequest(
            email="user@example.com",
            password=password,
        )