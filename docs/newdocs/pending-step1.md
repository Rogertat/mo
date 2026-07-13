# Pending — STEP 1 (Move Only)

> **Source:** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md) Phases 1.0–1.10  
> **Status snapshot:** ~**95%** complete (2026-07-13)  
> **Index:** [pending.md](./pending.md)

Complete every unchecked item below. Prefer one story / PR at a time. No new DB migrations. No API shape changes.

---

## Priority order

1. ~~Root cleanup (1.10)~~ — **done**  
2. ~~Goals platform persistence (1.9.2)~~ — **done**  
3. ~~Job queue wiring (1.9.8)~~ — **done** (HEAL path)  
4. Remaining query stubs — cleanup (optional / wait for controller thinning)  

---

## P1 — Root cleanup (Phase 1.10)

**Plan:** After Step 1, backend root should only allow: `main.py`, `app.py`, `__init__.py`, `env_defaults.py`, plus temporary shims (prefer remove in Step 2.8).

### Tasks

- [x] **Move or merge `admin.py`**
  - Target: `core/governance/admin.py`
  - Updated `main.py` imports (`from core.governance.admin import setup_admin`)
  - No root shim (tests did not import `admin`)
  - Tests: `pytest tests/test_main.py -q` (admin setup path)

- [x] **Move or absorb `analytics_service.py`**
  - Moved to `core/audit/analytics_service.py` (not a duplicate of `presence.py`)
  - `main.py` + `tests/test_analytics_service.py` retargeted
  - Tests: `pytest tests/test_analytics_service.py tests/test_main.py -q`

- [x] **Resolve `data_layer.py` at root**
  - Moved to `scripts/data_layer.py` (legacy capture script; unused in production)
  - Updated `tests/test_data_layer.py`

- [x] **Relocate tooling scripts off business root (or document as allowed tools)**
  - Moved to `backend/scripts/`: `config_example.py`, `config_generator.py`, `run_tests.py`, `start_backend.py`
  - Controllers + `Deployment-and-Publish-Flow.md` updated

- [x] **Keep as intentional shims only until 2.8**
  - `database.py` → `db.engine` (allowed)
  - `run_migration.py` → `db/migration/run_migration.py` (allowed delegate)

### Acceptance

```text
Get-ChildItem backend/*.py -Name
# Expected business files only: main.py, app.py, __init__.py, env_defaults.py
# (+ database.py / run_migration.py shims if still needed)
python -c "from main import app"
pytest tests/test_main.py -q
```

**Verified 2026-07-13:** root allowlist + `database.py` / `run_migration.py`; `from main import app` → 310 routes.

---

## P1 — Goals platform persistence (Story 1.9.2 / Appendix E.1)

**File:** `backend/core/contract/goals.py`

### Current state (incorrect vs plan)

```python
def save_platform_selection(self, *, project_id: int, platforms: List[str]) -> Dict[str, Any]:
    """Seam for platform selection persistence (wired fully in Step 2)."""
    return {"project_id": project_id, "platforms": list(platforms or [])}
```

This is a **no-op stub** — no DB write. **→ Fixed.**

### Tasks

- [x] Decide persistence column/table **without new migration** (use existing `projects.project_analytics_tool`)
- [x] Implement real `GoalsManager.save_platform_selection` write + read (`get_platform_selection`)
- [x] Wire route(s): `PUT/GET /api/projects/{id}/platforms` + `PUT /api/projects/{id}` when analytics tool updates
- [x] Ensure audit entrypoint falls back to stored platforms when `audit_types` omitted
- [x] Unit test: `tests/test_goals_platform_selection.py` — save → reload → same list

### Acceptance

- Saving platforms in Goals stage survives reload
- Heal/audit entrypoints see selected platforms
- No new table/column migration

---

## P2 — In-memory job queue wiring (Story 1.9.8)

**Files:** `backend/core/jobs/queue.py`, `worker.py`, `types.py`

