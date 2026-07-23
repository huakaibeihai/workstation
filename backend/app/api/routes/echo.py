from fastapi import APIRouter
from backend.app.schemas.echo import EchoRequest, EchoResponse

router = APIRouter()

@router.post("/echo", response_model=EchoResponse)
def echo_message(echo_request: EchoRequest):
    return EchoResponse(
        message=echo_request.message,
        length=len(echo_request.message),
    )