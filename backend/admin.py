from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from database import engine
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, MetricDB, DimensionDB, 
    EvarDB, PropertyDB, EventDB, MapGoalKpiDB, MapGoalKpiCategoryDB, 
    MapKpiCategoryKpiDB, MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB, 
    MapDimensionEvarDB, MapDimensionPropertyDB, KpiStructuredDetailsDB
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

# SQLAdmin Model Views with improved display names
class ProjectAdmin(ModelView, model=ProjectDB):
    name = "Projects"
    icon_type = "fa"
    icon = "fa-project-diagram"
    column_list = [ProjectDB.id, ProjectDB.title, ProjectDB.owner, ProjectDB.created_date, 
                  ProjectDB.xdr_status, ProjectDB.tagxpert_status, ProjectDB.project_type,
                  ProjectDB.project_name, ProjectDB.project_description,
                  ProjectDB.project_industry, ProjectDB.project_platform, ProjectDB.project_domain_url,
                  ProjectDB.project_environment, ProjectDB.project_analytics_tool]
    column_searchable_list = [ProjectDB.title, ProjectDB.owner, ProjectDB.project_type, 
                            ProjectDB.project_name, ProjectDB.project_industry,
                            ProjectDB.project_platform, ProjectDB.project_environment]
    column_sortable_list = [ProjectDB.id, ProjectDB.created_date, ProjectDB.xdr_status, ProjectDB.tagxpert_status]
    column_details_exclude_list = []
    column_default_sort = ("created_date", True)

# Admin views for new entities with improved display names
class GoalAdmin(ModelView, model=GoalDB):
    name = "Goals"
    icon_type = "fa"
    icon = "fa-bullseye"
    column_list = [GoalDB.id, GoalDB.name, GoalDB.is_active]
    column_searchable_list = [GoalDB.name]
    column_sortable_list = [GoalDB.id, GoalDB.name]

class KpiCategoryAdmin(ModelView, model=KpiCategoryDB):
    name = "KPI Categories"
    icon_type = "fa"
    icon = "fa-layer-group"
    column_list = [KpiCategoryDB.id, KpiCategoryDB.name, KpiCategoryDB.is_active]
    column_searchable_list = [KpiCategoryDB.name]
    column_sortable_list = [KpiCategoryDB.id, KpiCategoryDB.name]

class KpiAdmin(ModelView, model=KpiDB):
    name = "KPIs"
    icon_type = "fa"
    icon = "fa-chart-line"
    column_list = [KpiDB.id, KpiDB.name, KpiDB.is_active]
    column_searchable_list = [KpiDB.name]
    column_sortable_list = [KpiDB.id, KpiDB.name]

class TypeAdmin(ModelView, model=TypeDB):
    name = "Types"
    icon_type = "fa"
    icon = "fa-tag"
    column_list = [TypeDB.id, TypeDB.name, TypeDB.is_active]
    column_searchable_list = [TypeDB.name]
    column_sortable_list = [TypeDB.id, TypeDB.name]

class MetricAdmin(ModelView, model=MetricDB):
    name = "Metrics"
    icon_type = "fa"
    icon = "fa-tachometer-alt"
    column_list = [MetricDB.id, MetricDB.name, MetricDB.is_active]
    column_searchable_list = [MetricDB.name]
    column_sortable_list = [MetricDB.id, MetricDB.name]

class DimensionAdmin(ModelView, model=DimensionDB):
    name = "Dimensions"
    icon_type = "fa"
    icon = "fa-cube"
    column_list = [DimensionDB.id, DimensionDB.name, DimensionDB.is_active]
    column_searchable_list = [DimensionDB.name]
    column_sortable_list = [DimensionDB.id, DimensionDB.name]

class EvarAdmin(ModelView, model=EvarDB):
    name = "EVars"
    icon_type = "fa"
    icon = "fa-code"
    column_list = [EvarDB.id, EvarDB.name, EvarDB.is_active]
    column_searchable_list = [EvarDB.name]
    column_sortable_list = [EvarDB.id, EvarDB.name]

