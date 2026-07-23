# Architecture

This document describes the current backend architecture.

## Backend Entry Point

The public ASGI entry point is:

```text
backend/main.py
```

It imports the FastAPI application from:

```text
backend/app/main.py
```

This keeps the external startup command stable:

```bash
uvicorn backend.main:app --reload
```

## Application Factory

`backend/app/main.py` exposes `create_app()`.

The factory is responsible for:

- creating the `FastAPI` instance
- registering API routers
- registering application-level exception handlers
- conditionally enabling debug routes

The module also creates a default `app` instance for Uvicorn.

## Routing Layer

Route modules live in:

```text
backend/app/api/routes/
```

Current routes:

- `health.py`: service health check
- `metadata.py`: runtime project metadata
- `echo.py`: request validation example endpoint
- `auth.py`: authentication route contracts
- `debug.py`: controlled error endpoint for local debugging
- `chat.py`: validated async chat endpoint and provider error mapping
- `conversations.py`: authenticated Conversation creation, owned listing,
  owned detail loading, rename, and delete
- `files.py`: authenticated multipart text upload, validation/error mapping,
  physical storage, metadata persistence, compensating cleanup, and scoped
  stored-text content loading
- `file_chunks.py`: authenticated deterministic chunk creation and atomic
  replacement
- `file_embeddings.py`: authenticated provider orchestration, response
  validation, and atomic embedding replacement
- `file_search.py`: authenticated query embedding, compatibility checks, and
  application-side semantic ranking
- `rag.py`: authenticated cross-file retrieval, grounded answer generation,
  citations, and Conversation persistence
- `tools.py`: bounded model -> tool -> execution -> final-answer loop

Each route module owns an `APIRouter`. `create_app()` attaches those routers to
the FastAPI application with `app.include_router(...)`.

All current backend API routes are mounted under the versioned prefix:

```text
/api/v1
```

Versioning is applied when routers are included in `create_app()`, not inside
individual route modules. This keeps route files focused on resource paths and
lets the application layer control public API versioning.

## Schema Layer

Request and response models live in:

```text
backend/app/schemas/
```

Current schemas:

- `EchoRequest`
- `EchoResponse`
- `RegisterRequest`
- `LoginRequest`
- `AuthUserResponse`
- `AuthTokenResponse`
- `ChatRequest`
- `ChatResponse`
- `ConversationCreateRequest`
- `ConversationResponse`
- `MessageResponse`
- `ConversationCreateResponse`
- `ConversationListResponse`
- `ConversationDetailResponse`
- `ConversationRenameRequest`
- `StoredFileResponse`
- `FileChunkingResponse`
- `FileEmbeddingResponse`
- `FileSearchRequest`
- `FileSearchItem`
- `FileSearchResponse`
- `RagAskRequest`
- `RagCitation`
- `RagAskResponse`

Schemas use Pydantic validation so route handlers receive already-validated
data.

## Configuration Layer

Application settings live in:

```text
backend/app/core/config.py
```

Settings are loaded with `pydantic-settings` from environment variables and an
optional `.env` file.

Current settings:

- `PROJECT_NAME`
- `API_VERSION`
- `SERVICE_NAME`
- `ENVIRONMENT`
- `ENABLE_DEBUG_ROUTES`
- `LOG_LEVEL`
- `JWT_SECRET_KEY`
- `JWT_ALGORITHM`
- `ACCESS_TOKEN_EXPIRE_MINUTES`
- `DATABASE_URL`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `DEEPSEEK_API_KEY`
- `DEEPSEEK_BASE_URL`
- `DEEPSEEK_MODEL`
- `DEEPSEEK_TIMEOUT_SECONDS`
- `UPLOAD_DIRECTORY`
- `MAX_UPLOAD_SIZE_BYTES`
- `CHUNK_SIZE_CHARS`
- `CHUNK_OVERLAP_CHARS`
- `SILICONFLOW_API_KEY`
- `SILICONFLOW_BASE_URL`
- `SILICONFLOW_EMBEDDING_MODEL`
- `SILICONFLOW_EMBEDDING_DIMENSIONS`
- `SILICONFLOW_TIMEOUT_SECONDS`

