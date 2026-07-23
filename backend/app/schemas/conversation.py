from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.schemas.chat import ChatRequest


class ConversationCreateRequest(ChatRequest):
    pass


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str
    created_at: datetime


class ConversationCreateResponse(BaseModel):
    conversation: ConversationResponse
    message: MessageResponse


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    limit: int
    offset: int


class ConversationDetailResponse(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]

class ConversationRenameRequest(BaseModel):
    title: str = Field(
        ...,
        min_length=1,
        max_length=100,
    )

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(
        cls,
        title: object,
    ) -> object:
        if isinstance(title, str):
            return title.strip()

        return title
