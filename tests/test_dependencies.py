from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user_id, get_db
from backend.app.core.token import create_access_token


def test_get_current_user_id_returns_subject_from_token():
    token = create_access_token(subject="1")
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )

    user_id = get_current_user_id(credentials)

    assert user_id == 1


def test_get_current_user_id_rejects_invalid_token():
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="invalid-token",
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(credentials)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid access token."


def test_get_db_closes_session(monkeypatch):
    mock_db = Mock(spec=Session)

    monkeypatch.setattr(
        "backend.app.api.dependencies.SessionLocal",
        lambda: mock_db,
    )

    dependency = get_db()
    yielded_db = next(dependency)

    assert yielded_db is mock_db

    dependency.close()

    mock_db.close.assert_called_once()


def test_get_current_user_id_rejects_non_integer_subject():
    token = create_access_token(subject="not-a-user-id")
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(credentials)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid access token."