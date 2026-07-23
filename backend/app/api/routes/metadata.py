from fastapi import APIRouter
from backend.app.core.config import settings

router = APIRouter()

@router.get("/metadata")
def get_metadata():
    return {
        "project_name": settings.PROJECT_NAME,
        "api_version": settings.API_VERSION,
        "environment": settings.ENVIRONMENT,
    }