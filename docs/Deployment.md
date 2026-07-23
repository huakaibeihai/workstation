# 配置與部署

目前 repository 提供完整 local Demo Compose stack：PostgreSQL/pgvector、
FastAPI backend，以及由 Nginx 提供的 React frontend。

## 環境需求

- Python 3.12+
- Node.js 20+
- Docker 與 Docker Compose

## Environment Variables

建立 local environment file：

```powershell
Copy-Item .env.example .env
```

必須替換的 production-facing values：

```text
JWT_SECRET_KEY=<strong-random-secret>
DEEPSEEK_API_KEY=<deepseek-api-key>
SILICONFLOW_API_KEY=<siliconflow-api-key>
```

Database 預設配置：

```text
POSTGRES_DB=enterprise_ai_workspace
POSTGRES_USER=enterprise_ai
POSTGRES_PASSWORD=enterprise_ai
DATABASE_URL=postgresql+psycopg://enterprise_ai:enterprise_ai@localhost:5432/enterprise_ai_workspace
```

公開部署前必須替換範例 database password。真實 `.env` 已被 `.gitignore`
排除，不得提交 API keys、JWT secret 或 production credentials。

## 啟動 PostgreSQL

```powershell
docker compose up -d db
docker compose ps
```

Compose service 使用 `pgvector/pgvector:0.8.2-pg17-bookworm`，並透過
`pg_isready` 執行 health check。

停止 service：

```powershell
docker compose down
```

若要連同 local database volume 一起刪除：

```powershell
docker compose down --volumes
```

最後一個命令會永久刪除 local PostgreSQL data，執行前必須確認資料不再需要。

## 執行 Database Migration

Application startup 不會建立或修改 tables。啟動 backend 前執行：

```powershell
python -m alembic upgrade head
python -m alembic current
```

檢查 ORM metadata 與 migration 是否一致：

```powershell
python -m alembic check
```

## 啟動 Backend

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload
```

- API：`http://127.0.0.1:8000`
- OpenAPI：`http://127.0.0.1:8000/docs`

## 啟動 Frontend

```powershell
Set-Location frontend
npm install
npm run dev
```

Vite development server 使用 `http://127.0.0.1:5173`，並把 `/api` proxy
到 FastAPI backend。

## 驗證

Backend：

```powershell
python -m compileall -q backend
python -m pytest -q
```

Frontend：

```powershell
Set-Location frontend
npm ci
npm run build
```

## 目前部署邊界

- PostgreSQL 已 containerized。
- Backend 與 frontend 已 containerized。
- Backend startup 會先執行 `alembic upgrade head`。
- Nginx 會把 `/api` reverse proxy 到 FastAPI。
- 舊 SQLite development data 不會自動匯入。
- Automated tests 使用 isolated SQLite 與 offline provider fakes。
- Public deployment 還需要 HTTPS、reverse proxy、CORS policy、secret
  management 與 persistent upload storage。
