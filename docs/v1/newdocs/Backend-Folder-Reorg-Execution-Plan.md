# Backend Folder Reorganization — Execution Plan

> **Status:** Ready for execution (analysis complete as of 2026-07-14)  
> **Repo:** `Acclerator-XDR-Web-App/backend`  
> **Companion:** [Backend-Folder-Reorg-Tracking.md](./Backend-Folder-Reorg-Tracking.md) (status tables)  
> **Related:** [Target-Logical-Architecture.md](./Target-Logical-Architecture.md), [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)

---

## 1. Goal (TO-BE)

Organize `backend/` into **only** these packages (plus allowed bootstrap / tests):

| Folder | Responsibility |
|--------|----------------|
| `/core` | Audit / quick-scan / heal / rollback / deploy / platform / interaction algorithms. Constants live under `core/constants/` (already a package — keep it). |
| `/db` | `engine.py`, `/migration`, `/query` |
| `/models` | All Pydantic API schemas + SQLAlchemy/SQLModel ORM entities |
| `/monitoring` | Logging, exception types, exception handlers, instrument/route-error decorators |
| `/controllers` | Thin FastAPI routes → call `core` only |
| `/util` | Pure helpers (URL, XDM, file, inventory, link) |
| `/middleware` | Auth / JWT / RBAC / WebSocket auth / request logging only |
| Root | `main.py`, `__init__.py` only (see note on `app.py`) |
| `/tests` | Allowed; not part of runtime layout |

**Delete entirely:** `services/`, `routers/`, `tools/`, `scripts/` (after confirmation below).

**Import direction (hard rule):**

```
controllers → core → (models | db.query | util | monitoring)
core must NOT import controllers
middleware may be used by controllers / main (auth deps)
```

---

## 2. Current AS-IS Snapshot (post prior migration)

### Already done

| Item | Evidence |
|------|----------|
| `services/` deleted | Folder absent; no production `from services.` imports |
| `routers/` deleted | Folder absent; routes live under `controllers/` |
| Algorithms under `core/` | ~317 `.py` files; subfolders: `audit`, `heal`, `deploy`, `quick_scan`, `rollback`, `platform`, `interaction`, `contract`, `validate`, `governance`, `browser`, `jobs`, `proof`, `realtime`, `constants` |
| `db/migration` + `db/query` | Present; 10 query modules |
| `models/` | ~30 domain files (ORM + schemas) |
| Auth/JWT already in `middleware/` | `auth.py`, `jwt_auth.py`, `rbac.py`, `websocket_auth.py` |
| Logging in `monitoring/` | `logging_config.py`, `structured_logging.py` |

### Still open (this plan)

| Gap | Detail |
|-----|--------|
| Root clutter | `database.py` (shim), `env_defaults.py`, `run_migration.py`, fat `app.py` (~1314 LOC), fat `main.py` (~1504 LOC) |
| Fat controllers | `autotag_controller` ~5.4k, `base_controller` ~5.0k, `mapping_controller` ~3.1k LOC of business logic |
| Exceptions in wrong home | `middleware/exceptions.py`, `exception_handlers.py` (user wants → `monitoring/`); stale `.pyc` already under `monitoring/__pycache__` from prior move |
| `@route_errors` unused | Defined in `middleware/decorators.py`; controllers still hand-roll `try/except` (autotag alone has ~73 `except Exception`) |
| Inline Pydantic | `app.py` (many Adobe DTOs), `validation_controller.py` (3 models) |
| `tools/` + `scripts/` remain | Not imported by runtime; deletable |
| ~1725 `__pycache__` dirs | Cleanup pass required |
| Compat root `database` | **100+ files** still `from database import …` |

### Conflict with older architecture doc

Older `Target-Logical-Architecture.md` §2 keeps exceptions under `middleware/`. **This execution plan follows the latest product request:** exceptions + instrumentation decorators → `monitoring/`. Auth stays in `middleware/`.

---

## 3. Target tree (end state)

```
backend/
├── main.py                          # bootstrap only
├── __init__.py
├── controllers/                     # thin HTTP
├── core/                            # all domain algorithms + constants/
├── db/
│   ├── engine.py
│   ├── migration/
│   └── query/
├── models/                          # Pydantic + ORM
├── monitoring/                      # logging + exceptions + decorators
├── middleware/                      # auth / JWT / RBAC / WS auth / request log
├── util/                            # pure helpers
├── tests/                           # allowed
├── requirements.txt / env.example / pytest.ini / README.md
└── logs/                            # runtime output (gitignored OK)
```

**Not present at end:** `services/`, `routers/`, `tools/`, `scripts/`, root `database.py`, root `env_defaults.py`, root `run_migration.py`. Prefer merging Adobe surface into `controllers/adobe_aep_controller.py` + `core/platform/aep_websdk/` so root `app.py` can also go (or remain as a 10-line mount shim for one release).

