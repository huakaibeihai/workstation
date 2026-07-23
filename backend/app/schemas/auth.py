from pydantic import BaseModel, EmailStr, Field, field_validator


class PasswordRequest(BaseModel):
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password_byte_length(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 UTF-8 bytes."
            )

        return password


class RegisterRequest(PasswordRequest):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=100)


class LoginRequest(PasswordRequest):
    email: EmailStr


class AuthUserResponse(BaseModel):
    id: int
    email: EmailStr
    full_name: str | None = None
    is_active: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUserResponse