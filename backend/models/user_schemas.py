from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


class UserBase(BaseModel):
    name: str
    email: EmailStr
    role: str = "admin"

class UserCreate(UserBase):
    password: str

    @field_validator("password")
    @classmethod
    def _password_not_blank(cls, value: str) -> str:
        # A blank password would otherwise reach auth.get_password_hash, which raises
        # ValueError("Password is required") — unhandled in register_user/create_user_admin_only,
        # surfacing as an HTTP 500. Reject it at the request boundary so callers get a clean 422.
        # (Value is returned unchanged; passwords are not stripped/mutated.)
        if value is None or not str(value).strip():
            raise ValueError("Password is required")
        return value

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(UserBase):
    id: int
    created_date: datetime
    is_active: bool = True
    allowed_domain: Optional[str] = None

    class Config:
        from_attributes = True

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    role: Optional[str] = None

class UserStatusUpdate(BaseModel):
    is_active: bool

class BulkDeleteUsersRequest(BaseModel):
    user_ids: List[int] = Field(..., min_length=1)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User
    must_change_password: bool = False

# Metadata models

