"""
Additional tests to increase code coverage beyond 30%
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestAppPyAdditional:
    """Additional tests for app.py to increase coverage"""
    
    def test_adobe_config_values(self):
        """Test ADOBE_CONFIG has all required values"""
        from app import ADOBE_CONFIG
        
        assert "IMS_URL" in ADOBE_CONFIG
        assert "REACTOR_BASE_URL" in ADOBE_CONFIG
        assert "SCOPES" in ADOBE_CONFIG
        assert "COMPANY_ID" in ADOBE_CONFIG
        assert "IMS_ORG" in ADOBE_CONFIG
        assert isinstance(ADOBE_CONFIG["SCOPES"], str)
    
    def test_token_response_model(self):
        """Test TokenResponse model"""
        from app import TokenResponse
        
        token = TokenResponse(
            access_token="test_token",
            token_type="Bearer",
            expires_in=3600
        )
        
        assert token.access_token == "test_token"
        assert token.token_type == "Bearer"
        assert token.expires_in == 3600
    
    def test_property_request_model(self):
        """Test PropertyRequest model"""
        from app import PropertyRequest, PropertyAttributes
        
        attr = PropertyAttributes(
            name="Test Property",
            domains=["example.com"],
            platform="web"
        )
        request = PropertyRequest(
            attributes=attr,
            type="properties"
        )
        
        assert request.type == "properties"
        assert request.attributes.name == "Test Property"
    
    def test_property_data_model(self):
        """Test PropertyData model"""
        from app import PropertyData, PropertyRequest, PropertyAttributes
        
        attr = PropertyAttributes(
            name="Test Property",
            domains=["example.com"],
            platform="web"
        )
        prop_req = PropertyRequest(
            attributes=attr,
            type="properties"
        )
        prop_data = PropertyData(data=prop_req)
        
        assert prop_data.data.type == "properties"
    
    def test_global_exception_handler_setup(self):
        """Test that global exception handler is set up"""
        from app import app
        
        # Check that exception handler is registered
        assert app.exception_handlers is not None
        assert Exception in app.exception_handlers
    
    def test_http_exception_handler_setup(self):
        """Test that HTTP exception handler is set up"""
        from app import app
        from fastapi import HTTPException
        
        assert app.exception_handlers is not None
        assert HTTPException in app.exception_handlers
    
    def test_middleware_setup(self):
        """Test that middleware is set up"""
        from app import app
        
        # Check that middlewares are registered
        # In newer FastAPI versions, app.user_middleware contains the middleware list
        assert hasattr(app, 'user_middleware')
        # The app should have at least one middleware registered
        assert len(app.user_middleware) > 0


class TestAuthFunctions:
    """Additional auth function tests"""
    
    def test_verify_password_edge_cases(self):
        """Test edge cases for password verification"""
        from middleware.auth import verify_password, get_password_hash

        # Empty passwords are rejected: hashing raises, verification is False
        with pytest.raises(ValueError, match="Password is required"):
            get_password_hash("")
        assert verify_password("", get_password_hash("nonempty")) is False

        # Test with special characters
        special_pass = "!@#$%^&*()"
        hash_special = get_password_hash(special_pass)
        assert verify_password(special_pass, hash_special) is True
    
    def test_password_hash_consistency(self):
        """Test that password hashing is consistent"""
        from middleware.auth import get_password_hash, verify_password
        
        password = "test_password_123"
        hash1 = get_password_hash(password)
        hash2 = get_password_hash(password)

        # bcrypt salts each hash, so the same password produces different hashes
        assert hash1 != hash2

        # But both should verify
        assert verify_password(password, hash1) is True
        assert verify_password(password, hash2) is True


class TestModelsAdditional:
    """Additional model tests"""
    
    def test_user_model_fields(self):
        """Test all UserDB fields"""
        from models import UserDB
        
        user = UserDB(
            id=1,
            name="Test User",
            email="test@example.com",
            role="admin",
            hashed_password="hash123",
            created_date=datetime.now()
        )
        
        assert user.id == 1
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "admin"
        assert user.hashed_password == "hash123"
        assert isinstance(user.created_date, datetime)
    
    def test_project_model_all_fields(self):
        """Test all ProjectDB fields"""
        from models import ProjectDB
        
        project = ProjectDB(
            id=1,
            title="Test Project",
            owner="Test Owner",
            xdr_status=50,
            tagxpert_status=50,
            project_type="test",
            project_name="Test Project Name",
            project_description="Description",
            project_industry="Technology",
            project_platform="Web",
            project_domain_url="https://example.com",
            project_environment="production",
            project_analytics_tool="Adobe Analytics",
            project_industry_id=1,
            tag_management_type="Automatic",
            is_active=True,
            xdr_excel_json={"test": "data"},
            datalayer_json={"test": "data"}
        )
        
        assert project.id == 1
        assert project.title == "Test Project"
        assert project.xdr_status == 50
        assert project.tagxpert_status == 50
        assert project.is_active is True
    
    def test_industry_model_defaults(self):
        """Test Industry model with defaults"""
        from models import Industry
        
        industry = Industry(
            id=1,
            name="Test Industry"
        )
        
        # is_active should default to True
        assert industry.is_active is True


class TestDatabaseAdditional:
    """Additional database tests"""
    
    def test_connection_string_components(self):
        """Test connection string components"""
        from database import MYSQL_CONFIG, create_connection_string
        
        # Check MYSQL_CONFIG structure
        assert 'host' in MYSQL_CONFIG
        assert 'user' in MYSQL_CONFIG
        assert 'password' in MYSQL_CONFIG
        assert 'database' in MYSQL_CONFIG
        assert 'port' in MYSQL_CONFIG
    
    def test_database_session_manager_attributes(self):
        """Test DatabaseSessionManager attributes"""
        from database import DatabaseSessionManager
        
        manager = DatabaseSessionManager()
        
        assert manager.session is None
        assert manager.connection_attempts == 0
        assert manager.max_retries == 3
        assert manager.retry_delay == 1


class TestSchemasAdditional:
    """Additional schema tests"""
    
    def test_all_user_related_schemas(self):
        """Test all user schemas"""
        from models import UserBase, UserCreate, UserLogin, User
        
        # Test UserBase
        base = UserBase(name="Test", email="test@example.com", role="user")
        assert base.name == "Test"
        
        # Test UserCreate
        create = UserCreate(
            name="Test",
            email="test@example.com",
            role="user",
            password="pass123"
        )
        assert create.password == "pass123"
        
        # Test UserLogin
        login = UserLogin(email="test@example.com", password="pass123")
        assert login.email == "test@example.com"
        
        # Test User
        user = User(
            id=1,
            name="Test",
            email="test@example.com",
            role="user",
            created_date=datetime.now()
        )
        assert user.id == 1
    
    def test_project_schemas_with_optional_fields(self):
        """Test project schemas with optional fields"""
        from models import ProjectBase, ProjectCreate
        
        # Test with all fields
        project = ProjectBase(
            title="Test",
            owner="Owner",
            xdr_status=100,
            tagxpert_status=100,
            project_type="type",
            project_name="Name",
            project_description="Desc",
            project_industry="Tech",
            project_platform="Web",
            project_domain_url="https://example.com",
            project_environment="prod",
            project_analytics_tool="Tool",
            tag_management_type="Auto",
            is_active=True
        )
        
        assert project.title == "Test"
        assert project.owner == "Owner"
        assert project.xdr_status == 100


class TestAppModelsAdditional:
    """Additional app model tests"""
    
    def test_property_response_model(self):
        """Test PropertyResponse model"""
        from app import PropertyResponse
        
        response = PropertyResponse(data={"id": "123", "name": "Test"})
        assert response.data["id"] == "123"
    
    def test_extension_template_model(self):
        """Test ExtensionTemplate model"""
        from app import ExtensionTemplate
        
        template = ExtensionTemplate(
            name="Test Extension",
            delegate_descriptor_id="desc123",
            extension_package_id="pkg123",
            settings='{"key": "value"}',
            description="Test description",
            required=True
        )
        
        assert template.name == "Test Extension"
        assert template.delegate_descriptor_id == "desc123"
        assert template.required is True


class TestUtilityFunctions:
    """Test utility functions from various modules"""
    
    def test_utc_now_function(self):
        """Test utc_now function"""
        from models import utc_now
        
        result = utc_now()
        assert isinstance(result, datetime)
        assert result.tzinfo is not None
    
    def test_password_functions_edge_cases(self):
        """Test password functions with edge cases"""
        from middleware.auth import get_password_hash, verify_password
        
        # Test unicode characters
        unicode_pass = "测试密码123"
        hash_unicode = get_password_hash(unicode_pass)
        assert verify_password(unicode_pass, hash_unicode) is True
        
        # Test very long password
        long_pass = "a" * 100
        hash_long = get_password_hash(long_pass)
        assert verify_password(long_pass, hash_long) is True


class TestAppServicesAdditional:
    """Additional tests for app services"""
    
    def test_property_service_helper_methods(self):
        """Test PropertyService helper methods"""
        from app import AdobePropertyService
        
        # Test _extract_brand_name with various formats
        assert AdobePropertyService._extract_brand_name("test.com") == "Test"
        assert AdobePropertyService._extract_brand_name("blog.example.org") == "Example"
        
        # Test generate_property_name
        prop_name = AdobePropertyService.generate_property_name("test.com", "web")
        assert prop_name == "01|test.com|web"
    
    def test_extension_service_templates(self):
        """Test extension service templates"""
        from app import AdobeExtensionService
        
        templates = AdobeExtensionService.get_extension_templates()
        
        # Verify template structure
        for key, template in templates.items():
            assert hasattr(template, 'name')
            assert hasattr(template, 'delegate_descriptor_id')
            assert hasattr(template, 'extension_package_id')
            assert hasattr(template, 'settings')
            assert hasattr(template, 'required')


class TestModelFieldsValidation:
    """Test model field validations"""
    
    def test_models_with_all_optional_fields(self):
        """Test models with all optional fields populated"""
        from models import (
            KpiCategoryDB, KpiDB, GoalDB, 
            MetricDB, DimensionDB, EvarDB,
            PropertyDB, EventDB
        )
        
        # Test with all fields
        kpi_cat = KpiCategoryDB(name="Test", is_active=True)
        assert kpi_cat.is_active is True
        
        kpi = KpiDB(name="Test KPI", is_active=True)
        assert kpi.is_active is True
        
        goal = GoalDB(name="Test Goal", is_active=True)
        assert goal.is_active is True
        
        metric = MetricDB(name="Test Metric", is_active=True)
        assert metric.is_active is True
        
        dimension = DimensionDB(name="Test Dimension", is_active=True)
        assert dimension.is_active is True
    
    def test_json_fields_in_models(self):
        """Test JSON field handling in models"""
        from models import ProjectDB, EvarDB, EventDB
        
        # Test with JSON fields
        project = ProjectDB(
            title="Test",
            xdr_excel_json={"key": "value"},
            datalayer_json={"data": "layer"}
        )
        assert project.xdr_excel_json == {"key": "value"}
        assert project.datalayer_json == {"data": "layer"}
        
        evar = EvarDB(
            name="test",
            datalayer_path={"path": ["data", "layer"]}
        )
        assert evar.datalayer_path == {"path": ["data", "layer"]}
        
        event = EventDB(
            name="test",
            datalayer_path={"trigger": "click"}
        )
        assert event.datalayer_path == {"trigger": "click"}

