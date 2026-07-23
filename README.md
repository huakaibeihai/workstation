# Enterprise AI Workspace

Enterprise AI Workspace 是一個面向 AI Application Engineer 職位的全端作品集專案。
目前已實現 authentication、LLM chat、SSE streaming、conversation history、
text file management，以及基礎 RAG pipeline。

正式 runtime database 使用 PostgreSQL、pgvector 與 Alembic；automated tests
繼續使用完全隔離的 SQLite database。

## 核心能力

- JWT authentication：register、login、current user
- DeepSeek chat 與 SSE streaming
- Conversation 與 Message history
- `.txt` file upload、list、content、download、delete
- Deterministic text chunking
- SiliconFlow `Qwen/Qwen3-VL-Embedding-8B` embedding
- Authenticated per-file semantic retrieval
- Cross-file RAG answer、traceable citations 與 Conversation persistence
- PostgreSQL `VECTOR(768)` 與 cosine HNSW index
- Alembic schema migration
- React + Vite demo frontend
- Offline provider tests 與完整 backend regression suite

## Tech Stack

- Frontend：React、Vite
- Backend：FastAPI、Pydantic、SQLAlchemy
- Database：PostgreSQL 17、pgvector、Alembic
- AI Providers：DeepSeek、SiliconFlow
- Infrastructure：Docker Compose
- Testing：pytest、httpx `MockTransport`、SQLite

## 專案結構

```text
backend/             FastAPI application、ORM models、services、Alembic
frontend/            React + Vite frontend
scripts/             CLI chat client 與 offline streaming demo
tests/               Backend unit 與 integration tests
docs/                API、Architecture、Database、Deployment 文件
docker-compose.yml   PostgreSQL + pgvector service
.env.example         Environment variables 範例
```

## 快速啟動

### 1. 建立 environment file

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

Linux/macOS：

```bash
cp .env.example .env
```

至少需要配置：

```text
JWT_SECRET_KEY=<strong-random-secret>
DEEPSEEK_API_KEY=<deepseek-api-key>
SILICONFLOW_API_KEY=<siliconflow-api-key>
```

不要提交真實 `.env` 或 API keys。

### 2. 安裝 backend dependencies

```powershell
python -m pip install -r backend/requirements.txt
python -m pip install pytest
```

### 3. 啟動 PostgreSQL

```powershell
docker compose up -d db
docker compose ps
```

### 4. 執行 Alembic migration

```powershell
python -m alembic upgrade head
python -m alembic current
```

Application startup 不會執行 `Base.metadata.create_all()`；runtime schema 必須
由 Alembic 管理。

### 5. 啟動 backend

```powershell
python -m uvicorn backend.main:app --reload
```

- API：`http://127.0.0.1:8000`
- OpenAPI：`http://127.0.0.1:8000/docs`

### 6. 啟動 frontend

```powershell
Set-Location frontend
npm install
npm run dev
```

Frontend：`http://127.0.0.1:5173`

Vite 在 local development 中會把 `/api` proxy 到
`http://127.0.0.1:8000`。

## 主要 API

- `GET /api/v1/health`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/chat`
- `POST /api/v1/chat/stream`
- `POST /api/v1/conversations`
- `GET /api/v1/conversations`
- `GET /api/v1/conversations/{conversation_id}`
- `PATCH /api/v1/conversations/{conversation_id}`
- `DELETE /api/v1/conversations/{conversation_id}`
- `POST /api/v1/files`
- `GET /api/v1/files`
- `GET /api/v1/files/{file_id}/content`
- `GET /api/v1/files/{file_id}/download`
- `DELETE /api/v1/files/{file_id}`
- `POST /api/v1/files/{file_id}/chunks`
- `POST /api/v1/files/{file_id}/embeddings`
- `POST /api/v1/files/{file_id}/search`
- `POST /api/v1/rag/ask`
- `POST /api/v1/tools/ask`

完整 request、response 與 error contract 請參考
[`docs/API.md`](docs/API.md)。

## Database 與 Vector Storage

Production configuration：

```text
DATABASE_URL=postgresql+psycopg://enterprise_ai:enterprise_ai@localhost:5432/enterprise_ai_workspace
SILICONFLOW_EMBEDDING_DIMENSIONS=768
```

`ChunkEmbedding.embedding` 使用 dialect-aware type：

- PostgreSQL：`VECTOR(768)`
- SQLite tests：`JSON`

PostgreSQL migration 會啟用 `vector` extension，並建立：

```text
USING hnsw (embedding vector_cosine_ops)
```

詳細設計請參考 [`docs/Database.md`](docs/Database.md)。

## 測試

執行 backend tests：

```powershell
python -m pytest -q
```

目前完整 backend regression suite：`264 passed`。

驗證 frontend build：

```powershell
Set-Location frontend
npm ci
npm run build
```

Automated tests 不會呼叫付費 AI API，也不會寫入 development PostgreSQL。

## Offline Streaming Demo

啟動不消耗 DeepSeek 額度的 delayed Fake Provider：

```powershell
python -m uvicorn scripts.streaming_demo_app:app --host 127.0.0.1 --port 8001
```

另一個 terminal：

```powershell
curl.exe --no-buffer --json '{"message":"Hello"}' http://127.0.0.1:8001/api/v1/chat/stream
```

也可以使用 CLI client：

```powershell
python scripts/chat_client.py "Explain dependency injection."
```

## 文件

- [`docs/API.md`](docs/API.md)：API contract
- [`docs/Architecture.md`](docs/Architecture.md)：current architecture
- [`docs/Database.md`](docs/Database.md)：PostgreSQL、pgvector、Alembic
- [`docs/Deployment.md`](docs/Deployment.md)：configuration 與啟動流程
- [`docs/Decisions.md`](docs/Decisions.md)：engineering decisions
- [`docs/PRD.md`](docs/PRD.md)：product requirements

## Current Limitations

- Frontend 已聯通 registration/login、file processing、RAG citations 與
  Conversation history，但尚未加入 incremental SSE rendering。
- Legacy per-file search 仍使用 application-side ranking；`/rag/ask` 使用
  PostgreSQL database-side cross-file ranking。
- Docker runtime 尚未在目前 workstation 驗證，因為本機沒有 Docker。
- 舊 SQLite development data 不會自動遷移至 PostgreSQL。

## Tool Calling Demo

登录后点击“运行 Tool Calling”。DeepSeek 会生成
`list_user_files` function call，Backend 验证 arguments、执行当前 User
范围内的只读查询，再把 `role="tool"` result 交给模型生成最终回答。

## 完整 Docker Demo

配置 `.env` 後執行：

```powershell
docker compose up --build
```

開啟 `http://127.0.0.1:8080`。Backend 會先執行 Alembic migration，Nginx
負責 React static files 與 `/api` reverse proxy。
