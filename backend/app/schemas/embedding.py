from pydantic import BaseModel


class FileEmbeddingResponse(BaseModel):
    file_id: int
    chunk_count: int
    model: str
    dimensions: int