## Security Layer

Security helpers live in:

```text
backend/app/core/security.py
backend/app/core/token.py
```

Current helpers:

- `hash_password`: hashes a plain-text password with bcrypt.
- `verify_password`: verifies a plain-text password against a stored bcrypt
  hash.
- `create_access_token`: creates a signed JWT access token.
- `decode_access_token`: decodes and validates a JWT access token.

`/auth/register` uses persistent storage and bcrypt password hashing.
`/auth/login` loads the stored user, verifies credentials, checks account state,
and signs a JWT for the stored user id. `/auth/me` validates that token and
loads the current database user.

## Dependency Layer

API dependencies live in:

```text
backend/app/api/dependencies.py
```

Current dependencies:

- `get_db`: creates a request-scoped SQLAlchemy Session and closes it after the
  request.
- `get_current_user_id`: reads a Bearer token from the `Authorization` header,
  decodes it, and returns the token `sub` value as the current user id.
- `require_active_user`: loads the current User and applies the shared missing
  and inactive-account contract used by Conversation and File routes.
- `get_chat_provider`: validates DeepSeek configuration, creates a
  request-scoped `httpx.AsyncClient`, yields a `DeepSeekChatProvider`, and
  closes the client when the request ends.
- `get_embedding_provider`: validates SiliconFlow configuration, creates a
  request-scoped `httpx.AsyncClient`, yields a
  `SiliconFlowEmbeddingProvider`, and closes the client when the request ends.

`GET /api/v1/auth/me` uses `get_current_user_id`, converts the JWT subject to an
integer, and loads the current `User` through a request-scoped Session.

## Chat Provider Layer

Chat provider contracts live in:

```text
backend/app/services/chat_provider.py
```

`ChatProvider` is a structural `Protocol` with two async capabilities:

```text
generate_reply(message: str) -> str
stream_reply(message: str) -> AsyncGenerator[str, None]
```

`POST /api/v1/chat` receives a provider through FastAPI dependency injection.
The concrete adapter lives in:

```text
backend/app/services/deepseek_provider.py
```

`DeepSeekChatProvider` builds the DeepSeek request, checks HTTP status, parses
the response, validates the answer, and translates upstream failures into
`ChatProviderError`. Tests either replace the dependency with deterministic
fake providers or replace only the outbound HTTP transport with
`httpx.MockTransport`.

Sprint 4 extends the provider boundary with a closable
`stream_reply(message) -> AsyncGenerator[str, None]` contract.
`DeepSeekChatProvider.stream_reply` requests upstream SSE with `stream=true`,
keeps the HTTP response unbuffered through `AsyncClient.stream()`, and
consumes lines with `aiter_lines()`.

`POST /api/v1/chat/stream` prefetches the first chunk before returning
`StreamingResponse`. Failures before response headers become stable HTTP
errors; failures after streaming begins become project-owned SSE `error`
events. The route validates every Provider chunk at its public trust boundary;
valid content is normalized into `delta` events followed by `done`.

The nested downstream generator closes the Provider generator in `finally`.
This propagates client cancellation to the upstream HTTP response, while the
request-scoped dependency remains responsible for closing the `AsyncClient`.

## Persistence Layer

Database infrastructure lives in:

```text
backend/app/core/database.py
```

ORM models live in:

```text
backend/app/model/user.py
backend/app/model/conversation.py
backend/app/model/message.py
backend/app/model/stored_file.py
backend/app/model/document_chunk.py
backend/app/model/chunk_embedding.py
```

`User 1 -> N Conversation 1 -> N Message` is represented through
`Conversation.user_id` and `Message.conversation_id` Foreign Keys.
`POST /api/v1/conversations` derives ownership from the JWT subject, verifies
current User state, flushes the Conversation to obtain its id, and commits the
Conversation and first User Message together. SQLAlchemy write failures roll
back the shared transaction.

