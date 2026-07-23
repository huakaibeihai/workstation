from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user_id, get_db
from backend.app.core.exceptions import AppError
from backend.app.core.security import hash_password, verify_password
from backend.app.core.token import create_access_token
from backend.app.model.user import User
from backend.app.schemas.auth import (
    AuthTokenResponse,
    AuthUserResponse,
    LoginRequest,
    RegisterRequest,
)


router = APIRouter()


@router.post("/auth/register", response_model=AuthUserResponse)
def register_user(
    register_request: RegisterRequest,
    db: Session = Depends(get_db),
):
    existing_user = db.scalar(
        select(User).where(User.email == register_request.email)
    )

    if existing_user is not None:
        raise AppError(
            message="Email is already registered.",
            status_code=409,
            code="email_already_registered",
        )
    user = User(
        email=register_request.email,
        hashed_password=hash_password(register_request.password),
        full_name=register_request.full_name,
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise AppError(
            message="Unable to register user due to a data conflict.",
            status_code=409,
            code="registration_conflict",
        ) from error
    db.refresh(user)

    return AuthUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
    )


@router.post("/auth/login", response_model=AuthTokenResponse)
def login_user(
    login_request: LoginRequest,
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User).where(User.email == login_request.email)
    )

    if user is None or not verify_password(
        login_request.password,
        user.hashed_password,
    ):
        raise AppError(
            message="Invalid email or password.",
            status_code=401,
            code="invalid_credentials",
        )

    if not user.is_active:
        raise AppError(
            message="User account is inactive.",
            status_code=403,
            code="inactive_user",
        )

    return AuthTokenResponse(
        access_token=create_access_token(subject=str(user.id)),
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
        ),
    )


@router.get("/auth/me", response_model=AuthUserResponse)
def get_me(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    user = db.get(User, current_user_id)

    if user is None:
        raise AppError(
            message="Current user not found.",
            status_code=401,
            code="current_user_not_found",
        )

    if not user.is_active:
        raise AppError(
            message="User account is inactive.",
            status_code=403,
            code="inactive_user",
        )

    return AuthUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
    )