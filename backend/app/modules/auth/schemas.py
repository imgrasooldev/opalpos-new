import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.modules.auth.models import Role


class RegisterRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=150)
    owner_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=30)
    password: str = Field(min_length=8, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def email_or_phone(self) -> RegisterRequest:
        if not self.email and not self.phone:
            raise ValueError("Give an email or a phone number.")
        return self


class LoginRequest(BaseModel):
    login: str = Field(min_length=3, max_length=255, description="Email or phone number")
    password: str = Field(min_length=1, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    role: Role