`GET /api/v1/conversations` verifies current User state, filters by the JWT
subject, orders by `updated_at DESC, id DESC`, and applies bounded
`limit`/`offset` pagination before materializing ORM rows. It returns
Conversation summaries only.

`GET /api/v1/conversations/{conversation_id}` scopes the Conversation lookup by
both resource id and JWT subject, then loads Messages through the same
request-scoped Session in `created_at ASC, id ASC` order. Missing and cross-user
resources intentionally share the same public `404` contract.

`PATCH /api/v1/conversations/{conversation_id}` reuses the scoped ownership
lookup, normalizes and validates the requested title, then performs
`flush -> refresh -> response conversion -> commit`. Preparing the response
before commit avoids a post-commit refresh failure producing an ambiguous
client-visible outcome.

`DELETE /api/v1/conversations/{conversation_id}` performs a scoped ownership
lookup, executes an explicit bulk delete for child Messages, marks the loaded
Conversation for deletion, and commits both changes once. It returns an empty
`204` and does not rely on undeclared database cascade behavior.

Sprint 6 introduces a `StoredFile` metadata boundary, a pure
`validate_text_file(...)` service, and `LocalFileStorage`. Validation has no
FastAPI, database, or filesystem dependency. Storage writes exact bytes under a
generated UUID key and never uses the original filename as a physical path.

`POST /api/v1/files` reads at most the configured limit plus one byte, maps
service validation codes to HTTP responses, writes the physical file, then
persists metadata through the request Session. If SQLAlchemy persistence fails,
the route rolls back and performs compensating file deletion because filesystem
writes are outside the database transaction. A cleanup failure is logged while
the primary `file_persistence_error` remains the public response.

`GET /api/v1/files/{file_id}/content` scopes metadata lookup by both public
resource id and authenticated User id, resolves the internal UUID key, reads
bytes through `LocalFileStorage`, and parses strict UTF-8 through the pure
`text_parser` service. Missing and cross-user resources share one `404`;
database, physical-read, and corrupted-content failures remain distinct `500`
contracts.

Sprint 7 adds the `DocumentChunk` persistence boundary:

```text
StoredFile 1 -> N DocumentChunk
```

`POST /api/v1/files/{file_id}/chunks` reuses JWT ownership, active-user checks,
local byte loading, and strict UTF-8 parsing. The pure `chunk_text(...)` service
then creates deterministic character-based chunks with explicit overlap and
zero-based indexes. The route deletes previous chunks and inserts the new set
before one final commit, so a SQLAlchemy failure can roll back the complete
replacement. The public response exposes only `file_id` and `chunk_count`.

Feature 2 adds a separate embedding persistence boundary:

```text
StoredFile 1 -> N DocumentChunk 1 -> 1 ChunkEmbedding
```

`POST /api/v1/files/{file_id}/embeddings` loads owned chunks in explicit order
and sends their text through the provider-neutral `EmbeddingProvider`
contract. `SiliconFlowEmbeddingProvider` calls `/v1/embeddings` with
`Qwen/Qwen3-VL-Embedding-8B`, then validates and reorders the returned vectors.
The route validates the batch again before replacing `ChunkEmbedding` rows in
one transaction. Re-chunking and file deletion explicitly remove dependent
embeddings first so stale or orphan rows cannot remain.

Vectors use pgvector `VECTOR(768)` with model and dimension metadata in
PostgreSQL. A cosine HNSW index provides the production vector-index
foundation. The same ORM column uses JSON only under the SQLite test dialect.

Feature 3 adds application-side semantic retrieval without changing the
persistence schema. `POST /api/v1/files/{file_id}/search` outer-joins ordered
chunks with embeddings so missing or partial coverage remains visible. It
embeds one query through the existing Provider, verifies model and dimension
compatibility, and passes provider-neutral candidates to the pure
`vector_similarity` service.

`cosine_similarity(...)` rejects empty, non-finite, mismatched, and zero-norm
vectors. `rank_candidates(...)` orders by
`score DESC, chunk_index ASC, chunk_id ASC` and applies bounded `top_k`.
Retrieval is read-only: it performs no database writes or commit.

