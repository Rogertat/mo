import pytest
from datetime import datetime, timezone
from models import (
    utc_now,
    UserDB,
    Industry,
    ProjectDB,
    GoalDB,
    KpiCategoryDB,
    KpiDB,
    TypeDB,
    MetricDB,
    DimensionDB,
    EvarDB,
    PropertyDB,
    EventDB,
    AutotagDB,
    AutotagConfigureDB,
    AuditDB,
    AuditLogDB,
    AuditSessionLogDB
)


class TestUtilityFunctions:
    """Test utility functions"""
    
    def test_utc_now(self):
        """Test UTC now function"""
        result = utc_now()
        
        assert isinstance(result, datetime)
        assert result.tzinfo is not None


class TestUserModel:
    """Test UserDB model"""
    
    def test_user_db_creation(self):
        """Test creating a UserDB instance"""
        user = UserDB(
            name="Test User",
            email="test@example.com",
            role="admin",
            hashed_password="hashed_password_123"
        )
        
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "admin"
        assert user.hashed_password == "hashed_password_123"
        assert isinstance(user.created_date, datetime)
    
    def test_user_db_str(self):
        """Test UserDB string representation"""
        user = UserDB(
            name="Test User",
            email="test@example.com",
            role="admin",
            hashed_password="hashed_password_123"
        )
        
        assert str(user) == "Test User"


class TestIndustryModel:
    """Test Industry model"""
    
    def test_industry_creation(self):
        """Test creating an Industry instance"""
        industry = Industry(
            name="Technology",
            is_active=True
        )
        
        assert industry.name == "Technology"
        assert industry.is_active is True
        assert industry.id is None
    
    def test_industry_repr(self):
        """Test Industry representation"""
        industry = Industry(
            id=1,
            name="Technology",
            is_active=True
        )
        
        repr_str = repr(industry)
        assert "Technology" in repr_str
        assert "active=True" in repr_str


class TestProjectModel:
    """Test ProjectDB model"""
    
    def test_project_db_creation(self):
        """Test creating a ProjectDB instance"""
        project = ProjectDB(
            title="Test Project",
            owner="Test Owner",
            project_name="Test Project Name",
            project_domain_url="https://example.com"
        )
        
        assert project.title == "Test Project"
        assert project.owner == "Test Owner"
        assert project.project_name == "Test Project Name"
        assert project.project_domain_url == "https://example.com"
        assert project.xdr_status == 50
        assert project.tagxpert_status == 50
        assert project.is_active is True
        assert isinstance(project.created_date, datetime)
    
    def test_project_db_str(self):
        """Test ProjectDB string representation"""
        project = ProjectDB(
            title="Test Project",
            owner="Test Owner"
        )
        
        assert str(project) == "Test Project"


class TestGoalModel:
    """Test GoalDB model"""
    
    def test_goal_creation(self):
        """Test creating a GoalDB instance"""
        goal = GoalDB(
            name="Increase Sales",
            is_active=True
        )
        
        assert goal.name == "Increase Sales"
        assert goal.is_active is True
        assert goal.id is None
    
    def test_goal_str(self):
        """Test GoalDB string representation"""
        goal = GoalDB(name="Increase Sales")
        
        assert str(goal) == "Increase Sales"


class TestKpiModels:
    """Test KPI related models"""
    
    def test_kpi_category_creation(self):
        """Test creating a KpiCategoryDB instance"""
        kpi_category = KpiCategoryDB(
            name="Conversion",
            is_active=True
        )
        
        assert kpi_category.name == "Conversion"
        assert kpi_category.is_active is True
    
    def test_kpi_creation(self):
        """Test creating a KpiDB instance"""
        kpi = KpiDB(
            name="Click-Through Rate",
            is_active=True
        )
        
        assert kpi.name == "Click-Through Rate"
        assert kpi.is_active is True
    
    def test_kpi_category_str(self):
        """Test KpiCategoryDB string representation"""
        kpi_category = KpiCategoryDB(name="Conversion")
        
        assert str(kpi_category) == "Conversion"
    
    def test_kpi_str(self):
        """Test KpiDB string representation"""
        kpi = KpiDB(name="Click-Through Rate")
        
        assert str(kpi) == "Click-Through Rate"


class TestMetricDimensionModels:
    """Test Metric and Dimension models"""
    
    def test_metric_creation(self):
        """Test creating a MetricDB instance"""
        metric = MetricDB(
            name="Page Views",
            is_active=True
        )
        
        assert metric.name == "Page Views"
        assert metric.is_active is True
    
    def test_dimension_creation(self):
        """Test creating a DimensionDB instance"""
        dimension = DimensionDB(
            name="Country",
            is_active=True
        )
        
        assert dimension.name == "Country"
        assert dimension.is_active is True
    
    def test_metric_str(self):
        """Test MetricDB string representation"""
        metric = MetricDB(name="Page Views")
        
        assert str(metric) == "Page Views"
    
    def test_dimension_str(self):
        """Test DimensionDB string representation"""
        dimension = DimensionDB(name="Country")
        
        assert str(dimension) == "Country"


