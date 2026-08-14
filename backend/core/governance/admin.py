from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from datetime import datetime, timezone
from database import engine
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, MetricDB, DimensionDB, 
    EvarDB, PropertyDB, EventDB, MapGoalKpiDB, MapGoalKpiCategoryDB, 
    MapKpiCategoryKpiDB, MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB, 
    MapDimensionEvarDB, MapDimensionPropertyDB, KpiStructuredDetailsDB,
    UserDB, MapGoalKpiCategoryKpiDB,MapGoalKpiCategoryDB, Industry,
    MapGoalIndustryDB, AutotagDB
)

from models.mapping_schemas import (
    MapGoalKpiCategoryKpiCreate,
    MapGoalKpiCategoryKpiUpdate
)

import os

GOAL_NAME = "goal.name"
KPI_CATEGORY_NAME = "kpi_category.name"
KPI_NAME = "kpi.name"
METRIC_NAME = "metric.name"
DIMENSION_NAME = "dimension.name"
EVENT_NAME = "event.name"
PROPERTY_NAME = "property.name"
EVAR_NAME = "evar.name"
INDUSTRY_NAME = "industry.name"
PROJECT_TITLE = "project.title"

# SQLAdmin Authentication
class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        try:
            form = await request.form()
            username = form.get("username") or form.get("email", "")
            password = form.get("password", "")
            
            # Use environment variables for admin credentials
            admin_username = os.getenv('ADMIN_USERNAME', 'admin')
            admin_password = (os.getenv('ADMIN_PASSWORD') or "").strip()
            
            # Debug logging (remove in production)
            print(f"[AdminAuth] Login attempt - Username: {username}, Expected: {admin_username}")
            print(f"[AdminAuth] Password match: {password == admin_password}")
            
            if admin_password and username == admin_username and password == admin_password:
                request.session.update({"token": "authenticated"})
                print("[AdminAuth] Login successful")
                return True
            else:
                print("[AdminAuth] Login failed - invalid credentials")
                return False
        except Exception as e:
            print(f"[AdminAuth] Login error: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        # Token should be "authenticated" (matching what we set in login)
        return token == "authenticated" or token == "..."

# Enhanced User Admin with new columns
class UserAdmin(ModelView, model=UserDB):
    name = "User"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        UserDB.id, UserDB.name, UserDB.email, UserDB.role, 
        UserDB.created_date
    ]
    column_searchable_list = [UserDB.name, UserDB.email, UserDB.role]
    column_sortable_list = [UserDB.id, UserDB.name, UserDB.email, UserDB.created_date]
    column_details_exclude_list = [UserDB.hashed_password]  # Hide password
    column_default_sort = ("created_date", True)
    
class IndustryAdmin(ModelView, model=Industry):
    name = "Industry"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [Industry.id, Industry.name, Industry.is_active]
    column_searchable_list = [Industry.name]
    column_sortable_list = [Industry.id, Industry.name]
    column_filters = [Industry.is_active]
    column_default_sort = ("id", True)
    form_excluded_columns = [
        "industry_goals",
        "projects"
    ]


# Enhanced Project Admin with new columns and relationships
class ProjectAdmin(ModelView, model=ProjectDB):
    name = "Project"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        ProjectDB.id, ProjectDB.title, ProjectDB.owner, ProjectDB.created_date, 
        ProjectDB.xdr_status, ProjectDB.tagxpert_status, ProjectDB.validate_status, ProjectDB.project_type,
        ProjectDB.project_name, ProjectDB.project_description,
        ProjectDB.project_industry, ProjectDB.project_platform, ProjectDB.project_domain_url,
        ProjectDB.project_environment, ProjectDB.project_analytics_tool
    ]
    column_searchable_list = [
        ProjectDB.title, ProjectDB.owner, ProjectDB.project_type, 
        ProjectDB.project_name, ProjectDB.project_industry,
        ProjectDB.project_platform, ProjectDB.project_environment
    ]
    column_sortable_list = [
        ProjectDB.id, ProjectDB.created_date, ProjectDB.xdr_status, 
        ProjectDB.tagxpert_status, ProjectDB.validate_status
    ]
    column_details_exclude_list = []
    column_default_sort = ("created_date", True)
    form_excluded_columns = [
        "kpi_structured_details",
        "autotag_configs",
        "autotag_configures",
        "complete_details"
    ]

