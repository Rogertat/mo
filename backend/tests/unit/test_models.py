import pytest
from datetime import datetime, timezone
from sqlmodel import Session, select
from models import (
    UserDB, ProjectDB, GoalDB, KpiDB, MetricDB, DimensionDB, EventDB, CompanyDB,
    MapGoalKpiDB, MapKpiCategoryKpiDB, MapMetricEventsDB, MapGoalKpiCategoryDB,
    AutoTagConfigurationDB, AutoTagProjectDetailsDB, AutoTagSchemaDetailsDB
)

class TestUserDB:
    """Test UserDB model"""
    
    def test_create_user(self, db_session: Session):
        """Test creating a user"""
        user = UserDB(
            name="Test User",
            email="test@example.com",
            hashed_password="hashed_password",
            role="user"
        )
        
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        
        assert user.id is not None
        assert user.name == "Test User"
        assert user.email == "test@example.com"
        assert user.role == "user"
        assert user.created_date is not None
        assert user.updated_date is not None
    
    def test_user_defaults(self, db_session: Session):
        """Test user default values"""
        user = UserDB(
            name="Test User",
            email="test@example.com",
            hashed_password="hashed_password"
        )
        
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        
        assert user.role == "user"  # Default role
        assert user.is_active is True  # Default active status

class TestProjectDB:
    """Test ProjectDB model"""
    
    def test_create_project(self, db_session: Session):
        """Test creating a project"""
        project = ProjectDB(
            title="Test Project",
            description="A test project",
            project_type="test",
            domain="test.com"
        )
        
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)
        
        assert project.id is not None
        assert project.title == "Test Project"
        assert project.description == "A test project"
        assert project.project_type == "test"
        assert project.domain == "test.com"
        assert project.created_date is not None
        assert project.updated_date is not None
    
    def test_project_defaults(self, db_session: Session):
        """Test project default values"""
        project = ProjectDB(
            title="Test Project",
            description="A test project"
        )
        
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)
        
        assert project.is_active is True  # Default active status
        assert project.created_date is not None
        assert project.updated_date is not None

class TestGoalDB:
    """Test GoalDB model"""
    
    def test_create_goal(self, db_session: Session):
        """Test creating a goal"""
        goal = GoalDB(
            name="Test Goal",
            description="A test goal"
        )
        
        db_session.add(goal)
        db_session.commit()
        db_session.refresh(goal)
        
        assert goal.id is not None
        assert goal.name == "Test Goal"
        assert goal.description == "A test goal"
        assert goal.created_date is not None
        assert goal.updated_date is not None
    
    def test_goal_defaults(self, db_session: Session):
        """Test goal default values"""
        goal = GoalDB(
            name="Test Goal"
        )
        
        db_session.add(goal)
        db_session.commit()
        db_session.refresh(goal)
        
        assert goal.is_active is True  # Default active status
        assert goal.created_date is not None
        assert goal.updated_date is not None

class TestKpiDB:
    """Test KpiDB model"""
    
    def test_create_kpi(self, db_session: Session):
        """Test creating a KPI"""
        kpi = KpiDB(
            name="Test KPI",
            description="A test KPI"
        )
        
        db_session.add(kpi)
        db_session.commit()
        db_session.refresh(kpi)
        
        assert kpi.id is not None
        assert kpi.name == "Test KPI"
        assert kpi.description == "A test KPI"
        assert kpi.created_date is not None
        assert kpi.updated_date is not None
    
    def test_kpi_defaults(self, db_session: Session):
        """Test KPI default values"""
        kpi = KpiDB(
            name="Test KPI"
        )
        
        db_session.add(kpi)
        db_session.commit()
        db_session.refresh(kpi)
        
        assert kpi.is_active is True  # Default active status
        assert kpi.created_date is not None
        assert kpi.updated_date is not None

class TestMetricDB:
    """Test MetricDB model"""
    
    def test_create_metric(self, db_session: Session):
        """Test creating a metric"""
        metric = MetricDB(
            name="Test Metric",
            description="A test metric"
        )
        
        db_session.add(metric)
        db_session.commit()
        db_session.refresh(metric)
        
        assert metric.id is not None
        assert metric.name == "Test Metric"
        assert metric.description == "A test metric"
        assert metric.created_date is not None
        assert metric.updated_date is not None
    
    def test_metric_defaults(self, db_session: Session):
        """Test metric default values"""
        metric = MetricDB(
            name="Test Metric"
        )
        
        db_session.add(metric)
        db_session.commit()
        db_session.refresh(metric)
        
        assert metric.is_active is True  # Default active status
        assert metric.created_date is not None
        assert metric.updated_date is not None

class TestDimensionDB:
    """Test DimensionDB model"""
    
    def test_create_dimension(self, db_session: Session):
        """Test creating a dimension"""
        dimension = DimensionDB(
            name="Test Dimension",
            description="A test dimension"
        )
        
        db_session.add(dimension)
        db_session.commit()
        db_session.refresh(dimension)
        
        assert dimension.id is not None
        assert dimension.name == "Test Dimension"
        assert dimension.description == "A test dimension"
        assert dimension.created_date is not None
        assert dimension.updated_date is not None
    
    def test_dimension_defaults(self, db_session: Session):
        """Test dimension default values"""
        dimension = DimensionDB(
            name="Test Dimension"
        )
        
        db_session.add(dimension)
        db_session.commit()
        db_session.refresh(dimension)
        
        assert dimension.is_active is True  # Default active status
        assert dimension.created_date is not None
        assert dimension.updated_date is not None

