import pytest
from unittest.mock import Mock, patch
from middleware.auth import (
    verify_password,
    get_password_hash,
    create_user,
    authenticate_user,
    get_user_by_email,
    get_user_by_id,
    get_users,
    update_user,
    delete_user,
    get_users_count,
    is_email_taken,
    search_users,
    get_active_users,
    get_users_by_role,
    change_user_password,
    reset_user_password
)
from models import UserDB
from sqlmodel import Session


class TestPasswordFunctions:
    """Test password hashing and verification functions"""
    
    def test_get_password_hash(self):
        """Test password hashing"""
        password = "test_password_123"
        hashed = get_password_hash(password)
        
        assert hashed is not None
        assert isinstance(hashed, str)
        assert hashed != password
        # Current implementation is bcrypt (modular-crypt format), not raw SHA-256
        assert hashed.startswith("$2")
        assert verify_password(password, hashed) is True
    
    def test_verify_password_correct(self):
        """Test password verification with correct password"""
        password = "test_password_123"
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True
    
    def test_verify_password_incorrect(self):
        """Test password verification with incorrect password"""
        password = "test_password_123"
        wrong_password = "wrong_password_456"
        hashed = get_password_hash(password)
        
        assert verify_password(wrong_password, hashed) is False


class TestUserOperations:
    """Test user CRUD operations"""
    
    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session"""
        return Mock(spec=Session)
    
    @pytest.fixture
    def sample_user(self):
        """Create a sample user object"""
        from types import SimpleNamespace
        user = SimpleNamespace()
        user.name = "Test User"
        user.email = "test@example.com"
        user.role = "admin"
        user.password = "password123"
        return user
    
    def test_create_user(self, mock_db_session, sample_user):
        """Test user creation"""
        with patch('middleware.auth.UserDB') as mock_userdb:
            mock_user_instance = Mock()
            mock_userdb.return_value = mock_user_instance
            
            result = create_user(mock_db_session, sample_user)
            
            mock_userdb.assert_called_once()
            mock_db_session.add.assert_called_once()
            mock_db_session.commit.assert_called_once()
            mock_db_session.refresh.assert_called_once()
    
    def test_authenticate_user_not_found(self, mock_db_session):
        """Test authentication when user not found"""
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.first.return_value = None
            mock_exec.return_value = mock_result
            
            result = authenticate_user(mock_db_session, "test@example.com", "password")
            
            assert result is False
    
    def test_authenticate_user_wrong_password(self, mock_db_session):
        """Test authentication with wrong password"""
        user = Mock()
        user.hashed_password = get_password_hash("correct_password")
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.first.return_value = user
            mock_exec.return_value = mock_result
            
            result = authenticate_user(mock_db_session, "test@example.com", "wrong_password")
            
            assert result is False
    
    def test_get_user_by_email(self, mock_db_session):
        """Test getting user by email"""
        user = Mock()
        user.email = "test@example.com"
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.first.return_value = user
            mock_exec.return_value = mock_result
            
            result = get_user_by_email(mock_db_session, "test@example.com")
            
            assert result == user
    
    def test_get_user_by_id(self, mock_db_session):
        """Test getting user by ID"""
        user = Mock()
        mock_db_session.get.return_value = user
        
        result = get_user_by_id(mock_db_session, 1)
        
        assert result == user
        mock_db_session.get.assert_called_once()
    
    def test_get_users(self, mock_db_session):
        """Test getting users list"""
        users = [Mock(), Mock()]
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.all.return_value = users
            mock_exec.return_value = mock_result
            
            result = get_users(mock_db_session, skip=0, limit=10)
            
            assert result == users
    
    def test_update_user(self, mock_db_session):
        """Test updating user"""
        user = Mock()
        user.name = "Old Name"
        user.email = "old@example.com"
        user.role = "user"
        user.hashed_password = "old_hash"
        
        mock_db_session.get.return_value = user
        
        update_data = Mock()
        update_data.name = "New Name"
        update_data.email = "new@example.com"
        update_data.role = "admin"
        update_data.password = "new_password"
        
        result = update_user(mock_db_session, 1, update_data)
        
        assert result is not None
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called_once()
        mock_db_session.refresh.assert_called_once()
    
    def test_delete_user(self, mock_db_session):
        """Test deleting user"""
        user = Mock()
        mock_db_session.get.return_value = user
        
        result = delete_user(mock_db_session, 1)
        
        assert result is True
        mock_db_session.delete.assert_called_once()
        mock_db_session.commit.assert_called_once()
    
    def test_delete_user_not_found(self, mock_db_session):
        """Test deleting non-existent user"""
        mock_db_session.get.return_value = None
        
        result = delete_user(mock_db_session, 999)
        
        assert result is False
    
    def test_get_users_count(self, mock_db_session):
        """Test getting users count"""
        users = [Mock(), Mock()]
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.all.return_value = users
            mock_exec.return_value = mock_result
            
            result = get_users_count(mock_db_session)
            
            assert result == 2
    
    def test_is_email_taken(self, mock_db_session):
        """Test checking if email is taken"""
        user = Mock()
        user.email = "test@example.com"
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.first.return_value = user
            mock_exec.return_value = mock_result
            
            result = is_email_taken(mock_db_session, "test@example.com")
            
            assert result is True
    
    def test_is_email_taken_not_taken(self, mock_db_session):
        """Test checking if email is not taken"""
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.first.return_value = None
            mock_exec.return_value = mock_result
            
            result = is_email_taken(mock_db_session, "new@example.com")
            
            assert result is False
    
    def test_search_users(self, mock_db_session):
        """Test searching users"""
        users = [Mock()]
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.all.return_value = users
            mock_exec.return_value = mock_result
            
            result = search_users(mock_db_session, "test", skip=0, limit=10)
            
            assert result == users
    
    def test_get_active_users(self, mock_db_session):
        """Test getting active users"""
        users = [Mock(), Mock()]
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.all.return_value = users
            mock_exec.return_value = mock_result
            
            result = get_active_users(mock_db_session, skip=0, limit=10)
            
            assert result == users
    
    def test_get_users_by_role(self, mock_db_session):
        """Test getting users by role"""
        users = [Mock()]
        
        with patch.object(mock_db_session, 'exec') as mock_exec:
            mock_result = Mock()
            mock_result.all.return_value = users
            mock_exec.return_value = mock_result
            
            result = get_users_by_role(mock_db_session, "admin")
            
            assert result == users
    
    def test_change_user_password_success(self, mock_db_session):
        """Test changing password successfully"""
        user = Mock()
        user.hashed_password = get_password_hash("old_password")
        mock_db_session.get.return_value = user
        
        result = change_user_password(mock_db_session, 1, "old_password", "new_password")
        
        assert result["success"] is True
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called_once()
    
    def test_change_user_password_user_not_found(self, mock_db_session):
        """Test changing password for non-existent user"""
        mock_db_session.get.return_value = None
        
        result = change_user_password(mock_db_session, 999, "old_password", "new_password")
        
        assert result["success"] is False
        assert "not found" in result["message"].lower()
    
    def test_change_user_password_wrong_current_password(self, mock_db_session):
        """Test changing password with wrong current password"""
        user = Mock()
        user.hashed_password = get_password_hash("correct_password")
        mock_db_session.get.return_value = user
        
        result = change_user_password(mock_db_session, 1, "wrong_password", "new_password")
        
        assert result["success"] is False
        assert "incorrect" in result["message"].lower()
    
    def test_reset_user_password_success(self, mock_db_session):
        """Test resetting password successfully"""
        user = Mock()
        mock_db_session.get.return_value = user
        
        result = reset_user_password(mock_db_session, 1, "new_password")
        
        assert result is True
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called_once()
    
    def test_reset_user_password_user_not_found(self, mock_db_session):
        """Test resetting password for non-existent user"""
        mock_db_session.get.return_value = None
        
        result = reset_user_password(mock_db_session, 999, "new_password")
        
        assert result is False

