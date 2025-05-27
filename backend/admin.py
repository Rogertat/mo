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
    UserDB, MapGoalKpiCategoryKpiDB,MapGoalKpiCategoryDB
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
    name = "Users"
    icon_type = "fa"
    icon = "fa-users"
    column_list = [
        UserDB.id, UserDB.name, UserDB.email, UserDB.role, 
        UserDB.created_date
    ]
    # Add new columns if they exist (after running relationship_manager.py)
    # Uncomment these after adding the columns:
    # column_list.extend([UserDB.department, UserDB.is_active])
    
    column_searchable_list = [UserDB.name, UserDB.email, UserDB.role]
    column_sortable_list = [UserDB.id, UserDB.name, UserDB.email, UserDB.created_date]
    column_details_exclude_list = [UserDB.hashed_password]  # Hide password
    column_default_sort = ("created_date", True)

# Enhanced Project Admin with new columns and relationships
class ProjectAdmin(ModelView, model=ProjectDB):
    name = "Projects"
    icon_type = "fa"
    icon = "fa-project-diagram"
    column_list = [
        ProjectDB.id, ProjectDB.title, ProjectDB.owner, ProjectDB.created_date, 
        ProjectDB.xdr_status, ProjectDB.tagxpert_status, ProjectDB.project_type,
        ProjectDB.project_name, ProjectDB.project_description,
        ProjectDB.project_industry, ProjectDB.project_platform, ProjectDB.project_domain_url,
        ProjectDB.project_environment, ProjectDB.project_analytics_tool
    ]
    # Add new columns if they exist (after running relationship_manager.py)
    # Uncomment these after adding the columns:
    # column_list.extend([ProjectDB.assigned_user_id, ProjectDB.priority, ProjectDB.status])
    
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
    
    # Enable filtering by new columns (uncomment after adding columns)
    # column_filters = [
    #     ProjectDB.priority,
    #     ProjectDB.status,
    #     ProjectDB.assigned_user_id
    # ]

# Enhanced Goal Admin
class GoalAdmin(ModelView, model=GoalDB):
    name = "Goals"
    icon_type = "fa"
    icon = "fa-bullseye"
    column_list = [GoalDB.id, GoalDB.name, GoalDB.is_active]
    column_searchable_list = [GoalDB.name]
    column_sortable_list = [GoalDB.id, GoalDB.name]
    column_filters = [GoalDB.is_active]

class KpiCategoryAdmin(ModelView, model=KpiCategoryDB):
    name = "KPI Categories"
    icon_type = "fa"
    icon = "fa-layer-group"
    column_list = [KpiCategoryDB.id, KpiCategoryDB.name, KpiCategoryDB.is_active]
    column_searchable_list = [KpiCategoryDB.name]
    column_sortable_list = [KpiCategoryDB.id, KpiCategoryDB.name]
    column_filters = [KpiCategoryDB.is_active]

# Enhanced KPI Admin with new columns
class KpiAdmin(ModelView, model=KpiDB):
    name = "KPIs"
    icon_type = "fa"
    icon = "fa-chart-line"
    column_list = [KpiDB.id, KpiDB.name, KpiDB.is_active]
    # Add new columns if they exist (after running relationship_manager.py)
    # Uncomment these after adding the columns:
    # column_list.extend([KpiDB.owner_id, KpiDB.target_value])
    
    column_searchable_list = [KpiDB.name]
    column_sortable_list = [KpiDB.id, KpiDB.name]
    column_filters = [KpiDB.is_active]
    
    # Enable filtering by owner (uncomment after adding columns)
    # column_filters.append(KpiDB.owner_id)

class TypeAdmin(ModelView, model=TypeDB):
    name = "Types"
    icon_type = "fa"
    icon = "fa-tag"
    column_list = [TypeDB.id, TypeDB.name, TypeDB.is_active]
    column_searchable_list = [TypeDB.name]
    column_sortable_list = [TypeDB.id, TypeDB.name]
    column_filters = [TypeDB.is_active]

class MetricAdmin(ModelView, model=MetricDB):
    name = "Metrics"
    icon_type = "fa"
    icon = "fa-tachometer-alt"
    column_list = [MetricDB.id, MetricDB.name, MetricDB.is_active]
    column_searchable_list = [MetricDB.name]
    column_sortable_list = [MetricDB.id, MetricDB.name]
    column_filters = [MetricDB.is_active]

class DimensionAdmin(ModelView, model=DimensionDB):
    name = "Dimensions"
    icon_type = "fa"
    icon = "fa-cube"
    column_list = [DimensionDB.id, DimensionDB.name, DimensionDB.is_active]
    column_searchable_list = [DimensionDB.name]
    column_sortable_list = [DimensionDB.id, DimensionDB.name]
    column_filters = [DimensionDB.is_active]

