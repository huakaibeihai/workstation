from backend.app.core.config import Settings
from pathlib import Path
import pytest
from pydantic import ValidationError

def test_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")

    fresh = Settings()

    assert fresh.ENVIRONMENT == "production"


def test_jwt_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret")
    monkeypatch.setenv("JWT_ALGORITHM", "HS512")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")

    fresh = Settings()

    assert fresh.JWT_SECRET_KEY == "test-secret"
    assert fresh.JWT_ALGORITHM == "HS512"
    assert fresh.ACCESS_TOKEN_EXPIRE_MINUTES == 60


def test_deepseek_settings_read_from_env(monkeypatch):
    monkeypatch.setenv(
        "DEEPSEEK_API_KEY",
        "test-deepseek-key",
    )
    monkeypatch.setenv(
        "DEEPSEEK_BASE_URL",
        "https://example.deepseek.test",
    )
    monkeypatch.setenv(
        "DEEPSEEK_MODEL",
        "deepseek-v4-flash",
    )
    monkeypatch.setenv(
        "DEEPSEEK_TIMEOUT_SECONDS",
        "60",
    )

    fresh = Settings()

    assert fresh.DEEPSEEK_API_KEY == "test-deepseek-key"
    assert (
        fresh.DEEPSEEK_BASE_URL
        == "https://example.deepseek.test"
    )
    assert fresh.DEEPSEEK_MODEL == "deepseek-v4-flash"
    assert fresh.DEEPSEEK_TIMEOUT_SECONDS == 60.0


def test_upload_settings_have_safe_defaults(
    monkeypatch,
):
    monkeypatch.delenv(
        "UPLOAD_DIRECTORY",
        raising=False,
    )
    monkeypatch.delenv(
        "MAX_UPLOAD_SIZE_BYTES",
        raising=False,
    )

    fresh = Settings(_env_file=None)

    assert fresh.UPLOAD_DIRECTORY == Path("uploads")
    assert fresh.MAX_UPLOAD_SIZE_BYTES == 1024 * 1024


def test_upload_settings_read_from_env(
    monkeypatch,
    tmp_path,
):
    upload_directory = tmp_path / "test-uploads"

    monkeypatch.setenv(
        "UPLOAD_DIRECTORY",
        str(upload_directory),
    )
    monkeypatch.setenv(
        "MAX_UPLOAD_SIZE_BYTES",
        "2048",
    )

    fresh = Settings(_env_file=None)

    assert fresh.UPLOAD_DIRECTORY == upload_directory
    assert fresh.MAX_UPLOAD_SIZE_BYTES == 2048


def test_chunk_settings_have_safe_defaults(monkeypatch):
    monkeypatch.delenv("CHUNK_SIZE_CHARS", raising=False)
    monkeypatch.delenv("CHUNK_OVERLAP_CHARS", raising=False)

    fresh = Settings(_env_file=None)

    assert fresh.CHUNK_SIZE_CHARS == 800
    assert fresh.CHUNK_OVERLAP_CHARS == 100


def test_chunk_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE_CHARS", "500")
    monkeypatch.setenv("CHUNK_OVERLAP_CHARS", "50")

    fresh = Settings(_env_file=None)

    assert fresh.CHUNK_SIZE_CHARS == 500
    assert fresh.CHUNK_OVERLAP_CHARS == 50


def test_chunk_settings_reject_overlap_not_smaller_than_size():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            CHUNK_SIZE_CHARS=100,
            CHUNK_OVERLAP_CHARS=100,
        )


def test_siliconflow_embedding_settings_have_safe_defaults(
    monkeypatch,
):
    for name in [
        "SILICONFLOW_API_KEY",
        "SILICONFLOW_BASE_URL",
        "SILICONFLOW_EMBEDDING_MODEL",
        "SILICONFLOW_EMBEDDING_DIMENSIONS",
        "SILICONFLOW_TIMEOUT_SECONDS",
    ]:
        monkeypatch.delenv(name, raising=False)

    fresh = Settings(_env_file=None)

    assert fresh.SILICONFLOW_API_KEY is None
    assert fresh.SILICONFLOW_BASE_URL == (
        "https://api.siliconflow.cn/v1/"
    )
    assert fresh.SILICONFLOW_EMBEDDING_MODEL == (
        "Qwen/Qwen3-VL-Embedding-8B"
    )
    assert fresh.SILICONFLOW_EMBEDDING_DIMENSIONS == 768
    assert fresh.SILICONFLOW_TIMEOUT_SECONDS == 60.0


def test_siliconflow_embedding_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-key")
    monkeypatch.setenv(
        "SILICONFLOW_BASE_URL",
        "https://embedding.example/v1",
    )
    monkeypatch.setenv(
        "SILICONFLOW_EMBEDDING_MODEL",
        "test-embedding-model",
    )
    monkeypatch.setenv("SILICONFLOW_EMBEDDING_DIMENSIONS", "3")
    monkeypatch.setenv("SILICONFLOW_TIMEOUT_SECONDS", "15")

    fresh = Settings(_env_file=None)

    assert fresh.SILICONFLOW_API_KEY == "test-key"
    assert fresh.SILICONFLOW_BASE_URL == "https://embedding.example/v1"
    assert fresh.SILICONFLOW_EMBEDDING_MODEL == "test-embedding-model"
    assert fresh.SILICONFLOW_EMBEDDING_DIMENSIONS == 3
    assert fresh.SILICONFLOW_TIMEOUT_SECONDS == 15.0


def test_postgresql_requires_fixed_embedding_dimensions():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            DATABASE_URL=(
                "postgresql+psycopg://user:password@db/app"
            ),
            SILICONFLOW_EMBEDDING_DIMENSIONS=3,
        )


def test_sqlite_allows_small_embedding_dimensions_for_tests():
    fresh = Settings(
        _env_file=None,
        DATABASE_URL="sqlite://",
        SILICONFLOW_EMBEDDING_DIMENSIONS=3,
    )

    assert fresh.SILICONFLOW_EMBEDDING_DIMENSIONS == 3
