from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
    )

    @field_validator("message")
    @classmethod
    def reject_whitespace_only_message(
        cls,
        message: str,
    ) -> str:
        if not message.strip():
            raise ValueError(
                "Message must contain non-whitespace characters."
            )

        return message

class ChatResponse(BaseModel):
    answer: str = Field(
        ...,
        min_length=1,
    )