class PropertyAdmin(ModelView, model=PropertyDB):
    name = "Properties"
    icon_type = "fa"
    icon = "fa-cubes"
    column_list = [PropertyDB.id, PropertyDB.name, PropertyDB.is_active]
    column_searchable_list = [PropertyDB.name]
    column_sortable_list = [PropertyDB.id, PropertyDB.name]

class EventAdmin(ModelView, model=EventDB):
    name = "Events"
    icon_type = "fa"
    icon = "fa-bolt"
    column_list = [EventDB.id, EventDB.name, EventDB.is_active]
    column_searchable_list = [EventDB.name]
    column_sortable_list = [EventDB.id, EventDB.name]

class MapGoalKpiAdmin(ModelView, model=MapGoalKpiDB):
    name = "Goal-KPI Mapping"
    icon_type = "fa"
    icon = "fa-project-diagram"
    column_list = [MapGoalKpiDB.id, MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint, 
                  MapGoalKpiDB.is_active, MapGoalKpiDB.created_date]
    column_searchable_list = [MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint]
    column_sortable_list = [MapGoalKpiDB.id, MapGoalKpiDB.goal_id_bigint, MapGoalKpiDB.kpi_id_bigint]
    column_default_sort = ("created_date", True)

class MapGoalKpiCategoryAdmin(ModelView, model=MapGoalKpiCategoryDB):
    name = "Goal-KPI Category Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapGoalKpiCategoryDB.id, MapGoalKpiCategoryDB.goal_id_bigint, 
                  MapGoalKpiCategoryDB.kpi_category_id_bigint, 
                  MapGoalKpiCategoryDB.is_active, MapGoalKpiCategoryDB.created_date]
    column_searchable_list = [MapGoalKpiCategoryDB.goal_id_bigint, MapGoalKpiCategoryDB.kpi_category_id_bigint]
    column_sortable_list = [MapGoalKpiCategoryDB.id, MapGoalKpiCategoryDB.goal_id_bigint, 
                           MapGoalKpiCategoryDB.kpi_category_id_bigint]
    column_default_sort = ("created_date", True)

class MapKpiCategoryKpiAdmin(ModelView, model=MapKpiCategoryKpiDB):
    name = "KPI Category-KPI Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [
        MapKpiCategoryKpiDB.id, 
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint, 
        MapKpiCategoryKpiDB.kpi_goal_id,  # Add new column
        MapKpiCategoryKpiDB.is_active,
        MapKpiCategoryKpiDB.created_date
    ]
    column_searchable_list = [
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint,
        MapKpiCategoryKpiDB.kpi_goal_id  # Add to searchable list
    ]
    column_sortable_list = [
        MapKpiCategoryKpiDB.id, 
        MapKpiCategoryKpiDB.kpi_category_id_bigint, 
        MapKpiCategoryKpiDB.kpi_id_bigint,
        MapKpiCategoryKpiDB.kpi_goal_id  # Add to sortable list
    ]
    column_default_sort = ("created_date", True)

class MapKpiMetricAdmin(ModelView, model=MapKpiMetricDB):
    name = "KPI-Metric Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapKpiMetricDB.id, MapKpiMetricDB.kpi_id_bigint, 
                  MapKpiMetricDB.metric_id_bigint, MapKpiMetricDB.is_active,
                  MapKpiMetricDB.created_date]
    column_searchable_list = [MapKpiMetricDB.kpi_id_bigint, MapKpiMetricDB.metric_id_bigint]
    column_sortable_list = [MapKpiMetricDB.id, MapKpiMetricDB.kpi_id_bigint, 
                           MapKpiMetricDB.metric_id_bigint]
    column_default_sort = ("created_date", True)

class MapKpiDimensionAdmin(ModelView, model=MapKpiDimensionDB):
    name = "KPI-Dimension Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapKpiDimensionDB.id, MapKpiDimensionDB.kpi_id_bigint, 
                  MapKpiDimensionDB.dimension_id_bigint, MapKpiDimensionDB.is_active,
                  MapKpiDimensionDB.created_date]
    column_searchable_list = [MapKpiDimensionDB.kpi_id_bigint, MapKpiDimensionDB.dimension_id_bigint]
    column_sortable_list = [MapKpiDimensionDB.id, MapKpiDimensionDB.kpi_id_bigint, 
                           MapKpiDimensionDB.dimension_id_bigint]
    column_default_sort = ("created_date", True)

