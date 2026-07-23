from fastapi import FastAPI
from fastapi.responses import JSONResponse

from backend.app.api.router import api_router
from backend.app.core.config import settings
from backend.app.core.exceptions import AppError
from backend.app.core.logging_config import setup_logging
from backend.app.middleware.logging_middleware import LoggingMiddleware


def create_app() -> FastAPI:
    setup_logging(settings.LOG_LEVEL)
    app = FastAPI(
        title=settings.PROJECT_NAME,
    )
    app.include_router(api_router, prefix="/api/v1")
    app.add_middleware(LoggingMiddleware)

    @app.exception_handler(AppError)
    def handle_app_error(request, error: AppError):
        return JSONResponse(
            status_code=error.status_code,
            content={
                "error": {
                    "code": error.code,
                    "message": error.message,
                }
            },
    )
    return app


app = create_app()
