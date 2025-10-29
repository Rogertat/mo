import pytest
from datetime import datetime
from pydantic import ValidationError
from schemas import (
    UserBase,
    UserCreate,
    UserLogin,
    User,
    IndustryCreateRequest,
    IndustryResponse,
    IndustryBase,
    IndustryCreate,
    IndustryUpdate,
    EventBase,
    EventCreate,
    EventUpdate,
    Event,
    ProjectBase,
    ProjectCreate,
    ProjectUpdate,
    Project,
    CategoryBase,
    CategoryCreate,
    CategoryUpdate,
    Category,
    AutotagBase,
    AutotagCreate,
    AutotagUpdate,
    Autotag
)


class TestUserSchemas:
    """Test user-related Pydantic schemas"""
    
    def test_user_base(self):
        """Test UserBase schema"""
        user = UserBase(
            name="Test User",
            email="test@example.com",
            role="admin"
        )
        
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "admin"
    
    def test_user_create(self):
        """Test UserCreate schema"""
        user = UserCreate(
            name="Test User",
            email="test@example.com",
            role="admin",
            password="password123"
        )
        
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "admin"
        assert user.password == "password123"
    
    def test_user_login(self):
        """Test UserLogin schema"""
        login = UserLogin(
            email="test@example.com",
            password="password123"
        )
        
        assert login.email == "test@example.com"
        assert login.password == "password123"
    
    def test_user_schema(self):
        """Test User schema"""
        user = User(
            id=1,
            name="Test User",
            email="test@example.com",
            role="admin",
            created_date=datetime.now()
        )
        
        assert user.id == 1
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "admin"


class TestIndustrySchemas:
    """Test industry-related Pydantic schemas"""
    
    def test_industry_create_request(self):
        """Test IndustryCreateRequest schema"""
        industry = IndustryCreateRequest(
            name="Technology",
            is_active=True
        )
        
        assert industry.name == "Technology"
        assert industry.is_active is True
    
    def test_industry_response(self):
        """Test IndustryResponse schema"""
        industry = IndustryResponse(
            id=1,
            name="Technology",
            is_active=True
        )
        
        assert industry.id == 1
        assert industry.name == "Technology"
        assert industry.is_active is True
    
    def test_industry_base(self):
        """Test IndustryBase schema"""
        industry = IndustryBase(
            name="Technology",
            is_active=True
        )
        
        assert industry.name == "Technology"
        assert industry.is_active is True
    
    def test_industry_create(self):
        """Test IndustryCreate schema"""
        industry = IndustryCreate(
            name="Technology",
            is_active=True
        )
        
        assert industry.name == "Technology"
        assert industry.is_active is True
    
    def test_industry_update(self):
        """Test IndustryUpdate schema"""
        industry = IndustryUpdate(
            name="New Technology",
            is_active=False
        )
        
        assert industry.name == "New Technology"
        assert industry.is_active is False


class TestEventSchemas:
    """Test event-related Pydantic schemas"""
    
    def test_event_base(self):
        """Test EventBase schema"""
        event = EventBase(
            name="event1",
            is_active=True,
            Context="Global",
            Adobe_Analytics_Name="event1"
        )
        
        assert event.name == "event1"
        assert event.is_active is True
        assert event.Context == "Global"
        assert event.Adobe_Analytics_Name == "event1"
    
    def test_event_create(self):
        """Test EventCreate schema"""
        event = EventCreate(
            name="event1",
            is_active=True,
            Context="Global",
            Adobe_Analytics_Name="event1"
        )
        
        assert event.name == "event1"
        assert event.is_active is True
    
    def test_event_update(self):
        """Test EventUpdate schema"""
        event = EventUpdate(
            name="new_event",
            is_active=False
        )
        
        assert event.name == "new_event"
        assert event.is_active is False
    
    def test_event_schema(self):
        """Test Event schema"""
        event = Event(
            id=1,
            name="event1",
            is_active=True
        )
        
        assert event.id == 1
        assert event.name == "event1"
        assert event.is_active is True


class TestProjectSchemas:
    """Test project-related Pydantic schemas"""
    
    def test_project_base(self):
        """Test ProjectBase schema"""
        project = ProjectBase(
            title="Test Project",
            owner="Test Owner",
            xdr_status=50,
            tagxpert_status=50
        )
        
        assert project.title == "Test Project"
        assert project.owner == "Test Owner"
        assert project.xdr_status == 50
        assert project.tagxpert_status == 50
    
    def test_project_create(self):
        """Test ProjectCreate schema"""
        project = ProjectCreate(
            title="Test Project",
            owner="Test Owner",
            project_industry_id=1,
            is_active=True
        )
        
        assert project.title == "Test Project"
        assert project.owner == "Test Owner"
        assert project.project_industry_id == 1
        assert project.is_active is True
    
    def test_project_update(self):
        """Test ProjectUpdate schema"""
        project = ProjectUpdate(
            title="Updated Project",
            owner="Updated Owner"
        )
        
        assert project.title == "Updated Project"
        assert project.owner == "Updated Owner"
    
    def test_project_schema(self):
        """Test Project schema"""
        project = Project(
            id=1,
            title="Test Project",
            owner="Test Owner",
            created_date="2024-01-01T00:00:00"
        )
        
        assert project.id == 1
        assert project.title == "Test Project"
        assert project.owner == "Test Owner"


