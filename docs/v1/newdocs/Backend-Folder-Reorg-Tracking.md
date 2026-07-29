# Backend Folder Reorganization — Tracking Matrix

> **Purpose:** Single source of truth for every planned move, delete, and import rewrite.  
> **Update rule:** Change `Status` when work lands. Use dates (`YYYY-MM-DD`).  
> **Plan:** [Backend-Folder-Reorg-Execution-Plan.md](./Backend-Folder-Reorg-Execution-Plan.md)  
> **Baseline date:** 2026-07-14  
> **Overall status:** `Pending execution`

**Status values:** `Pending` | `In Progress` | `Done` | `Skipped` | `N/A (already done)`

---

## A. Folder presence (target vs current)

| Folder / path | Target action | Current (2026-07-14) | Status | Done date | Notes |
|---------------|---------------|----------------------|--------|-----------|-------|
| `core/` | Keep / refine | Present (~317 py) | N/A (already done) | — | Algorithms home |
| `controllers/` | Keep / thin | Present (13 controllers) | Pending | — | Fat files remain |
| `db/` | Keep | Present (`engine`, `migration`, `query`) | N/A (already done) | — | |
| `models/` | Keep / complete | Present (~30 files) | Pending | — | Inline models still elsewhere |
| `monitoring/` | Expand | Logging only today | Pending | — | Add exceptions + decorators |
| `middleware/` | Auth-only | Auth + exceptions + decorators | Pending | — | Strip exceptions/decorators |
| `util/` | Keep / trim | Present | Pending | — | Move `audit_pipeline` to core |
| `services/` | Delete | **Absent** | N/A (already done) | — | Do not recreate |
| `routers/` | Delete | **Absent** | N/A (already done) | — | Do not recreate |
| `tools/` | Delete | Present (`audit_oracle.py`) | Pending | — | Phase 1 |
| `scripts/` | Delete | Present (~27 py + data) | Pending | — | Phase 1 |
| `tests/` | Keep | Present | N/A (already done) | — | Allowed |

---

## B. Root-level Python files

| Current file | Target | Action | Status | Done date | Notes |
|--------------|--------|--------|--------|-----------|-------|
| `main.py` | Stay root | Slim bootstrap | Pending | — | ~1504 LOC today — thin over Phases 5–6 |
| `__init__.py` | Stay root | Keep | N/A (already done) | — | |
| `database.py` | Delete | Rewrite callers → `db.engine` | Pending | — | Compat shim today |
| `env_defaults.py` | `util/env_defaults.py` | Move + rewrite callers | Pending | — | ~154 LOC |
| `run_migration.py` | Delete | Use `db/migration/run_migration.py` | Pending | — | Thin wrapper |
| `app.py` | Delete or ≤20-line shim | Decompose → controllers/core/models | Pending | — | ~1314 LOC |

**Allowed at root when complete:** `main.py`, `__init__.py` only (+ config/docs: `requirements.txt`, `env.example`, `pytest.ini`, `README.md`).

---

## C. Deletion inventory — `scripts/`