# Enhanced Goal Admin
class GoalAdmin(ModelView, model=GoalDB):
    name = "Goal"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [GoalDB.id, GoalDB.name, GoalDB.is_active]
    column_searchable_list = [GoalDB.name]
    column_sortable_list = [GoalDB.id, GoalDB.name]
    column_filters = [GoalDB.is_active]
    form_excluded_columns = [
        "goal_kpi_mappings",
        "goal_kpi_category_mappings",
        "goal_kpi_category_kpi_mappings",
        "kpi_structured_details",
        "kpi_category_kpi_goal_mappings",
        "goal_industries"
    ]

class KpiCategoryAdmin(ModelView, model=KpiCategoryDB):
    name = "KPI Categorie"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [KpiCategoryDB.id, KpiCategoryDB.name, KpiCategoryDB.is_active]
    column_searchable_list = [KpiCategoryDB.name]
    column_sortable_list = [KpiCategoryDB.id, KpiCategoryDB.name]
    column_filters = [KpiCategoryDB.is_active]
    form_excluded_columns = [
        "goal_kpi_category_mappings",
        "kpi_category_kpi_mappings",
        "goal_kpi_category_kpi_mappings",
        "kpi_structured_details"
    ]

# Enhanced KPI Admin with new columns
class KpiAdmin(ModelView, model=KpiDB):
    name = "KPI"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [KpiDB.id, KpiDB.name, KpiDB.is_active]
    column_searchable_list = [KpiDB.name]
    column_sortable_list = [KpiDB.id, KpiDB.name]
    column_filters = [KpiDB.is_active]
    form_excluded_columns = [
        "goal_kpi_mappings",
        "kpi_category_kpi_mappings",
        "kpi_metric_mappings",
        "kpi_dimension_mappings",
        "goal_kpi_category_kpi_mappings",
        "kpi_structured_details"
    ]

class TypeAdmin(ModelView, model=TypeDB):
    name = "Type"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [TypeDB.id, TypeDB.name, TypeDB.is_active]
    column_searchable_list = [TypeDB.name]
    column_sortable_list = [TypeDB.id, TypeDB.name]
    column_filters = [TypeDB.is_active]

class MetricAdmin(ModelView, model=MetricDB):
    name = "Metric"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [MetricDB.id, MetricDB.name, MetricDB.is_active]
    column_searchable_list = [MetricDB.name]
    column_sortable_list = [MetricDB.id, MetricDB.name]
    column_filters = [MetricDB.is_active]
    form_excluded_columns = [
        "kpi_metric_mappings",
        "metric_event_mappings",
        "kpi_structured_details"
    ]

class DimensionAdmin(ModelView, model=DimensionDB):
    name = "Dimension"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [DimensionDB.id, DimensionDB.name, DimensionDB.is_active]
    column_searchable_list = [DimensionDB.name]
    column_sortable_list = [DimensionDB.id, DimensionDB.name]
    column_filters = [DimensionDB.is_active]
    form_excluded_columns = [
        "kpi_dimension_mappings",
        "dimension_evar_mappings",
        "dimension_property_mappings",
        "kpi_structured_details"
    ]

