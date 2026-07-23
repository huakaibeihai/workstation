import pytest

from backend.app.core.token import create_access_token, decode_access_token


def test_create_access_token_contains_subject():
    token = create_access_token(subject="1")

    payload = decode_access_token(token)

    assert payload["sub"] == "1"
    assert "exp" in payload


def test_decode_access_token_rejects_invalid_token():
    with pytest.raises(ValueError, match="Invalid access token"):
        decode_access_token("invalid-token")