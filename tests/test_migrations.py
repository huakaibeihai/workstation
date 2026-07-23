import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import create_engine, inspect


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_initial_migration_upgrades_and_downgrades_sqlite(tmp_path) -> None:
    database_path = tmp_path / "migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    upgrade = _run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr

    engine = create_engine(database_url)
    assert set(inspect(engine).get_table_names()) == {
        "alembic_version",
        "chunk_embeddings",
        "conversations",
        "document_chunks",
        "messages",
        "stored_files",
        "users",
    }
    engine.dispose()

    check = _run_alembic(database_url, "check")
    assert check.returncode == 0, check.stderr
    assert "No new upgrade operations detected" in check.stdout

    downgrade = _run_alembic(database_url, "downgrade", "base")
    assert downgrade.returncode == 0, downgrade.stderr

    engine = create_engine(database_url)
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()


def test_postgresql_offline_migration_contains_vector_ddl() -> None:
    result = _run_alembic(
        "postgresql+psycopg://user:password@db/app",
        "upgrade",
        "head",
        "--sql",
    )

    assert result.returncode == 0, result.stderr
    assert "CREATE EXTENSION IF NOT EXISTS vector" in result.stdout
    assert "VECTOR(768)" in result.stdout
    assert "USING hnsw" in result.stdout
    assert "vector_cosine_ops" in result.stdout