class TestPropertyModels:
    """Test Property and related models"""
    
    def test_property_creation(self):
        """Test creating a PropertyDB instance"""
        property_obj = PropertyDB(
            name="Page Name",
            is_active=True,
            Context="Page",
            Adobe_Analytics_Name="pagename"
        )
        
        assert property_obj.name == "Page Name"
        assert property_obj.is_active is True
        assert property_obj.Context == "Page"
        assert property_obj.Adobe_Analytics_Name == "pagename"
    
    def test_property_str(self):
        """Test PropertyDB string representation"""
        property_obj = PropertyDB(name="Page Name")
        
        assert str(property_obj) == "Page Name"


class TestEventModel:
    """Test EventDB model"""
    
    def test_event_creation(self):
        """Test creating an EventDB instance"""
        event = EventDB(
            name="event1",
            is_active=True,
            Context="Global",
            Adobe_Analytics_Name="event1"
        )
        
        assert event.name == "event1"
        assert event.is_active is True
        assert event.Context == "Global"
        assert event.Adobe_Analytics_Name == "event1"
    
    def test_event_str(self):
        """Test EventDB string representation"""
        event = EventDB(name="event1")
        
        assert str(event) == "event1"


class TestAutotagModels:
    """Test Autotag related models"""
    
    def test_autotag_creation(self):
        """Test creating an AutotagDB instance"""
        autotag = AutotagDB(
            project_id=1,
            property_id="PR123",
            company_id="CO123",
            name="Auto-Tag Configuration",
            ims="IMS123",
            client_id="client123",
            client_secret="secret123",
            scopes="read write",
            report_suite_dev="dev123",
            report_suite_staging="staging123",
            report_suite_prod="prod123"
        )
        
        assert autotag.project_id == 1
        assert autotag.property_id == "PR123"
        assert autotag.company_id == "CO123"
        assert autotag.name == "Auto-Tag Configuration"
        assert autotag.status == "pending"
        assert autotag.progress == 0
        assert autotag.is_active is True
    
    def test_autotag_repr(self):
        """Test AutotagDB representation"""
        autotag = AutotagDB(
            id=1,
            project_id=1,
            name="Test Autotag"
        )
        
        repr_str = repr(autotag)
        assert "Test Autotag" in repr_str
    
    def test_autotag_str(self):
        """Test AutotagDB string representation"""
        autotag = AutotagDB(
            id=1,
            project_id=1,
            name="Test Autotag"
        )
        
        assert "Autotag Config 1" in str(autotag)


class TestAuditModels:
    """Test Audit related models"""
    
    def test_audit_creation(self):
        """Test creating an AuditDB instance"""
        audit = AuditDB(
            project_id=1,
            project_name="Test Project",
            analytics_tool="Adobe Analytics",
            platform="Web",
            tag_health="Good",
            status="completed"
        )
        
        assert audit.project_id == 1
        assert audit.project_name == "Test Project"
        assert audit.analytics_tool == "Adobe Analytics"
        assert audit.platform == "Web"
        assert audit.tag_health == "Good"
        assert audit.status == "completed"
        assert isinstance(audit.created_date, datetime)
    
    def test_audit_repr(self):
        """Test AuditDB representation"""
        audit = AuditDB(
            id=1,
            project_id=1,
            status="completed"
        )
        
        repr_str = repr(audit)
        assert "completed" in repr_str
    
    def test_audit_log_creation(self):
        """Test creating an AuditLogDB instance"""
        audit_log = AuditLogDB(
            project_id=1,
            project_name="Test Project",
            tag_detected="Adobe Analytics, Google Analytics",
            issues_found="Missing tags",
            score=85.5
        )
        
        assert audit_log.project_id == 1
        assert audit_log.project_name == "Test Project"
        assert audit_log.tag_detected == "Adobe Analytics, Google Analytics"
        assert audit_log.issues_found == "Missing tags"
        assert audit_log.score == 85.5
    
    def test_audit_session_log_creation(self):
        """Test creating an AuditSessionLogDB instance"""
        session_log = AuditSessionLogDB(
            audit_session_id="session_123",
            project_id=1,
            level="INFO",
            message="Test log message",
            url="https://example.com"
        )
        
        assert session_log.audit_session_id == "session_123"
        assert session_log.project_id == 1
        assert session_log.level == "INFO"
        assert session_log.message == "Test log message"
        assert session_log.url == "https://example.com"
        assert isinstance(session_log.created_date, datetime)


class TestTypeModel:
    """Test TypeDB model"""
    
    def test_type_creation(self):
        """Test creating a TypeDB instance"""
        type_obj = TypeDB(
            name="Custom",
            is_active=True
        )
        
        assert type_obj.name == "Custom"
        assert type_obj.is_active is True
    
    def test_type_str(self):
        """Test TypeDB string representation"""
        type_obj = TypeDB(name="Custom")
        
        assert str(type_obj) == "Custom"


class TestEvarModel:
    """Test EvarDB model"""
    
    def test_evar_creation(self):
        """Test creating an EvarDB instance"""
        evar = EvarDB(
            name="eVar1",
            is_active=True,
            Context="Page",
            Adobe_Analytics_Name="evar1",
            Status="Enabled",
            Platforms="Web"
        )
        
        assert evar.name == "eVar1"
        assert evar.is_active is True
        assert evar.Context == "Page"
        assert evar.Adobe_Analytics_Name == "evar1"
        assert evar.Status == "Enabled"
        assert evar.Platforms == "Web"
    
    def test_evar_str(self):
        """Test EvarDB string representation"""
        evar = EvarDB(name="eVar1")
        
        assert str(evar) == "eVar1"

