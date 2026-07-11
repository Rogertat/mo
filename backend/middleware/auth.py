from fastapi import Depends, HTTPException, status
from sqlmodel import Session, select, desc
from db.engine import get_db
from models import UserDB
import warnings
import hashlib

try:
    import bcrypt
except Exception:
    bcrypt = None

# Central password context:
# - `bcrypt_sha256` supports long passwords safely (pre-hash + bcrypt)
# - `bcrypt` kept for backwards compatibility with existing hashes
try:
    from passlib.context import CryptContext

    _PWD_CONTEXT = CryptContext(schemes=["bcrypt_sha256", "bcrypt"], deprecated="auto")
except Exception:
    _PWD_CONTEXT = None

# Helper functions for password
def verify_password(plain_password, hashed_password):
    """Verify a plain password against a hashed password."""
    if not plain_password or not hashed_password:
        return False

    # Primary safe path: direct bcrypt verify with SHA-256 prehash.
    # This avoids bcrypt's 72-byte raw password limit and passlib backend-init issues.
    if bcrypt and isinstance(hashed_password, str) and hashed_password.startswith("$2"):
        try:
            secret = hashlib.sha256(plain_password.encode("utf-8")).hexdigest().encode("utf-8")
            return bcrypt.checkpw(secret, hashed_password.encode("utf-8"))
        except Exception:
            # Continue to compatibility fallbacks below.
            pass

    # Prefer passlib for any modern hash format (bcrypt / bcrypt_sha256).
    # Fall back to legacy SHA-256 hashes already stored in DB.
    if _PWD_CONTEXT and isinstance(hashed_password, str) and hashed_password.startswith("$"):
        try:
            return _PWD_CONTEXT.verify(plain_password, hashed_password)
        except Exception:
            # Fall back to legacy verification below.
            pass

    password_hash = hashlib.sha256(plain_password.encode()).hexdigest()
    return password_hash == hashed_password

def get_password_hash(password):
    """Hash a password for storing in the database."""
    if not password:
        raise ValueError("Password is required")

    # Primary safe path: bcrypt(hash(sha256(password))) to avoid 72-byte limit.
    if bcrypt:
        secret = hashlib.sha256(password.encode("utf-8")).hexdigest().encode("utf-8")
        return bcrypt.hashpw(secret, bcrypt.gensalt()).decode("utf-8")

    if not _PWD_CONTEXT:
        raise RuntimeError("Password hashing backend is not available")
    return _PWD_CONTEXT.hash(password, scheme="bcrypt_sha256")

# User operations
def create_user(db: Session, user):
    """Create a new user in the database."""
    hashed_password = get_password_hash(user.password)
    db_user = UserDB(
        name=user.name,
        email=user.email,
        role=getattr(user, "role", None) or "admin",
        hashed_password=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def authenticate_user(db: Session, email: str, password: str):
    """Authenticate a user by email and password."""
    # SQLModel way to query
    statement = select(UserDB).where(UserDB.email == email)
    user = db.exec(statement).first()
    
    if not user:
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user

def get_user_by_email(db: Session, email: str):
    """Get a user by email address."""
    statement = select(UserDB).where(UserDB.email == email)
    return db.exec(statement).first()

def get_user_by_id(db: Session, user_id: int):
    """Get a user by ID."""
    return db.get(UserDB, user_id)

def get_users(db: Session, skip: int = 0, limit: int = 100, role: str = None):
    """Get users with optional filtering and pagination."""
    statement = select(UserDB)
    
    # Add role filter if specified
    if role:
        statement = statement.where(UserDB.role == role)
    
    # Newest users first.
    statement = statement.order_by(desc(UserDB.created_date)).offset(skip).limit(limit)
    
    # Execute and return results
    users = db.exec(statement).all()
    return users

def update_user(db: Session, user_id: int, user_update):
    """Update an existing user."""
    user = db.get(UserDB, user_id)
    if not user:
        return None
    
    # Update fields if provided
    if hasattr(user_update, 'name') and user_update.name is not None:
        user.name = user_update.name
    if hasattr(user_update, 'email') and user_update.email is not None:
        user.email = user_update.email
    if hasattr(user_update, 'role') and user_update.role is not None:
        user.role = user_update.role
    if hasattr(user_update, 'password') and user_update.password is not None:
        user.hashed_password = get_password_hash(user_update.password)
    
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

def delete_user(db: Session, user_id: int):
    """Delete a user by ID."""
    user = db.get(UserDB, user_id)
    if not user:
        return False
    
    db.delete(user)
    db.commit()
    return True

def get_users_count(db: Session, role: str = None):
    """Get total count of users with optional role filter."""
    statement = select(UserDB)
    
    if role:
        statement = statement.where(UserDB.role == role)
    
    users = db.exec(statement).all()
    return len(users)

def is_email_taken(db: Session, email: str, exclude_user_id: int = None):
    """Check if an email is already taken by another user."""
    statement = select(UserDB).where(UserDB.email == email)
    
    if exclude_user_id:
        statement = statement.where(UserDB.id != exclude_user_id)
    
    user = db.exec(statement).first()
    return user is not None

# Enhanced user operations for better functionality
def get_active_users(db: Session, skip: int = 0, limit: int = 100):
    """Get only active users (if you add is_active column later)."""
    statement = select(UserDB).offset(skip).limit(limit)
    # Uncomment this line if you add is_active column to UserDB
    # statement = statement.where(UserDB.is_active == True)
    
    return db.exec(statement).all()

def search_users(db: Session, search_term: str, skip: int = 0, limit: int = 100):
    """Search users by name or email."""
    statement = select(UserDB).where(
        (UserDB.name.contains(search_term)) | 
        (UserDB.email.contains(search_term))
    ).offset(skip).limit(limit)
    
    return db.exec(statement).all()

def get_users_by_role(db: Session, role: str):
    """Get all users with a specific role."""
    statement = select(UserDB).where(UserDB.role == role)
    return db.exec(statement).all()

# Password utilities
def change_user_password(db: Session, user_id: int, old_password: str, new_password: str):
    """Change a user's password after verifying the old password."""
    user = db.get(UserDB, user_id)
    if not user:
        return {"success": False, "message": "User not found"}
    
    # Verify old password
    if not verify_password(old_password, user.hashed_password):
        return {"success": False, "message": "Current password is incorrect"}
    
    # Update to new password
    user.hashed_password = get_password_hash(new_password)
    db.add(user)
    db.commit()
    
    return {"success": True, "message": "Password updated successfully"}

def reset_user_password(db: Session, user_id: int, new_password: str):
    """Reset a user's password (admin function)."""
    user = db.get(UserDB, user_id)
    if not user:
        return False
    
    user.hashed_password = get_password_hash(new_password)
    db.add(user)
    db.commit()
    return True