class EvarAdmin(ModelView, model=EvarDB):
    name = "EVars"
    icon_type = "fa"
    icon = "fa-code"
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

class PropertyAdmin(ModelView, model=PropertyDB):
    name = "Properties"
    icon_type = "fa"
    icon = "fa-cubes"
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

class EventAdmin(ModelView, model=EventDB):
    name = "Events"
    icon_type = "fa"
    icon = "fa-bolt"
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

# Enhanced Mapping Admins with better relationship display
class MapGoalKpiAdmin(ModelView, model=MapGoalKpiDB):
    name = "Goal-KPI Mapping"
    icon_type = "fa"
    icon = "fa-project-diagram"
    column_list = [
        MapGoalKpiDB.id, MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint, 
        MapGoalKpiDB.is_active, MapGoalKpiDB.created_date
    ]
    column_searchable_list = [MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint]
    column_sortable_list = [
        MapGoalKpiDB.id, MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint,
        MapGoalKpiDB.created_date
    ]
    column_filters = [MapGoalKpiDB.is_active]
    column_default_sort = ("created_date", True)

class MapGoalKpiCategoryAdmin(ModelView, model=MapGoalKpiCategoryDB):
    name = "Goal-KPI Category Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapGoalKpiCategoryDB.id, MapGoalKpiCategoryDB.goal_id_bigint, 
        MapGoalKpiCategoryDB.kpi_category_id_bigint, 
        MapGoalKpiCategoryDB.is_active, MapGoalKpiCategoryDB.created_date
    ]
    column_searchable_list = [
        MapGoalKpiCategoryDB.goal_id_bigint, MapGoalKpiCategoryDB.kpi_category_id_bigint
    ]
    column_sortable_list = [
        MapGoalKpiCategoryDB.id, MapGoalKpiCategoryDB.goal_id_bigint, 
        MapGoalKpiCategoryDB.kpi_category_id_bigint, MapGoalKpiCategoryDB.created_date
    ]
    column_filters = [MapGoalKpiCategoryDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiCategoryKpiAdmin(ModelView, model=MapKpiCategoryKpiDB):
    name = "KPI Category-KPI Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapKpiCategoryKpiDB.id, 
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint, 
        MapKpiCategoryKpiDB.kpi_goal_id,
        MapKpiCategoryKpiDB.is_active,
        MapKpiCategoryKpiDB.created_date
    ]
    column_searchable_list = [
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint,
        MapKpiCategoryKpiDB.kpi_goal_id
    ]
    column_sortable_list = [
        MapKpiCategoryKpiDB.id, 
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint,
        MapKpiCategoryKpiDB.kpi_goal_id,
        MapKpiCategoryKpiDB.created_date
    ]
    column_filters = [MapKpiCategoryKpiDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiMetricAdmin(ModelView, model=MapKpiMetricDB):
    name = "KPI-Metric Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapKpiMetricDB.id, MapKpiMetricDB.kpi_id_bigint, 
        MapKpiMetricDB.metric_id_bigint, MapKpiMetricDB.is_active,
        MapKpiMetricDB.created_date
    ]
    column_searchable_list = [MapKpiMetricDB.kpi_id_bigint, MapKpiMetricDB.metric_id_bigint]
    column_sortable_list = [
        MapKpiMetricDB.id, MapKpiMetricDB.kpi_id_bigint, 
        MapKpiMetricDB.metric_id_bigint, MapKpiMetricDB.created_date
    ]
    column_filters = [MapKpiMetricDB.is_active]
    column_default_sort = ("created_date", True)

class MapKpiDimensionAdmin(ModelView, model=MapKpiDimensionDB):
    name = "KPI-Dimension Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapKpiDimensionDB.id, MapKpiDimensionDB.kpi_id_bigint, 
        MapKpiDimensionDB.dimension_id_bigint, MapKpiDimensionDB.is_active,
        MapKpiDimensionDB.created_date
    ]
    column_searchable_list = [MapKpiDimensionDB.kpi_id_bigint, MapKpiDimensionDB.dimension_id_bigint]
    column_sortable_list = [
        MapKpiDimensionDB.id, MapKpiDimensionDB.kpi_id_bigint, 
        MapKpiDimensionDB.dimension_id_bigint, MapKpiDimensionDB.created_date
    ]
    column_filters = [MapKpiDimensionDB.is_active]
    column_default_sort = ("created_date", True)