class TestCategorySchemas:
    """Test category-related Pydantic schemas"""
    
    def test_category_base(self):
        """Test CategoryBase schema"""
        category = CategoryBase(
            name="Test Category",
            is_active=True
        )
        
        assert category.name == "Test Category"
        assert category.is_active is True
    
    def test_category_create(self):
        """Test CategoryCreate schema"""
        category = CategoryCreate(
            name="Test Category",
            is_active=True
        )
        
        assert category.name == "Test Category"
        assert category.is_active is True
    
    def test_category_update(self):
        """Test CategoryUpdate schema"""
        category = CategoryUpdate(
            name="Updated Category",
            is_active=False
        )
        
        assert category.name == "Updated Category"
        assert category.is_active is False
    
    def test_category_schema(self):
        """Test Category schema"""
        category = Category(
            id=1,
            name="Test Category",
            is_active=True
        )
        
        assert category.id == 1
        assert category.name == "Test Category"
        assert category.is_active is True


class TestAutotagSchemas:
    """Test autotag-related Pydantic schemas"""
    
    def test_autotag_base(self):
        """Test AutotagBase schema"""
        autotag = AutotagBase(
            project_id=1,
            ims="IMS123",
            client_id="client123",
            client_secret="secret123",
            scopes="read write",
            company_id="CO123",
            property_id="PR123",
            report_suite_dev="dev123",
            report_suite_staging="staging123",
            report_suite_prod="prod123"
        )
        
        assert autotag.project_id == 1
        assert autotag.ims == "IMS123"
        assert autotag.client_id == "client123"
        assert autotag.company_id == "CO123"
        assert autotag.property_id == "PR123"
    
    def test_autotag_create(self):
        """Test AutotagCreate schema"""
        autotag = AutotagCreate(
            project_id=1,
            ims="IMS123",
            client_id="client123",
            client_secret="secret123",
            scopes="read write",
            company_id="CO123",
            property_id="PR123",
            report_suite_dev="dev123",
            report_suite_staging="staging123",
            report_suite_prod="prod123"
        )
        
        assert autotag.project_id == 1
        assert autotag.name == "Auto-Tag Configuration"
    
    def test_autotag_update(self):
        """Test AutotagUpdate schema"""
        autotag = AutotagUpdate(
            project_id=2,
            ims="IMS456"
        )
        
        assert autotag.project_id == 2
        assert autotag.ims == "IMS456"
    
    def test_autotag_schema(self):
        """Test Autotag schema"""
        autotag = Autotag(
            id=1,
            project_id=1,
            ims="IMS123",
            client_id="client123",
            client_secret="secret123",
            scopes="read write",
            company_id="CO123",
            property_id="PR123",
            report_suite_dev="dev123",
            report_suite_staging="staging123",
            report_suite_prod="prod123"
        )
        
        assert autotag.id == 1
        assert autotag.project_id == 1


class TestSchemaValidation:
    """Test schema validation"""
    
    def test_user_email_validation(self):
        """Test email validation in UserBase"""
        # Valid email
        user = UserBase(
            name="Test",
            email="test@example.com",
            role="user"
        )
        assert user.email == "test@example.com"
    
    def test_industry_name_validation(self):
        """Test industry name validation"""
        # Valid name
        industry = IndustryBase(
            name="Technology",
            is_active=True
        )
        assert industry.name == "Technology"
    
    def test_project_required_fields(self):
        """Test project required fields"""
        project = ProjectBase(
            title="Required Field",
            owner="Owner"
        )
        assert project.title == "Required Field"
        assert project.owner == "Owner"


class TestSchemaDefaults:
    """Test schema default values"""
    
    def test_project_defaults(self):
        """Test ProjectBase default values"""
        project = ProjectBase(title="Test")
        
        assert project.title == "Test"
        assert project.owner == "Ganesh"
        assert project.xdr_status == 0
        assert project.tagxpert_status == 0
        assert project.project_type == "general"
    
    def test_autotag_defaults(self):
        """Test AutotagBase default values"""
        autotag = AutotagBase(
            ims="IMS123",
            client_id="client123",
            client_secret="secret123",
            scopes="read",
            company_id="CO123",
            property_id="PR123",
            report_suite_dev="dev123",
            report_suite_staging="staging123",
            report_suite_prod="prod123"
        )
        
        assert autotag.is_active is True
        assert autotag.name == "Auto-Tag Configuration"
    
    def test_category_defaults(self):
        """Test CategoryBase default values"""
        category = CategoryBase(name="Test Category")
        
        assert category.is_active is True