| File | Class | Optional preserve target | Status | Done date |
|------|-------|--------------------------|--------|-----------|
| `scripts/__init__.py` | Package | — | Pending | — |
| `scripts/start_backend.py` | DEV-ONLY | `devtools/` or docs | Pending | — |
| `scripts/run_tests.py` | DEV-ONLY | `devtools/` | Pending | — |
| `scripts/seed_banking_auto_heal_prerequisites.py` | DEV-ONLY | `tests/manual/` | Pending | — |
| `scripts/reset_db_keep_required_seed.py` | DEV-ONLY | `tests/manual/` | Pending | — |
| `scripts/close_recipe_group.py` | DEV-ONLY | `tests/manual/` | Pending | — |
| `scripts/live_check_aep_detection.py` | DEV-ONLY | `tests/manual/` | Pending | — |
| `scripts/capture_aep_ground_truth.py` | DEV-ONLY | `tests/manual/` | Pending | — |
| `scripts/poll_audit_and_report.py` | DEV-ONLY | — | Pending | — |
| `scripts/poll_implementation.py` | DEV-ONLY | — | Pending | — |
| `scripts/show_impl_status.py` | DEV-ONLY | — | Pending | — |
| `scripts/verify_audit314_heal_preview.py` | DEV-ONLY | — | Pending | — |
| `scripts/verify_audit_group_migration.py` | ONE-OFF | — | Pending | — |
| `scripts/fix_project_367_trigger_types.py` | ONE-OFF | — | Pending | — |
| `scripts/dump_event_trigger_datalayer.py` | DEV-ONLY | — | Pending | — |
| `scripts/config_generator.py` | DEV-ONLY | — | Pending | — |
| `scripts/config_example.py` | DEV-ONLY | — | Pending | — |
| `scripts/data_layer.py` | DEV-ONLY | — | Pending | — |
| `scripts/example_data_element_usage.py` | DEAD | — | Pending | — |
| `scripts/extract_router_models.py` | DEAD | — | Pending | — |
| `scripts/split_models.py` | DEAD | — | Pending | — |
| `scripts/restore_missing_schemas.py` | DEAD | — | Pending | — |
| `scripts/core_services_shim.py` | DEAD | — | Pending | — |
| `scripts/remove_compat_shims.py` | ONE-SHOT | — | Pending | — |
| `scripts/fix_deleted_shim_imports.py` | ONE-SHOT | — | Pending | — |
| `scripts/fix_patch_targets.py` | ONE-SHOT | — | Pending | — |
| `scripts/repair_import_corruptions.py` | ONE-SHOT | — | Pending | — |
| `scripts/update_reexport_stubs.py` | DEAD | — | Pending | — |
| `scripts/.last_audit_id.txt` | DATA | — | Pending | — |
| `scripts/.send_beacon_preview_body.json` | DATA | — | Pending | — |
| `scripts/db_tables_sample_*.json` | DATA | — | Pending | — |
| **Folder `scripts/`** | DELETE | — | Pending | — |

**Runtime dependency:** None confirmed. Production code does not import `scripts.`.

---

## D. Deletion inventory — `tools/`

| File | Class | Optional preserve | Status | Done date |
|------|-------|-------------------|--------|-----------|
| `tools/audit_oracle.py` | DEV-ONLY | `tests/manual/audit_oracle.py` | Pending | — |
| **Folder `tools/`** | DELETE | — | Pending | — |

**Runtime dependency:** None. Zero `from tools.` / `import tools` in production.

---

## E. Import rewrite — `database` → `db.engine`

| Area | Example callers | Est. files | Status | Done date |
|------|-----------------|------------|--------|-----------|
| Controllers | `autotag_controller`, `base_controller`, `websocket_controller`, … | ~12 | Pending | — |
| Core | `audit/orchestrator`, `deploy/orchestrator`, `quick_scan/*`, `governance/*`, platform heal/rollback | ~30+ | Pending | — |
| `db/migration/*` | Many migration scripts | ~25+ | Pending | — |
| Tests | `test_database`, integration, manual, check | ~40+ | Pending | — |
| Scripts (if not yet deleted) | seed/reset/verify | ~5 | Pending | — |
| Root shim `database.py` | Delete after callers = 0 | 1 | Pending | — |

**Verification:** grep `from database import|import database` → 0 matches under `backend/` (excluding docs).

---

## F. Import rewrite — `env_defaults` → `util.env_defaults`

| Caller area | Files (sample) | Status | Done date |
|-------------|----------------|--------|-----------|
| Controllers | `base_controller`, `autotag_controller` | Pending | — |
| Core deploy | `orchestrator`, `notifications`, `recheck_tasks` | Pending | — |
| Core heal / audit / interaction | `gap_resolver`, `aep` engine, probes, `cta_engine` | Pending | — |
| Core platform / governance | `aep_client`, `config`, `deploy_scheduler` | Pending | — |
| Tests | `test_aep_presence`, `test_aep_mode_factory`, `test_tags_client`, … | Pending | — |
| Root `env_defaults.py` | Move then delete | Pending | — |

**Verification:** grep `from env_defaults import|import env_defaults` → 0.

---

## G. Monitoring consolidation moves

| Current | Target | Status | Done date | Notes |
|---------|--------|--------|-----------|-------|
| `middleware/exceptions.py` | `monitoring/exceptions.py` | Pending | — | User preference over older arch doc |
| `middleware/exception_handlers.py` | `monitoring/exception_handlers.py` | Pending | — | Wire in `main.py` |
| `middleware/decorators.py` (`instrument`, `route_errors`, …) | `monitoring/decorators.py` | Pending | — | Auth stays middleware |
| `monitoring/logging_config.py` | Keep | N/A (already done) | — | |
| `monitoring/structured_logging.py` | Keep | N/A (already done) | — | |
| Stale `monitoring/__pycache__/exceptions*.pyc` | Delete | Pending | — | Ghost from prior attempt |
| Stale `monitoring/__pycache__/exception_handlers*.pyc` | Delete | Pending | — | |
| Stale `monitoring/__pycache__/request_logging*.pyc` | Delete | Pending | — | File lives in middleware |