class EvarAdmin(ModelView, model=EvarDB):
    name = "EVar"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        EvarDB.id, EvarDB.name, EvarDB.is_active, EvarDB.Context,
        EvarDB.Adobe_Analytics_Name, EvarDB.Status, EvarDB.Platforms, EvarDB.allocation, EvarDB.type
    ]
    column_searchable_list = [EvarDB.name, EvarDB.Context, EvarDB.Adobe_Analytics_Name]
    column_sortable_list = [EvarDB.id, EvarDB.name, EvarDB.Status]
    column_filters = [EvarDB.is_active, EvarDB.Status, EvarDB.Platforms]
    column_details_list = [
        EvarDB.id, EvarDB.name, EvarDB.is_active, EvarDB.Context,
        EvarDB.Adobe_Analytics_Name, EvarDB.Status, EvarDB.Expiration,
        EvarDB.Platforms, EvarDB.Description, EvarDB.WhereWhenToSet,
        EvarDB.SetExample, EvarDB.KeyNotes
    ]
    form_excluded_columns = [
        "dimension_evar_mappings",
        "kpi_structured_details"
    ]

class PropertyAdmin(ModelView, model=PropertyDB):
    name = "Propertie"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        PropertyDB.id, PropertyDB.name, PropertyDB.is_active, PropertyDB.Context,
        PropertyDB.Adobe_Analytics_Name, PropertyDB.Status, PropertyDB.Platforms
    ]
    column_searchable_list = [PropertyDB.name, PropertyDB.Context, PropertyDB.Adobe_Analytics_Name]
    column_sortable_list = [PropertyDB.id, PropertyDB.name, PropertyDB.Status]
    column_filters = [PropertyDB.is_active, PropertyDB.Status, PropertyDB.Platforms]
    column_details_list = [
        PropertyDB.id, PropertyDB.name, PropertyDB.is_active, PropertyDB.Context,
        PropertyDB.Adobe_Analytics_Name, PropertyDB.Status, PropertyDB.Platforms,
        PropertyDB.Description, PropertyDB.WhereWhenToSet, PropertyDB.SetExample,
        PropertyDB.KeyNotes, PropertyDB.ReportsAndAnalytics, PropertyDB.Path
    ]
    form_excluded_columns = [
        "dimension_property_mappings",
        "kpi_structured_details"
    ]

class EventAdmin(ModelView, model=EventDB):
    name = "Event"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        EventDB.id, EventDB.name, EventDB.is_active, EventDB.Context,
        EventDB.Adobe_Analytics_Name, EventDB.Status, EventDB.Type, EventDB.visibility, 
        EventDB.tech_spec_trigger, EventDB.unique_event_recording, EventDB.event_scope, EventDB.event_trigger_type
    ]
    column_searchable_list = [EventDB.name, EventDB.Context, EventDB.Adobe_Analytics_Name, EventDB.Type, EventDB.event_scope, EventDB.event_trigger_type]
    column_sortable_list = [EventDB.id, EventDB.name, EventDB.Status, EventDB.Type, EventDB.event_scope, EventDB.event_trigger_type]
    column_filters = [EventDB.is_active, EventDB.Status, EventDB.Platforms, EventDB.Type, EventDB.event_scope, EventDB.event_trigger_type]
    column_details_list = [
        EventDB.id, EventDB.name, EventDB.is_active, EventDB.Context,
        EventDB.Adobe_Analytics_Name, EventDB.Status, EventDB.Platforms,
        EventDB.Description, EventDB.WhereWhenToSet, EventDB.SetExample,
        EventDB.KeyNotes, EventDB.Type, EventDB.visibility, EventDB.tech_spec_trigger,
        EventDB.tech_spec_metric, EventDB.tech_spec_dimension, EventDB.datalayer_trigger,
        EventDB.datalayer_event_name, EventDB.aep_xdm_path, EventDB.unique_event_recording, EventDB.event_scope, EventDB.event_trigger_type
    ]
    form_excluded_columns = [
        "metric_event_mappings",
        "kpi_structured_details"
    ]

# Enhanced Mapping Admins with better relationship display

class MapGoalIndustryAdmin(ModelView, model=MapGoalIndustryDB):
    name = "Goal-Industry Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    
    column_list = [
        MapGoalIndustryDB.id,
        GOAL_NAME,           # requires relationship setup
        INDUSTRY_NAME,       # requires relationship setup
        MapGoalIndustryDB.is_active,
        MapGoalIndustryDB.created_date
    ]
    
    column_searchable_list = [GOAL_NAME, INDUSTRY_NAME]
    column_sortable_list = [
        MapGoalIndustryDB.id,
        GOAL_NAME,
        INDUSTRY_NAME,
        MapGoalIndustryDB.created_date
    ]
    
    column_filters = [MapGoalIndustryDB.is_active]
    column_default_sort = ("created_date", True)


