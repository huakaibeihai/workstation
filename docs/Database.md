# Database 設計

作品集 runtime 使用 PostgreSQL 17 與 pgvector extension。SQLAlchemy
負責 ORM mapping，Alembic 是唯一的 runtime schema management 入口。
SQLite 只保留為 isolated test adapter。

## Database Configuration

Application 讀取標準 SQLAlchemy URL：

```text
DATABASE_URL=postgresql+psycopg://enterprise_ai:enterprise_ai@localhost:5432/enterprise_ai_workspace
```

`backend/app/core/database.py` 只在 SQLite URL 中加入
`check_same_thread=False`。PostgreSQL 使用 psycopg driver defaults，避免將
SQLite-only arguments 傳給 PostgreSQL driver。

## Schema Lifecycle

Application startup 不會建立或修改 tables。啟動 FastAPI 前必須執行：

```powershell
python -m alembic upgrade head
```

Initial migration 建立：

- `users`
- `conversations`
- `messages`
- `stored_files`
- `document_chunks`
- `chunk_embeddings`

PostgreSQL migration 同時啟用 `vector` extension 並建立 cosine HNSW index。
`Base.metadata.create_all()` 只允許在明確隔離的 SQLite tests 中使用，不能
代替 schema migration。

## Vector Storage

`ChunkEmbedding.embedding` 使用 dialect-aware column type：

- PostgreSQL：`VECTOR(768)`
- SQLite tests：`JSON`

PostgreSQL dimension 固定為目前
`Qwen/Qwen3-VL-Embedding-8B` 的 output contract。當 `DATABASE_URL`
是 PostgreSQL 時，configuration 會拒絕不是 `768` 的
`SILICONFLOW_EMBEDDING_DIMENSIONS`。

Vector index：

```text
ix_chunk_embeddings_embedding_hnsw
USING hnsw (embedding vector_cosine_ops)
```

此 Feature 已建立 production vector storage 與 index foundation。現有
per-file retrieval 仍使用 application-side ranking；database-side
cross-file retrieval 是下一個獨立 Feature。

## Ownership 與 Relationships

```text
User 1 -> N Conversation 1 -> N Message
User 1 -> N StoredFile 1 -> N DocumentChunk 1 -> 1 ChunkEmbedding
```

Resource ownership 來自 authenticated JWT subject 與 scoped SQL queries。
Foreign Keys 保護 referential integrity，但不能取代 authorization。

## Request Sessions

`get_db()` 為每個 request 建立一個 SQLAlchemy Session，並在 `finally`
中關閉。Business routes 管理自己的 transaction boundaries；database
operation 失敗時必須 `rollback()`。

切換至 PostgreSQL 不會改變既有 Session 與 transaction 規則。

## Test Isolation

API tests 使用 `StaticPool` 建立新的 in-memory SQLite database：

1. 在建立 `TestClient` 前明確建立 metadata。
2. 使用 FastAPI `dependency_overrides` 替換 `get_db()`。
3. Test 結束後 drop schema 並 dispose Engine。

Migration tests 還會：

- 將 temporary SQLite database upgrade 到 `head`
- 執行 `alembic check`
- downgrade 到 `base`
- compile PostgreSQL migration SQL 並驗證 pgvector DDL

Automated tests 不需要 local PostgreSQL，也不會呼叫付費 AI API。

## Current Limitations

- 舊 SQLite development data 不會遷移；PostgreSQL 使用 fresh database。
- Live PostgreSQL migration 需要 Docker 或另一個 reachable PostgreSQL。
- Current migration 是 initial portfolio schema，不包含 legacy data
  conversion。
- Per-file application-side ranking 將保留到 cross-file RAG Feature。
