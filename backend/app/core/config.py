from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Enterprise AI Workspace API"
    API_VERSION: str = "v1"
    SERVICE_NAME: str = "enterprise-ai-workspace-backend"
    ENVIRONMENT: str = "development"
    ENABLE_DEBUG_ROUTES: bool = True
    LOG_LEVEL: str = "INFO"
    JWT_SECRET_KEY: str = "dev-secret-key-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DATABASE_URL: str = "sqlite:///./enterprise_ai_workspace.db"
    POSTGRES_DB: str = "enterprise_ai_workspace"
    POSTGRES_USER: str = "enterprise_ai"
    POSTGRES_PASSWORD: str = "enterprise_ai"
    DEEPSEEK_API_KEY: str | None = None
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-v4-flash"
    DEEPSEEK_TIMEOUT_SECONDS: float = 60.0
    UPLOAD_DIRECTORY: Path = Path("uploads")
    MAX_UPLOAD_SIZE_BYTES: int = Field(
        default=1024 * 1024,
        gt=0,
    )
    CHUNK_SIZE_CHARS: int = Field(default=800, gt=0)
    CHUNK_OVERLAP_CHARS: int = Field(default=100, ge=0)
    SILICONFLOW_API_KEY: str | None = None
    SILICONFLOW_BASE_URL: str = "https://api.siliconflow.cn/v1/"
    SILICONFLOW_EMBEDDING_MODEL: str = (
        "Qwen/Qwen3-VL-Embedding-8B"
    )
    SILICONFLOW_EMBEDDING_DIMENSIONS: int = Field(
        default=768,
        gt=0,
    )
    SILICONFLOW_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        gt=0,
    )
    model_config = SettingsConfigDict(env_file=".env")

    @model_validator(mode="after")
    def validate_chunk_configuration(self) -> "Settings":
        if self.CHUNK_OVERLAP_CHARS >= self.CHUNK_SIZE_CHARS:
            raise ValueError(
                "CHUNK_OVERLAP_CHARS must be smaller than "
                "CHUNK_SIZE_CHARS."
            )

        if (
            self.DATABASE_URL.startswith("postgresql")
            and self.SILICONFLOW_EMBEDDING_DIMENSIONS != 768
        ):
            raise ValueError(
                "PostgreSQL vector storage requires "
                "SILICONFLOW_EMBEDDING_DIMENSIONS=768."
            )

        return self


settings = Settings()