class MapGoalKpiAdmin(ModelView, model=MapGoalKpiDB):
    name = "Goal-KPI Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapGoalKpiDB.id,
        GOAL_NAME,
        KPI_NAME,
        MapGoalKpiDB.is_active,
        MapGoalKpiDB.created_date
    ]
    column_searchable_list = [GOAL_NAME, KPI_NAME]
    column_sortable_list = [
        MapGoalKpiDB.id,
        GOAL_NAME,
        KPI_NAME,
        MapGoalKpiDB.created_date
    ]
    column_filters = [MapGoalKpiDB.is_active]
    column_default_sort = ("created_date", True)

class MapGoalKpiCategoryAdmin(ModelView, model=MapGoalKpiCategoryDB):
    name = "Goal-KPI Category Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapGoalKpiCategoryDB.id,
        GOAL_NAME,
        KPI_CATEGORY_NAME,
        MapGoalKpiCategoryDB.is_active,
        MapGoalKpiCategoryDB.created_date
    ]
    column_searchable_list = [GOAL_NAME, KPI_CATEGORY_NAME]
    column_sortable_list = [
        MapGoalKpiCategoryDB.id,
        GOAL_NAME,
        KPI_CATEGORY_NAME,
        MapGoalKpiCategoryDB.created_date
    ]
    column_filters = [MapGoalKpiCategoryDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiCategoryKpiAdmin(ModelView, model=MapKpiCategoryKpiDB):
    name = "KPI Category-KPI Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapKpiCategoryKpiDB.id,
        KPI_CATEGORY_NAME,
        KPI_NAME,
        GOAL_NAME,
        MapKpiCategoryKpiDB.is_active,
        MapKpiCategoryKpiDB.created_date
    ]
    column_searchable_list = [KPI_CATEGORY_NAME, KPI_NAME, GOAL_NAME]
    column_sortable_list = [
        MapKpiCategoryKpiDB.id,
        KPI_CATEGORY_NAME,
        KPI_NAME,
        GOAL_NAME,
        MapKpiCategoryKpiDB.created_date
    ]
    column_filters = [MapKpiCategoryKpiDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiMetricAdmin(ModelView, model=MapKpiMetricDB):
    name = "KPI-Metric Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapKpiMetricDB.id,
        KPI_NAME,
        METRIC_NAME,
        MapKpiMetricDB.is_active,
        MapKpiMetricDB.created_date
    ]
    column_searchable_list = [KPI_NAME, METRIC_NAME]
    column_sortable_list = [
        MapKpiMetricDB.id,
        KPI_NAME,
        METRIC_NAME,
        MapKpiMetricDB.created_date
    ]
    column_filters = [MapKpiMetricDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiDimensionAdmin(ModelView, model=MapKpiDimensionDB):
    name = "KPI-Dimension Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapKpiDimensionDB.id,
        KPI_NAME,
        DIMENSION_NAME,
        MapKpiDimensionDB.is_active,
        MapKpiDimensionDB.created_date
    ]
    column_searchable_list = [KPI_NAME, DIMENSION_NAME]
    column_sortable_list = [
        MapKpiDimensionDB.id,
        KPI_NAME,
        DIMENSION_NAME,
        MapKpiDimensionDB.created_date
    ]
    column_filters = [MapKpiDimensionDB.is_active]
    column_default_sort = ("created_date", True)

class MapMetricEventAdmin(ModelView, model=MapMetricEventDB):
    name = "Metric-Event Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapMetricEventDB.id,
        METRIC_NAME,
        EVENT_NAME,
        MapMetricEventDB.is_active,
        MapMetricEventDB.created_date
    ]
    column_searchable_list = [METRIC_NAME, EVENT_NAME]
    column_sortable_list = [
        MapMetricEventDB.id,
        METRIC_NAME,
        EVENT_NAME,
        MapMetricEventDB.created_date
    ]
    column_filters = [MapMetricEventDB.is_active]
    column_default_sort = ("created_date", True)

