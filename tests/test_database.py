from unittest.mock import patch

from backend.app.core.database import create_database_engine


def test_create_database_engine_configures_sqlite_driver() -> None:
    with patch("backend.app.core.database.create_engine") as create_engine:
        create_database_engine("sqlite:///test.db")

    create_engine.assert_called_once_with(
        "sqlite:///test.db",
        connect_args={"check_same_thread": False},
    )


def test_create_database_engine_uses_postgresql_defaults() -> None:
    database_url = "postgresql+psycopg://user:password@db/app"

    with patch("backend.app.core.database.create_engine") as create_engine:
        create_database_engine(database_url)

    create_engine.assert_called_once_with(database_url)