class MapMetricEventAdmin(ModelView, model=MapMetricEventDB):
    name = "Metric-Event Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapMetricEventDB.id, MapMetricEventDB.metric_id_bigint, 
        MapMetricEventDB.event_id_bigint, MapMetricEventDB.is_active,
        MapMetricEventDB.created_date
    ]
    column_searchable_list = [MapMetricEventDB.metric_id_bigint, MapMetricEventDB.event_id_bigint]
    column_sortable_list = [
        MapMetricEventDB.id, MapMetricEventDB.metric_id_bigint, 
        MapMetricEventDB.event_id_bigint, MapMetricEventDB.created_date
    ]
    column_filters = [MapMetricEventDB.is_active]
    column_default_sort = ("created_date", True)

class MapDimensionEvarAdmin(ModelView, model=MapDimensionEvarDB):
    name = "Dimension-EVar Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapDimensionEvarDB.id, MapDimensionEvarDB.dimension_id_bigint, 
        MapDimensionEvarDB.evar_id_bigint, MapDimensionEvarDB.is_active,
        MapDimensionEvarDB.created_date
    ]
    column_searchable_list = [MapDimensionEvarDB.dimension_id_bigint, MapDimensionEvarDB.evar_id_bigint]
    column_sortable_list = [
        MapDimensionEvarDB.id, MapDimensionEvarDB.dimension_id_bigint, 
        MapDimensionEvarDB.evar_id_bigint, MapDimensionEvarDB.created_date
    ]
    column_filters = [MapDimensionEvarDB.is_active]
    column_default_sort = ("created_date", True)

class MapDimensionPropertyAdmin(ModelView, model=MapDimensionPropertyDB):
    name = "Dimension-Property Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapDimensionPropertyDB.id, MapDimensionPropertyDB.dimension_id_bigint, 
        MapDimensionPropertyDB.property_id_bigint, MapDimensionPropertyDB.is_active,
        MapDimensionPropertyDB.created_date
    ]
    column_searchable_list = [
        MapDimensionPropertyDB.dimension_id_bigint, MapDimensionPropertyDB.property_id_bigint
    ]
    column_sortable_list = [
        MapDimensionPropertyDB.id, MapDimensionPropertyDB.dimension_id_bigint, 
        MapDimensionPropertyDB.property_id_bigint, MapDimensionPropertyDB.created_date
    ]
    column_filters = [MapDimensionPropertyDB.is_active]
    column_default_sort = ("created_date", True)

class KpiStructuredDetailsAdmin(ModelView, model=KpiStructuredDetailsDB):
    name = "KPI Structured Details"
    icon_type = "fa"
    icon = "fa-file-alt"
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
    icon = "fa-project-diagram"
    
    column_list = [
        MapGoalKpiCategoryKpiDB.id, 
        MapGoalKpiCategoryKpiDB.goal_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_id_bigint,
        MapGoalKpiCategoryKpiDB.is_active,
        MapGoalKpiCategoryKpiDB.created_date,
        MapGoalKpiCategoryKpiDB.updated_date
    ]
    
    column_searchable_list = [
        MapGoalKpiCategoryKpiDB.goal_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_id_bigint
    ]
    
    column_sortable_list = [
        MapGoalKpiCategoryKpiDB.id, 
        MapGoalKpiCategoryKpiDB.goal_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapGoalKpiCategoryKpiDB.kpi_id_bigint,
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
#     icon = "fa-bullseye"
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
        title="Analytics Dashboard",
        base_url="/admin"
    )
    
    # Add views in logical grouping
    
    # Core entities
    admin.add_view(UserAdmin)        # Add Users first
    admin.add_view(ProjectAdmin)
    admin.add_view(GoalAdmin)
    admin.add_view(KpiCategoryAdmin)
    admin.add_view(KpiAdmin)
    admin.add_view(TypeAdmin)
    
    # Tracking entities
    admin.add_view(MetricAdmin)
    admin.add_view(DimensionAdmin)
    admin.add_view(EvarAdmin)
    admin.add_view(PropertyAdmin)
    admin.add_view(EventAdmin)
    
    # Details and Analytics
    admin.add_view(KpiStructuredDetailsAdmin)
    
    # Mapping entities (relationships)
    admin.add_view(MapGoalKpiAdmin)
    admin.add_view(MapGoalKpiCategoryAdmin)
    admin.add_view(MapKpiCategoryKpiAdmin)
    admin.add_view(MapKpiMetricAdmin)
    admin.add_view(MapKpiDimensionAdmin)
    admin.add_view(MapMetricEventAdmin)
    admin.add_view(MapDimensionEvarAdmin)
    admin.add_view(MapDimensionPropertyAdmin)
    admin.add_view(MapGoalKpiCategoryKpiAdmin)
    
    # Extended tables (uncomment after creating with relationship_manager.py)
    # admin.add_view(ProjectGoalsAdmin)
    # admin.add_view(UserPermissionsAdmin) 
    # admin.add_view(AuditLogAdmin)
    
    return admin