### Call sites to update (exceptions)

| File | Status | Done date |
|------|--------|-----------|
| `middleware/exception_handlers.py` (self) | Pending | — |
| `controllers/autotag_controller.py` | Pending | — |
| `core/platform/gtm/rollback.py` | Pending | — |
| `core/platform/launch/rollback.py` | Pending | — |
| `tests/test_exception_handlers.py` | Pending | — |
| `tests/test_deploy_surface_gate.py` | Pending | — |
| `main.py` (handler registration) | Pending | — |

### Call sites to update (decorators)

| File | Status | Done date |
|------|--------|-----------|
| `core/audit/orchestrator.py` | Pending | — |
| `core/heal/orchestrator.py` | Pending | — |
| `core/deploy/orchestrator.py` | Pending | — |
| `core/rollback/orchestrator.py` | Pending | — |
| `core/validate/sync_run.py` | Pending | — |
| `app.py` | Pending | — |
| `tests/test_instrument_decorator.py` | Pending | — |
| `tests/test_response_logger.py` | Pending | — |

---

## H. Middleware retained (auth only)

| File | Stay in middleware? | Status | Notes |
|------|---------------------|--------|-------|
| `middleware/auth.py` | Yes | N/A (already done) | |
| `middleware/jwt_auth.py` | Yes | N/A (already done) | |
| `middleware/rbac.py` | Yes | N/A (already done) | |
| `middleware/websocket_auth.py` | Yes | N/A (already done) | |
| `middleware/request_logging.py` | Yes | N/A (already done) | Cross-cutting HTTP logging |
| `middleware/__init__.py` | Yes | Pending | Drop exception re-exports after move |

---

## I. Models consolidation

| Source | Models / symbols | Target file | Status | Done date |
|--------|------------------|-------------|--------|-----------|
| `app.py` | `TokenResponse`, `Property*`, `Extension*`, Adobe format DTOs | `models/adobe_aep_schemas.py` | Pending | — |
| `controllers/validation_controller.py` | `ValidationRequest`, `ValidationResponse`, `LogsResponse` | `models/validation_schemas.py` (new) | Pending | — |
| `models/*.py` (existing ORM + schemas) | — | Keep | N/A (already done) | — |
| Internal `core/**/models.py` dataclasses | Pipeline DTOs | Keep in `core` (unless API-public) | Skipped | — | Intentional |

---

## J. Controller thinning backlog

| Controller | Current ~LOC | Extract target(s) | Decorator pass | Status | Done date |
|------------|--------------|-------------------|----------------|--------|-----------|
| `autotag_controller.py` | ~5378 | `core/heal`, `core/deploy`, `core/rollback` | Pending | Pending | — |
| `base_controller.py` | ~4996 | `core/governance` | Pending | Pending | — |
| `mapping_controller.py` | ~3117 | `core/contract` / mapping | Pending | Pending | — |
| `adobe_aep_controller.py` | ~685 | `core/platform/aep_websdk` | Pending | Pending | — |
| `deploy_request_controller.py` | ~603 | `core/governance` / deploy | Pending | Pending | — |
| `validation_controller.py` | ~522 | `core/validate` + models | Pending | Pending | — |
| `quick_scan_controller.py` | ~311 | Already closer to thin | Pending | Pending | — |
| `audit_interaction_filter_controller.py` | ~178 | `core/audit` | Pending | Pending | — |
| `websocket_controller.py` | ~176 | `core/realtime` | Pending | Pending | — |
| `tracking_blueprint_controller.py` | ~131 | `core/contract` | Pending | Pending | — |
| `deploy_credentials_controller.py` | ~60 | Thin OK | Pending | Pending | — |
| `heal_interaction_controller.py` | ~42 | Thin OK | Pending | Pending | — |
| `diagnosis_controller.py` | ~20 | Thin OK | Pending | Pending | — |

**Endpoint try/except volume (baseline):** `autotag` ~73, `base` ~50, `adobe_aep` ~18, `mapping` ~15, others fewer. Track down via `@route_errors`.

---

## K. `app.py` decomposition

