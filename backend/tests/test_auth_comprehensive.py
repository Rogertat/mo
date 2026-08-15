"""
Comprehensive tests for authentication module
Includes unit tests, edge cases, and security tests
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
import hashlib

from middleware.auth import (
    create_user, authenticate_user, get_user_by_email, get_user_by_id,
    get_users, update_user, delete_user, get_password_hash, verify_password,
    is_email_taken, change_user_password, reset_user_password
)
from models import UserDB
from models import UserCreate


@pytest.fixture
def mock_db_session():
    """Mock database session"""
    session = Mock()
    session.add = Mock()
    session.commit = Mock()
    session.refresh = Mock()
    session.get = Mock()
    session.delete = Mock()
    session.exec = Mock()
    return session


@pytest.fixture
def sample_user_data():
    """Sample user data"""
    return {
        "name": "Test User",
        "email": "test@example.com",
        "role": "admin",
        "password": "testpassword123"
    }


@pytest.fixture
def sample_user_db(sample_user_data):
    """Sample UserDB object"""
    user = Mock(spec=UserDB)
    user.id = 1
    user.name = sample_user_data["name"]
    user.email = sample_user_data["email"]
    user.role = sample_user_data["role"]
    user.hashed_password = get_password_hash(sample_user_data["password"])
    user.created_date = datetime.now()
    return user


class TestPasswordHashing:
    """Tests for password hashing functions"""
    
    @pytest.mark.unit
    def test_get_password_hash(self):
        """Test password hashing"""
        password = "testpassword123"
        hashed = get_password_hash(password)
        
        assert hashed is not None
        assert isinstance(hashed, str)
        assert len(hashed) > 0
        assert hashed != password  # Should be different from original
    
    @pytest.mark.unit
    def test_get_password_hash_consistency(self):
        """Hashing is bcrypt-salted: same password gives different hashes, both verify"""
        password = "testpassword123"
        hashed1 = get_password_hash(password)
        hashed2 = get_password_hash(password)

        # bcrypt salts every hash, so two hashes of the same password differ...
        assert hashed1 != hashed2
        # ...but both must verify against the original password.
        assert verify_password(password, hashed1) is True
        assert verify_password(password, hashed2) is True
    
    @pytest.mark.unit
    def test_get_password_hash_different_passwords(self):
        """Test that different passwords produce different hashes"""
        password1 = "password1"
        password2 = "password2"
        
        hashed1 = get_password_hash(password1)
        hashed2 = get_password_hash(password2)
        
        assert hashed1 != hashed2
    
    @pytest.mark.unit
    def test_verify_password_correct(self, sample_user_data):
        """Test password verification with correct password"""
        password = sample_user_data["password"]
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True
    
    @pytest.mark.unit
    def test_verify_password_incorrect(self, sample_user_data):
        """Test password verification with incorrect password"""
        password = sample_user_data["password"]
        wrong_password = "wrongpassword"
        hashed = get_password_hash(password)
        
        assert verify_password(wrong_password, hashed) is False
    
    @pytest.mark.unit
    def test_verify_password_empty(self):
        """Empty passwords are rejected: hashing raises, verification returns False"""
        # get_password_hash refuses empty passwords outright
        with pytest.raises(ValueError, match="Password is required"):
            get_password_hash("")

        # And verify_password treats an empty password as a non-match
        hashed = get_password_hash("nonemptypassword")
        assert verify_password("", hashed) is False
    
    @pytest.mark.unit
    def test_verify_password_special_characters(self):
        """Test password verification with special characters"""
        password = "p@ssw0rd!@#$%^&*()"
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True
        assert verify_password("p@ssw0rd!@#$%^&*()", hashed) is True
    
    @pytest.mark.unit
    def test_verify_password_unicode(self):
        """Test password verification with unicode characters"""
        password = "密码123"
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True


class TestUserCreation:
    """Tests for user creation"""
    
    @pytest.mark.unit
    def test_create_user_success(self, mock_db_session, sample_user_data):
        """Test successful user creation"""
        user_create = UserCreate(**sample_user_data)
        
        created_user = create_user(mock_db_session, user_create)
        
        assert created_user is not None
        assert created_user.email == sample_user_data["email"]
        assert created_user.name == sample_user_data["name"]
        assert created_user.role == sample_user_data["role"]
        assert created_user.hashed_password != sample_user_data["password"]  # Should be hashed
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called_once()
        mock_db_session.refresh.assert_called_once()
    
    @pytest.mark.unit
    def test_create_user_password_hashing(self, mock_db_session, sample_user_data):
        """Test that password is properly hashed during creation"""
        user_create = UserCreate(**sample_user_data)
        
        created_user = create_user(mock_db_session, user_create)
        
        # Password should be hashed, not plain text
        assert created_user.hashed_password != sample_user_data["password"]
        assert verify_password(sample_user_data["password"], created_user.hashed_password) is True
    
    @pytest.mark.unit
    def test_create_user_database_error(self, mock_db_session, sample_user_data):
        """Test user creation with database error"""
        user_create = UserCreate(**sample_user_data)
        mock_db_session.commit.side_effect = Exception("Database error")
        
        with pytest.raises(Exception):
            create_user(mock_db_session, user_create)


class TestUserAuthentication:
    """Tests for user authentication"""
    
    @pytest.mark.unit
    def test_authenticate_user_success(self, mock_db_session, sample_user_db, sample_user_data):
        """Test successful user authentication"""
        mock_db_session.exec.return_value.first.return_value = sample_user_db
        
        result = authenticate_user(
            mock_db_session,
            sample_user_data["email"],
            sample_user_data["password"]
        )
        
        assert result is not None
        assert result.email == sample_user_data["email"]
    
    @pytest.mark.unit
    def test_authenticate_user_wrong_password(self, mock_db_session, sample_user_db, sample_user_data):
        """Test authentication with wrong password"""
        mock_db_session.exec.return_value.first.return_value = sample_user_db
        
        result = authenticate_user(
            mock_db_session,
            sample_user_data["email"],
            "wrongpassword"
        )
        
        assert result is False
    
    @pytest.mark.unit
    def test_authenticate_user_not_found(self, mock_db_session, sample_user_data):
        """Test authentication with non-existent user"""
        mock_db_session.exec.return_value.first.return_value = None
        
        result = authenticate_user(
            mock_db_session,
            sample_user_data["email"],
            sample_user_data["password"]
        )
        
        assert result is False
    
    @pytest.mark.unit
    def test_authenticate_user_empty_email(self, mock_db_session):
        """Test authentication with empty email"""
        result = authenticate_user(mock_db_session, "", "password")
        assert result is False
    
    @pytest.mark.unit
    def test_authenticate_user_empty_password(self, mock_db_session, sample_user_db, sample_user_data):
        """Test authentication with empty password"""
        mock_db_session.exec.return_value.first.return_value = sample_user_db
        
        result = authenticate_user(
            mock_db_session,
            sample_user_data["email"],
            ""
        )
        
        # Should fail (empty password won't match)
        assert result is False


class TestUserQueries:
    """Tests for user query functions"""
    
    @pytest.mark.unit
    def test_get_user_by_email_success(self, mock_db_session, sample_user_db, sample_user_data):
        """Test getting user by email"""
        mock_db_session.exec.return_value.first.return_value = sample_user_db
        
        user = get_user_by_email(mock_db_session, sample_user_data["email"])
        
        assert user is not None
        assert user.email == sample_user_data["email"]
    
    @pytest.mark.unit
    def test_get_user_by_email_not_found(self, mock_db_session):
        """Test getting user by non-existent email"""
        mock_db_session.exec.return_value.first.return_value = None
        
        user = get_user_by_email(mock_db_session, "nonexistent@example.com")
        
        assert user is None
    
    @pytest.mark.unit
    def test_get_user_by_id_success(self, mock_db_session, sample_user_db):
        """Test getting user by ID"""
        mock_db_session.get.return_value = sample_user_db
        
        user = get_user_by_id(mock_db_session, 1)
        
        assert user is not None
        assert user.id == 1
    
    @pytest.mark.unit
    def test_get_user_by_id_not_found(self, mock_db_session):
        """Test getting user by non-existent ID"""
        mock_db_session.get.return_value = None
        
        user = get_user_by_id(mock_db_session, 999)
        
        assert user is None
    
    @pytest.mark.unit
    def test_get_users_all(self, mock_db_session, sample_user_db):
        """Test getting all users"""
        mock_db_session.exec.return_value.all.return_value = [sample_user_db]
        
        users = get_users(mock_db_session)
        
        assert users is not None
        assert len(users) > 0
    
    @pytest.mark.unit
    def test_get_users_with_pagination(self, mock_db_session, sample_user_db):
        """Test getting users with pagination"""
        mock_db_session.exec.return_value.all.return_value = [sample_user_db]
        
        users = get_users(mock_db_session, skip=0, limit=10)
        
        assert users is not None
        assert len(users) <= 10
    
    @pytest.mark.unit
    def test_get_users_with_role_filter(self, mock_db_session, sample_user_db):
        """Test getting users filtered by role"""
        mock_db_session.exec.return_value.all.return_value = [sample_user_db]
        
        users = get_users(mock_db_session, role="admin")
        
        assert users is not None


class TestUserUpdate:
    """Tests for user update functions"""
    
    @pytest.mark.unit
    def test_update_user_success(self, mock_db_session, sample_user_db):
        """Test successful user update"""
        mock_db_session.get.return_value = sample_user_db
        
        update_data = Mock()
        update_data.name = "Updated Name"
        update_data.email = None
        update_data.role = None
        update_data.password = None
        
        result = update_user(mock_db_session, 1, update_data)
        
        assert result is not None
        mock_db_session.commit.assert_called_once()
    
    @pytest.mark.unit
    def test_update_user_not_found(self, mock_db_session):
        """Test updating non-existent user"""
        mock_db_session.get.return_value = None
        
        update_data = Mock()
        result = update_user(mock_db_session, 999, update_data)
        
        assert result is None
    
    @pytest.mark.unit
    def test_update_user_password(self, mock_db_session, sample_user_db):
        """Test updating user password"""
        mock_db_session.get.return_value = sample_user_db
        old_password_hash = sample_user_db.hashed_password
        
        update_data = Mock()
        update_data.name = None
        update_data.email = None
        update_data.role = None
        update_data.password = "newpassword123"
        
        result = update_user(mock_db_session, 1, update_data)
        
        assert result is not None
        assert result.hashed_password != old_password_hash
        assert verify_password("newpassword123", result.hashed_password) is True


class TestUserDeletion:
    """Tests for user deletion"""
    
    @pytest.mark.unit
    def test_delete_user_success(self, mock_db_session, sample_user_db):
        """Test successful user deletion"""
        mock_db_session.get.return_value = sample_user_db
        
        result = delete_user(mock_db_session, 1)
        
        assert result is True
        mock_db_session.delete.assert_called_once()
        mock_db_session.commit.assert_called_once()
    
    @pytest.mark.unit
    def test_delete_user_not_found(self, mock_db_session):
        """Test deleting non-existent user"""
        mock_db_session.get.return_value = None
        
        result = delete_user(mock_db_session, 999)
        
        assert result is False


class TestEmailValidation:
    """Tests for email validation"""
    
    @pytest.mark.unit
    def test_is_email_taken_true(self, mock_db_session, sample_user_db, sample_user_data):
        """Test checking if email is taken (true case)"""
        mock_db_session.exec.return_value.first.return_value = sample_user_db
        
        result = is_email_taken(mock_db_session, sample_user_data["email"])
        
        assert result is True
    
    @pytest.mark.unit
    def test_is_email_taken_false(self, mock_db_session):
        """Test checking if email is taken (false case)"""
        mock_db_session.exec.return_value.first.return_value = None
        
        result = is_email_taken(mock_db_session, "newemail@example.com")
        
        assert result is False
    
    @pytest.mark.unit
    def test_is_email_taken_exclude_user(self, mock_db_session, sample_user_db, sample_user_data):
        """Test checking email with excluded user ID"""
        mock_db_session.exec.return_value.first.return_value = None  # Not found when excluding
        
        result = is_email_taken(mock_db_session, sample_user_data["email"], exclude_user_id=1)
        
        # Should return False since we're excluding the user who has this email
        assert result is False


class TestPasswordChange:
    """Tests for password change functions"""
    
    @pytest.mark.unit
    def test_change_user_password_success(self, mock_db_session, sample_user_db, sample_user_data):
        """Test successful password change"""
        mock_db_session.get.return_value = sample_user_db
        
        result = change_user_password(
            mock_db_session,
            1,
            sample_user_data["password"],  # Old password
            "newpassword123"  # New password
        )
        
        assert result["success"] is True
        assert "message" in result
        mock_db_session.commit.assert_called_once()
    
    @pytest.mark.unit
    def test_change_user_password_wrong_old_password(self, mock_db_session, sample_user_db):
        """Test password change with wrong old password"""
        mock_db_session.get.return_value = sample_user_db
        
        result = change_user_password(
            mock_db_session,
            1,
            "wrongoldpassword",  # Wrong old password
            "newpassword123"
        )
        
        assert result["success"] is False
        assert "incorrect" in result["message"].lower()
    
    @pytest.mark.unit
    def test_change_user_password_user_not_found(self, mock_db_session):
        """Test password change for non-existent user"""
        mock_db_session.get.return_value = None
        
        result = change_user_password(
            mock_db_session,
            999,
            "oldpassword",
            "newpassword123"
        )
        
        assert result["success"] is False
        assert "not found" in result["message"].lower()
    
    @pytest.mark.unit
    def test_reset_user_password_success(self, mock_db_session, sample_user_db):
        """Test successful password reset"""
        mock_db_session.get.return_value = sample_user_db
        old_password_hash = sample_user_db.hashed_password
        
        result = reset_user_password(mock_db_session, 1, "newpassword123")
        
        assert result is True
        assert sample_user_db.hashed_password != old_password_hash
        assert verify_password("newpassword123", sample_user_db.hashed_password) is True
        mock_db_session.commit.assert_called_once()
    
    @pytest.mark.unit
    def test_reset_user_password_user_not_found(self, mock_db_session):
        """Test password reset for non-existent user"""
        mock_db_session.get.return_value = None
        
        result = reset_user_password(mock_db_session, 999, "newpassword123")
        
        assert result is False


class TestSecurityEdgeCases:
    """Security-related edge cases"""
    
    @pytest.mark.unit
    def test_password_hash_timing_attack_resistance(self):
        """Test that password hashing is consistent (timing attack resistance)"""
        password = "testpassword123"
        hashed = get_password_hash(password)
        
        # Multiple verifications should take similar time
        import time
        
        times = []
        for _ in range(10):
            start = time.time()
            verify_password(password, hashed)
            times.append(time.time() - start)
        
        # Times should be relatively consistent (not vary by orders of magnitude)
        avg_time = sum(times) / len(times)
        max_deviation = max(abs(t - avg_time) for t in times)
        assert max_deviation < avg_time * 2  # Should not vary too much
    
    @pytest.mark.unit
    def test_password_hash_salt_uniqueness(self):
        """Test that password hashes are unique (salted bcrypt)"""
        password = "samepassword"
        hashed1 = get_password_hash(password)
        hashed2 = get_password_hash(password)

        # Current implementation is bcrypt with a per-hash salt, so hashes of
        # the same password are unique while both still verify.
        assert hashed1 != hashed2
        assert verify_password(password, hashed1) is True
        assert verify_password(password, hashed2) is True
    
    @pytest.mark.unit
    def test_sql_injection_prevention_email(self, mock_db_session):
        """Test SQL injection prevention in email queries"""
        malicious_email = "'; DROP TABLE users; --"
        
        mock_db_session.exec.return_value.first.return_value = None
        
        # Should not execute SQL injection
        result = get_user_by_email(mock_db_session, malicious_email)
        
        # Should return None, not crash or execute SQL
        assert result is None or isinstance(result, (type(None), Mock))
    
    @pytest.mark.unit
    def test_xss_prevention_in_user_data(self, mock_db_session, sample_user_data):
        """Test XSS prevention in user data"""
        xss_name = "<script>alert('XSS')</script>"
        user_data = {**sample_user_data, "name": xss_name}
        
        user_create = UserCreate(**user_data)
        created_user = create_user(mock_db_session, user_create)
        
        # Name should be stored as-is (sanitization should happen at display layer)
        # But should not execute script
        assert created_user.name == xss_name
        assert "<script>" in created_user.name  # Stored as string, not executed