---

## 4. Scripts / tools essentiality verdict

### `scripts/` — **SAFE TO DELETE** (0 ESSENTIAL-RUNTIME)

| Class | Scripts |
|-------|---------|
| DEV-ONLY | `start_backend.py`, `run_tests.py`, `seed_banking_auto_heal_prerequisites.py`, `reset_db_keep_required_seed.py`, `close_recipe_group.py`, `live_check_aep_detection.py`, `capture_aep_ground_truth.py`, `poll_*`, `show_impl_status.py`, `verify_audit314_heal_preview.py`, `dump_event_trigger_datalayer.py`, `config_generator.py`, `config_example.py`, `data_layer.py` |
| ONE-OFF / DEAD | `verify_audit_group_migration.py`, `fix_project_367_trigger_types.py`, `extract_router_models.py`, `split_models.py`, `restore_missing_schemas.py`, `core_services_shim.py`, `remove_compat_shims.py`, `fix_deleted_shim_imports.py`, `fix_patch_targets.py`, `repair_import_corruptions.py`, `update_reexport_stubs.py`, `example_data_element_usage.py` |

**Production import check:** only `scripts/capture_aep_ground_truth.py` imports another script. No `core/` / `controllers/` / `main.py` imports `scripts.`.

**Optional preserve:** if operators still need seed/poll CLIs, move survivors to repo-level `devtools/` or `backend/tests/manual/` **before** deleting `scripts/`. Not required for runtime.

### `tools/` — **SAFE TO DELETE**

| File | Verdict |
|------|---------|
| `tools/audit_oracle.py` | DEV-ONLY Playwright ground-truth CLI. Zero production imports. |

Optional: move to `tests/manual/audit_oracle.py` before delete.

### `services/` / `routers/` — already gone

No further action except keep import gates in CI so they cannot return.

---

## 5. Phased execution plan

Execute **one phase at a time**. Each phase ends with the verification gate in §7. Update the tracking MD as rows move from `Pending` → `Done`.

### Phase 0 — Baseline & freeze

| # | Task | Notes |
|---|------|-------|
| 0.1 | Record baseline: `python -c "from main import app"` + targeted pytest smoke | Capture failures before churn |
| 0.2 | Freeze: no new root `.py` business files | Allowed root end-state only |
| 0.3 | Open tracking MD; mark all rows `Pending` | Companion doc |
| 0.4 | Wipe **all** `__pycache__` / `.pytest_cache` under `backend/` | Including `venv1` only if intentional; prefer `Get-ChildItem -Recurse -Directory -Filter __pycache__ \| Remove-Item -Recurse -Force` excluding `venv1` |

**Exit criteria:** App imports; tracking MD created; caches cleared.

---

### Phase 1 — Delete non-runtime folders (`scripts/`, `tools/`)

| # | Task | Notes |
|---|------|-------|
| 1.1 | Confirm again: `Grep` for `from scripts.|import scripts|from tools.|import tools` in production | Must be zero outside scripts/tools themselves |
| 1.2 | (Optional) Move useful CLIs → `tests/manual/` or repo `devtools/` | Seed, start, oracle |
| 1.3 | Delete `backend/scripts/` entirely | Including JSON side-files |
| 1.4 | Delete `backend/tools/` entirely | |
| 1.5 | Grep + pytest import gate | No references left |

**Exit criteria:** Folders gone; `from main import app` OK; no stale imports.

---

### Phase 2 — Root shim elimination (`database` → `db.engine`)

Highest blast radius; do mechanically.

| # | Task | Notes |
|---|------|-------|
| 2.1 | Inventory all `from database import` / `import database` | ~100+ files across core, controllers, db/migration, tests |
| 2.2 | Rewrite every caller to `from db.engine import …` | Same symbols (`get_db`, `engine`, `DatabaseSessionManager`, …) |
| 2.3 | Delete root `database.py` | Only after grep count = 0 |
| 2.4 | Point `run_migration.py` callers at `db.migration.run_migration` | Then delete root `run_migration.py` |
| 2.5 | Move `env_defaults.py` → `util/env_defaults.py` (preferred) or `core/config/env_defaults.py` | Rewrite ~20 call sites; delete root file |
| 2.6 | Run import gate + pytest `tests/test_database.py`, migrations smoke | |

**Exit criteria:** No root `database.py` / `env_defaults.py` / `run_migration.py`; all imports use `db.engine` / `util.env_defaults`.

---

### Phase 3 — Monitoring owns exceptions + decorators

