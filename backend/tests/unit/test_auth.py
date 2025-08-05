import pytest
from unittest.mock import Mock, patch
from sqlmodel import Session, select
from auth import (
    verify_password, get_password_hash, create_user, authenticate_user,
    get_user_by_email, get_user_by_id, get_users, update_user, delete_user,
    get_users_count, is_email_taken, get_active_users, search_users,
    get_users_by_role, change_user_password, reset_user_password
)
from models import UserDB
from schemas import UserCreate, UserUpdate

class TestPasswordFunctions:
    """Test password hashing and verification functions"""
    
    def test_get_password_hash(self):
        """Test password hashing"""
        password = "testpassword123"
        hashed = get_password_hash(password)
        
        assert hashed != password
        assert len(hashed) > len(password)
        assert hashed.startswith("$2b$")
    
    def test_verify_password_correct(self):
        """Test password verification with correct password"""
        password = "testpassword123"
        hashed = get_password_hash(password)
        
        result = verify_password(password, hashed)
        assert result is True
    
    def test_verify_password_incorrect(self):
        """Test password verification with incorrect password"""
        password = "testpassword123"
        wrong_password = "wrongpassword"
        hashed = get_password_hash(password)
        
        result = verify_password(wrong_password, hashed)
        assert result is False

class TestUserOperations:
    """Test user CRUD operations"""
    
    def test_create_user(self, db_session: Session):
        """Test user creation"""
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        
        user = create_user(db_session, user_data)
        
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "user"
        assert user.hashed_password is not None
        assert user.hashed_password != "testpassword123"
    
    def test_authenticate_user_success(self, db_session: Session):
        """Test successful user authentication"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        create_user(db_session, user_data)
        
        # Test authentication
        user = authenticate_user(db_session, "test@example.com", "testpassword123")
        
        assert user is not None
        assert user.email == "test@example.com"
    
    def test_authenticate_user_wrong_password(self, db_session: Session):
        """Test user authentication with wrong password"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        create_user(db_session, user_data)
        
        # Test authentication with wrong password
        user = authenticate_user(db_session, "test@example.com", "wrongpassword")
        
        assert user is False
    
    def test_authenticate_user_nonexistent(self, db_session: Session):
        """Test user authentication with nonexistent user"""
        user = authenticate_user(db_session, "nonexistent@example.com", "testpassword123")
        
        assert user is False
    
    def test_get_user_by_email(self, db_session: Session):
        """Test getting user by email"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        create_user(db_session, user_data)
        
        # Test getting user by email
        user = get_user_by_email(db_session, "test@example.com")
        
        assert user is not None
        assert user.email == "test@example.com"
    
    def test_get_user_by_email_nonexistent(self, db_session: Session):
        """Test getting user by nonexistent email"""
        user = get_user_by_email(db_session, "nonexistent@example.com")
        
        assert user is None
    
    def test_get_user_by_id(self, db_session: Session):
        """Test getting user by ID"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Test getting user by ID
        user = get_user_by_id(db_session, created_user.id)
        
        assert user is not None
        assert user.id == created_user.id
        assert user.email == "test@example.com"
    
    def test_get_user_by_id_nonexistent(self, db_session: Session):
        """Test getting user by nonexistent ID"""
        user = get_user_by_id(db_session, 999)
        
        assert user is None
    
    def test_get_users(self, db_session: Session):
        """Test getting users with pagination"""
        # Create multiple users
        users_data = [
            UserCreate(name="User 1", email="user1@example.com", password="pass1", role="user"),
            UserCreate(name="User 2", email="user2@example.com", password="pass2", role="user"),
            UserCreate(name="User 3", email="user3@example.com", password="pass3", role="admin"),
        ]
        
        for user_data in users_data:
            create_user(db_session, user_data)
        
        # Test getting all users
        users = get_users(db_session)
        assert len(users) == 3
        
        # Test pagination
        users = get_users(db_session, skip=1, limit=2)
        assert len(users) == 2
        
        # Test role filtering
        users = get_users(db_session, role="admin")
        assert len(users) == 1
        assert users[0].role == "admin"
    
    def test_update_user(self, db_session: Session):
        """Test user update"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Update user
        update_data = UserUpdate(name="Updated User", role="admin")
        updated_user = update_user(db_session, created_user.id, update_data)
        
        assert updated_user is not None
        assert updated_user.name == "Updated User"
        assert updated_user.role == "admin"
        assert updated_user.email == "test@example.com"  # Should remain unchanged
    
    def test_update_user_nonexistent(self, db_session: Session):
        """Test updating nonexistent user"""
        update_data = UserUpdate(name="Updated User")
        result = update_user(db_session, 999, update_data)
        
        assert result is None
    
    def test_delete_user(self, db_session: Session):
        """Test user deletion"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Delete user
        result = delete_user(db_session, created_user.id)
        
        assert result is True
        
        # Verify user is deleted
        user = get_user_by_id(db_session, created_user.id)
        assert user is None
    
    def test_delete_user_nonexistent(self, db_session: Session):
        """Test deleting nonexistent user"""
        result = delete_user(db_session, 999)
        
        assert result is False
    
    def test_get_users_count(self, db_session: Session):
        """Test getting users count"""
        # Create multiple users
        users_data = [
            UserCreate(name="User 1", email="user1@example.com", password="pass1", role="user"),
            UserCreate(name="User 2", email="user2@example.com", password="pass2", role="user"),
            UserCreate(name="User 3", email="user3@example.com", password="pass3", role="admin"),
        ]
        
        for user_data in users_data:
            create_user(db_session, user_data)
        
        # Test total count
        total_count = get_users_count(db_session)
        assert total_count == 3
        
        # Test role-specific count
        user_count = get_users_count(db_session, role="user")
        assert user_count == 2
        
        admin_count = get_users_count(db_session, role="admin")
        assert admin_count == 1
    
    def test_is_email_taken(self, db_session: Session):
        """Test email availability check"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="testpassword123",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Test existing email
        assert is_email_taken(db_session, "test@example.com") is True
        
        # Test new email
        assert is_email_taken(db_session, "new@example.com") is False
        
        # Test with exclude
        assert is_email_taken(db_session, "test@example.com", exclude_user_id=created_user.id) is False
    
    def test_get_active_users(self, db_session: Session):
        """Test getting active users"""
        # Create users with different statuses
        users_data = [
            UserCreate(name="Active User 1", email="active1@example.com", password="pass1", role="user"),
            UserCreate(name="Active User 2", email="active2@example.com", password="pass2", role="user"),
        ]
        
        for user_data in users_data:
            create_user(db_session, user_data)
        
        # Test getting active users
        active_users = get_active_users(db_session)
        assert len(active_users) == 2
        
        # Test pagination
        active_users = get_active_users(db_session, skip=1, limit=1)
        assert len(active_users) == 1
    
    def test_search_users(self, db_session: Session):
        """Test user search functionality"""
        # Create users with different names
        users_data = [
            UserCreate(name="John Doe", email="john@example.com", password="pass1", role="user"),
            UserCreate(name="Jane Smith", email="jane@example.com", password="pass2", role="user"),
            UserCreate(name="Bob Johnson", email="bob@example.com", password="pass3", role="admin"),
        ]
        
        for user_data in users_data:
            create_user(db_session, user_data)
        
        # Test search by name
        results = search_users(db_session, "John")
        assert len(results) == 2  # John Doe and Bob Johnson
        
        # Test search by email
        results = search_users(db_session, "jane")
        assert len(results) == 1
        assert results[0].email == "jane@example.com"
        
        # Test pagination
        results = search_users(db_session, "o", skip=1, limit=1)
        assert len(results) == 1
    
    def test_get_users_by_role(self, db_session: Session):
        """Test getting users by role"""
        # Create users with different roles
        users_data = [
            UserCreate(name="User 1", email="user1@example.com", password="pass1", role="user"),
            UserCreate(name="User 2", email="user2@example.com", password="pass2", role="user"),
            UserCreate(name="Admin 1", email="admin1@example.com", password="pass3", role="admin"),
        ]
        
        for user_data in users_data:
            create_user(db_session, user_data)
        
        # Test getting users by role
        users = get_users_by_role(db_session, "user")
        assert len(users) == 2
        
        admins = get_users_by_role(db_session, "admin")
        assert len(admins) == 1
        assert admins[0].role == "admin"
    
    def test_change_user_password(self, db_session: Session):
        """Test changing user password"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="oldpassword",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Change password
        result = change_user_password(db_session, created_user.id, "oldpassword", "newpassword")
        
        assert result is True
        
        # Verify new password works
        user = authenticate_user(db_session, "test@example.com", "newpassword")
        assert user is not None
        
        # Verify old password doesn't work
        user = authenticate_user(db_session, "test@example.com", "oldpassword")
        assert user is False
    
    def test_change_user_password_wrong_old_password(self, db_session: Session):
        """Test changing password with wrong old password"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="oldpassword",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Try to change password with wrong old password
        result = change_user_password(db_session, created_user.id, "wrongpassword", "newpassword")
        
        assert result is False
        
        # Verify old password still works
        user = authenticate_user(db_session, "test@example.com", "oldpassword")
        assert user is not None
    
    def test_reset_user_password(self, db_session: Session):
        """Test resetting user password"""
        # Create a user first
        user_data = UserCreate(
            name="Test User",
            email="test@example.com",
            password="oldpassword",
            role="user"
        )
        created_user = create_user(db_session, user_data)
        
        # Reset password
        result = reset_user_password(db_session, created_user.id, "newpassword")
        
        assert result is True
        
        # Verify new password works
        user = authenticate_user(db_session, "test@example.com", "newpassword")
        assert user is not None
        
        # Verify old password doesn't work
        user = authenticate_user(db_session, "test@example.com", "oldpassword")
        assert user is False 