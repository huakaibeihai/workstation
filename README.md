# Enterprise AI Workspace

## Overview

Enterprise AI Workspace is an AI Application Engineer portfolio project. It
combines authentication, streaming chat, conversation history, file handling,
and a tested RAG foundation. The runtime schema uses PostgreSQL, pgvector, and
Alembic while automated tests remain isolated on SQLite.

## Tech Stack

- React
- FastAPI
- PostgreSQL
- Docker
- LLM

## API Endpoints

- `GET /api/v1/health`
- `GET /api/v1/metadata`
- `GET /api/v1/debug/error` (debug endpoint)
- `POST /api/v1/echo`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/chat`
- `POST /api/v1/chat/stream`
- `POST /api/v1/conversations`
- `POST /api/v1/files`
- `POST /api/v1/files/{file_id}/chunks`
- `POST /api/v1/files/{file_id}/embeddings`
- `POST /api/v1/files/{file_id}/search`

Detailed request and response contracts are documented in
[`docs/API.md`](docs/API.md).

## Configuration

Application settings are loaded from environment variables (and an optional
`.env` file) via `pydantic-settings`. Copy the template and adjust values as
needed:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

The real `.env` file is git-ignored; only `.env.example` is committed. The
portfolio configuration uses PostgreSQL through `DATABASE_URL`. Tests remain
isolated on SQLite and never use the development database.

Live chat requires `DEEPSEEK_API_KEY`. The default provider settings are:

```text
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_TIMEOUT_SECONDS=60
```

Chunk embedding generation requires `SILICONFLOW_API_KEY`. The current defaults
are:

```text
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1/
SILICONFLOW_EMBEDDING_MODEL=Qwen/Qwen3-VL-Embedding-8B
SILICONFLOW_EMBEDDING_DIMENSIONS=768
SILICONFLOW_TIMEOUT_SECONDS=60
```

## Backend Setup

```bash
pip install -r backend/requirements.txt
pip install pytest
```

## Start PostgreSQL and Apply Migrations

Start the pgvector-enabled PostgreSQL service:

```bash
docker compose up -d db
```

Create or update the schema before starting the application:

```bash
python -m alembic upgrade head
```

Useful migration checks:

```bash
python -m alembic current
python -m alembic check
```

The portfolio database is intentionally fresh. This project does not import
data from the earlier local SQLite learning database.

## Run Backend

```bash
uvicorn backend.main:app --reload
```

## Demonstrate Backend Streaming

Start the offline demo server, which uses a delayed Fake Provider and does not
call DeepSeek or consume API balance:

```powershell
python -m uvicorn scripts.streaming_demo_app:app --host 127.0.0.1 --port 8001
```

In a second terminal, disable client output buffering and call the real socket:

```powershell
curl.exe --no-buffer --json '{"message":"Hello"}' http://127.0.0.1:8001/api/v1/chat/stream
```

The first `delta` appears immediately, the second appears about two seconds
later, and the response ends with `done`. Interrupting the client after the
first event demonstrates cancellation and Provider cleanup.

## Chat Test Client

`scripts/chat_client.py` is a small Python CLI for testing the completed chat
APIs without a frontend. Streaming mode is the default:

```powershell
python scripts/chat_client.py "Explain dependency injection."
```

Call the non-streaming endpoint with:

```powershell
python scripts/chat_client.py "Explain dependency injection." --mode complete
```

To use the offline delayed demo server on port `8001`:

```powershell
python scripts/chat_client.py "Hello" --base-url http://127.0.0.1:8001/api/v1
```

The base URL can also be set through `CHAT_API_BASE_URL`. The client validates
messages, applies an explicit timeout, parses structured API errors, and
handles the project-owned `delta`, `error`, and `done` SSE events. It does not
retry AI requests automatically.

## Frontend Setup

```bash
cd frontend
npm install
```

The frontend uses React and Vite. For local development, Vite proxies `/api`
requests to `http://127.0.0.1:8000`, so start the backend before using chat.

## Run Frontend

