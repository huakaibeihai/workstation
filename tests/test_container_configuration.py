from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_compose_defines_complete_demo_stack():
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(
        encoding="utf-8"
    )

    assert "  db:" in compose
    assert "  backend:" in compose
    assert "  frontend:" in compose
    assert "condition: service_healthy" in compose
    assert "uploads_data:/app/uploads" in compose
    assert "postgresql+psycopg://" in compose


def test_backend_container_runs_migrations_before_server():
    dockerfile = (PROJECT_ROOT / "backend/Dockerfile").read_text(
        encoding="utf-8"
    )

    migration_position = dockerfile.index(
        "python -m alembic upgrade head"
    )
    server_position = dockerfile.index(
        "python -m uvicorn backend.main:app"
    )
    assert migration_position < server_position


def test_frontend_container_proxies_api_to_backend():
    nginx_config = (PROJECT_ROOT / "frontend/nginx.conf").read_text(
        encoding="utf-8"
    )

    assert "location /api/" in nginx_config
    assert "proxy_pass http://backend:8000;" in nginx_config
    assert "try_files $uri $uri/ /index.html;" in nginx_config
