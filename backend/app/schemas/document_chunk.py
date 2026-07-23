from pydantic import BaseModel


class FileChunkingResponse(BaseModel):
    file_id: int
    chunk_count: int