```bash
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. The page demonstrates the existing
`POST /api/v1/chat` contract with explicit empty, loading, error, and success
states. Set `VITE_API_BASE_URL` only when the frontend should call a different
backend origin; that deployment also requires an appropriate backend CORS
policy.

## Run Tests

```bash
python -m pytest -q
```

## Documentation

- [`docs/API.md`](docs/API.md): backend API contract
- [`docs/Architecture.md`](docs/Architecture.md): current backend architecture
- [`docs/Decisions.md`](docs/Decisions.md): engineering decisions made so far
- [`docs/project-structure.md`](docs/project-structure.md): repository layout
- [`docs/learning-log.md`](docs/learning-log.md): learning notes
- [`docs/knowledge/rag-text-chunking.md`](docs/knowledge/rag-text-chunking.md):
  chunking behavior and transaction semantics
- [`docs/knowledge/rag-embeddings.md`](docs/knowledge/rag-embeddings.md):
  embedding provider, validation, and persistence boundaries

## Current Status

The project currently includes backend health check, metadata, echo, debug
error, and authentication endpoints with tests. Registration uses SQLAlchemy
and SQLite persistence with bcrypt password hashing, duplicate-email handling,
and transaction rollback. Login verifies stored bcrypt credentials, and
`/auth/me` resolves the JWT subject to the current database user.

Sprint 3 now includes a validated async chat endpoint behind a replaceable
`ChatProvider` boundary and a concrete DeepSeek provider. The provider uses a
request-scoped `httpx.AsyncClient`, explicit upstream error translation, and
offline `MockTransport` tests. Without `DEEPSEEK_API_KEY`, chat returns a
structured `503` response.

The project follows a backend-first architecture: backend APIs are developed as
independently testable and demonstrable capabilities. The frozen portfolio
roadmap now includes a focused frontend that connects only the completed
authentication, streaming, history, upload, and RAG workflows.

A minimal AI-assisted React chat page now provides a portfolio-friendly way to
exercise the completed chat API. API calls live in `frontend/src/api/chat.js`,
while React components model empty, loading, error, and success states.

Sprint 4 Backend Streaming is complete. `POST /api/v1/chat/stream` exposes a
project-owned `delta`/`error`/`done` SSE contract, validates Provider chunks,
prefetches the first chunk for stable pre-header errors, translates DeepSeek
stream failures, and propagates client cancellation through explicit async
generator cleanup. Offline unit/integration tests and a real-socket demo verify
the behavior.

Sprint 5 Conversation History is complete. Its Features add
`Conversation` and `Message` models, authenticated
`POST /api/v1/conversations`, and authenticated
`GET /api/v1/conversations`. Creation persists one Conversation and its first
User Message in a single transaction. Listing is scoped to the current User,
uses bounded `limit`/`offset` pagination, and orders deterministically by
`updated_at DESC, id DESC`. Authenticated
`GET /api/v1/conversations/{conversation_id}` loads one owned Conversation and
its Messages in `created_at ASC, id ASC` order without revealing cross-user
resource existence. Authenticated
`PATCH /api/v1/conversations/{conversation_id}` renames an owned Conversation
with trimmed 1-to-100-character validation, cross-user mutation protection, and
rollback-safe transaction handling. Authenticated
`DELETE /api/v1/conversations/{conversation_id}` removes its Messages and then
the owned Conversation in one transaction, returning an empty `204`. Sprint 5
is complete. Sprint 6 has completed authenticated UTF-8 text upload:
`POST /api/v1/files` validates `.txt` multipart content, stores exact bytes
under UUID keys, persists safe metadata, and compensates for database failure
by deleting an already-written file. Authenticated
`GET /api/v1/files/{file_id}/content` scopes access by ownership, reloads the
physical bytes, and returns strict UTF-8 text without exposing storage keys.
Authenticated file metadata listing, database-first deletion, raw download,
and HTTP byte ranges complete Sprint 6.

Sprint 7 RAG is active. Feature 1 adds authenticated
`POST /api/v1/files/{file_id}/chunks`, deterministic character-based overlap,
persisted ordered `DocumentChunk` rows, and atomic re-chunking. Feature 2 adds
authenticated `POST /api/v1/files/{file_id}/embeddings`, a provider-neutral
embedding boundary, SiliconFlow `Qwen/Qwen3-VL-Embedding-8B`, strict vector
validation, and rollback-safe `ChunkEmbedding` JSON persistence. Feature 2 and
its learning check are complete. Feature 3 adds authenticated per-file semantic
retrieval with query embeddings, cosine similarity, deterministic `top_k`, and
model/dimension compatibility checks. Feature 3 implementation, tests, and
documentation are complete.

Portfolio closeout Feature A adds PostgreSQL, the pgvector `VECTOR(768)` type,
a cosine HNSW index, an initial Alembic migration, and a pgvector-enabled
PostgreSQL Compose service. Application startup no longer calls
`Base.metadata.create_all()`; schema changes must be applied with Alembic.
SQLite remains only as the isolated test adapter. Cross-file retrieval,
citations, and answer generation are the next Feature.
