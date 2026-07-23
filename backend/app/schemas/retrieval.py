from pydantic import BaseModel, Field, field_validator


class FileSearchRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
    )
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, query: object) -> object:
        if isinstance(query, str):
            return query.strip()

        return query


class FileSearchItem(BaseModel):
    chunk_id: int
    chunk_index: int
    content: str
    score: float


class FileSearchResponse(BaseModel):
    file_id: int
    items: list[FileSearchItem]
