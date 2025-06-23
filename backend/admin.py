from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from database import engine
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, MetricDB, DimensionDB, 
    EvarDB, PropertyDB, EventDB, MapGoalKpiDB, MapGoalKpiCategoryDB, 
    MapKpiCategoryKpiDB, MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB, 
    MapDimensionEvarDB, MapDimensionPropertyDB, KpiStructuredDetailsDB,
    UserDB, MapGoalKpiCategoryKpiDB,MapGoalKpiCategoryDB, Industry,
    MapGoalIndustryDB, AutotagDB
)

from schemas import (
    MapGoalKpiCategoryKpiCreate,
    MapGoalKpiCategoryKpiUpdate
)

# SQLAdmin Authentication
class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = form.get("username")
        password = form.get("password")
        
        # You can modify these credentials as needed
        if username == "admin" and password == "admin":
            request.session.update({"token": "..."})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        return True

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
        ProjectDB.xdr_status, ProjectDB.tagxpert_status, ProjectDB.project_type,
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
        ProjectDB.tagxpert_status
    ]
    column_details_exclude_list = []
    column_default_sort = ("created_date", True)
    form_excluded_columns = [
        "kpi_structured_details",
        "autotag_configs"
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
        EventDB.Adobe_Analytics_Name, EventDB.Status, EventDB.Type,EventDB.visibility, EventDB.tech_spec_trigger, EventDB.unique_event_recording
    ]
    column_searchable_list = [EventDB.name, EventDB.Context, EventDB.Adobe_Analytics_Name, EventDB.Type]
    column_sortable_list = [EventDB.id, EventDB.name, EventDB.Status, EventDB.Type]
    column_filters = [EventDB.is_active, EventDB.Status, EventDB.Platforms, EventDB.Type]
    column_details_list = [
        EventDB.id, EventDB.name, EventDB.is_active, EventDB.Context,
        EventDB.Adobe_Analytics_Name, EventDB.Status, EventDB.Platforms,
        EventDB.Description, EventDB.WhereWhenToSet, EventDB.SetExample,
        EventDB.KeyNotes, EventDB.Type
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
        "goal.name",           # requires relationship setup
        "industry.name",       # requires relationship setup
        MapGoalIndustryDB.is_active,
        MapGoalIndustryDB.created_date
    ]
    
    column_searchable_list = ["goal.name", "industry.name"]
    column_sortable_list = [
        MapGoalIndustryDB.id,
        "goal.name",
        "industry.name",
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
        "goal.name",
        "kpi.name",
        MapGoalKpiDB.is_active,
        MapGoalKpiDB.created_date
    ]
    column_searchable_list = ["goal.name", "kpi.name"]
    column_sortable_list = [
        MapGoalKpiDB.id,
        "goal.name",
        "kpi.name",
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
        "goal.name",
        "kpi_category.name",
        MapGoalKpiCategoryDB.is_active,
        MapGoalKpiCategoryDB.created_date
    ]
    column_searchable_list = ["goal.name", "kpi_category.name"]
    column_sortable_list = [
        MapGoalKpiCategoryDB.id,
        "goal.name",
        "kpi_category.name",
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
        "kpi_category.name",
        "kpi.name",
        "goal.name",
        MapKpiCategoryKpiDB.is_active,
        MapKpiCategoryKpiDB.created_date
    ]
    column_searchable_list = ["kpi_category.name", "kpi.name", "goal.name"]
    column_sortable_list = [
        MapKpiCategoryKpiDB.id,
        "kpi_category.name",
        "kpi.name",
        "goal.name",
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
        "kpi.name",
        "metric.name",
        MapKpiMetricDB.is_active,
        MapKpiMetricDB.created_date
    ]
    column_searchable_list = ["kpi.name", "metric.name"]
    column_sortable_list = [
        MapKpiMetricDB.id,
        "kpi.name",
        "metric.name",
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
        "kpi.name",
        "dimension.name",
        MapKpiDimensionDB.is_active,
        MapKpiDimensionDB.created_date
    ]
    column_searchable_list = ["kpi.name", "dimension.name"]
    column_sortable_list = [
        MapKpiDimensionDB.id,
        "kpi.name",
        "dimension.name",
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
        "metric.name",
        "event.name",
        MapMetricEventDB.is_active,
        MapMetricEventDB.created_date
    ]
    column_searchable_list = ["metric.name", "event.name"]
    column_sortable_list = [
        MapMetricEventDB.id,
        "metric.name",
        "event.name",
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
        "dimension.name",
        "evar.name",
        MapDimensionEvarDB.is_active,
        MapDimensionEvarDB.created_date
    ]
    column_searchable_list = ["dimension.name", "evar.name"]
    column_sortable_list = [
        MapDimensionEvarDB.id,
        "dimension.name",
        "evar.name",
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
        "dimension.name",
        "property.name",
        MapDimensionPropertyDB.is_active,
        MapDimensionPropertyDB.created_date
    ]
    column_searchable_list = ["dimension.name", "property.name"]
    column_sortable_list = [
        MapDimensionPropertyDB.id,
        "dimension.name",
        "property.name",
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
        PROJECT_TITLE,
        AutotagDB.ims,
        AutotagDB.client_id,
        AutotagDB.company_id,
        AutotagDB.property_id,
        AutotagDB.is_active,
        AutotagDB.created_date
    ]
    column_searchable_list = [
        PROJECT_TITLE, 
        AutotagDB.ims,
        AutotagDB.client_id,
        AutotagDB.company_id
    ]
    column_sortable_list = [
        AutotagDB.id,
        PROJECT_TITLE,
        AutotagDB.created_date
    ]
    column_filters = [AutotagDB.is_active]
    column_default_sort = ("created_date", True)
    # Hide sensitive fields from list view (only use exclude, not both exclude and include)
    column_details_exclude_list = [AutotagDB.client_secret]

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
        "goal.name",
        "kpi_category.name",
        "kpi.name",
        MapGoalKpiCategoryKpiDB.is_active,
        MapGoalKpiCategoryKpiDB.created_date,
        MapGoalKpiCategoryKpiDB.updated_date
    ]
    
    column_searchable_list = ["goal.name", "kpi_category.name", "kpi.name"]
    
    column_sortable_list = [
        MapGoalKpiCategoryKpiDB.id,
        "goal.name",
        "kpi_category.name",
        "kpi.name",
        MapGoalKpiCategoryKpiDB.created_date
    ]
    
    column_filters = [MapGoalKpiCategoryKpiDB.is_active]
    column_default_sort = ("created_date", True)


