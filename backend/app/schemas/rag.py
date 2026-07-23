from pydantic import BaseModel, Field, field_validator


class RagAskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)
    conversation_id: int | None = Field(default=None, gt=0)

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, query: object) -> object:
        if isinstance(query, str):
            return query.strip()

        return query


class RagCitation(BaseModel):
    citation_id: int
    file_id: int
    filename: str
    chunk_id: int
    chunk_index: int
    content: str
    score: float


class RagAskResponse(BaseModel):
    conversation_id: int
    answer: str
    citations: list[RagCitation]