### Current state

- `InMemoryJobQueue` + `default_queue` exist
- Comment: *“not wired to routes in Step 1”* **→ Fixed for HEAL**
- Long-running audit/heal still use in-process / `BackgroundTasks` paths (Launch/AEP remain on BackgroundTasks; GTM heal uses queue)

### Tasks

- [x] Document which job types map to which orchestrators (`JOB_TYPE_ORCHESTRATORS` in `types.py` vs architecture §13.4)
- [x] Wire production path: GTM heal start → `enqueue_and_dispatch(JOB_HEAL, …)`
- [x] Publish progress via existing `core/realtime/websocket_manager.py` (no Redis)
- [x] Keep API response shape unchanged (same “started” JSON)
- [x] Tests: `tests/test_jobs_queue.py` — enqueue → worker calls stub orchestrator; status readable

### Acceptance

- Controllers import/use `core.jobs` (`autotag_controller` GTM trigger)
- Smoke: start GTM heal still returns same HTTP contract

---

## P2 — Remaining Step 1 shims under `core/`

These should have been temporary; delete when callers use new paths (often finished in 2.8).

| Shim | Canonical path | Task |
|------|----------------|------|
| `core/exceptions.py` | `middleware/exceptions.py` | [x] Flipped → deleted |
| `core/exception_handlers.py` | `middleware/exception_handlers.py` | [x] Flipped → deleted |
| `core/structured_logging.py` | `monitoring/structured_logging.py` | [x] Flipped → deleted |
| `core/url_protocol.py` | `util/url_protocol.py` | [x] Deleted (callers already canonical) |
| `core/quick_scan_status_manager.py` | `core/quick_scan/status_manager.py` | [x] Deleted (callers already canonical) |

### Acceptance

```bash
# From backend/
# No re-export shim files left under core/*.py except __init__.py (ideal)
python -c "from main import app"
pytest tests/ -q --tb=line
```

**Verified:** `core/*.py` is only `__init__.py`.

---

## P3 — `db/query/` coverage (Phase 1.4 / §15.4)

Already present: autotag, heal_interaction, audit_interaction_filter, tracking_blueprint, analytics_presence.

Still missing (create when extracting from controllers — can wait for thinning):

- [ ] `db/query/project_queries.py`
- [ ] `db/query/user_queries.py`
- [ ] `db/query/deploy_request_queries.py`
- [ ] `db/query/audit_queries.py`
- [ ] `db/query/activity_queries.py`

### Acceptance

- Controllers stop embedding SQL for those entities where extraction happened
- No behavior change

---

## P3 — Misc leftovers

- [x] Delete or keep-as-error-only: `util/module_mirror.py` — **deleted**
- [x] Confirm `data/audit_interaction_registry.json` vs `core/constants/audit_interaction_registry.json` — single load path (`interaction_filter_defaults` → `core/constants/…`); removed stale `data/` copy; script retargeted
- [x] Confirm zero live `from services.` / `from routers.` in production code (tests/scripts notes OK if documented) — `services/` and `routers/` dirs absent; live imports ~0

### Quick checks

```bash
# From backend/
# services/ and routers/ directories must not exist
# Live imports should be ~0 outside archived comments / migration scripts
```

---

## Step 1 complete criteria (from plan)

- [x] Target folder tree matches architecture §2–§3 (remaining: optional `db/query/*` extracts)
- [x] `from services` → 0 (production)
- [x] `from routers` → 0
- [x] Root cleanup done (allowlist)
- [x] App starts; smoke §9.1
- [ ] Full pytest ≥ baseline pass rate — see [pending-deferred.md](./pending-deferred.md) (27 known unrelated failures)

---

## Related docs

- [pending-step2.md](./pending-step2.md) — interfaces, registry stubs, renames  
- [pending-deferred.md](./pending-deferred.md) — post–Step 3 / out-of-epic  
- [pending.md](./pending.md) — overall index  
