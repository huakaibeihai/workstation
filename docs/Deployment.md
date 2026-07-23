# Configuration and Deployment

This repository currently provides a pgvector-enabled PostgreSQL Compose
service. The FastAPI backend and React frontend run locally until the final
application-container Feature is completed.

## Prerequisites

- Python 3.12+
- Node.js 20+
- Docker with Compose support

## Environment Configuration

Create the local environment file:

```powershell
Copy-Item .env.example .env
```

Required production-facing values:

```text
JWT_SECRET_KEY=<strong-random-secret>
DEEPSEEK_API_KEY=<deepseek-api-key>
SILICONFLOW_API_KEY=<siliconflow-api-key>
```

Database defaults:

```text
POSTGRES_DB=enterprise_ai_workspace
POSTGRES_USER=enterprise_ai
POSTGRES_PASSWORD=enterprise_ai
DATABASE_URL=postgresql+psycopg://enterprise_ai:enterprise_ai@localhost:5432/enterprise_ai_workspace
```

Change the example database password before any public deployment. Never
commit the generated `.env` file.

## PostgreSQL

Start PostgreSQL with pgvector:

```powershell
docker compose up -d db
```

Check service health:

```powershell
docker compose ps
```

Apply the schema:

```powershell
python -m alembic upgrade head
python -m alembic current
```

## Backend

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload
```

The API is available at `http://127.0.0.1:8000`; OpenAPI documentation is at
`http://127.0.0.1:8000/docs`.

## Frontend

```powershell
Set-Location frontend
npm install
npm run dev
```

The Vite development server uses `http://127.0.0.1:5173` and proxies `/api`
requests to the backend.

## Verification

```powershell
python -m pytest -q
Set-Location frontend
npm run build
```

## Current Deployment Boundary

- PostgreSQL is containerized.
- Backend and frontend containers are not included yet.
- Existing SQLite development data is intentionally not imported.
- Automated tests use isolated SQLite databases and offline provider fakes.