| Chunk in `app.py` | Target | Status | Done date |
|-------------------|--------|--------|-----------|
| FastAPI app factory / mount | `main.py` include_router OR thin shim | Pending | — |
| Pydantic DTOs | `models/adobe_aep_schemas.py` | Pending | — |
| Property / extension business logic | `core/platform/aep_websdk/` | Pending | — |
| HTTP route handlers | `controllers/adobe_aep_controller.py` | Pending | — |
| Tests `test_app.py`, `test_app_enhanced.py` | Update imports | Pending | — |
| Delete fat `app.py` | — | Pending | — |

---

## L. Util hygiene

| Item | Action | Status | Done date |
|------|--------|--------|-----------|
| `util/audit_pipeline.py` | Move logic to `core/audit/pipeline/` | Pending | — |
| `util/url_utils.py` | Keep | N/A (already done) | — |
| `util/url_protocol.py` | Keep | N/A (already done) | — |
| `util/link_utils.py` | Keep | N/A (already done) | — |
| `util/inventory_utils.py` | Keep | N/A (already done) | — |
| `util/aep_xdm_utils.py` | Keep | N/A (already done) | — |
| `util/file_manager.py` | Keep | N/A (already done) | — |
| Core re-export shims (`quick_scan/url_utils`, `xdm_utils`, probe utils) | Point callers at `util.*`, then remove shims | Pending | — |
| `util/__pycache__/module_mirror.*.pyc` | Delete ghost | Pending | — |

---

## M. Constants

| Item | Decision | Status | Notes |
|------|----------|--------|-------|
| `core/constants/` package | **Keep as package** | N/A (already done) | Better than single `constants.py` |
| Flatten to one `constants.py` | **Do not flatten** | Skipped | Domain split already correct |

---

## N. Cache / ghost cleanup

| Item | Action | Status | Done date |
|------|--------|--------|-----------|
| All `backend/**/__pycache__` (~1725 dirs) | Delete recursively (exclude `venv1` unless intentional) | Pending | — |
| `.pytest_cache` | Delete | Pending | — |
| Empty dirs left after pycache-only leftovers | Remove | Pending | — |
| `htmlcov/`, `coverage.xml` | Optional clean / gitignore | Pending | — |

---

## O. Phase checklist (rollup)

| Phase | Title | Status | Started | Completed | Verification notes |
|-------|-------|--------|---------|-----------|--------------------|
| 0 | Baseline + cache wipe + freeze | Pending | | | |
| 1 | Delete `scripts/` + `tools/` | Pending | | | |
| 2 | Eliminate root `database` / `env_defaults` / `run_migration` | Pending | | | |
| 3 | Move exceptions + decorators → `monitoring/` | Pending | | | |
| 4 | Models consolidation | Pending | | | |
| 5 | Decompose `app.py` | Pending | | | |
| 6 | Thin controllers → `core` | Pending | | | |
| 7 | Apply monitoring decorators on endpoints | Pending | | | |
| 8 | Util hygiene | Pending | | | |
| 9 | Final gates + full pytest | Pending | | | |

---

## P. Import gate log (fill after each phase)

| Gate pattern | Phase 0 | Phase 1 | Phase 2 | Phase 3 | Phase 9 |
|--------------|---------|---------|---------|---------|---------|
| `services.` / `routers.` | 0 | | | | |
| `tools.` | >0 (folder exists) | 0 | | | |
| `scripts.` | >0 (folder exists) | 0 | | | |
| `from database` / `import database` | >100 | | 0 | | |
| `from env_defaults` | >20 | | 0 | | |
| `middleware.exceptions` | >0 | | | 0 | |
| `from main import app` boot | | | | | |
| Full pytest | | | | | |

---

## Q. Change log (append-only during execution)

| Date | Phase | What changed | Verified how | Author |
|------|-------|--------------|--------------|--------|
| 2026-07-14 | — | Analysis complete; plan + tracking docs created | Inventory + grep | Agent |
| | | | | |

---

## R. Final acceptance criteria

Mark project complete only when **all** are true:

- [ ] No `services/`, `routers/`, `tools/`, `scripts/` under `backend/`
- [ ] No business logic `.py` at `backend/` root except `main.py` (+ `__init__.py`)
- [ ] No `from database` / `from env_defaults` imports
- [ ] Exceptions + route/instrument decorators live under `monitoring/`
- [ ] Auth/JWT/RBAC live under `middleware/`
- [ ] Controllers are thin wrappers (no large remaining orchestration bodies in top 3 controllers — tracked in §J)
- [ ] All public Pydantic API models under `models/`
- [ ] `__pycache__` wiped; no ghost modules
- [ ] `python -c "from main import app"` succeeds
- [ ] Agreed pytest suite green
- [ ] This tracking doc shows Phase 0–9 = `Done`