| # | Task | Notes |
|---|------|-------|
| 3.1 | Move `middleware/exceptions.py` → `monitoring/exceptions.py` | Temporary re-export shim in middleware for one PR if needed |
| 3.2 | Move `middleware/exception_handlers.py` → `monitoring/exception_handlers.py` | Update `main.py` registration |
| 3.3 | Move route/instrument decorators from `middleware/decorators.py` → `monitoring/decorators.py` | Keep HTTP Response helpers with middleware **or** move all; prefer all error/instrument pieces in monitoring |
| 3.4 | Rewrite imports (`middleware.exceptions` → `monitoring.exceptions`, etc.) | ~handful of production sites + tests |
| 3.5 | Delete middleware shims once grep = 0 | Auth files stay in middleware |
| 3.6 | Clear stale `monitoring/__pycache__/*.pyc` from prior partial move | `exceptions`, `exception_handlers`, `request_logging` leftovers |

**Exit criteria:** `monitoring/` = logging + exceptions + decorators; `middleware/` = auth/JWT/RBAC/WS/request logging only.

---

### Phase 4 — Models consolidation

| # | Task | Notes |
|---|------|-------|
| 4.1 | Extract inline `BaseModel` classes from `app.py` → `models/adobe_aep_schemas.py` (merge with existing) | |
| 4.2 | Move `ValidationRequest/Response/LogsResponse` from `validation_controller.py` → `models/` | |
| 4.3 | Audit `core/**` for public API Pydantic models that belong in `models/` | Dataclasses used as internal pipeline DTOs may stay in `core` |
| 4.4 | Ensure ORM tables remain only under `models/` | Already true for SQLModel tables |

**Exit criteria:** Controllers/app do not define new Pydantic models; only import from `models/`.

---

### Phase 5 — Decompose `app.py` / thin Adobe surface

| # | Task | Notes |
|---|------|-------|
| 5.1 | Move Adobe property/extension business logic from `app.py` → `core/platform/aep_websdk/` (or `core/adobe/`) | |
| 5.2 | Move HTTP routes into `controllers/adobe_aep_controller.py` (or keep mount but thin) | |
| 5.3 | Update `main.py` mount / include_router | Prefer `include_router` over dual FastAPI apps long-term |
| 5.4 | Delete or shrink `app.py` to ≤20-line shim | Update `tests/test_app*.py` |

**Exit criteria:** Root has no fat `app.py`; Adobe HTTP goes through controllers → core.

---

### Phase 6 — Thin controllers → `core`

Do largest files first; **move logic, do not change API contracts**.

| Priority | Source | Extract into |
|----------|--------|----------------|
| P0 | `controllers/autotag_controller.py` (~5.4k) | `core/heal/`, `core/deploy/`, `core/rollback/` facades already exist — wire endpoints to them |
| P0 | `controllers/base_controller.py` (~5.0k) | `core/governance/` (users, projects, activity, SSO helpers) |
| P1 | `controllers/mapping_controller.py` (~3.1k) | `core/contract/` / goals mapping modules |
| P2 | `controllers/validation_controller.py` | `core/validate/` |
| P2 | `controllers/adobe_aep_controller.py` | After Phase 5 |
| P3 | Smaller controllers | Keep as thin wrappers; apply decorators |

Per endpoint pattern (target):

```python
@router.post("/…")
@route_errors("…")
async def endpoint(payload: SomeRequest, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return await some_core_function(db, user, payload)
```

**Exit criteria:** Controllers are mostly Depends + one core call; business logic lives in `core/`.

---

### Phase 7 — Decorator adoption (monitoring)

| # | Task | Notes |
|---|------|-------|
| 7.1 | Apply `@route_errors` to controller endpoints that currently wrap `except Exception → HTTPException(500)` | Start with `quick_scan`, `adobe_aep`, then autotag/base |
| 7.2 | Keep `@instrument` / `@log_call` on orchestrator public methods | Already used on audit/heal/deploy/rollback/validate |
| 7.3 | Optionally add `@log_errors` in monitoring that records structured logs then re-raises | Removes inline `logger.error` spam |
| 7.4 | Count remaining bare `except Exception` in controllers | Track to near-zero for endpoint bodies |

**Exit criteria:** Endpoint-level try/except mostly removed; decorators own cross-cutting error translation.

---

### Phase 8 — Util hygiene

| # | Task | Notes |
|---|------|-------|
| 8.1 | Move algorithmic `util/audit_pipeline.py` → `core/audit/pipeline/` (if not already duplicated) | Leave re-export in util only if tests need it temporarily |
| 8.2 | Remove core re-export shims once callers use `util.*` directly | `core/quick_scan/url_utils.py`, `core/.../xdm_utils.py`, probe `link_utils` / `inventory_utils` |
| 8.3 | Delete orphan `util/__pycache__/module_mirror.cpython-*.pyc` | Ghost from deleted `module_mirror` |

**Exit criteria:** `util/` = pure helpers; no algorithm runners; no ghost pyc.

---

### Phase 9 — Final cleanup & gates

