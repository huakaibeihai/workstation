import pytest
from pydantic import ValidationError

from backend.app.schemas.chat import ChatRequest, ChatResponse


def test_chat_request_accepts_valid_message():
    request = ChatRequest(
        message="What is dependency injection?"
    )

    assert request.message == "What is dependency injection?"


def test_chat_request_rejects_empty_message():
    with pytest.raises(ValidationError):
        ChatRequest(message="")


def test_chat_request_rejects_message_over_4000_characters():
    with pytest.raises(ValidationError):
        ChatRequest(message="a" * 4001)


def test_chat_request_rejects_whitespace_only_message():
    with pytest.raises(ValidationError):
        ChatRequest(message="   \n")


def test_chat_response_accepts_non_empty_answer():
    response = ChatResponse(
        answer="Dependency injection supplies required dependencies."
    )

    assert response.answer == (
        "Dependency injection supplies required dependencies."
    )