The legacy per-file endpoint still loads one file's vectors and ranks them in
Python. `POST /api/v1/rag/ask` adds the portfolio path: it validates owned
embedding availability before spending Provider calls, embeds the query,
retrieves compatible chunks across all files owned by the current User, builds
a numbered-source prompt, calls `ChatProvider`, returns stable citations, and
persists the User/Assistant message pair.

PostgreSQL retrieval uses pgvector's cosine-distance `<=>` operator with a
typed `VECTOR(768)` bind parameter so the HNSW index remains usable. SQLite
tests use the same cosine rules through an application-side fallback.

Provider work completes before history mutation. A failed embedding request,
retrieval, Chat Provider response, or invalid answer therefore creates no
Conversation. Successful persistence creates or validates one owned
Conversation and writes both Messages in one transaction.

Runtime schema ownership belongs to Alembic. `backend/app/main.py` does not run
DDL during startup. `backend/alembic/versions/` contains the ordered schema
history, and the application is started only after `python -m alembic upgrade
head`. Tests explicitly call `Base.metadata.create_all(...)` against their
isolated SQLite database.

## Error Handling

Custom application errors live in:

```text
backend/app/core/exceptions.py
```

`AppError` carries:

- `message`
- `status_code`
- `code`

`backend/app/main.py` registers a FastAPI exception handler that converts
`AppError` into a consistent JSON response.

Logging configuration sets `disable_existing_loggers` to `False` so module
loggers created before `setup_logging()` remain enabled. This is required for
secondary cleanup failures to remain observable.

## Test Structure

Tests live in:

```text
tests/
```

`tests/conftest.py` provides a shared `client` fixture built from `create_app()`.
The fixture uses in-memory SQLite, `StaticPool`, explicit metadata setup, and
FastAPI `dependency_overrides` so API tests do not touch development data.

DeepSeek tests remain offline. Provider tests use `httpx.MockTransport`, and a
route integration test runs the real dependency/provider chain while replacing
only the external network transport.

Semantic retrieval tests use deterministic Fake Embedding Providers and
in-memory SQLite rows. Pure vector tests cover cosine relationships, invalid
vectors, `top_k`, and deterministic tie-breaking without HTTP or database
dependencies.

`scripts/streaming_demo_app.py` provides a delayed Fake Provider for a real
Uvicorn/socket demonstration without calling the paid external API.

## Frontend Architecture

The minimal React/Vite frontend lives in:

```text
frontend/
```

Current responsibilities:

- `src/App.jsx`: owns auth state, file-processing status, RAG questions,
  citations, and Conversation history selection.
- `src/api/workspace.js`: owns authenticated API requests, timeout handling,
  multipart upload, structured errors, and the complete Demo data flow.
- `src/styles.css`: provides the responsive presentation layer.

The UI stores only the access token in `localStorage`; Provider secrets remain
backend-only. Upload processing calls the existing endpoints in order:
upload -> chunks -> embeddings.

In local development, `vite.config.js` proxies `/api` to the FastAPI server at
`http://127.0.0.1:8000`. The React components therefore depend on the backend
API contract rather than on DeepSeek-specific details or secrets.

## Container Architecture

```text
Browser :8080
  -> Nginx / React
  -> /api reverse proxy
  -> FastAPI :8000
  -> PostgreSQL + pgvector :5432
```

The backend container runs `alembic upgrade head` before starting Uvicorn.
Compose waits for PostgreSQL health before backend startup and for backend
health before frontend startup. PostgreSQL and uploaded files use separate
named volumes.

## Tool Calling Boundary

`DeepSeekToolCallingProvider` owns the two upstream Chat Completion requests.
The route owns authorization and tool execution. The first response must
contain one `list_user_files` call with valid empty JSON arguments. The route
executes an ownership-scoped read-only query and returns its JSON as a
`role="tool"` message for the second request. No Agent state machine, dynamic
tool loading, mutation tool, MCP, or recursive loop is included.
