# Pending — STEP 1 (Move Only)

> **Source:** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md) Phases 1.0–1.10  
> **Status snapshot:** ~**100%** complete (2026-07-13)  
> **Index:** [pending.md](./pending.md)

All Step 1 checklist items below are done. Residual full-suite pytest debt remains in [pending-deferred.md](./pending-deferred.md).

---

## Priority order

1. ~~Root cleanup (1.10)~~ — **done**  
2. ~~Goals platform persistence (1.9.2)~~ — **done**  
3. ~~Job queue wiring (1.9.8)~~ — **done** (HEAL path)  
4. ~~`db/query/` entity coverage~~ — **done**  

---

## P1 — Root cleanup (Phase 1.10)

- [x] **Move or merge `admin.py`** → `core/governance/admin.py`
- [x] **Move or absorb `analytics_service.py`** → `core/audit/analytics_service.py`
- [x] **Resolve `data_layer.py`** → `scripts/data_layer.py`
- [x] **Relocate tooling scripts** → `backend/scripts/` (`config_example`, `config_generator`, `run_tests`, `start_backend`)
- [x] **Keep intentional shims:** `database.py`, `run_migration.py`

**Verified:** root allowlist + shims; `from main import app` → 310 routes.

---

## P1 — Goals platform persistence (Story 1.9.2 / Appendix E.1)

- [x] Persist on `projects.project_analytics_tool` (no migration)
- [x] `GoalsManager.save_platform_selection` / `get_platform_selection`
- [x] Routes: `GET/PUT /api/projects/{id}/platforms` + project update path
- [x] Audit falls back to stored platforms when `audit_types` omitted
- [x] Tests: `tests/test_goals_platform_selection.py`

---

## P2 — In-memory job queue wiring (Story 1.9.8)

- [x] `JOB_TYPE_ORCHESTRATORS` documented in `types.py`
- [x] GTM heal → `enqueue_and_dispatch(JOB_HEAL, …)`
- [x] Progress via `websocket_manager` (no Redis)
- [x] API “started” JSON unchanged
- [x] Tests: `tests/test_jobs_queue.py`

---

## P2 — Remaining Step 1 shims under `core/`

| Shim | Status |
|------|--------|
| `core/exceptions.py` | [x] deleted |
| `core/exception_handlers.py` | [x] deleted |
| `core/structured_logging.py` | [x] deleted |
| `core/url_protocol.py` | [x] deleted |
| `core/quick_scan_status_manager.py` | [x] deleted |

**Verified:** `core/*.py` is only `__init__.py`.

---

## P3 — `db/query/` coverage (Phase 1.4 / §15.4)

Already present: autotag, heal_interaction, audit_interaction_filter, tracking_blueprint, analytics_presence.

- [x] `db/query/project_queries.py` — wired from `base_controller`, `governance/project`, `contract/xdr`
- [x] `db/query/user_queries.py` — wired from `middleware/auth`
- [x] `db/query/deploy_request_queries.py` — wired from deploy controller / scheduler / reconciliation
- [x] `db/query/audit_queries.py` — wired from audits list + schedule list + audit scheduler
- [x] `db/query/activity_queries.py` — wired from activity log + deploy package collector

Tests: `tests/test_db_query_entities.py`

---

## P3 — Misc leftovers

- [x] Deleted `util/module_mirror.py`
- [x] Single registry load path: `core/constants/audit_interaction_registry.json`
- [x] Zero live `from services.` / `from routers.` in production (`services/` / `routers/` absent)

---

## Step 1 complete criteria (from plan)

- [x] Target folder tree matches architecture §2–§3
- [x] `from services` → 0 (production)
- [x] `from routers` → 0
- [x] Root cleanup done (allowlist)
- [x] App starts; smoke §9.1 (`from main import app` → 310 routes)
- [x] Step 1 story pytest coverage added/pass (`goals`, `jobs`, `db_query_entities`, root-cleanup suites)
- [ ] Full `pytest tests/` baseline — tracked in [pending-deferred.md](./pending-deferred.md) (27 known unrelated failures; not Step 1 code)

---

## Related docs

- [pending-step2.md](./pending-step2.md) — interfaces, registry stubs, renames  
- [pending-deferred.md](./pending-deferred.md) — post–Step 3 / out-of-epic  
- [pending.md](./pending.md) — overall index  
