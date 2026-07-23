# Architecture Decisions

This document records important engineering decisions made during development.

## ADR-001: Use FastAPI for the backend API

Status: Accepted

FastAPI is used as the backend framework because it provides strong support for
typed request validation, automatic OpenAPI generation, and testable API
applications.

## ADR-002: Keep `backend/main.py` as the public ASGI entry point

Status: Accepted

`backend/main.py` re-exports the application from `backend/app/main.py`.

This keeps the startup command simple while allowing the internal application
code to live in a cleaner package structure.

## ADR-003: Use an application factory

Status: Accepted

`create_app()` builds the FastAPI application.

This makes tests easier because the test suite can create an application
instance directly without depending on a running server.

## ADR-004: Organize API endpoints with routers

Status: Accepted

Each endpoint group owns an `APIRouter` under `backend/app/api/routes/`.

This keeps route implementation separate from application startup and makes the
backend easier to extend feature by feature.

## ADR-005: Use Pydantic models for request and response schemas

Status: Accepted

Pydantic models are used for API validation and response shape control.

This makes API behavior explicit and testable.

## ADR-006: Load settings from environment variables

Status: Accepted

`pydantic-settings` loads configuration from environment variables and an
optional `.env` file.

This separates runtime configuration from source code and prepares the project
for Docker and deployment.

## ADR-007: Use a consistent custom error response shape

Status: Accepted

Custom application errors use:

```json
{
  "error": {
    "code": "example_error",
    "message": "Human-readable error message."
  }
}
```

This gives frontend and API clients a predictable error contract.

## ADR-008: Mount public API routes under `/api/v1`

Status: Accepted

Public backend routes use a versioned API prefix:

```text
/api/v1
```

The prefix is applied in `create_app()` through `app.include_router(...,
prefix="/api/v1")`. Individual route modules keep their local paths, such as
`/health` and `/echo`.

This gives the project room to introduce future API versions without rewriting
every route module.

## ADR-009: Use bcrypt for password hashing

Status: Accepted

Passwords are hashed with `bcrypt` before storage. The backend should never
store or return plain-text passwords.

`bcrypt` is used directly in `backend/app/core/security.py` to keep the current
Sprint 2 security foundation small and explicit.

## ADR-010: Define authentication contracts before persistence

Status: Accepted

Sprint 2 starts authentication with schemas and route contracts before adding a
database or JWT implementation.

The authentication endpoints started as route contracts:

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`

`/auth/register` now persists real users. `/auth/login` verifies stored
credentials and signs a JWT for the stored user id. `/auth/me` performs a
database-backed current-user lookup.

## ADR-011: Use python-jose for JWT utilities

Status: Accepted

JWT access tokens are created and decoded with `python-jose`.

The project does not implement JWT signing manually. Token behavior depends on
environment-driven settings:

- `JWT_SECRET_KEY`
- `JWT_ALGORITHM`
- `ACCESS_TOKEN_EXPIRE_MINUTES`

The token utility converts third-party `JWTError` exceptions into `ValueError`
so later API layers can map invalid tokens to an HTTP response without leaking
library-specific exceptions through the application.

## ADR-012: Use FastAPI dependencies for current user extraction

Status: Accepted

Bearer token extraction lives in `backend/app/api/dependencies.py` instead of
inside individual route handlers.

`get_current_user_id` uses FastAPI's `HTTPBearer` and `Depends` to read the
`Authorization` header, decode the access token, and return the token subject.

Invalid tokens are mapped to `HTTPException` with `401 Unauthorized`, keeping
protected route handlers focused on business behavior.

## ADR-013: Use SQLite for the authentication persistence learning stage

Status: Accepted

The current SQLAlchemy foundation uses a local SQLite database configured by
`DATABASE_URL`. PostgreSQL remains the roadmap target, but SQLite keeps the
current learning step focused on ORM mapping, Session lifecycle, transactions,
and API persistence.

Tests use isolated in-memory SQLite with `StaticPool` and FastAPI dependency
overrides. `Base.metadata.create_all()` is used for the current foundation and
is not treated as a replacement for future Alembic migrations.

## ADR-014: Keep database constraints as the final integrity boundary

Status: Accepted

Registration performs an email pre-check to return a clear business error, but
the unique database constraint remains authoritative. `IntegrityError` is
rolled back and mapped to a generic registration conflict because not every
integrity failure necessarily means duplicate email.

## ADR-015: Prioritize backend while allowing AI-assisted validation UI

Status: Accepted

The project follows a backend-first development sequence. Active backend
Sprints focus on independently testable and demonstrable APIs for chat,
streaming, conversation history, file upload, RAG, tools, and agent workflows.

Focused frontend pages may be implemented efficiently with AI assistance after
their backend API exists. These pages must stay simple, keep API calls outside
presentation components, model important UI states explicitly, and remain easy
for the user to understand and modify.

The complete product UI remains deferred to a dedicated Frontend Sprint and
does not block backend Sprint completion. This keeps backend progress focused
while still providing portfolio demonstrations of completed APIs.

## ADR-016: Own a closable and validated streaming boundary

Status: Accepted

`ChatProvider.stream_reply` returns `AsyncGenerator[str, None]` rather than the
broader `AsyncIterator[str]` because the route must call `aclose()` when the
downstream client stops reading. The concrete Provider remains responsible for
closing its upstream response context, while the dependency owns the complete
`AsyncClient` lifecycle.

Provider adapters validate external response formats, and the chat route also
validates the generic Provider chunk contract before exposing public SSE. This
defense in depth prevents a replacement Provider from leaking empty or
non-string chunks to clients. Failures before response start remain HTTP
errors; failures after start become stable SSE `error` events.