class TestEventDB:
    """Test EventDB model"""
    
    def test_create_event(self, db_session: Session):
        """Test creating an event"""
        event = EventDB(
            name="Test Event",
            description="A test event"
        )
        
        db_session.add(event)
        db_session.commit()
        db_session.refresh(event)
        
        assert event.id is not None
        assert event.name == "Test Event"
        assert event.description == "A test event"
        assert event.created_date is not None
        assert event.updated_date is not None
    
    def test_event_defaults(self, db_session: Session):
        """Test event default values"""
        event = EventDB(
            name="Test Event"
        )
        
        db_session.add(event)
        db_session.commit()
        db_session.refresh(event)
        
        assert event.is_active is True  # Default active status
        assert event.created_date is not None
        assert event.updated_date is not None

class TestCompanyDB:
    """Test CompanyDB model"""
    
    def test_create_company(self, db_session: Session):
        """Test creating a company"""
        company = CompanyDB(
            name="Test Company",
            description="A test company"
        )
        
        db_session.add(company)
        db_session.commit()
        db_session.refresh(company)
        
        assert company.id is not None
        assert company.name == "Test Company"
        assert company.description == "A test company"
        assert company.created_date is not None
        assert company.updated_date is not None
    
    def test_company_defaults(self, db_session: Session):
        """Test company default values"""
        company = CompanyDB(
            name="Test Company"
        )
        
        db_session.add(company)
        db_session.commit()
        db_session.refresh(company)
        
        assert company.is_active is True  # Default active status
        assert company.created_date is not None
        assert company.updated_date is not None

class TestMappingModels:
    """Test mapping models"""
    
    def test_map_goal_kpi(self, db_session: Session):
        """Test MapGoalKpiDB model"""
        # Create goal and KPI first
        goal = GoalDB(name="Test Goal")
        kpi = KpiDB(name="Test KPI")
        
        db_session.add(goal)
        db_session.add(kpi)
        db_session.commit()
        db_session.refresh(goal)
        db_session.refresh(kpi)
        
        # Create mapping
        mapping = MapGoalKpiDB(
            goal_id_bigint=goal.id,
            kpi_id_bigint=kpi.id
        )
        
        db_session.add(mapping)
        db_session.commit()
        db_session.refresh(mapping)
        
        assert mapping.id is not None
        assert mapping.goal_id_bigint == goal.id
        assert mapping.kpi_id_bigint == kpi.id
        assert mapping.created_date is not None
    
    def test_map_kpi_category_kpi(self, db_session: Session):
        """Test MapKpiCategoryKpiDB model"""
        # Create KPI first
        kpi = KpiDB(name="Test KPI")
        db_session.add(kpi)
        db_session.commit()
        db_session.refresh(kpi)
        
        # Create mapping
        mapping = MapKpiCategoryKpiDB(
            kpi_category_id_bigint=1,
            kpi_id_bigint=kpi.id
        )
        
        db_session.add(mapping)
        db_session.commit()
        db_session.refresh(mapping)
        
        assert mapping.id is not None
        assert mapping.kpi_category_id_bigint == 1
        assert mapping.kpi_id_bigint == kpi.id
        assert mapping.created_date is not None
    
    def test_map_metric_events(self, db_session: Session):
        """Test MapMetricEventsDB model"""
        # Create metric and event first
        metric = MetricDB(name="Test Metric")
        event = EventDB(name="Test Event")
        
        db_session.add(metric)
        db_session.add(event)
        db_session.commit()
        db_session.refresh(metric)
        db_session.refresh(event)
        
        # Create mapping
        mapping = MapMetricEventsDB(
            metric_id_bigint=metric.id,
            event_id_bigint=event.id
        )
        
        db_session.add(mapping)
        db_session.commit()
        db_session.refresh(mapping)
        
        assert mapping.id is not None
        assert mapping.metric_id_bigint == metric.id
        assert mapping.event_id_bigint == event.id
        assert mapping.created_date is not None
    
    def test_map_goal_kpi_category(self, db_session: Session):
        """Test MapGoalKpiCategoryDB model"""
        # Create goal first
        goal = GoalDB(name="Test Goal")
        db_session.add(goal)
        db_session.commit()
        db_session.refresh(goal)
        
        # Create mapping
        mapping = MapGoalKpiCategoryDB(
            goal_id_bigint=goal.id,
            kpi_category_id_bigint=1
        )
        
        db_session.add(mapping)
        db_session.commit()
        db_session.refresh(mapping)
        
        assert mapping.id is not None
        assert mapping.goal_id_bigint == goal.id
        assert mapping.kpi_category_id_bigint == 1
        assert mapping.created_date is not None

