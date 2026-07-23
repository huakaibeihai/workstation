from fastapi import APIRouter
from backend.app.core.exceptions import AppError
router = APIRouter()

@router.get("/debug/error")
def debug_error():
    raise AppError(
        message="This is a test error.",
        status_code=418,
        code="example_error",
    )