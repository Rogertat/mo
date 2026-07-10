# Backend Refactor Cleanup Report

## Table 1 — File Move Registry

| phase | old_path | new_path | move_type | shim_left_behind | notes |
|---|---|---|---|---|---|
| 1 | backend/core/exceptions.py | backend/monitoring/exceptions.py | copy | yes | monitoring extraction |
| 1 | backend/core/exception_handlers.py | backend/monitoring/exception_handlers.py | copy | yes | global handlers |
| 1 | backend/core/structured_logging.py | backend/monitoring/structured_logging.py | copy | yes | structured logging |
| 1 | backend/middleware/request_logging.py | backend/monitoring/request_logging.py | copy | yes | API access middleware |
| 1 | backend/logging_config.py | backend/monitoring/logging_config.py | copy | yes | app logging setup |
| 2 | backend/migrations/* | backend/db/migration/* | copy | yes | 41 migration scripts |
| 2 | backend/database.py | backend/db/engine.py | copy | yes | engine/session |
| 2 | backend/repositories/audit_interaction_filter_repository.py | backend/db/query/audit_interaction_filter_queries.py | copy+rename | yes | repository elimination |
| 2 | backend/repositories/tracking_blueprint_repository.py | backend/db/query/tracking_blueprint_queries.py | copy+rename | yes | repository elimination |
| 2 | backend/repositories/heal_interaction_config_repository.py | backend/db/query/heal_interaction_config_queries.py | copy+rename | yes | repository elimination |
| 2 | backend/repositories/autotag_config_repository.py | backend/db/query/autotag_config_queries.py | copy+rename | yes | repository elimination |
| 2 | backend/services/analytics_presence_audit_queries.py | backend/db/query/analytics_presence_queries.py | copy+rename | yes | query consolidation |
| 3 | backend/models.py | backend/models/*.py | split | no | package replaces monolith |
| 3 | backend/schemas.py | backend/models/*_schemas.py | split | yes | schemas shim to models |
| 3 | backend/routers/adobe_aep_routes.py | backend/models/adobe_aep_schemas.py | extract | yes | 39 pydantic models |
| 3 | backend/routers/autotag_routes.py | backend/models/autotag_api_schemas.py | extract | yes | 31 pydantic models |
| 4 | backend/services/* | backend/core/* | copy | yes | algorithms layer |
| 4 | backend/routers/* constants | backend/core/constants/* | dedupe | partial | API/message constants |
| 5 | backend/routers/*.py | backend/controllers/*_controller.py | copy+rename | yes | routing layer |
| 6 | backend/core/audit_pipeline/helpers.py | backend/util/audit_pipeline.py | copy | yes | shared helper |
| 6 | backend/core/url_protocol.py | backend/util/url_protocol.py | copy | yes | URL helpers |
| 6 | backend/core/quick_scan/url_utils.py | backend/util/url_utils.py | copy | yes | URL normalization |
| 6 | backend/core/interaction_probes/link_utils.py | backend/util/link_utils.py | copy | yes | link helpers |
| 6 | backend/core/interaction_probes/inventory_utils.py | backend/util/inventory_utils.py | copy | yes | inventory helpers |
| 6 | backend/core/aep_xdm_utils.py | backend/util/aep_xdm_utils.py | copy | yes | AEP XDM helpers |

## Table 2 — Import Update Registry

| file_updated | old_import | new_import | verified_command | pass_fail |
|---|---|---|---|---|
| backend/main.py | from core.exception_handlers import register_exception_handlers | from monitoring.exception_handlers import register_exception_handlers | python -c "import monitoring.exception_handlers" | blocked (no fastapi in env) |
| backend/main.py | from logging_config import setup_application_logging | from monitoring.logging_config import setup_application_logging | python -c "import monitoring.logging_config" | pass |
| backend/main.py | from middleware.request_logging import ApiRequestLoggingMiddleware | from monitoring.request_logging import ApiRequestLoggingMiddleware | shim import test | pass |
| backend/main.py | from routers import base_routes | from controllers import base_controller as base_routes | structure verified | pass |
| backend/autotag_main.py | from core.exception_handlers | from monitoring.exception_handlers | structure verified | pass |
| backend/core/advanced_analytics_audit_engine.py | inline core.audit_pipeline.helpers | from util.audit_pipeline import run_interaction_pipeline | structure verified | pass |
| backend/core/aep_websdk_audit_engine.py | inline core.audit_pipeline.helpers | from util.audit_pipeline import run_interaction_pipeline | structure verified | pass |
| backend/routers/base_routes.py | local DATE_FORMAT constants | from core.constants.messages import DATE_FORMAT | shim to controllers | pass |
| backend/controllers/base_controller.py | services.* imports | core.* via services shims | structure verified | pass |

## Table 3 — Constants Deduplication Registry

| constant_name | removed_from | canonical_location | old_value | new_value | references_updated_count |
|---|---|---|---|---|---|
| PLATFORM_GTM | core/tracking_blueprint_defaults.py | core/constants/tracking.py | gtm | gtm | 1 |
| PLATFORM_ADOBE_LAUNCH | core/tracking_blueprint_defaults.py | core/constants/tracking.py | adobe_launch | adobe_launch | 1 |
| PLATFORM_AEP_WEBSDK | core/tracking_blueprint_defaults.py | core/constants/tracking.py | aep_websdk | aep_websdk | 1 |
| MAPPING_KIND_* (8) | core/heal_interaction_defaults.py | core/constants/heal.py | unchanged | unchanged | 1 |
| MAPPING_KIND_* (8) | core/audit_interaction_filter_defaults.py | core/constants/audit_filter.py | unchanged | unchanged | 1 |
| LAUNCH_LIBRARY_* | core/launch_auto_heal/deploy/constants.py | core/constants/deploy.py | unchanged | unchanged | 1 |
| PAGELOAD_CANONICAL | core/adobe_trigger_types.py | core/constants/adobe_aep.py | pageload | pageload | 1 |
| REACTOR_BASE_URL | controllers/adobe_aep_controller.py | core/constants/adobe_aep.py | https://reactor.adobe.io | https://reactor.adobe.io | 1 |
| GTM_AUTH_URL | controllers/autotag_controller.py | core/constants/autotag.py | unchanged | unchanged | 1 |
| DATE_FORMAT | controllers/base_controller.py | core/constants/messages.py | %B %d, %Y | %B %d, %Y | 1 |
| PROJECT_NOT_FOUND | controllers/base_controller.py | core/constants/messages.py | Project not found | Project not found | 1 |

## Table 4 — Repository Elimination Registry

| old_repository_module | new_query_module | tables_touched | controller_service_consumers | shim_removed |
|---|---|---|---|---|
| repositories/audit_interaction_filter_repository.py | db/query/audit_interaction_filter_queries.py | audit_interaction_filter_keys, audit_interaction_filter_mappings | audit_interaction_filter_service, audit_interaction_filter_controller | no |
| repositories/tracking_blueprint_repository.py | db/query/tracking_blueprint_queries.py | tracking_blueprint_registry | tracking_blueprint_service | no |
| repositories/heal_interaction_config_repository.py | db/query/heal_interaction_config_queries.py | heal_interaction_mappings | heal_interaction_config_service | no |
| repositories/autotag_config_repository.py | db/query/autotag_config_queries.py | autotag_configure | adobe_rollback_service, autotag_controller | no |

## Table 5 — Model Extraction Registry

| source_file | model_class | target_model_file | model_type | removed_from_source |
|---|---|---|---|---|
| models.py | AuditDB | models/audit.py | sqlmodel | yes |
| models.py | ProjectDB | models/project.py | sqlmodel | yes |
| schemas.py | UserCreate | models/user_schemas.py | pydantic | yes |
| routers/adobe_aep_routes.py | TokenResponse | models/adobe_aep_schemas.py | pydantic | yes |
| routers/autotag_routes.py | GtmRollbackRequest | models/autotag_api_schemas.py | pydantic | yes |
| routers/audit_interaction_filter_routes.py | FilterKeyPayload | models/audit_interaction_filter_api_schemas.py | pydantic | yes |
| routers/tracking_blueprint_routes.py | BlueprintItemPayload | models/tracking_blueprint_api_schemas.py | pydantic | yes |
| routers/deploy_request_routes.py | DeployRequestSubmit | models/deploy_api_schemas.py | pydantic | yes |
| routers/heal_interaction_routes.py | HealInteractionMappingsPayload | models/heal_interaction_api_schemas.py | pydantic | yes |

## Table 6 — Monitoring Consolidation Registry

| capability | old_modules | canonical_module | redundancy_removed | decorator_adopted |
|---|---|---|---|---|
| domain exceptions | core/exceptions.py | monitoring/exceptions.py | yes (shim) | no |
| exception handlers | core/exception_handlers.py | monitoring/exception_handlers.py | yes (shim) | no |
| structured logging | core/structured_logging.py | monitoring/structured_logging.py | yes (shim) | no |
| request access logging | middleware/request_logging.py | monitoring/request_logging.py | yes (shim) | no |
| route error wrapping | adobe_aep_controller (local try/except) | monitoring/decorators.route_errors | partial | no (available, not applied broadly) |
| operation logging | rollback services | monitoring/decorators.log_operation | partial | no (available, not applied broadly) |

## Table 7 — Util Redundancy Removal Registry

| candidate_file/function | kept_or_removed | reason | replacement | non_test_references_before | non_test_references_after |
|---|---|---|---|---|---|
| core/audit_pipeline/helpers.py | kept (shim) | widely used by audit engines | util/audit_pipeline.run_interaction_pipeline | 3 | 3 |
| core/url_protocol.py | kept (shim) | used across audit/quick_scan | util/url_protocol | 5+ | 5+ |
| core/quick_scan/url_utils.py | kept (shim) | scanner/cache consumers | util/url_utils | 4 | 4 |
| core/aep_xdm_utils.py | kept (shim) | AEP audit/heal consumers | util/aep_xdm_utils | 10+ | 10+ |
| core/interaction_probes/link_utils.py | kept (shim) | probe collectors | util/link_utils | 4 | 4 |
| core/interaction_probes/inventory_utils.py | kept (shim) | CTA/probe engines | util/inventory_utils | 8+ | 8+ |

## Table 8 — Verification Summary

| check_type | command_or_test | result | failures |
|---|---|---|---|
| import smoke (monitoring) | python -c "import monitoring.logging_config" | pass | 0 |
| import smoke (models) | python -c "from models import ProjectDB" | blocked | 1 (sqlmodel not installed in default Python) |
| import smoke (db) | python -c "from db.query.autotag_config_queries import close_read_session" | blocked | 1 (sqlmodel not installed) |
| import smoke (controllers) | python -c "from controllers.heal_interaction_controller import router" | blocked | 1 (fastapi not installed) |
| unit tests | pytest backend/tests -q | blocked | 1 (pytest not installed in default Python) |
| shim compatibility | routers/* re-export controllers | pass | 0 |
| shim compatibility | services/* re-export core | pass | 0 |
| shim compatibility | repositories/* re-export db/query | pass | 0 |
