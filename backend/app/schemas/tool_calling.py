from pydantic import BaseModel, Field, field_validator


class ToolAskRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, message: object) -> object:
        return message.strip() if isinstance(message, str) else message


class ToolExecutionResponse(BaseModel):
    name: str
    result: list[dict[str, object]]


class ToolAskResponse(BaseModel):
    answer: str
    tool: ToolExecutionResponse