class MapDimensionEvarAdmin(ModelView, model=MapDimensionEvarDB):
    name = "Dimension-EVar Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapDimensionEvarDB.id,
        DIMENSION_NAME,
        EVAR_NAME,
        MapDimensionEvarDB.is_active,
        MapDimensionEvarDB.created_date
    ]
    column_searchable_list = [DIMENSION_NAME, EVAR_NAME]
    column_sortable_list = [
        MapDimensionEvarDB.id,
        DIMENSION_NAME,
        EVAR_NAME,
        MapDimensionEvarDB.created_date
    ]
    column_filters = [MapDimensionEvarDB.is_active]
    column_default_sort = ("created_date", True)

class MapDimensionPropertyAdmin(ModelView, model=MapDimensionPropertyDB):
    name = "Dimension-Property Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        MapDimensionPropertyDB.id,
        DIMENSION_NAME,
        PROPERTY_NAME,
        MapDimensionPropertyDB.is_active,
        MapDimensionPropertyDB.created_date
    ]
    column_searchable_list = [DIMENSION_NAME, PROPERTY_NAME]
    column_sortable_list = [
        MapDimensionPropertyDB.id,
        DIMENSION_NAME,
        PROPERTY_NAME,
        MapDimensionPropertyDB.created_date
    ]
    column_filters = [MapDimensionPropertyDB.is_active]
    column_default_sort = ("created_date", True)

PROJECT_TITLE = "project.title"
class AutotagAdmin(ModelView, model=AutotagDB):
    name = "Autotag Configuration"
    icon_type = "fa"
    icon = "fa-cog"
    column_list = [
        AutotagDB.id,
        AutotagDB.project_id,
        AutotagDB.name,
        AutotagDB.property_id,
        AutotagDB.company_id,
        AutotagDB.analytics_extension_id,
        AutotagDB.plugins_extension_id,
        AutotagDB.datalayer_extension_id,
        AutotagDB.status,
        AutotagDB.progress,
        AutotagDB.created_at,
        AutotagDB.updated_at
    ]
    column_searchable_list = [
        AutotagDB.name,
        AutotagDB.property_id,
        AutotagDB.company_id
    ]
    column_sortable_list = [
        AutotagDB.id,
        AutotagDB.project_id,
        AutotagDB.name,
        AutotagDB.status,
        AutotagDB.progress,
        AutotagDB.created_at,
        AutotagDB.updated_at
    ]
    column_default_sort = ('created_at', True)
    
    form_columns = [
        AutotagDB.project_id,
        AutotagDB.name,
        AutotagDB.description,
        AutotagDB.property_id,
        AutotagDB.company_id,
        AutotagDB.analytics_extension_id,
        AutotagDB.plugins_extension_id,
        AutotagDB.datalayer_extension_id,
        AutotagDB.status,
        AutotagDB.progress,
        AutotagDB.report_suites,
        AutotagDB.data_elements_created,
        AutotagDB.rules_created,
        AutotagDB.logs
    ]

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True
    can_export = True

    def after_model_change(self, form, model, is_created):
        """Called after model is created/updated."""
        model.updated_at = datetime.now(timezone.utc)
        self.session.commit()