| # | Task | Notes |
|---|------|-------|
| 9.1 | Full `__pycache__` wipe again | |
| 9.2 | Import gates (must all be zero) — see §7 | |
| 9.3 | Full pytest suite | |
| 9.4 | Manual smoke: login → project → quick scan → audit → heal (if creds) | |
| 9.5 | Mark tracking MD all `Done`; archive this plan status to Complete | |

---

## 6. Per-move procedure (mandatory)

For **every** file move:

1. **Discover** — Grep old import patterns; list callers + tests.
2. **Create** target package + `__init__.py` if missing.
3. **`git mv`** (preserve history).
4. **Fix imports inside** moved file only (no logic edits in move-only stories).
5. **Optional one-release shim** at old path that re-exports (then delete in same or next phase once callers updated).
6. **Update callers + tests**.
7. **Verify** — `python -c "from main import app"` + scoped pytest.
8. **Delete** old file/shim when grep = 0.
9. **Update tracking table** row → `Done` with date.

Never leave a broken half-state across phases without a shim or updated callers.

---

## 7. Rigorous verification gates

Run after every phase (from `backend/`):

### 7.1 Import gates (must be empty / expected-only)

```text
# Forbidden packages
pattern: from services\.|import services\.|from routers\.|import routers\.
pattern: from tools\.|import tools\.
pattern: from scripts\.|import scripts\.

# Root shims (zero after Phase 2)
pattern: from database import|import database
pattern: from env_defaults import|import env_defaults
pattern: from run_migration import|import run_migration

# After Phase 3 (exceptions relocated)
pattern: from middleware\.exceptions|from middleware\.exception_handlers
# (decorators: adjust when moved)

# Controllers must not grow new BaseModel definitions (spot-check)
pattern: ^class \w+\(.*BaseModel  in controllers/
```

### 7.2 App boot

```bash
python -c "from main import app; print('OK', len(app.routes))"
```

### 7.3 Pytest (minimum per phase)

| Phase | Minimum tests |
|-------|----------------|
| 0–1 | `test_main.py` (import/smoke) |
| 2 | `test_database.py`, a few controller integration tests |
| 3 | `test_exception_handlers.py`, `test_instrument_decorator.py` |
| 4–5 | `test_app.py`, `test_app_enhanced.py`, adobe/aep route tests |
| 6–7 | `test_routers_comprehensive.py`, `test_integration_comprehensive.py`, autotag/deploy/quick_scan suites |
| 9 | Full `pytest tests/ -q --tb=short` |

### 7.4 Structure gate

```text
Allowed top-level dirs: controllers, core, db, models, monitoring, middleware, util, tests, logs
Allowed root py: main.py, __init__.py  (+ temporary app.py only if still thinning)
Forbidden dirs: services, routers, tools, scripts
```

---

## 8. Risk register

| Risk | Impact | Mitigation |
|------|--------|------------|
| Mass `database` → `db.engine` miss | ImportError at runtime | Automated rewrite + grep gate + full test |
| Thinning fat controllers breaks routes | API regressions | Move-only first; same function signatures; keep response shapes |
| Dual FastAPI (`main` + `app`) mount break | `/adobe` 404 | Preserve mount path until routes migrated; then single app |
| Deleting scripts operators still use | Lost CLIs | Optional move to `devtools/` before delete |
| Exception move breaks imports | 500s / unhandled | Temporary middleware re-export shim one PR |
| `__pycache__` stale modules | Phantom imports | Wipe caches between phases |

---

## 9. Out of scope (do not mix into this reorg)

- Changing REST contracts, status codes, or JSON shapes
- New DB schema migrations (unless a move forces a path-only update)
- Algorithm rewrites / heal correctness fixes
- Frontend changes
- Renaming public class names (unless required for package clarity in a later refactor step)

---

## 10. Suggested PR / commit slicing

| PR | Contents |
|----|----------|
| PR-A | Phase 0–1: cache wipe + delete scripts/tools (+ optional manual CLI moves) |
| PR-B | Phase 2: `database` / `env_defaults` / `run_migration` elimination |
| PR-C | Phase 3: monitoring exceptions + decorators |
| PR-D | Phase 4–5: models + `app.py` decomposition |
| PR-E+ | Phase 6–7: one controller family per PR (autotag, then base, then mapping) |
| PR-Z | Phase 8–9: util hygiene + final gates |

---

## 11. Execution kickoff prompt (for Cursor Agent)

Copy when ready to execute:

```text
Execute Phase N from docs/newdocs/Backend-Folder-Reorg-Execution-Plan.md.
Follow the per-move procedure. Update every row in
docs/newdocs/Backend-Folder-Reorg-Tracking.md as you go.
Do not change API contracts. After the phase, run the §7 verification gates
and paste results. Stop at phase boundary.
```