# ==============================================================================
# NEW ADMIN VIEWS FOR EXTENDED TABLES
# These will be available after running relationship_manager.py --apply
# ==============================================================================

# Uncomment these after creating the new tables with relationship_manager.py

# class ProjectGoalsAdmin(ModelView, model=ProjectGoalsDB):
#     name = "Project Goals"
#     icon_type = "fa"
#     icon = "fa-plus"
#     column_list = [
#         "id", "project_id", "goal_id", "priority", "status",
#         "target_date", "actual_date", "is_active", "created_date"
#     ]
#     column_searchable_list = ["priority", "status"]
#     column_sortable_list = ["id", "target_date", "created_date", "priority"]
#     column_filters = ["priority", "status", "is_active"]
#     column_default_sort = ("target_date", False)

# class UserPermissionsAdmin(ModelView, model=UserPermissionsDB):
#     name = "User Permissions"
#     icon_type = "fa"
#     icon = "fa-user-shield"
#     column_list = [
#         "id", "user_id", "resource_type", "resource_id", 
#         "permission_level", "granted_by", "is_active", "expires_date"
#     ]
#     column_searchable_list = ["resource_type", "permission_level"]
#     column_sortable_list = ["id", "granted_date", "expires_date"]
#     column_filters = ["resource_type", "permission_level", "is_active"]
#     column_default_sort = ("granted_date", True)

# class AuditLogAdmin(ModelView, model=AuditLogDB):
#     name = "Audit Log"
#     icon_type = "fa"
#     icon = "fa-history"
#     column_list = [
#         "id", "table_name", "record_id", "action", 
#         "changed_by", "changed_date", "ip_address"
#     ]
#     column_searchable_list = ["table_name", "action"]
#     column_sortable_list = ["id", "changed_date", "table_name"]
#     column_filters = ["table_name", "action"]
#     column_default_sort = ("changed_date", True)
#     # Make this read-only for security
#     can_create = False
#     can_edit = False
#     can_delete = False

def setup_admin(app):
    # Setup SQLAdmin
    authentication_backend = AdminAuth(secret_key="supersecretkey")
    admin = Admin(
        app, 
        engine, 
        authentication_backend=authentication_backend,
        title="Xelera Admin Dashboard",
        base_url="/admin"
    )
    
    # Add views in logical grouping
    
    # Core entities
    admin.add_view(UserAdmin)        # Add Users first
    admin.add_view(ProjectAdmin)
    admin.add_view(AutotagAdmin)     # Add Autotag Configuration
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