class KpiStructuredDetailsAdmin(ModelView, model=KpiStructuredDetailsDB):
    name = "KPI Structured Details"
    icon_type = "fa"
    icon = "fa-plus"
    column_list = [
        KpiStructuredDetailsDB.id,
        KpiStructuredDetailsDB.kpi_name,
        KpiStructuredDetailsDB.project_title,
        KpiStructuredDetailsDB.metric_name,
        KpiStructuredDetailsDB.dimension_name,
        KpiStructuredDetailsDB.is_kpi_active,
        KpiStructuredDetailsDB.created_date
    ]
    column_searchable_list = [
        KpiStructuredDetailsDB.kpi_name, 
        KpiStructuredDetailsDB.project_title,
        KpiStructuredDetailsDB.metric_name, 
        KpiStructuredDetailsDB.dimension_name
    ]
    column_sortable_list = [
        KpiStructuredDetailsDB.id, 
        KpiStructuredDetailsDB.kpi_id, 
        KpiStructuredDetailsDB.project_id,
        KpiStructuredDetailsDB.created_date, 
        KpiStructuredDetailsDB.updated_date
    ]
    column_filters = [
        KpiStructuredDetailsDB.is_kpi_active,
        KpiStructuredDetailsDB.is_metric_active,
        KpiStructuredDetailsDB.is_dimension_active
    ]
    column_default_sort = ("created_date", True)
    
class MapGoalKpiCategoryKpiAdmin(ModelView, model=MapGoalKpiCategoryKpiDB):
    name = "Goal-KPI Category-KPI Mapping"
    icon_type = "fa"
    icon = "fa-plus"
    
    column_list = [
        MapGoalKpiCategoryKpiDB.id,
        GOAL_NAME,
        KPI_CATEGORY_NAME,
        KPI_NAME,
        MapGoalKpiCategoryKpiDB.is_active,
        MapGoalKpiCategoryKpiDB.created_date,
        MapGoalKpiCategoryKpiDB.updated_date
    ]
    
    column_searchable_list = [GOAL_NAME, KPI_CATEGORY_NAME, KPI_NAME]
    
    column_sortable_list = [
        MapGoalKpiCategoryKpiDB.id,
        GOAL_NAME,
        KPI_CATEGORY_NAME,
        KPI_NAME,
        MapGoalKpiCategoryKpiDB.created_date
    ]
    
    column_filters = [MapGoalKpiCategoryKpiDB.is_active]
    column_default_sort = ("created_date", True)


# ==============================================================================
# NEW ADMIN VIEWS FOR EXTENDED TABLES
# These will be available after running relationship_manager.py --apply
# ==============================================================================

def setup_admin(app):
    # Setup SQLAdmin
    # Use the same secret key as SessionMiddleware
    secret_key = (os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET") or "").strip()
    authentication_backend = AdminAuth(secret_key=secret_key)
    admin = Admin(
        app, 
        engine, 
        authentication_backend=authentication_backend,
        title="Admin Dashboard",
        base_url="/admin"
    )
    
    # Add views in logical grouping
    
    # Core entities
    admin.add_view(UserAdmin)        # Add Users first
    admin.add_view(ProjectAdmin)
    # admin.add_view(AutotagAdmin)     # Add Autotag Configuration
    admin.add_view(IndustryAdmin)
    admin.add_view(GoalAdmin)
    admin.add_view(KpiAdmin)
    admin.add_view(KpiCategoryAdmin)
    admin.add_view(TypeAdmin)
    admin.add_view(MetricAdmin)
    admin.add_view(DimensionAdmin)
    admin.add_view(EvarAdmin)
    admin.add_view(PropertyAdmin)
    admin.add_view(EventAdmin)

    admin.add_view(MapGoalIndustryAdmin)
    admin.add_view(MapGoalKpiAdmin)
    admin.add_view(MapGoalKpiCategoryAdmin)
    admin.add_view(MapGoalKpiCategoryKpiAdmin)
    
    admin.add_view(MapKpiCategoryKpiAdmin)
    admin.add_view(MapKpiMetricAdmin)
    admin.add_view(MapKpiDimensionAdmin)
    
    admin.add_view(MapMetricEventAdmin)
    admin.add_view(MapDimensionEvarAdmin)
    admin.add_view(MapDimensionPropertyAdmin)
    
    # admin.add_view(KpiStructuredDetailsAdmin)
    
    # Extended tables (uncomment after creating with relationship_manager.py)
    # admin.add_view(ProjectGoalsAdmin)
    # admin.add_view(UserPermissionsAdmin) 
    # admin.add_view(AuditLogAdmin)
    
    return admin