# Database Design

The portfolio runtime uses PostgreSQL 17 with the pgvector extension.
SQLAlchemy remains the ORM and Alembic is the only runtime schema-management
path. SQLite is retained as an isolated test adapter.

## Configuration

The application reads one SQLAlchemy URL:

```text
DATABASE_URL=postgresql+psycopg://enterprise_ai:enterprise_ai@localhost:5432/enterprise_ai_workspace
```

`backend/app/core/database.py` creates SQLite engines with
`check_same_thread=False`; PostgreSQL engines use driver defaults. This keeps a
single Session and ORM architecture across both dialects without sending
SQLite-only arguments to psycopg.

## Schema Lifecycle

Application startup does not create or modify tables. Apply the committed
schema before starting FastAPI:

```bash
python -m alembic upgrade head
```

The initial revision creates `users`, `conversations`, `messages`,
`stored_files`, `document_chunks`, and `chunk_embeddings`. On PostgreSQL the
revision also enables the `vector` extension and creates the cosine HNSW index.
`Base.metadata.create_all()` is limited to explicitly isolated SQLite tests;
it is not a migration tool.

## Vector Storage

`ChunkEmbedding.embedding` is dialect-aware:

- PostgreSQL: `VECTOR(768)`
- SQLite tests: `JSON`

The PostgreSQL dimension is fixed to the current
`Qwen/Qwen3-VL-Embedding-8B` output contract. Configuration rejects a
PostgreSQL runtime whose `SILICONFLOW_EMBEDDING_DIMENSIONS` is not `768`.

The index is:

```text
ix_chunk_embeddings_embedding_hnsw
USING hnsw (embedding vector_cosine_ops)
```

This Feature establishes indexed storage. Existing per-file retrieval still
uses its application-side implementation; database-side cross-file retrieval
is the next independent Feature.

## Ownership and Relationships

```text
User 1 -> N Conversation 1 -> N Message
User 1 -> N StoredFile 1 -> N DocumentChunk 1 -> 1 ChunkEmbedding
```

Ownership continues to come from the authenticated JWT subject and scoped SQL
queries. Foreign Keys protect referential integrity but do not replace
authorization.

## Request Sessions

`get_db()` creates one SQLAlchemy Session per request and closes it in a
`finally` block. Business routes own their transaction boundaries and roll
back failed database operations. Moving to PostgreSQL does not change these
existing rules.

## Test Isolation

Tests create a new in-memory SQLite database with `StaticPool`, explicitly
create metadata before each `TestClient`, override `get_db()`, and drop the
schema afterward. Migration tests additionally:

- upgrade a temporary SQLite file to `head`
- verify `alembic check`
- downgrade to `base`
- compile PostgreSQL migration SQL and verify pgvector DDL

No automated test requires a local PostgreSQL service or paid AI API.

## Current Limitations

- Existing SQLite development data is not migrated; PostgreSQL starts fresh.
- Live PostgreSQL migration execution requires Docker or another reachable
  PostgreSQL server.
- The current migration is an initial portfolio schema, not a legacy data
  conversion.
- Application-side per-file ranking remains until the cross-file RAG Feature.
