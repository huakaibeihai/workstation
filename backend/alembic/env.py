from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from backend.app.core.config import settings
from backend.app.core.database import Base
from backend.app.model.chunk_embedding import ChunkEmbedding
from backend.app.model.conversation import Conversation
from backend.app.model.document_chunk import DocumentChunk
from backend.app.model.message import Message
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    settings.DATABASE_URL.replace("%", "%%"),
)

target_metadata = Base.metadata


def include_object(
    _object,
    name: str | None,
    type_: str,
    _reflected: bool,
    _compare_to,
) -> bool:
    if (
        type_ == "index"
        and name == "ix_chunk_embeddings_embedding_hnsw"
        and context.get_context().dialect.name != "postgresql"
    ):
        return False

    return True


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
