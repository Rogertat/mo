from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class UserDB(SQLModel, table=True):
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(max_length=255)
    email: str = Field(max_length=255, unique=True, index=True)
    role: str = Field(max_length=50)
    allowed_domain: Optional[str] = Field(default=None, max_length=255, index=True)
    hashed_password: str = Field(max_length=255)
    created_date: datetime = Field(default_factory=utc_now)
    is_active: bool = Field(default=True)
    
    def __str__(self):
        return self.name or f"User {self.id}"

class SignupRequestDB(SQLModel, table=True):
    __tablename__ = "signup_requests"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255)
    domain_name: str = Field(max_length=255)
    mobile_number: str = Field(max_length=20, index=True)
    email: str = Field(max_length=255, index=True)
    status: str = Field(default="pending", max_length=20, index=True)  # pending | approved | rejected
    submitted_at: datetime = Field(default_factory=utc_now, index=True)
    approved_at: Optional[datetime] = Field(default=None)
    approved_by: Optional[str] = Field(default=None, max_length=255)
    created_user_id: Optional[int] = Field(default=None, foreign_key="users.id")