class MapMetricEventAdmin(ModelView, model=MapMetricEventDB):
    name = "Metric-Event Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapMetricEventDB.id, MapMetricEventDB.metric_id_bigint, 
                  MapMetricEventDB.event_id_bigint, MapMetricEventDB.is_active,
                  MapMetricEventDB.created_date]
    column_searchable_list = [MapMetricEventDB.metric_id_bigint, MapMetricEventDB.event_id_bigint]
    column_sortable_list = [MapMetricEventDB.id, MapMetricEventDB.metric_id_bigint, 
                           MapMetricEventDB.event_id_bigint]
    column_default_sort = ("created_date", True)

class MapDimensionEvarAdmin(ModelView, model=MapDimensionEvarDB):
    name = "Dimension-EVar Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapDimensionEvarDB.id, MapDimensionEvarDB.dimension_id_bigint, 
                  MapDimensionEvarDB.evar_id_bigint, MapDimensionEvarDB.is_active,
                  MapDimensionEvarDB.created_date]
    column_searchable_list = [MapDimensionEvarDB.dimension_id_bigint, MapDimensionEvarDB.evar_id_bigint]
    column_sortable_list = [MapDimensionEvarDB.id, MapDimensionEvarDB.dimension_id_bigint, 
                           MapDimensionEvarDB.evar_id_bigint]
    column_default_sort = ("created_date", True)

class MapDimensionPropertyAdmin(ModelView, model=MapDimensionPropertyDB):
    name = "Dimension-Property Mapping"
    icon_type = "fa"
    icon = "fa-sitemap"
    column_list = [MapDimensionPropertyDB.id, MapDimensionPropertyDB.dimension_id_bigint, 
                  MapDimensionPropertyDB.property_id_bigint, MapDimensionPropertyDB.is_active,
                  MapDimensionPropertyDB.created_date]
    column_searchable_list = [MapDimensionPropertyDB.dimension_id_bigint, MapDimensionPropertyDB.property_id_bigint]
    column_sortable_list = [MapDimensionPropertyDB.id, MapDimensionPropertyDB.dimension_id_bigint, 
                           MapDimensionPropertyDB.property_id_bigint]
    column_default_sort = ("created_date", True)

class KpiStructuredDetailsAdmin(ModelView, model=KpiStructuredDetailsDB):
    name = "KPI Structured Details"
    icon_type = "fa"
    icon = "fa-file-alt"
    column_searchable_list = [KpiStructuredDetailsDB.kpi_name, KpiStructuredDetailsDB.metric_name, KpiStructuredDetailsDB.dimension_name]
    column_sortable_list = [
        KpiStructuredDetailsDB.id, KpiStructuredDetailsDB.kpi_id, KpiStructuredDetailsDB.metric_id, 
        KpiStructuredDetailsDB.dimension_id, KpiStructuredDetailsDB.created_date, KpiStructuredDetailsDB.updated_date
    ]
    column_default_sort = ("kpi_id", True)
    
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


def setup_admin(app):
    # Setup SQLAdmin
    authentication_backend = AdminAuth(secret_key="supersecretkey")
    admin = Admin(
        app, 
        engine, 
        authentication_backend=authentication_backend,
        title="Analytics Dashboard",  # Customize admin panel title
        base_url="/admin"  # Customize admin panel URL if needed
    )
    
    # Add views in a logical grouping
    
    # Main entities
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
    
    # Details
    admin.add_view(KpiStructuredDetailsAdmin)
    
    # Mapping entities
    admin.add_view(MapGoalKpiAdmin)
    admin.add_view(MapGoalKpiCategoryAdmin)
    admin.add_view(MapKpiCategoryKpiAdmin)
    admin.add_view(MapKpiMetricAdmin)
    admin.add_view(MapKpiDimensionAdmin)
    admin.add_view(MapMetricEventAdmin)
    admin.add_view(MapDimensionEvarAdmin)
    admin.add_view(MapDimensionPropertyAdmin)
    admin.add_view(MapGoalKpiCategoryKpiAdmin)
    
    return admin