class TestAutoTagModels:
    """Test AutoTag configuration models"""
    
    def test_auto_tag_configuration(self, db_session: Session):
        """Test AutoTagConfigurationDB model"""
        config = AutoTagConfigurationDB(
            auto_tag_schema_details='{"test": "schema"}',
            auto_tag_project_details='{"test": "project"}',
            is_active=True
        )
        
        db_session.add(config)
        db_session.commit()
        db_session.refresh(config)
        
        assert config.id is not None
        assert config.auto_tag_schema_details == '{"test": "schema"}'
        assert config.auto_tag_project_details == '{"test": "project"}'
        assert config.is_active is True
        assert config.created_date is not None
        assert config.updated_date is not None
    
    def test_auto_tag_project_details(self, db_session: Session):
        """Test AutoTagProjectDetailsDB model"""
        project_details = AutoTagProjectDetailsDB(
            project_name="Test Project",
            project_domain="test.com",
            report_suite_production="rs_prod",
            report_suite_staging="rs_staging"
        )
        
        db_session.add(project_details)
        db_session.commit()
        db_session.refresh(project_details)
        
        assert project_details.id is not None
        assert project_details.project_name == "Test Project"
        assert project_details.project_domain == "test.com"
        assert project_details.report_suite_production == "rs_prod"
        assert project_details.report_suite_staging == "rs_staging"
        assert project_details.created_date is not None
        assert project_details.updated_date is not None
    
    def test_auto_tag_schema_details(self, db_session: Session):
        """Test AutoTagSchemaDetailsDB model"""
        schema_details = AutoTagSchemaDetailsDB(
            schema_name="Test Schema",
            schema_version="1.0",
            schema_data='{"test": "data"}'
        )
        
        db_session.add(schema_details)
        db_session.commit()
        db_session.refresh(schema_details)
        
        assert schema_details.id is not None
        assert schema_details.schema_name == "Test Schema"
        assert schema_details.schema_version == "1.0"
        assert schema_details.schema_data == '{"test": "data"}'
        assert schema_details.created_date is not None
        assert schema_details.updated_date is not None

class TestModelRelationships:
    """Test model relationships and constraints"""
    
    def test_user_project_relationship(self, db_session: Session):
        """Test user-project relationship"""
        # Create user
        user = UserDB(
            name="Test User",
            email="test@example.com",
            hashed_password="hashed_password"
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        
        # Create project
        project = ProjectDB(
            title="Test Project",
            description="A test project",
            user_id=user.id
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)
        
        assert project.user_id == user.id
    
    def test_goal_kpi_relationship(self, db_session: Session):
        """Test goal-KPI relationship through mapping"""
        # Create goal and KPI
        goal = GoalDB(name="Test Goal")
        kpi = KpiDB(name="Test KPI")
        
        db_session.add(goal)
        db_session.add(kpi)
        db_session.commit()
        db_session.refresh(goal)
        db_session.refresh(kpi)
        
        # Create mapping
        mapping = MapGoalKpiDB(
            goal_id_bigint=goal.id,
            kpi_id_bigint=kpi.id
        )
        db_session.add(mapping)
        db_session.commit()
        
        # Verify mapping exists
        result = db_session.exec(
            select(MapGoalKpiDB).where(
                MapGoalKpiDB.goal_id_bigint == goal.id,
                MapGoalKpiDB.kpi_id_bigint == kpi.id
            )
        ).first()
        
        assert result is not None
        assert result.goal_id_bigint == goal.id
        assert result.kpi_id_bigint == kpi.id

class TestModelValidation:
    """Test model validation and constraints"""
    
    def test_user_email_uniqueness(self, db_session: Session):
        """Test user email uniqueness constraint"""
        # Create first user
        user1 = UserDB(
            name="User 1",
            email="test@example.com",
            hashed_password="hashed_password"
        )
        db_session.add(user1)
        db_session.commit()
        
        # Try to create second user with same email
        user2 = UserDB(
            name="User 2",
            email="test@example.com",
            hashed_password="hashed_password"
        )
        db_session.add(user2)
        
        # Should raise integrity error
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_project_title_uniqueness(self, db_session: Session):
        """Test project title uniqueness constraint"""
        # Create first project
        project1 = ProjectDB(
            title="Test Project",
            description="First project"
        )
        db_session.add(project1)
        db_session.commit()
        
        # Try to create second project with same title
        project2 = ProjectDB(
            title="Test Project",
            description="Second project"
        )
        db_session.add(project2)
        
        # Should raise integrity error
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_required_fields(self, db_session: Session):
        """Test required fields validation"""
        # Try to create user without required fields
        user = UserDB()
        db_session.add(user)
        
        # Should raise validation error
        with pytest.raises(Exception):
            db_session.commit()
    
    def test_field_length_limits(self, db_session: Session):
        """Test field length limits"""
        # Try to create user with email longer than 255 characters
        long_email = "a" * 256 + "@example.com"
        user = UserDB(
            name="Test User",
            email=long_email,
            hashed_password="hashed_password"
        )
        db_session.add(user)
        
        # Should raise validation error
        with pytest.raises(Exception):
            db_session.commit() 