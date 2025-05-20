from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from database import get_db
from models import UserDB
import warnings

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__ident="2b")

# Helper functions for password
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

# User operations
def create_user(db: Session, user):
    hashed_password = get_password_hash(user.password)
    db_user = UserDB(
        name=user.name,
        email=user.email,
        role=user.role,
        hashed_password=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def authenticate_user(db: Session, email: str, password: str):
    user = db.query(UserDB).filter(UserDB.email == email).first()
    if not user:
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user

def get_user_by_email(db: Session, email: str):
    return db.query(UserDB).filter(UserDB.email == email).first()

def get_users(db: Session, skip: int = 0, limit: int = 100, role: str = None):
    query = db.query(UserDB)
    if role:
        query = query.filter(UserDB.role == role)
    return query.offset(skip).limit(limit).all()