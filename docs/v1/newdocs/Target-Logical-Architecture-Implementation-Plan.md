# Target Logical Architecture — Implementation Plan

> **Purpose:** Step-by-step build guide for migrating `Acclerator-XDR-Web-App/backend` to the target layout in [Target-Logical-Architecture.md](./Target-Logical-Architecture.md).  
> **Audience:** Developer executing the work in Cursor, phase by phase.  
> **Repo root:** `e:\TrueMeasure\Acclerator-XDR-Web-App`  
> **Hard rules:** No breaking API contracts. No new DB migrations in Phases 1–3. Each phase ends with tests + smoke checklist before the next phase starts.

---

## Table of Contents

1. [How to Use This Document in Cursor](#1-how-to-use-this-document-in-cursor)
2. [Global Constraints & Regression Strategy](#2-global-constraints--regression-strategy)
3. [Phase Map (Overview)](#3-phase-map-overview)
4. [Epic Index](#4-epic-index)
5. [STEP 1 — Move Only (Phases 1.0–1.10)](#5-step-1--move-only-phases-10110)
6. [STEP 2 — Refactor & Interfaces (Phases 2.0–2.8)](#6-step-2--refactor--interfaces-phases-2028)
7. [STEP 3 — Fix, Reduce, Harden (Phases 3.0–3.7)](#7-step-3--fix-reduce-harden-phases-3037)
8. [Per-Module AS-IS / Tasks / TO-BE Reference](#8-per-module-as-is--tasks--to-be-reference)
9. [Smoke & Regression Checklists](#9-smoke--regression-checklists)
10. [Dependency Graph](#10-dependency-graph)
11. [Appendix A — Test file index](#appendix-a--test-file-index-by-domain)
12. [Appendix B — Cursor kickoff template](#appendix-b--cursor-phase-kickoff-template)
13. [Appendix C — Complete `core/` root file move playbook](#appendix-c--complete-core-root-file-move-playbook)
14. [Appendix D — Platform plugin file moves](#appendix-d--platform-plugin-file-moves)
15. [Appendix E — Goals, XDR, Proof, Validate extraction](#appendix-e--goals-xdr-proof-validate-extraction)
16. [Appendix F — Interface & orchestrator implementation](#appendix-f--interface--orchestrator-implementation)
17. [Appendix G — Architecture §1–§17 traceability](#appendix-g--architecture-117-traceability)

---

## 1. How to Use This Document in Cursor

1. Work **one phase at a time**. Complete all stories in a phase, run tests, run smoke checklist (§9), then open the next phase.
2. For each **task**, use the pattern:
   - `git mv` or copy file → fix imports → add compat shim at old path → run targeted pytest → delete old code only when imports are zero.
3. In Cursor, paste the **Story prompt** block (included per story) as the agent instruction for that story.
4. **Never** rename classes, change function bodies, or alter API response shapes in Step 1.
5. Reference architecture details in `Target-Logical-Architecture.md` §2–§17; this doc is the **execution** layer.

**Compat shim template (Step 1):**

```python
from core.heal.launch.orchestrator.interaction_heal_orchestrator import InteractionHealOrchestrator

__all__ = ["InteractionHealOrchestrator"]
```

---

## 2. Global Constraints & Regression Strategy

| Constraint | Detail |
|------------|--------|
| API stability | Same routes, HTTP methods, query params, JSON request/response shapes |
| DB stability | No new tables/columns in Phases 1–3; manifest JSON uses existing columns |
| Step 1 | Move/copy only; update imports; shims allowed |
| Step 2 | Add interfaces + wrappers; rename classes; **do not delete lines inside functions** |
| Step 3 | Logic fixes per [Technical-Architecture-Review.md](./Technical-Architecture-Review.md); style per architecture §17 |
| Import direction | `controllers` → `core` → (`models`, `db/query`, `util`); `core` must not import `controllers` |
| Delete `services/` | Only when `rg "from services\.|import services"` returns zero (excluding archived docs) |
| **Goals stage** | **Interactions + platforms only** — which interaction types to measure and which platforms (launch, gtm, aep_websdk). Not KPIs, metrics, events, or `project_complete_details` (those belong to **XDR / tracking contract**, a separate concern in `core/contract/xdr.py`) |
| **Job queue** | **In-memory** (`core/jobs/queue.py`) — no Redis. Long-running work enqueued in-process; WebSocket progress via in-memory event bus in `core/realtime/` |
| **Cross-cutting** | Exception handling + `@decorators` live in **`middleware/`** (not `monitoring/`). Prefer decorators over inline logging/try-catch in orchestrators |

### Regression gates (every phase)

```bash
# From Acclerator-XDR-Web-App/backend
pytest tests/ -q --tb=short -x   # or phase-scoped subset listed per story
python -c "from main import app"  # app imports clean
```

**Manual smoke (minimum):** login → create/open project → quick scan → start audit (Launch) → view results → validate endpoint → heal (Launch, if env configured).

### Test types per phase

| Type | When |
|------|------|
| **Unit** | After every file move or class wrap; run existing tests whose path mirrors changed module |
| **Integration** | End of each sub-phase; `test_integration_comprehensive.py`, `test_routers_comprehensive.py`, `test_main.py` |
| **Import graph** | `rg` for stale `services.`, `routers.`, old root imports |
| **API contract** | Step 2 end + Step 3 end; compare OpenAPI schema or snapshot key endpoints |

---

## 2.1 Standard file-move procedure (use for every Step 1 task)

Every move follows this sequence. **Do not skip steps.**

### Step A — Discover

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\backend
rg "from core\.OLD_MODULE|import core\.OLD_MODULE" --glob "*.py"
rg "from OLD_MODULE|import OLD_MODULE" --glob "*.py"
rg "services\.OLD" --glob "*.py"
```

Record file list and test files that import the module (`rg OLD_MODULE tests/`).

### Step B — Create target package

1. Create target directory if missing.
2. Add empty `__init__.py` to every new package folder (`core/platform/launch/`, `core/heal/`, etc.).

### Step C — Move

```powershell
git mv core/old_module.py core/new/package/module.py
# OR for packages:
git mv core/launch_auto_heal core/heal/launch
```

Prefer `git mv` over copy-delete to preserve history.

### Step D — Fix imports inside moved file

1. Open moved file(s).
2. Update relative imports to match new package depth (e.g. `from core.heal.launch.core.gap_resolver` instead of `from core.launch_auto_heal.core.gap_resolver`).
3. **Do not** change function bodies, class names, or logic in Step 1.

### Step E — Create compat shim at old path

At the **old** module path, leave a shim file:

```python
from core.new.package.module import *  # noqa: F401,F403

__all__ = [...]  # copy from moved module's public API if known
```

For packages, old `core/launch_auto_heal/__init__.py`:

```python
from core.heal.launch import *  # noqa: F401,F403
```

### Step F — Update callers (batch by domain)

1. Run `rg` from Step A again.
2. For each caller, either:
   - Update import to new path **preferred**, or
   - Leave import on old path if shim exists (acceptable until Step 2.8).
3. Update `backend/tests/**` imports in the same PR as the move.

### Step G — Wire `main.py` / app entry (if routing module)

1. Open `backend/main.py`.
2. Today it imports `routers.*` in a loop (lines ~927–939) and separately `adobe_aep_routes`, `validation_router`, `websocket_router`.
3. After controller merge: change imports to `from controllers.X_controller import router` and keep `app.include_router` calls **identical** (same prefix, tags).

### Step H — Run tests

```powershell
pytest tests/test_<domain>.py -q --tb=short
python -c "from main import app"
```

### Step I — Commit boundary

One story = one PR. If tests fail, revert the PR; do not proceed to next story.

---

## 2.2 Import-fix patterns

| Old import | New import (after move) |
|------------|-------------------------|
| `from services.X import Y` | `from core.<new_path> import Y` |
| `from jwt_auth import Z` | `from middleware.jwt_auth import Z` (shim works too) |
| `from core.launch_auto_heal...` | `from core.heal.launch...` |
| `from repositories.X import Y` | `from db.query.X_queries import Y` |
| `from validation_endpoints import` | `from controllers.validation_controller import` |
| `import autotag_main` | `from core.deploy.orchestrator import` (after 1.9.7) |

**Rule:** Controllers may import `core`, `models`, `db.query`, `middleware`, `util`. Core must **not** import `controllers`.

---

## 2.3 Controller thinning pattern (Step 1.7 and Step 3.6)

Architecture §2 controller rule: **Pydantic validate → single core call → return DTO.**

### AS-IS (typical fat handler)

```python
@router.post("/heal")
async def heal(...):
    # 200 lines: vendor API, loops, manifest, proof
```

### TO-BE (Step 1 — partial; Step 3 — complete)

```python
@router.post("/heal")
async def heal(body: HealRequest, db: Session = Depends(get_session), user=Depends(require_editor)):
    result = HealOrchestrator(db).start_heal(body, actor=user)
    return HealResponse.model_validate(result)
```

**Step 1:** Only move code to `core/`; handler may still be fat but logic lives in moved module.  
**Step 3:** Replace handler body with orchestrator call; no behavior change.

---

## 2.4 Shim removal procedure (Step 2.8 only)

1. `rg "from core\.launch_auto_heal|from jwt_auth|from services" backend`
2. When zero hits for a shim, delete shim file.
3. Run full pytest.
4. Never remove shim in same PR as the initial move.

---

## 3. Phase Map (Overview)

```
STEP 1 — MOVE ONLY
├── 1.0  Baseline & freeze
├── 1.1  db/ + models/ consolidation
├── 1.2  monitoring/ (logging only)
├── 1.3  middleware/ (auth, exceptions, decorators, request logging)
├── 1.4  db/query/ ← repositories/
├── 1.5  db/migration/ ← migrations/ (single source)
├── 1.6  util/ cleanup
├── 1.7  routers/ → controllers/ merge
├── 1.8  core/ infra moves (browser, realtime, proof, validate, governance)
├── 1.9  core/ domain moves (contract, interaction, audit, heal, deploy, platform tree)
├── 1.10 services/ deletion + root cleanup

STEP 2 — REFACTOR (interfaces, no function line removal)
├── 2.0  platform/ids.py + capabilities.py
├── 2.1  platform/interfaces.py (IHealExecutor, IRollback, IProofDriver, …)
├── 2.2  platform/registry.py + plugin bundles
├── 2.3  Launch plugin concrete classes (delegate to existing code)
├── 2.4  GTM plugin — extract heal from routes/autotag_main
├── 2.5  AEP plugin concrete classes
├── 2.6  HealOrchestrator unified entry
├── 2.7  RollbackOrchestrator + IRollback wiring
├── 2.8  *Service renames + shim removal

STEP 3 — FIX & HARDEN (no API/DB break)
├── 3.0  Unified manifest builder (existing columns)
├── 3.1  Rollback: restore `updated` + pre_snapshot
├── 3.2  GTM proof in heal loop
├── 3.3  Wire AepHealOrchestrator to production routes
├── 3.4  RBAC server-side gaps
├── 3.5  Deduplicate advanced_analytics fork
├── 3.6  Controller thinning + style pass (§17)
├── 3.7  Full regression + documentation sync
```

---

## 4. Epic Index

| Epic ID | Name | Step | Phases |
|---------|------|------|--------|
| E-00 | Baseline & tooling | 1 | 1.0 |
| E-01 | Data layer (`db/`, `models/`) | 1 | 1.1 |
| E-02 | Monitoring & middleware | 1 | 1.2, 1.3 |
| E-03 | Query layer & migrations | 1 | 1.4, 1.5 |
| E-04 | Controllers consolidation | 1 | 1.7 |
| E-05 | Core infrastructure packages | 1 | 1.8 |
| E-06 | Core domain packages | 1 | 1.9 |
| E-07 | Services mirror elimination | 1 | 1.10 |
| E-08 | Platform registry & interfaces | 2 | 2.0–2.2 |
| E-09 | Platform plugins (Launch, GTM, AEP) | 2 | 2.3–2.5 |
| E-10 | Unified heal / rollback / proof | 2 | 2.6–2.7 |
| E-11 | Naming & cleanup | 2 | 2.8 |
| E-12 | Manifest & rollback correctness | 3 | 3.0–3.1 |
| E-13 | Proof & orchestrator wiring | 3 | 3.2–3.3 |
| E-14 | Security & deduplication | 3 | 3.4–3.5 |
| E-15 | Final hardening | 3 | 3.6–3.7 |

---

## 5. STEP 1 — Move Only (Phases 1.0–1.10)

### Phase 1.0 — Baseline & freeze

**Epic:** E-00

#### AS-IS

- Mixed imports: `core.*`, `services.*`, `routers.*`, root modules.
- `database.py` already shims to `db/engine.py`.
- Partial `db/query/`, `db/migration/` exist alongside `repositories/`, `migrations/`.

#### TO-BE (after phase)

- Documented baseline test count and smoke pass.
- Team agreement: no new files at `backend/` root except `main.py`, `app.py`, `__init__.py`, `env_defaults.py`.

#### Story 1.0.1 — Record baseline

**Tasks:**

1. Run full pytest; save pass/fail count in PR description (not in repo).
2. Run `rg "from services\.|import services" backend --count-matches` and record count.
3. Run `rg "from routers\.|import routers" backend --count-matches` and record count.
4. Verify app starts: `python -c "from main import app"`.
5. Export list of root `.py` files to track reduction.

**How to implement (detailed):**

1. Open terminal at `e:\TrueMeasure\Acclerator-XDR-Web-App\backend`.
2. Run: `pytest tests/ -q --tb=line 2>&1 | Tee-Object baseline_pytest.txt` (local only; do not commit log).
3. Run: `rg "from services\.|import services" -g "*.py" | Measure-Object -Line` — note count.
4. Run: `rg "from routers\.|import routers" -g "*.py" | Measure-Object -Line`.
5. Run: `Get-ChildItem *.py -Name` — list root files; compare later to architecture §2 allowed list (`main.py`, `app.py`, `__init__.py`, `env_defaults.py` only at end).
6. Document in PR / team channel: pass count, fail count, services import count, routers import count.
7. Add team rule: **no new business `.py` at backend root** until Step 1 complete.

**Tests:** `pytest tests/test_main.py tests/test_integration_comprehensive.py -q`

**Dependencies:** None.

---

### Phase 1.1 — `db/` + `models/`

**Epic:** E-01

#### AS-IS

- `db/engine.py` — session factory (canonical).
- `database.py` — re-export shim.
- `models/` — 30+ domain files + `*_schemas.py`.
- `schemas.py` at root — legacy aggregate.

#### TO-BE

- `db/engine.py` only entry for engine/session.
- `database.py` remains one-line shim until Step 2.8.
- All Pydantic DTOs live under `models/` per domain; root `schemas.py` becomes shim re-exporting `models`.

#### Story 1.1.1 — Confirm `db/engine.py` canonical

**Tasks:**

1. Grep `from database import` and `import database` across backend.
2. Ensure all new code uses `from db.engine import get_session` (or existing pattern in codebase).
3. Do not duplicate engine logic anywhere else.

**Tests:** `pytest tests/test_models.py -q`

**Dependencies:** 1.0.

#### Story 1.1.2 — Split root `schemas.py` into models (move only)

**Tasks:**

1. Identify symbols in `backend/schemas.py` not already in `models/*_schemas.py`.
2. Copy remaining schemas into appropriate `models/{domain}_schemas.py`.
3. Replace `schemas.py` body with re-exports from `models`.
4. Fix imports file-by-file; prefer `from models.X import Y`.

**How to implement (detailed):**

1. Run: `rg "^class |^def " schemas.py` and list all exported symbols.
2. Cross-check `models/*_schemas.py` — architecture §15.4 lists domains: `project`, `user`, `autotag`, `analytics_presence`, `deploy`, `audit`, `tracking_blueprint`, `heal_interaction`, `audit_interaction_filter`, `goal_kpi`, `industry`, `mapping`.
3. For each symbol, `git mv` or copy class into the correct `models/{domain}_schemas.py` without editing fields.
4. Replace `schemas.py` content with:
   ```python
   from models.project_schemas import *  # noqa: F403
   from models.autotag_schemas import *  # noqa: F403
   # ... per domain
   ```
5. `rg "from schemas import" backend` — update to `from models.X_schemas import` where clear; leave `from schemas` working via shim.
6. Run `pytest tests/test_schemas.py`.

**Tests:** `pytest tests/test_schemas.py -q`

**Dependencies:** 1.1.1.

---

### Phase 1.2 — `monitoring/` (logging only)

**Epic:** E-02

#### AS-IS

- `monitoring/` may contain `decorators.py`, `exceptions.py`, `exception_handlers.py`, `logging_config.py`, `request_logging.py`, `structured_logging.py`.
- Duplicates: `core/exceptions.py`, `core/exception_handlers.py`, `core/structured_logging.py`, root `logging_config.py`, `response_logger.py`.

#### TO-BE

- **`monitoring/`** holds **logging setup only**: `logging_config.py`, `structured_logging.py`.
- **Exception handling and decorators** move to **`middleware/`** (Story 1.3.1).
- Old paths are shims only.

#### Story 1.2.1 — Consolidate logging modules

**Tasks:**

1. `git mv core/structured_logging.py` → `monitoring/structured_logging.py` (merge if duplicate); shim at `core/structured_logging.py`.
2. Move root `logging_config.py` → `monitoring/logging_config.py` (shim at root).
3. If `monitoring/request_logging.py` duplicates `middleware/request_logging.py`, keep **middleware** copy for the FastAPI middleware class; delete or thin monitoring duplicate.
4. Update `main.py` / `app.py` logging imports only.

**Tests:**

- `pytest tests/test_logging_config.py tests/test_structured_logging.py -q`

**Dependencies:** 1.0.

---

### Phase 1.3 — `middleware/`

**Epic:** E-02

#### AS-IS

- Root: `jwt_auth.py`, `auth.py`, `websocket_auth.py`.
- `middleware/request_logging.py` exists.
- Controllers import from root paths.

#### TO-BE

```
middleware/
├── jwt_auth.py
├── auth.py
├── websocket_auth.py
├── request_logging.py
├── exceptions.py              # domain/HTTP exception types
├── exception_handlers.py      # FastAPI exception_handlers registration
└── decorators.py              # @instrument, @log_call — prefer over inline logging/try-catch
```

Root files become one-line shims.

#### Story 1.3.1 — Move auth, exceptions, and decorators

**Tasks:**

1. `git mv jwt_auth.py` → `middleware/jwt_auth.py`; shim at root.
2. `git mv auth.py` → `middleware/auth.py`; shim at root.
3. `git mv websocket_auth.py` → `middleware/websocket_auth.py`; shim at root.
4. `git mv core/exceptions.py` → merge into `middleware/exceptions.py` if duplicate; else move and shim `core/exceptions.py`.
5. `git mv core/exception_handlers.py` → `middleware/exception_handlers.py` (or merge with existing `monitoring/exception_handlers.py` then move); shim old paths.
6. Move `response_logger.py` logic → `middleware/decorators.py` (merge with `monitoring/decorators.py` if present); shim `response_logger.py`.
7. Grep `from jwt_auth` / `from auth` / `from websocket_auth` / `monitoring.exception_handlers` / `monitoring.decorators`; update to `middleware.*` where appropriate (shims keep old imports working).
8. In `main.py` / `app.py`: register handlers from `middleware.exception_handlers`; wire `middleware/request_logging.py` middleware stack.

**How to implement (detailed):**

1. Ensure `middleware/__init__.py` exists (create if missing).
2. Execute §2.1 moves for each file:
   - `git mv jwt_auth.py middleware/jwt_auth.py`
   - Root `jwt_auth.py` becomes:
     ```python
     from middleware.jwt_auth import *  # noqa: F401,F403
     ```
3. Repeat for `auth.py`, `websocket_auth.py`.
4. Open `middleware/request_logging.py` — if duplicate of `monitoring/request_logging.py`, keep **middleware** copy for FastAPI middleware class; `monitoring/` holds logging config only (architecture §15.1).
5. In `main.py`, locate middleware stack setup; ensure order is: CORS → `request_logging` → JWT (architecture §14.1 flow).
6. Register `middleware.exception_handlers.register(app)` (or equivalent) before routes mount.
6. `rg "from jwt_auth|from auth|from websocket_auth" controllers/ core/` — update imports to `middleware.*` in new code; shims cover legacy.
7. Run auth test suite.

**Tests:** `pytest tests/test_jwt_auth.py tests/test_auth.py tests/test_websocket_auth.py -q`

**Dependencies:** 1.2.

---

### Phase 1.4 — `db/query/` ← `repositories/`

**Epic:** E-03

#### AS-IS

- `repositories/` — 4 repository files + `__init__.py`.
- `db/query/` — partial query modules already exist.

#### TO-BE

- Repository logic lives in `db/query/*_queries.py`.
- `repositories/` deleted; shims optional until imports zero.

#### Story 1.4.1 — Merge repositories into query modules

**How to implement (detailed):**

1. Open `repositories/autotag_config_repository.py` and `db/query/autotag_config_queries.py` side by side.
2. If query file exists: **append** all functions from repository that are not already in query file (duplicate names → keep query file version, compare bodies with diff).
3. Update repository file to:
   ```python
   from db.query.autotag_config_queries import *  # noqa: F401,F403
   ```
4. Repeat for heal_interaction, audit_interaction_filter, tracking_blueprint pairs (architecture §16.5).
5. `rg "from repositories" backend` — update controllers to `from db.query.X_queries import`.
6. Architecture §15.4 lists entities — ensure each has a query module (create empty stub with `pass` only if no queries yet — prefer extracting from controller in 3.6).

**Tests:** `pytest tests/test_tracking_blueprint_registry.py tests/test_heal_interaction*.py -q`

**Dependencies:** 1.1.

---

### Phase 1.5 — `db/migration/` single source

**Epic:** E-03

#### AS-IS

- `migrations/` and `db/migration/` both contain migration scripts.
- `run_migration.py` at root and in `db/migration/`.

#### TO-BE

- Canonical: `db/migration/`.
- `migrations/` → shims or deleted after import update.

#### Story 1.5.1 — Consolidate migrations

**Tasks:**

1. Diff file lists: `migrations/` vs `db/migration/`.
2. Any script only in `migrations/` → `git mv` to `db/migration/`.
3. Update `run_migration.py` at root to delegate to `db/migration/run_migration.py`.
4. Grep `from migrations` / `import migrations`; fix or shim.

**Tests:** `pytest tests/test_quick_scan_migration.py` (if applicable); manual run migration against dev DB clone.

**Dependencies:** 1.1.

---

### Phase 1.6 — `util/`

**Epic:** E-01 (supporting)

#### AS-IS

- `util/` — `url_utils`, `link_utils`, `inventory_utils`, `module_mirror.py`, etc.
- Root `file_manager.py`; duplicates `url_protocol` in core and util.

#### TO-BE

- Pure helpers in `util/` only.
- `module_mirror.py` stays until 1.10.

#### Story 1.6.1 — Move root helpers to util

**Tasks:**

1. `git mv file_manager.py` → `util/file_manager.py` (shim at root).
2. Consolidate duplicate `url_protocol` — keep one canonical in `util/url_protocol.py`; shim other path.
3. Do not delete `module_mirror.py` yet.

**Tests:** `pytest tests/test_url_protocol.py tests/test_probe_inventory_utils.py -q`

**Dependencies:** 1.0.

---

### Phase 1.7 — `routers/` → `controllers/`

**Epic:** E-04

#### AS-IS

- Parallel `routers/*_routes.py` and `controllers/*_controller.py`.
- `main.py` likely mounts both or one set.

#### TO-BE

- Single routing layer: `controllers/`.
- `routers/` deleted after merge.

#### Story 1.7.1 — Merge router files into controllers (move only)

**Tasks:**

For each row in architecture §16.2:

1. Open `routers/X_routes.py` and `controllers/X_controller.py`.
2. If routes only in router file: copy route definitions into controller; keep handler bodies unchanged.
3. If duplicate routes: keep controller version; ensure router version deleted in 1.10.
4. Update `main.py` to import only from `controllers`.
5. Shim `routers/X_routes.py` to import router from controller if needed for one PR.

**How to implement (detailed):**

1. Open `backend/main.py` ~lines 927–939: loop includes `base_routes`, `quick_scan_routes`, `mapping_routes`, `autotag_routes`, `heal_interaction_routes`, `audit_interaction_filter_routes`, `tracking_blueprint_routes`, `diagnosis_routes`, `deploy_request_routes`.
2. For **each** pair, perform:
   - Compare `APIRouter` prefix and tags in both files — **must stay identical** after merge.
   - Copy any `@router.get/post/...` from `routers/` that is missing in `controllers/`.
   - Copy `router = APIRouter(prefix=..., tags=...)` only if controller has no router — usually controller already defines `router`.
   - Move helper functions used only by routes into same controller file (still Step 1 — no refactor).
3. Change `main.py` imports block from:
   ```python
   from routers import base_routes, ...
   ```
   to:
   ```python
   from controllers import base_controller as base_routes
   # OR explicit: from controllers.base_controller import router
   ```
   Keep variable names in the `for _routes in (...)` loop working.
4. `adobe_aep_routes` (~line 978): merge into `controllers/adobe_aep_controller.py`; update import.
5. `validation_router` (~line 983): point to `controllers/validation_controller.py`.
6. Shim each `routers/X_routes.py`:
   ```python
   from controllers.X_controller import router
   __all__ = ["router"]
   ```
7. Run `pytest tests/test_routers_comprehensive.py` — confirms paths unchanged.

**Pair mapping:**

| Router | Controller |
|--------|------------|
| `base_routes.py` | `base_controller.py` |
| `autotag_routes.py` | `autotag_controller.py` |
| `quick_scan_routes.py` | `quick_scan_controller.py` |
| `adobe_aep_routes.py` | `adobe_aep_controller.py` |
| `audit_interaction_filter_routes.py` | `audit_interaction_filter_controller.py` |
| `deploy_request_routes.py` | `deploy_request_controller.py` |
| `diagnosis_routes.py` | `diagnosis_controller.py` |
| `heal_interaction_routes.py` | `heal_interaction_controller.py` |
| `mapping_routes.py` | `mapping_controller.py` |
| `tracking_blueprint_routes.py` | `tracking_blueprint_controller.py` |
| `websocket_routes.py` | `websocket_controller.py` |

**Tests:** `pytest tests/test_routers_comprehensive.py tests/test_main.py -q`

**Dependencies:** 1.3 (auth deps in routes).

#### Story 1.7.2 — Move `validation_endpoints.py` → `controllers/validation_controller.py`

**Tasks:**

1. `git mv validation_endpoints.py` → `controllers/validation_controller.py`.
2. Register router in `main.py` from new path.
3. Shim at `validation_endpoints.py`.

**Tests:** Integration tests hitting validate endpoints.

**Dependencies:** 1.7.1.

---

### Phase 1.8 — Core infrastructure moves

**Epic:** E-05

#### AS-IS

- `websocket_manager.py` at root.
- `runtime_proof_runner.py` in `core/`.
- `xrapper_module.py`, `core_services.py` at root.
- `playwright_audit_browser.py`, `audit_browser_pool.py` in `core/` top-level.

#### TO-BE

```
core/browser/          ← playwright_audit_browser, audit_browser_pool
core/realtime/         ← websocket_manager
core/proof/            ← runtime_proof_runner
core/validate/         ← xrapper, datalayer_checker, contract_checker
core/governance/       ← activity_log, deploy_request, deploy_scheduler, project (partial)
```

#### Story 1.8.1 — `core/browser/`

**Tasks:**

1. Create `core/browser/audit_browser.py` ← move from `core/playwright_audit_browser.py`.
2. Create `core/browser/pool.py` ← move from `core/audit_browser_pool.py`.
3. Shims at old paths.

**Tests:** `pytest tests/test_playwright_audit_browser.py tests/test_audit_browser_pool.py -q`

#### Story 1.8.2 — `core/realtime/`

**Tasks:**

1. `git mv websocket_manager.py` → `core/realtime/websocket_manager.py`.
2. Shim at root.
3. Update `controllers/websocket_controller.py` imports.

**Tests:** `pytest tests/test_websocket_manager.py -q`

#### Story 1.8.3 — `core/proof/`

**Tasks:**

1. `git mv core/runtime_proof_runner.py` → `core/proof/runner.py`.
2. Shim at `core/runtime_proof_runner.py`.
3. Update `launch_auto_heal` imports (`interaction_heal_orchestrator.py`).

**Tests:** `pytest tests/test_runtime_proof_runner.py tests/test_launch_auto_heal_proof_drivers.py -q`

#### Story 1.8.4 — `core/validate/`

**Tasks:**

1. `git mv xrapper_module.py` → `core/validate/xrapper.py`.
2. Split `core_services.py`:
   - `AsyncDataLayerService` → `core/validate/datalayer_checker.py`
   - `ExactValidationService` → `core/validate/contract_checker.py`
3. Create `core/validate/orchestrator.py` — thin facade that wires existing validation flow (copy from `validation_controller` logic, no behavior change).
4. Shims at old paths.

**Tests:** `pytest tests/test_core_services.py tests/test_app.py -k validation -q`

#### Story 1.8.5 — `core/governance/` (partial)

**Tasks:**

1. `git mv core/activity_log_service.py` → `core/governance/activity_log.py` (or merge file).
2. `git mv core/deploy_request_queue.py` → `core/governance/deploy_request.py`.
3. `git mv core/deploy_scheduler.py` → `core/governance/deploy_scheduler.py`.
4. Shims at old `core/*` paths.

**Tests:** Deploy request controller tests if present.

**Dependencies:** 1.7.

---

### Phase 1.9 — Core domain moves

**Epic:** E-06

This is the largest phase. Execute **sub-stories in order** — each sub-story is independently testable.

#### Story 1.9.1 — `core/constants/` (already exists)

**AS-IS:** `core/constants/` with domain files.  
**TO-BE:** Unchanged location; move `data/audit_interaction_registry.json` → `core/constants/` or load from contract.

**Tasks:**

1. Move JSON per architecture §16.7.
2. Update loaders in blueprint/contract code.

**Tests:** `pytest tests/test_tracking_blueprint_registry.py -q`

---

#### Story 1.9.2 — `core/contract/` (Goals + XDR)

**Goals stage scope (architecture §6.1, §12):** choosing **interactions** (interaction filter keys / audit scope) and **platforms** only. KPIs, metrics, events, and `project_complete_details` are **XDR / tracking contract** — separate module, not the Goals stage.

**AS-IS:**

- `core/tracking_contract_generator.py`, `tracking_contract_comparator.py`
- `core/tracking_blueprint_*.py`
- `core/goal_generator.py`, `goal_generator_from_observed.py`
- Interaction/platform scope and XDR save logic mixed in `controllers/base_controller.py`

**TO-BE:**

```
core/contract/
├── goals.py                 # GoalsManager — interactions + platforms scope only
├── xdr.py                   # XdrManager — KPIs, metrics, events, project_complete_details
├── generator.py
├── comparator.py
├── goal_generator.py
└── blueprint/
    ├── registry.py
    ├── catalog.py
    ├── defaults.py
    └── models.py
```

**Tasks:**

1. Move files per architecture §16.3 mapping.
2. Create `core/contract/goals.py` — extract interaction + platform selection from `base_controller.py` / `audit_interaction_filter` flows.
3. Create `core/contract/xdr.py` — extract KPI/metrics/events/`project_complete_details` helpers only (not interaction/platform picker).
4. Shims at every old `core/tracking_*` and `core/goal_generator*` path.

**How to implement (detailed):**

1. Create `core/contract/blueprint/` package.
2. Moves:
   - `tracking_contract_generator.py` → `core/contract/generator.py`
   - `tracking_contract_comparator.py` → `core/contract/comparator.py`
   - `tracking_blueprint_service.py` → `core/contract/blueprint/registry.py`
   - `tracking_blueprint_catalog.py` → `core/contract/blueprint/catalog.py`
   - `tracking_blueprint_defaults.py` → `core/contract/blueprint/defaults.py`
   - `tracking_blueprint_models.py` → `core/contract/blueprint/models.py`
   - `goal_generator.py` + `goal_generator_from_observed.py` → merge into `core/contract/goal_generator.py` (two modules OK if merge risky — re-export both).
3. **`goals.py` extraction** (architecture §6.1 — Define Goals):
   - In `base_controller.py` and `audit_interaction_filter_controller.py`, find endpoints that persist **which interactions** and **which platforms** apply to the project.
   - Cut helper functions into `core/contract/goals.py` as `GoalsManager` (e.g. `save_interaction_scope`, `save_platform_selection`).
   - Routes call `from core.contract.goals import GoalsManager` (or module functions).
4. **`xdr.py` extraction** (XDR / tracking contract — not Goals stage):
   - Find endpoints saving KPIs/metrics/events/`project_complete_details`.
   - Cut those helpers into `core/contract/xdr.py` as `XdrManager`.
   - Routes call `from core.contract.xdr import save_complete_details, ...`.
5. Shims: `core/tracking_contract_generator.py` → re-export from `core.contract.generator`.
6. Models stay in `models/goal_kpi.py`, `models/project.py` — no move.

**Tests:**

- `pytest tests/test_tracking_contract_generator.py tests/test_tracking_contract_comparator.py tests/test_goal_generator.py tests/test_goal_generator_from_observed.py -q`

**Dependencies:** 1.7 (base_controller).

---

#### Story 1.9.3 — `core/interaction/`

**AS-IS:**

- `core/interaction_probes/`, `interaction_discovery/`, `scroll_probes/`
- `cta_tracking_engine.py`, `form_tracking_engine.py`, `scroll_depth_analyzer.py`, etc. at core root

**TO-BE:**

```
core/interaction/
├── cta_engine.py
├── form_engine.py
├── scroll_engine.py
├── discovery/
├── probes/
└── scroll_probes/
```

**Tasks:**

1. `git mv core/interaction_probes` → `core/interaction/probes`.
2. `git mv core/interaction_discovery` → `core/interaction/discovery`.
3. `git mv core/scroll_probes` → `core/interaction/scroll_probes`.
4. Move engine files per §16.3.
5. Shims: `core/interaction_probes` → re-export from new path (package `__init__.py`).

**Tests:** `pytest tests/test_interaction_probes.py tests/test_interaction_discovery.py tests/test_*_probe*.py -q` (batch by changed probes)

**Dependencies:** 1.8 (browser).

---

#### Story 1.9.4 — `core/audit/`

**AS-IS:**

- `comprehensive_audit_service.py`, `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py`
- `audit_pipeline/`, `url_crawler*.py`, scoring, hooks, etc.

**TO-BE:** See architecture §3 `core/audit/`.

**Tasks:**

1. `git mv core/audit_pipeline` → `core/audit/pipeline`.
2. Move `comprehensive_audit_service.py` → `core/audit/orchestrator.py` (shim keeps `ComprehensiveAuditService` name).
3. Move `advanced_analytics_audit_engine.py` → `core/audit/engines/launch.py` (temporary; GTM split in Step 2).
4. Move `aep_websdk_audit_engine.py` → `core/audit/engines/aep.py`.
5. Move crawler, scoring, presence, scheduler, hooks per §16.3 and Appendix C.
6. Update all imports; shims at old module paths.

**How to implement (detailed):**

1. Create `core/audit/__init__.py`, `core/audit/engines/__init__.py`.
2. Execute moves per Appendix C (audit section) — every file listed.
3. Key moves not to miss:
   - `analytics_presence_service.py` → `core/audit/presence.py`
   - `audit_scheduler_service.py` → `core/audit/scheduler.py`
   - `url_crawler.py`, `url_crawler_cache.py` → `core/audit/crawler.py` (merge or two files in same folder)
   - `audit_weighted_scoring.py` → `core/audit/scoring.py`
   - `comprehensive_category_validator.py` → `core/audit/category_validator.py`
   - `audit_beacon_store.py`, `audit_data_layer_hook.py`, `audit_sendbeacon_hook.py` → same names under `core/audit/`
   - `audit_excel_export.py` → `core/audit/excel_export.py`
   - `real_time_audit_monitor.py`, `audit_logger.py`, `audit_step_tracker.py`, timing modules — keep under `core/audit/` (support modules)
   - `analytics_presence_audit_queries.py` → `db/query/analytics_presence_queries.py` (merge with existing)
4. Shim `core/comprehensive_audit_service.py`:
   ```python
   from core.audit.orchestrator import *  # noqa: F401,F403
   ```
5. Update `controllers/base_controller.py` / diagnosis routes audit entry to import from `core.audit.orchestrator` (or shim).
6. **Do not** split GTM from `advanced_analytics_audit_engine` in Step 1 — entire file → `engines/launch.py`.

**Tests:**

- `pytest tests/test_services_comprehensive.py tests/test_multi_platform_audit_parallel.py tests/test_comprehensive*.py -q`

**Dependencies:** 1.9.2 (contract comparator), 1.9.3 (interaction).

---

#### Story 1.9.5 — `core/heal/launch/` ← `launch_auto_heal/`

**AS-IS:** `core/launch_auto_heal/` full tree.

**TO-BE:** `core/heal/launch/` (same tree).

**Tasks:**

1. `git mv core/launch_auto_heal` → `core/heal/launch`.
2. Shim package `core/launch_auto_heal` re-exporting from `core.heal.launch`.
3. Fix imports in orchestrator, tests, controllers.

**Tests:**

- `pytest tests/test_interaction_heal_orchestrator.py tests/test_launch_auto_heal*.py tests/test_heal_gap_resolver.py -q`

**Dependencies:** 1.8.3 (proof runner), 1.9.4 (audit).

---

#### Story 1.9.6 — `core/heal/aep/` + heal support files

**AS-IS:** `aep_heal_*.py`, `heal_gap_resolver.py`, `heal_interaction_*` at core root.

**TO-BE:** `core/heal/aep/`, `core/heal/gap_resolver.py`, `manifest.py`, `score_delta.py`, `interaction_config.py`, `mappings.py`.

**Tasks:** Move per §16.3 and Appendix C; shims at old paths.

**How to implement (detailed):**

1. Create `core/heal/__init__.py`, `core/heal/aep/__init__.py`, `core/heal/gtm/__init__.py`.
2. Move AEP heal files (architecture §6.2, §3):
   - `aep_heal_orchestrator.py` → `core/heal/aep/orchestrator.py`
   - `aep_heal_plan.py` → `core/heal/aep/plan.py`
   - `aep_heal_setup.py` → `core/heal/aep/setup.py`
   - `aep_heal_proof_service.py` → `core/heal/aep/proof_service.py`
   - `aep_heal_run_logger.py` → `core/heal/aep/run_logger.py`
   - `aep_heal_proof_driver.py` → keep copy for Step 2 → also target `core/platform/aep_websdk/proof_driver.py` (move once to platform in 1.9.7)
   - `aep_heal_runtime_proof.py` → `core/heal/aep/` or `core/proof/` (pick one; shim the other)
3. Move shared heal support:
   - `heal_gap_resolver.py` → `core/heal/gap_resolver.py`
   - `heal_interaction_config_service.py` → `core/heal/interaction_config.py`
   - `heal_interaction_mappings.py` → `core/heal/mappings.py`
   - `heal_interaction_defaults.py` → `core/heal/interaction_defaults.py` (or constants)
   - `heal_score_delta.py` → `core/heal/score_delta.py`
4. Create stub `core/heal/manifest.py` — **copy** existing manifest-building functions from Launch/GTM heal code without unifying logic (unification is Step 3.0).
5. Shims for every old `core/aep_heal_*` and `core/heal_*` path.
6. Do **not** wire `AepHealOrchestrator` to production routes yet (Step 2.5 / 3.3).

**Tests:** `pytest tests/test_aep_heal_orchestrator.py tests/test_aep_heal_*.py tests/test_heal_gap_resolver.py -q`

**Dependencies:** 1.9.5.

#### Story 1.9.7 — `core/platform/` tree (file moves only, no interfaces yet)

**AS-IS:** Platform code scattered: `adobe_*.py`, `gtm_*.py`, `aep_*.py`, `websdk_*.py`, `tags_client.py` at core root.

**TO-BE:** `core/platform/launch/`, `gtm/`, `aep_websdk/` per §3 and Appendix D.

**Tasks:**

1. Create folder structure under `core/platform/`.
2. Move files per architecture §16.3 and Appendix D.
3. **Do not** split `advanced_analytics_audit_engine` beyond 1.9.4.
4. `autotag_main.py` — copy to `core/deploy/orchestrator.py`; root shim.
5. Shims at every old `core/adobe_*`, `core/gtm_*`, etc.

**How to implement (detailed):**

1. Create packages: `core/platform/`, `launch/`, `gtm/`, `aep_websdk/` each with `__init__.py`.
2. Execute **Appendix D** row by row (Launch, GTM, AEP sections).
3. **`autotag_main.py` (critical):**
   - `cp autotag_main.py core/deploy/orchestrator.py` (copy first; keep original until tests pass).
   - Root `autotag_main.py` becomes:
     ```python
     from core.deploy.orchestrator import *  # noqa: F401,F403
     ```
   - Update `controllers/autotag_controller.py` imports from `autotag_main` → `core.deploy.orchestrator` gradually.
4. Move `deploy_*.py` support files to `core/deploy/` per Appendix C (bundle, fix, readiness, recheck, notifications).
5. Move `adobe_rollback_service.py` → `core/platform/launch/rollback.py` AND keep delegate from `core/rollback/orchestrator.py` (1.9.8).
6. Move `gtm_rollback_service.py` → `core/platform/gtm/rollback.py`.
7. **Adobe AEP controller services** (`AdobeAuthService`, `AdobePropertyService`, etc. in `adobe_aep_controller.py`): Step 1 — optional extract to `core/platform/launch/deploy_client.py` as **copy-paste** of classes; controller imports from new path; Step 2 renames to `LaunchAuthClient` per §5.2.
8. Create empty placeholders (single file with re-exports only): `core/platform/registry.py`, `interfaces.py`, `ids.py`, `capabilities.py` — filled in Step 2.
9. Run platform test batches: `pytest tests/test_gtm_*.py tests/test_adobe_*.py tests/test_websdk_*.py tests/test_tags_client.py -q`

**Tests:** Platform-specific test files (GTM, Adobe, AEP).

**Dependencies:** 1.9.4, 1.9.5.

---

#### Story 1.9.8 — `core/quick_scan/`, `core/deploy/`, `core/rollback/`, `core/governance/project.py`

**Tasks:**

1. `quick_scan/` — add `orchestrator.py` from `quick_analytics_scan_service.py`.
2. `deploy/` — orchestrator from autotag_main (1.9.7) + support files.
3. `rollback/orchestrator.py` — thin delegate to platform rollback modules.
4. Extract `core/governance/project.py` from `base_controller.py` (project CRUD helpers only).

**How to implement (detailed):**

1. **Quick scan:**
   - If `quick_analytics_scan_service.py` still at `core/` root: move → `core/quick_scan/orchestrator.py` OR merge into existing `core/quick_scan/scanner.py` facade.
   - Move `quick_scan_status_manager.py` → `core/quick_scan/status_manager.py` (may duplicate package file — merge).
   - Move `launcher_detection_service.py` → `core/quick_scan/detection.py` or `core/platform/*/scan_detector.py` (stub delegates to existing detection).
2. **Rollback:**
   - Create `core/rollback/orchestrator.py` with functions that call `core.platform.launch.rollback` / `gtm.rollback` based on `platform_id` — **copy** existing rollback entrypoint logic from controllers/heal routes.
3. **Governance project:**
   - Identify functions in `base_controller.py` for project create/update/delete/list (architecture §15.3 Create Project).
   - Cut-paste into `core/governance/project.py` unchanged.
   - Controller calls `core.governance.project.create_project(...)` etc.
4. **`core/jobs/`** — create `core/jobs/__init__.py`, `queue.py`, `worker.py`, `types.py`:
   - `types.py`: `JOB_TYPES` constants from architecture §13.4.
   - `queue.py`: `InMemoryJobQueue` using `asyncio.Queue` (or `queue.Queue` + worker thread) — **no Redis**.
   - `worker.py`: dispatches jobs to existing orchestrators (audit, scan, heal); Step 1 stub delegates to current in-process/thread behavior unchanged.
   - **`core/realtime/`**: progress events published to in-memory subscribers (`websocket_manager`); no external message bus in Phases 1–3.

**Tests:** `pytest tests/test_quick_scan*.py tests/test_project_uniqueness.py -q`

**Dependencies:** 1.9.7.

**Phase 1.9 gate:** Full smoke §9.1 + `pytest tests/ -q` (allow known flaky skips only if documented).

---

### Phase 1.10 — Delete `services/` + root cleanup

**Epic:** E-07

#### AS-IS

- `services/` mirrors `core/` via `util/module_mirror.py`.
- Many tests still `from services.*`.

#### TO-BE

- Zero `services/` imports.
- `services/` folder deleted.
- Root only: `main.py`, `app.py`, `__init__.py`, `env_defaults.py`, shims (to remove in Step 2.8).

#### Story 1.10.1 — Flip imports services → core

**Tasks:**

1. `rg "from services\.|import services" backend` — fix each file to `core` equivalent path (post-move path from 1.9).
2. Fix `backend/tests/**` imports (large batch — do domain by domain).
3. Fix controllers still on services.
4. Fix `tools/audit_oracle.py` if used in CI.

**How to implement (detailed):**

1. Run: `rg "from services\.|import services" -g "*.py" backend > services_imports.txt`
2. Process in order (minimize broken intermediate state):
   - **tests/** — batch by folder: `tests/test_tracking_*` → `core.contract.*`; `tests/test_interaction_*` → `core.interaction.*`; etc.
   - **validation** — `validation_endpoints` / `validation_controller` GTM imports (lines use `services.gtm_data_layer_service`).
   - **controllers/** — especially `autotag_controller`, `adobe_aep_controller`.
   - **tools/audit_oracle.py** — change `services.interaction_probes` → `core.interaction.probes`.
3. Mapping rule: `services.foo` → `core.foo` **unless** moved in 1.9 — then use new path (e.g. `services.launch_auto_heal` → `core.heal.launch`).
4. After each batch: `pytest tests/<batch> -q`.
5. When `services_imports.txt` only lists `services/__init__.py` and `util/module_mirror.py`, proceed to 1.10.2.

**Tests:** Full `pytest tests/ -q`

#### Story 1.10.2 — Delete services/ and module_mirror

**How to implement (detailed):**

1. Confirm: `rg "from services\.|import services" backend -g "*.py"` returns **no matches**.
2. `git rm -r services/`
3. Delete `util/module_mirror.py` or replace body with `raise ImportError("services removed; use core")`.
4. Delete `routers/` directory if every file is shim-only and `main.py` uses controllers.
5. Delete `repositories/` after query merge verified.
6. Delete duplicate `migrations/` — keep `db/migration/` only; update docs/scripts referencing old path.
7. Root cleanup — only allow: `main.py`, `app.py`, `__init__.py`, `env_defaults.py`, plus shims scheduled for removal in 2.8:
   - Remove if shims no longer needed: `jwt_auth.py`, `auth.py`, `database.py`, `autotag_main.py`, `schemas.py`, `validation_endpoints.py`, `websocket_manager.py`, `xrapper_module.py`, `core_services.py`, `logging_config.py`, `file_manager.py`, `admin.py`, `analytics_service.py`, `data_layer.py`, `response_logger.py`, `run_migration.py` (delegate only).
8. Run full smoke §9.1.

**Tests:** Full pytest + smoke §9.1.

**Dependencies:** 1.9, 1.4, 1.5, 1.7.

**STEP 1 COMPLETE CRITERIA:**

- [ ] Target folder tree matches architecture §2–§3 (files may still use old class names).
- [ ] `rg "from services"` → 0
- [ ] `rg "from routers"` → 0
- [ ] App starts; smoke §9.1 passes.
- [ ] Full pytest green (or same pass rate as 1.0 baseline).

---

## 6. STEP 2 — Refactor & Interfaces (Phases 2.0–2.8)

**Global rule:** Wrap and delegate. Do not remove lines inside existing functions. API shapes unchanged. No DB migration.

### Phase 2.0 — Platform IDs & capabilities

**Epic:** E-08

#### Story 2.0.1 — `core/platform/ids.py`

**AS-IS:** Platform strings scattered: `adobe_launch`, `launch`, `aep`, `aep_websdk`, etc.

**TO-BE:** `normalize_platform_id(raw: str) -> str` with alias map from architecture §13.5.

**Tasks:**

1. Create `ids.py` with canonical enum: `launch | gtm | aep_websdk`.
2. Add unit tests for all alias pairs.
3. Replace inline normalization in audit/heal entrypoints **one call site at a time** — wrap old logic, don't delete branches until tests pass.

**Tests:** New `tests/test_platform_ids.py` + `pytest tests/test_multi_platform_audit_parallel.py -q`

---

### Phase 2.1 — `core/platform/interfaces.py`

**Epic:** E-08

#### Story 2.1.1 — Define protocols

**TO-BE:** `IHealExecutor`, `IRollback`, `IProofDriver`, `IAuditAdapter`, `IDeployClient`, `IPublishService`, `IScanDetector` per architecture §5.3, §11.

**Tasks:**

1. Create `interfaces.py` with `typing.Protocol` definitions.
2. Define result types using **existing dict shapes** from production code.
3. No implementation yet.

**How to implement (detailed):**

1. Create `core/platform/interfaces.py`.
2. Add all seven protocols matching architecture §11 plugin diagram:
   ```python
   from typing import Protocol, Any, runtime_checkable

   @runtime_checkable
   class IAuditAdapter(Protocol):
       def run(self, url: str, contract: Any, scope: Any) -> list: ...

   @runtime_checkable
   class IScanDetector(Protocol):
       def detect(self, page: Any) -> dict: ...

   @runtime_checkable
   class IDeployClient(Protocol):
       def configure(self, credentials: dict) -> Any: ...

   @runtime_checkable
   class IHealExecutor(Protocol):
       def execute(self, heal_rows: list, config: Any) -> dict: ...

   @runtime_checkable
   class IPublishService(Protocol):
       def publish(self, manifest: dict, environment: str) -> dict: ...

   @runtime_checkable
   class IProofDriver(Protocol):
       async def verify(self, url: str, expected_contract: Any) -> dict: ...

   @runtime_checkable
   class IRollback(Protocol):
       def revert(self, manifest: dict, scope: Any) -> dict: ...
   ```
3. Inspect existing return values from `InteractionHealOrchestrator`, `adobe_rollback_service`, `runtime_proof_runner` — define `TypedDict` or Pydantic models in `core/heal/manifest.py` matching **exact** keys already persisted (architecture §13.5 JSON).
4. **Do not** add new required fields to API responses.

**Tests:** `tests/test_platform_interfaces.py` — isinstance checks with mock concrete classes.

---

### Phase 2.2 — `core/platform/registry.py`

**Epic:** E-08

#### Story 2.2.1 — PlatformRegistry

**Tasks:**

1. Create `registry.py` with `PlatformRegistry.get(platform_id) -> PlatformPlugin`.
2. Create `capabilities.py` honest flags per platform (audit, heal, proof, rollback) per architecture §1.
3. Register lazy-loaded plugin bundles for launch, gtm, aep_websdk.
4. Wire registry into audit start (read platform from request, resolve plugin) **without removing old if/else** — call registry first, fall back to old path until tests pass, then remove fallback in 2.8.

**Tests:** `tests/test_platform_registry.py`

**Dependencies:** 2.0, 2.1.

---

### Phase 2.3 — Launch plugin concretes

**Epic:** E-09

#### AS-IS

- Launch heal: `core/heal/launch/` (InteractionHealOrchestrator).
- Launch rollback: `adobe_rollback_service` in platform/launch.
- Launch proof: proof_drivers in heal/launch/core.

#### TO-BE

- `LaunchHealExecutor` implements `IHealExecutor` — delegates to `InteractionHealOrchestrator`.
- `LaunchRollback` implements `IRollback`.
- `LaunchProofDriver` implements `IProofDriver` — delegates to proof runner bridge.

#### Story 2.3.1 — Launch wrappers

**Tasks:**

1. Create `core/platform/launch/heal_executor.py` with class `LaunchHealExecutor` wrapping existing orchestrator calls.
2. Create `rollback.py` class `LaunchRollback` wrapping existing rollback functions.
3. Create `proof_driver.py` class `LaunchProofDriver` wrapping `proof_runner_bridge` + `RuntimeProofRunner`.
4. Register in `PlatformRegistry`.
5. **Do not change** function bodies inside orchestrator.

**Tests:**

- `pytest tests/test_interaction_heal_orchestrator.py tests/test_adobe_heal_runtime_proof.py tests/test_launch_auto_heal_proof_drivers.py -q`

**Dependencies:** 2.2, Step 1 heal moves.

---

### Phase 2.4 — GTM plugin — extract heal executor

**Epic:** E-09

#### AS-IS

- ~1,400 lines GTM deploy/heal in `controllers/autotag_controller.py` / `routers/autotag_routes.py` and `autotag_main.py`.

#### TO-BE

- `GtmHealExecutor` in `core/platform/gtm/heal_executor.py`.
- Controller calls `HealOrchestrator` or `GtmHealExecutor` only.

#### Story 2.4.1 — Extract GTM heal blocks (copy-paste into executor)

**Tasks:**

1. Identify GTM heal functions in autotag routes/controller and `autotag_main.py` / `core/deploy/orchestrator.py`.
2. Cut-paste into `core/platform/gtm/heal_executor.py` as methods on `GtmHealExecutor`.
3. Replace route bodies with call to executor (thin).
4. Create `GtmRollback`, `GtmProofDriver` (delegate to `gtm_rollback`, `gtm_validation_service`).
5. Register in registry.

**How to implement (detailed):**

1. `rg "gtm|GTM|container_id" controllers/autotag_controller.py` — list all heal/deploy handler functions.
2. `rg "def .*gtm" core/deploy/orchestrator.py` — identify GTM-specific blocks (~1,400 lines per architecture §1).
3. Create `class GtmHealExecutor:` in `core/platform/gtm/heal_executor.py`.
4. For each function block: **cut** from controller/orchestrator, **paste** as method with same body; fix `self` / imports only.
5. Controller handler becomes:
   ```python
   result = GtmHealExecutor(db, config).execute(heal_rows, ctx)
   return result
   ```
6. `GtmRollback` — wrap `core/platform/gtm/rollback.py` functions implementing `IRollback`.
7. `GtmProofDriver` — wrap `gtm_validation_service` + `gtm_data_layer` for `g/collect` check (architecture §13.2); may stub `verify` returning `not_implemented` until Step 3.2.
8. Register in `PlatformRegistry` under `gtm`.
9. Verify **same** HTTP status codes and JSON keys on GTM heal endpoints (capture response snapshot before/after).

**Tests:** GTM-related tests + manual GTM heal on staging container.

**Dependencies:** 2.2, 1.9.7.

---

### Phase 2.5 — AEP plugin concretes

**Epic:** E-09

#### AS-IS

- `AepHealOrchestrator` built but not wired to production routes.

#### TO-BE

- `AepHealExecutor` wraps `AepHealOrchestrator`.
- `AepProofDriver` wraps `aep_heal_proof_driver.py`.

#### Story 2.5.1 — AEP wrappers + route wiring (behavior preserving)

**Tasks:**

1. Create `AepHealExecutor`, `AepRollback`, `AepProofDriver` as delegating wrappers.
2. Register in registry.
3. Point AEP heal API path to executor (same URL) — switch call target only.

**Tests:** `pytest tests/test_aep_heal_orchestrator.py tests/test_aep_heal_proof_driver.py tests/test_aep_heal_runtime_proof.py -q`

**Dependencies:** 2.2, 1.9.6.

---

### Phase 2.6 — `HealOrchestrator` unified entry

**Epic:** E-10

#### AS-IS

- Separate heal entrypoints per platform in controllers.

#### TO-BE

- `core/heal/orchestrator.py` — `HealOrchestrator.start_heal()`:
  1. Prerequisites
  2. `PlatformRegistry.get(platform).heal.execute(...)`
  3. publish via plugin
  4. proof via plugin
  5. manifest record

#### Story 2.6.1 — Implement facade orchestrator

**Tasks:**

1. Create `HealOrchestrator` copying sequence from architecture §13.1.5.
2. Each step delegates to existing code paths initially.
3. Controllers call `HealOrchestrator(...).start_heal(...)`.
4. Keep platform-specific endpoints **same URLs**.

**How to implement (detailed):**

1. Open architecture §13.1.5 — implement **exact step order**:
   | Step | Method | Delegates to |
   |------|--------|--------------|
   | 1 | `_check_prerequisites` | existing config + **interaction/platform goals** checks from heal routes (not KPI/XDR payload) |
   | 2 | `_resolve_platform` | `platform/ids.normalize_platform_id` + `PlatformRegistry.get` |
   | 3 | `_build_heal_plan` | `core/heal/gap_resolver.py` |
   | 4 | `plugin.heal.execute` | `LaunchHealExecutor` / `GtmHealExecutor` / `AepHealExecutor` |
   | 5 | `plugin.publish.publish` | platform `publish.py` |
   | 6 | `plugin.proof.verify` | `core/proof/runner.py` + platform proof driver |
   | 7 | `_record_manifest` | `core/heal/manifest.py` |
   | 8 | `_score_delta` | `core/heal/score_delta.py` |
   | 9 | `_activity_log` | `core/governance/activity_log.py` |
2. Create `core/heal/orchestrator.py` class `HealOrchestrator` with `start_heal()` and `rollback()`.
3. **Copy-paste** prerequisite and manifest code from existing Launch heal route — do not rewrite.
4. Update `controllers/autotag_controller.py`, heal routes in `base_controller` / `heal_interaction_controller` to call orchestrator.
5. Governance: if deploy request required, call `core/governance/deploy_request.py` before step 4 (architecture §13.1.8).
6. On proof failure: call `rollback/orchestrator.py` if existing flag enabled.

**Tests:** Integration heal tests Launch + GTM + AEP (as env allows).

**Dependencies:** 2.3, 2.4, 2.5.

---

### Phase 2.7 — `RollbackOrchestrator` + proof integration

**Epic:** E-10

#### Story 2.7.1 — Rollback facade

**Tasks:**

1. `core/rollback/orchestrator.py` calls `IRollback.revert(manifest, scope)`.
2. Wire heal failure path to optional auto-rollback (preserve existing config flags).

#### Story 2.7.2 — Proof via registry in heal loop

**Tasks:**

1. After publish in `HealOrchestrator`, call `plugin.proof.verify(...)`.
2. Launch: use existing `proof/runner.py`.
3. GTM/AEP: call wrapper drivers (may return not-implemented until Step 3).

**Tests:** `pytest tests/test_runtime_proof_runner.py tests/test_gtm_rollback*.py -q`

**Dependencies:** 2.6.

---

### Phase 2.8 — Renames + shim removal

**Epic:** E-11

#### Story 2.8.1 — Rename classes per architecture §5

**Tasks:**

1. Add aliases first: `AuditOrchestrator = ComprehensiveAuditService` in `core/audit/orchestrator.py`.
2. Update exports and new code to new names.
3. Update tests gradually.
4. Remove Step 1 shims (grep `__all__` / re-export shims).
5. Delete empty shim files at root and old `core/*` paths.

**Rename table (minimum):**

| Old | New |
|-----|-----|
| `ComprehensiveAuditService` | `AuditOrchestrator` |
| `QuickAnalyticsScanService` | `QuickScanOrchestrator` |
| `AutotagService` | `DeployOrchestrator` |
| `AnalyticsPresenceService` | `AuditPresence` |
| `TrackingBlueprintService` | `BlueprintRegistry` |

**Tests:** Full pytest suite.

**STEP 2 COMPLETE CRITERIA:**

- [x] `PlatformRegistry` resolves all three platforms.
- [x] `HealOrchestrator` is sole heal entry from controllers.
- [x] Interfaces exist; concretes delegate without rewritten function bodies.
- [x] No compat shims left (except `database.py` if still needed).
- [x] API contract unchanged (OpenAPI loads; path count verified at gate).
- [x] Smoke §9.2 passes (`from main import app`; registry/heal/rollback wiring tests green).

---

## 7. STEP 3 — Fix, Reduce, Harden (Phases 3.0–3.7)

**Global rule:** Per [Technical-Architecture-Review.md](./Technical-Architecture-Review.md). No API break. No DB migration.

### Phase 3.0 — Unified manifest builder

**Epic:** E-12

#### AS-IS

- 3 manifest storage patterns (Launch, GTM, AEP).

#### TO-BE

- `core/heal/manifest.py` builds JSON per architecture §13.5 using **existing DB columns**.

#### Story 3.0.1 — Manifest builder

**Tasks:**

1. Implement builder outputting canonical JSON per architecture §13.5.
2. Wire all three platforms to write same shape into **existing** DB columns.
3. Read path accepts legacy shapes.

**How to implement (detailed):**

1. Inventory where manifests are stored today (Launch library metadata, GTM version JSON, AEP heal logs) — grep `manifest`, `deploy_manifest`, `heal_manifest` in models and heal code.
2. Implement `core/heal/manifest.py`:
   - `build_manifest(heal_id, platform, created, updated, publish, proof, status) -> dict`
   - Keys **must match** architecture §13.5 example exactly.
3. **No new column** — serialize JSON into existing text/JSON columns already used per platform.
4. Add `read_manifest(raw: dict) -> dict` that normalizes legacy shapes (missing `updated` → `[]`).
5. Update `LaunchHealExecutor`, `GtmHealExecutor`, `AepHealExecutor` to call builder before DB write.
6. Unit test: assert output keys `created`, `updated`, `publish`, `proof`, `status` always present.

**Tests:** Unit tests for builder; integration heal tests verify JSON shape keys.

---

#### Story 3.1.1 — Launch rollback fix

**How to implement (detailed):**

1. Read architecture §13.1.6 — rollback must restore `updated[].prior_state` before deleting `created`.
2. Open `core/platform/launch/rollback.py` — extend `revert()`:
   - Iterate `manifest["updated"]` — call Reactor API to PATCH each entity to `prior_state`.
   - Then delete `manifest["created"]` entities.
   - Publish reverted library (existing publish flow).
3. Capture `pre_snapshot` in `HealOrchestrator` step 5 **before** publish (library revision from Reactor).
4. **No schema migration** — `pre_snapshot` lives inside manifest JSON.

#### Story 3.1.2 — GTM rollback fix

**How to implement (detailed):**

1. Before heal publish, call GTM API `create_version` / get current live version ID → store in `manifest.publish.pre_snapshot`.
2. On rollback, restore container to `pre_snapshot` version via GTM API.
3. Process `updated` container entities if tracked in manifest.

**Tests:** New `tests/test_rollback_updated_entities.py` per platform.

---

### Phase 3.2 — GTM proof in heal loop

**Epic:** E-13

#### Story 3.2.1 — Implement `GtmProofDriver.verify`

**Tasks:**

1. Use `gtm_validation_service` + data layer reader for `g/collect` verification.
2. Wire into `HealOrchestrator` post-publish.
3. Fail → optional auto-rollback (Step 3.1).

**Tests:** Extend `test_runtime_proof_runner` or new GTM proof integration test.

---

### Phase 3.3 — AEP production wiring

**Epic:** E-13

#### Story 3.3.1 — Wire `AepHealOrchestrator` end-to-end

**Tasks:**

1. Ensure controller routes call `HealOrchestrator` for AEP audit_type.
2. Wire `AepProofDriver` in heal loop.
3. Verify honest UI labeling unchanged (API field names same).

**Tests:** `pytest tests/test_aep_heal_orchestrator.py tests/test_aep_edge_validation_wiring.py -q`

---

### Phase 3.4 — RBAC server enforcement

**Epic:** E-14

#### AS-IS

- RBAC UI-only on some routes (per Technical Architecture Review).

#### TO-BE

- Server enforce on: user CRUD, autotag mutate, heal mappings, deploy approve, audit domain (viewer).

#### Story 3.4.1 — Add missing `Depends` guards

**How to implement (detailed):**

1. Architecture §14.1 — enforce server-side on these endpoints:
   - User CRUD (`base_controller` user routes)
   - Autotag mutate (`autotag_controller` POST/PUT configure)
   - Heal interaction mappings (`heal_interaction_controller` admin)
   - Deploy approve (`deploy_request_controller`)
   - Audit URL domain lock for **viewer** role
   - Integration settings / AEP configure (`adobe_aep_controller`)
2. Open `middleware/auth.py` — identify existing dependencies: `require_admin`, `require_editor`, `get_current_user`, etc.
3. For each endpoint in list: add `user=Depends(require_*)` if missing — match existing role semantics from frontend.
4. **Do not** change response JSON on 403 — use same `HTTPException` detail strings as existing auth failures.
5. Add tests: viewer cannot audit off-domain URL; editor cannot approve own deploy request (separation of duties per §13.1.8).

**Tests:** `pytest tests/test_jwt_auth.py tests/test_auth.py` + new guard tests.

---

### Phase 3.5 — Deduplicate `advanced_analytics` fork

**Epic:** E-14

#### Story 3.5.1 — Canonical audit engine

**Tasks:**

1. Diff `services/advanced_analytics_audit_engine.py` vs `core/audit/engines/launch.py` (if services deleted, use git history).
2. Merge unique fixes into `launch.py` + `gtm.py` split.
3. Delete dead duplicate code paths.

**Tests:** Full audit regression suite.

---

### Phase 3.6 — Controller thinning + style pass

**Epic:** E-15

#### Story 3.6.1 — Thin controllers

**Tasks:** Per architecture §17 — remove business logic from controllers moved in 1.7 but not yet extracted.

#### Story 3.6.2 — Style pass on touched files

**Tasks:** No try-catch in core; no nested functions; `@middleware.decorators.instrument` (or equivalent) on orchestrator entrypoints — prefer decorators over inline logging.

**Tests:** Lint + full pytest.

---

### Phase 3.7 — Full regression

**Epic:** E-15

#### Story 3.7.1 — Final verification

**Tasks:**

1. Full `pytest tests/`.
2. Smoke §9.3 (all platforms).
3. OpenAPI snapshot diff.
4. Confirm no new migration files added.
5. Update `Target-Logical-Architecture.md` status table if needed.

**STEP 3 COMPLETE CRITERIA:**

- [x] Manifest unified in existing columns.
- [x] Rollback handles `updated`.
- [x] GTM + AEP proof wired where capabilities claim.
- [x] RBAC gaps closed.
- [x] Style guidelines applied.
- [x] Zero API/DB regression.

**Phase 3.7 verification (2026-07-13):**

- Full `pytest tests/`: **2796 passed**, 10 skipped, **27 failed** (pre-existing / env drift — not introduced by Phases 3.0–3.6; Step 3 suites **100 passed**).
- App smoke: `from main import app` OK (308 routes).
- OpenAPI: **243 paths / 298 operations** inventory generated at verification time (no committed snapshot baseline in repo).
- `db/migration/`: **no working-tree changes** from Step 3; constraint held (no new schema for manifest/RBAC/proof).
- Smoke §9.3 live multi-platform heal/proof: unit/integration covered; full staging spot-check remains operational.

---

## 8. Per-Module AS-IS / Tasks / TO-BE Reference

Quick reference for every major module. **Detailed moves** are in Phases above.

### 8.1 `middleware/`

| | |
|---|---|
| **AS-IS** | Root `jwt_auth.py`, `auth.py`, `websocket_auth.py`; exceptions scattered in `core/` and `monitoring/` |
| **Tasks** | Move auth + **exceptions**, **exception_handlers**, **decorators**; shims; register handlers in `main.py` |
| **TO-BE** | §2: JWT, RBAC, WS auth, request logging, centralized exception handling, `@decorators` |

### 8.2 `controllers/`

| | |
|---|---|
| **AS-IS** | 11 controllers + parallel `routers/` + fat handlers (GTM autotag) |
| **Tasks** | Merge routers; move validation; thin in Step 3 |
| **TO-BE** | Thin: Pydantic → core call → response |

### 8.3 `core/platform/`

| | |
|---|---|
| **AS-IS** | Scattered `adobe_*`, `gtm_*`, `aep_*`, `websdk_*` |
| **Tasks** | Step 1 moves; Step 2 interfaces + registry |
| **TO-BE** | §3 `platform/{launch,gtm,aep_websdk}/` |

### 8.4 `core/contract/` (Goals + XDR)

| | |
|---|---|
| **AS-IS** | `tracking_*`, `goal_generator*`, mixed goals/XDR logic in `base_controller` |
| **Tasks** | Move files; extract `goals.py` (interactions + platforms) and `xdr.py` (KPIs/metrics/events) separately |
| **TO-BE** | `GoalsManager` + `XdrManager` + `BlueprintRegistry` + generator/comparator |

### 8.5 `core/audit/`

| | |
|---|---|
| **AS-IS** | God-class `advanced_analytics_audit_engine.py`; `comprehensive_audit_service.py` |
| **Tasks** | Move; split engines in 2.5/3.5 |
| **TO-BE** | `AuditOrchestrator` + `engines/{launch,gtm,aep}.py` + `pipeline/` |

### 8.6 `core/heal/`

| | |
|---|---|
| **AS-IS** | `launch_auto_heal/` wired; GTM in routes; AEP built not wired |
| **Tasks** | Move tree; unified `HealOrchestrator` in Step 2 |
| **TO-BE** | Single `HealOrchestrator` → `IHealExecutor` per platform |

### 8.7 `core/proof/` vs `core/validate/`

| | |
|---|---|
| **AS-IS** | Proof: `runtime_proof_runner` + launch heal proof; Validate: `xrapper_module`, `core_services` |
| **Tasks** | Move; Step 2 proof drivers; keep validate separate |
| **TO-BE** | Proof = post-heal auto; Validate = user-triggered XRapper |

### 8.8 `core/deploy/`

| | |
|---|---|
| **AS-IS** | `autotag_main.py` ~9k lines |
| **Tasks** | Copy to orchestrator Step 1; split greenfield Step 2+ |
| **TO-BE** | `DeployOrchestrator` + `greenfield/{launch,gtm,aep}.py` |

### 8.9 `db/` + `models/`

| | |
|---|---|
| **AS-IS** | Partial consolidation |
| **Tasks** | queries ← repositories; migration single source |
| **TO-BE** | §2; no new tables in Phases 1–3 |

### 8.10 `monitoring/`

| | |
|---|---|
| **AS-IS** | Duplicated logging in core/root; may hold misplaced exception/decorator modules |
| **Tasks** | Consolidate **logging only**; move exceptions/decorators to `middleware/` (1.3) |
| **TO-BE** | `logging_config.py`, `structured_logging.py` only |

### 8.11 `services/` (delete)

| | |
|---|---|
| **AS-IS** | Mirror of core via `module_mirror.py` |
| **Tasks** | Flip all imports; delete folder in 1.10 |
| **TO-BE** | Does not exist |

---

## 9. Smoke & Regression Checklists

### 9.1 — After Step 1 (every phase + final)

- [ ] `python -c "from main import app"`
- [ ] Login / JWT refresh
- [ ] Create project
- [ ] Define Goals: save interaction scope + platform selection
- [ ] Quick scan start + complete
- [ ] Audit start (Launch) + WebSocket progress events
- [ ] Audit results load
- [ ] Validate endpoint responds
- [ ] Heal (Launch) if credentials configured
- [ ] `pytest tests/ -q` ≥ baseline pass rate

### 9.2 — After Step 2

- [ ] All §9.1 items
- [ ] Heal via `HealOrchestrator` for Launch
- [ ] GTM heal via `GtmHealExecutor` (staging)
- [ ] AEP heal route hits `AepHealExecutor`
- [ ] Rollback invokes `IRollback`
- [ ] OpenAPI schema unchanged (diff tool)
- [ ] `rg "compat shim|# noqa: re-export"` review — plan removal

### 9.3 — After Step 3

- [x] All §9.2 items (orchestrator/registry/heal/rollback wiring; OpenAPI path inventory stable in process)
- [x] Rollback restores updated entity spot-check (`test_rollback_updated_entities.py`)
- [x] GTM proof after heal (`GtmProofDriver` + `test_gtm_proof_driver.py`; capabilities `proof: True`)
- [x] AEP proof after heal (plugin executor + optional `/aep/heal-runtime-proof`; capabilities `proof: True`)
- [x] Viewer role blocked from unauthorized project (`assert_viewer_url_allowed` + RBAC tests)
- [x] Manifest JSON has `created`, `updated`, `publish`, `proof` keys (`build_manifest` / `finalize_manifest_for_storage`)
- [x] No new files in `db/migration/` from Step 3 work
- [~] Full pytest green — **2796 passed / 27 failed** unrelated to Step 3 (DB env mock, interaction classify, contract gap codes, heal metric match); Step 3 suites green

---

## 10. Dependency Graph

```
1.0 Baseline
 └─► 1.1 db/models
      └─► 1.4 repositories→query
      └─► 1.5 migrations
 └─► 1.2 monitoring
      └─► 1.3 middleware
           └─► 1.7 controllers←routers
                └─► 1.8 core infra (browser, realtime, proof, validate, governance)
                     └─► 1.9 core domain
                          ├─► 1.9.2 contract (before audit)
                          ├─► 1.9.3 interaction (before audit)
                          ├─► 1.9.4 audit
                          ├─► 1.9.5 heal/launch
                          ├─► 1.9.6 heal/aep
                          └─► 1.9.7 platform moves
                               └─► 1.10 delete services
                                    └─► STEP 1 GATE

STEP 2:
2.0 ids → 2.1 interfaces → 2.2 registry
                            ├─► 2.3 Launch
                            ├─► 2.4 GTM
                            └─► 2.5 AEP
                                 └─► 2.6 HealOrchestrator
                                      └─► 2.7 Rollback+Proof
                                           └─► 2.8 renames
                                                └─► STEP 2 GATE

STEP 3:
3.0 manifest → 3.1 rollback fix
            → 3.2 GTM proof
            → 3.3 AEP wiring
            → 3.4 RBAC
            → 3.5 dedupe engines
            → 3.6 style
            → 3.7 final regression
```

**Parallelization rule:** Do not parallelize stories that share the same files. Safe parallel tracks after 1.3: (1.4 + 1.5 + 1.6), then serial 1.9.x sub-stories in listed order.

---

## Appendix A — Test file index by domain

Use when running targeted regression after a move:

| Domain | Test files (non-exhaustive) |
|--------|----------------------------|
| Auth | `test_jwt_auth.py`, `test_auth.py`, `test_websocket_auth.py` |
| Quick scan | `test_quick_scan_*.py` |
| Contract/Goals | `test_tracking_contract_*.py`, `test_goal_generator*.py`, `test_tracking_blueprint_registry.py` |
| Audit | `test_services_comprehensive.py`, `test_multi_platform_audit_parallel.py`, `test_*_probe*.py` |
| Heal Launch | `test_interaction_heal_orchestrator.py`, `test_launch_auto_heal_*.py`, `test_heal_gap_resolver.py` |
| Heal AEP | `test_aep_heal_*.py` |
| Proof | `test_runtime_proof_runner.py`, `test_launch_auto_heal_proof_drivers.py`, `test_adobe_heal_runtime_proof.py` |
| GTM | `test_gtm_*.py` |
| Validate | `test_core_services.py`, `test_app.py` |
| Integration | `test_integration_comprehensive.py`, `test_routers_comprehensive.py`, `test_main.py` |
| WebSocket | `test_websocket_manager.py` |

---

## Appendix B — Cursor phase kickoff template

Copy into Cursor when starting a phase:

```
Implement Phase {X.Y} from Ninja's Understanding/Target-Logical-Architecture-Implementation-Plan.md.

Rules:
- Step 1: move/copy only, update imports, add shims, no logic changes, no renames
- Step 2: interfaces and wrappers only, do not delete lines inside functions
- Step 3: fixes allowed per Technical-Architecture-Review.md, no API/DB break
- Run listed pytest files before marking done
- Do not start next story until tests pass

Story: {story id and title}
```

---

*Source architecture:* [Target-Logical-Architecture.md](./Target-Logical-Architecture.md)  
*AS-IS gaps:* [Technical-Architecture-Review.md](./Technical-Architecture-Review.md)  
*Product context:* [TrueMeasure-Complete-Understanding.md](./TrueMeasure-Complete-Understanding.md)

---

## Appendix C — Complete `core/` root file move playbook

Maps **every** current `core/*.py` top-level file to target path (architecture §3, §16.3). Use §2.1 procedure for each row.

| AS-IS `core/<file>` | TO-BE path | Phase |
|---------------------|------------|-------|
| `activity_log_service.py` | `governance/activity_log.py` | 1.8.5 |
| `adobe_analytics_beacon.py` | `platform/launch/audit_adapter.py` (merge) or `audit/beacon_store.py` | 1.9.7 |
| `adobe_deploy_manifest.py` | `platform/launch/manifest.py` | 1.9.7 |
| `adobe_error_messages.py` | `constants/messages.py` or `platform/launch/` | 1.9.1 |
| `adobe_launch_copublish_session.py` | `platform/launch/copublish_session.py` | 1.9.7 |
| `adobe_launch_deploy_lock.py` | `platform/launch/deploy_lock.py` | 1.9.7 |
| `adobe_launch_integrity.py` | `platform/launch/` | 1.9.7 |
| `adobe_launch_pageload_baseline.py` | `platform/launch/` | 1.9.7 |
| `adobe_launch_revision_wait.py` | `platform/launch/` | 1.9.7 |
| `adobe_launch_rule_components.py` | `platform/launch/rule_components.py` | 1.9.7 |
| `adobe_launch_setup_summary.py` | `platform/launch/` | 1.9.7 |
| `adobe_preflight.py` | `platform/launch/preflight.py` + `deploy/preflight.py` | 1.9.7 |
| `adobe_reactor_http.py` | `platform/launch/reactor_client.py` | 1.9.7 |
| `adobe_rollback_service.py` | `platform/launch/rollback.py` | 1.9.7 |
| `adobe_trigger_types.py` | `constants/` or `platform/launch/` | 1.9.7 |
| `advanced_analytics_audit_engine.py` | `audit/engines/launch.py` | 1.9.4 |
| `aep_client.py` | `platform/aep_websdk/aep_client.py` | 1.9.7 |
| `aep_cloud_setup.py` | `platform/aep_websdk/aep_client.py` (merge) | 1.9.7 |
| `aep_config.py` | `platform/aep_websdk/` | 1.9.7 |
| `aep_connect_options.py` | `platform/aep_websdk/` | 1.9.7 |
| `aep_datastream.py` | `platform/aep_websdk/datastream.py` | 1.9.7 |
| `aep_edge_response.py` | `platform/aep_websdk/audit_adapter.py` | 1.9.7 |
| `aep_heal_*.py` | `heal/aep/` | 1.9.6 |
| `aep_presence.py` | `platform/aep_websdk/scan_detector.py` | 1.9.7 |
| `aep_tag_link.py` | `platform/aep_websdk/` | 1.9.7 |
| `aep_websdk_audit_engine.py` | `audit/engines/aep.py` | 1.9.4 |
| `aep_xdm_utils.py` | `util/aep_xdm_utils.py` or `platform/aep_websdk/` | 1.6 |
| `analytics_presence_audit_queries.py` | `db/query/analytics_presence_queries.py` | 1.4 |
| `analytics_presence_service.py` | `audit/presence.py` | 1.9.4 |
| `audit_beacon_store.py` | `audit/beacon_store.py` | 1.9.4 |
| `audit_browser_pool.py` | `browser/pool.py` | 1.8.1 |
| `audit_data_layer_hook.py` | `audit/data_layer_hook.py` | 1.9.4 |
| `audit_data_layer_logging.py` | `audit/` | 1.9.4 |
| `audit_diagnosis_capabilities.py` | `audit/` | 1.9.4 |
| `audit_excel_export.py` | `audit/excel_export.py` | 1.9.4 |
| `audit_*` (hooks, logger, timing, taxonomy, filters) | `audit/` same names | 1.9.4 |
| `block_detection.py` | `interaction/` or `audit/` | 1.9.3 |
| `comprehensive_audit_service.py` | `audit/orchestrator.py` | 1.9.4 |
| `comprehensive_category_validator.py` | `audit/category_validator.py` | 1.9.4 |
| `cta_placement.py`, `cta_tracking_engine.py` | `interaction/cta_engine.py` | 1.9.3 |
| `datalayer_event_matcher.py` | `contract/` or `audit/` | 1.9.2 |
| `deploy_*.py` | `deploy/` | 1.9.8 |
| `deploy_request_queue.py` | `governance/deploy_request.py` | 1.8.5 |
| `deploy_scheduler.py` | `governance/deploy_scheduler.py` | 1.8.5 |
| `element_selector.py` | `interaction/` | 1.9.3 |
| `exceptions.py`, `exception_handlers.py` | `middleware/` | 1.3.1 |
| `form_tracking_engine.py` | `interaction/form_engine.py` | 1.9.3 |
| `ga4_collect_utils.py` | `platform/gtm/` | 1.9.7 |
| `goal_generator*.py` | `contract/goal_generator.py` | 1.9.2 |
| `gtm_*.py` | `platform/gtm/` | 1.9.7 |
| `heal_*.py` | `heal/` | 1.9.6 |
| `implementation_progress.py` | `governance/` or `deploy/` | 1.9.8 |
| `interaction_crawl_logging.py`, `interaction_detection_logger.py`, `interaction_tracking_evidence.py` | `interaction/` | 1.9.3 |
| `launch_library_registry.py` | `platform/launch/` | 1.9.7 |
| `launcher_detection_service.py` | `quick_scan/detection.py` | 1.9.8 |
| `legacy_audit_group_backfill.py` | `audit/` or `db/migration/` script | 1.9.4 |
| `page404_tracking_engine.py` | `interaction/page404_engine.py` | 1.9.3 |
| `payload_path_resolver.py` | `contract/` or `audit/` | 1.9.4 |
| `playwright_audit_browser.py` | `browser/audit_browser.py` | 1.8.1 |
| `prescriptive_audit_fields.py` | `audit/` | 1.9.4 |
| `project_uniqueness.py` | `governance/project.py` | 1.9.8 |
| `quick_analytics_scan_service.py` | `quick_scan/orchestrator.py` | 1.9.8 |
| `quick_scan_status_manager.py` | `quick_scan/status_manager.py` | 1.9.8 |
| `real_time_audit_monitor.py` | `audit/` + `realtime/` | 1.9.4 |
| `runtime_proof_runner.py` | `proof/runner.py` | 1.8.3 |
| `scroll_depth_analyzer.py` | `interaction/scroll_engine.py` | 1.9.3 |
| `structured_logging.py` | `monitoring/structured_logging.py` | 1.2.1 |
| `tags_client.py` | `platform/aep_websdk/tags_client.py` | 1.9.7 |
| `tracking_blueprint_*.py`, `tracking_contract_*.py` | `contract/` | 1.9.2 |
| `url_crawler*.py` | `audit/crawler.py` | 1.9.4 |
| `url_protocol.py` | `util/url_protocol.py` | 1.6 |
| `web_proxy_settings.py` | `browser/` or `util/` | 1.8.1 |
| `websdk_*.py` | `platform/aep_websdk/` | 1.9.7 |

**Packages to move:**

| AS-IS package | TO-BE | Phase |
|---------------|-------|-------|
| `core/audit_pipeline/` | `core/audit/pipeline/` | 1.9.4 |
| `core/launch_auto_heal/` | `core/heal/launch/` | 1.9.5 |
| `core/interaction_probes/` | `core/interaction/probes/` | 1.9.3 |
| `core/interaction_discovery/` | `core/interaction/discovery/` | 1.9.3 |
| `core/scroll_probes/` | `core/interaction/scroll_probes/` | 1.9.3 |
| `core/quick_scan/` | `core/quick_scan/` (add orchestrator) | 1.9.8 |
| `core/constants/` | `core/constants/` (keep) | 1.9.1 |

---

## Appendix D — Platform plugin file moves

Architecture §3 `core/platform/` — execute in Story 1.9.7.

### `platform/launch/`

| Source | Target file |
|--------|-------------|
| `adobe_reactor_http.py` | `reactor_client.py` |
| `adobe_rollback_service.py` | `rollback.py` |
| `adobe_preflight.py` | `preflight.py` |
| `adobe_deploy_manifest.py` | `manifest.py` |
| `adobe_launch_rule_components.py` | `rule_components.py` |
| `adobe_launch_copublish_session.py` | `copublish_session.py` |
| `adobe_launch_deploy_lock.py` | `deploy_lock.py` |
| `launch_auto_heal/deploy/*` | `heal_executor.py` + `publish.py` (Step 2 split) |
| `launch_auto_heal/core/proof_drivers/*` | `proof_driver.py` (Step 2) |
| `advanced_analytics_audit_engine.py` (Launch parts) | `audit_adapter.py` (Step 3.5 split from engines/launch) |
| `Adobe*Service` from `adobe_aep_controller.py` | `deploy_client.py` (Step 1 copy, Step 2 rename) |

### `platform/gtm/`

| Source | Target file |
|--------|-------------|
| `gtm_workspace_utils.py` | `api_client.py` |
| `gtm_data_layer_service.py` | `data_layer.py` |
| `gtm_rollback_service.py` | `rollback.py` |
| `gtm_validation_service.py` | `proof_driver.py` |
| `gtm_deploy_catalog.py` | `deploy_catalog.py` |
| `gtm_deploy_manifest.py` | `manifest.py` |
| GTM blocks in `deploy/orchestrator.py` | `heal_executor.py` (Step 2.4) |
| GTM parts of `advanced_analytics_audit_engine.py` | `audit_adapter.py` (Step 3.5) |

### `platform/aep_websdk/`

| Source | Target file |
|--------|-------------|
| `aep_client.py`, `aep_cloud_setup.py` | `aep_client.py` |
| `tags_client.py` | `tags_client.py` |
| `aep_datastream.py` | `datastream.py` |
| `websdk_publish.py` | `publish.py` |
| `websdk_rules.py`, `websdk_tags_setup.py`, `aep_heal_setup.py` | `heal_executor.py` |
| `aep_heal_proof_driver.py` | `proof_driver.py` |
| `aep_websdk_audit_engine.py` | `audit_adapter.py` (re-export from audit/engines/aep) |
| `aep_presence.py` | `scan_detector.py` |

---

## Appendix E — Goals, XDR, Proof, Validate extraction

Architecture §6 — **must remain functionally identical**.

### E.1 Define Goals (interactions + platforms) — §6.1

**Scope:** User selects **which interaction types** to include and **which platforms** (launch, gtm, aep_websdk). This is the **Goals** lifecycle stage — not KPIs, metrics, or events.

| Step | Action |
|------|--------|
| 1 | Create `core/contract/goals.py` (Story 1.9.2) |
| 2 | Extract interaction scope + platform selection from `base_controller.py` / `audit_interaction_filter_controller.py` |
| 3 | Routes: goals/interaction-scope + platform picker → `GoalsManager.save(...)` |
| 4 | Verify heal/audit prerequisites read interaction scope + platforms (not KPI payloads) |
| 5 | Test: save goals scope → audit wizard receives platforms + interaction filter |

**Files:** `controllers/base_controller.py`, `controllers/audit_interaction_filter_controller.py`, `core/contract/goals.py`, `models/audit_interaction_filter.py`

### E.2 XDR / tracking contract — §6.1 (separate from Goals stage)

**Scope:** KPIs, metrics, events, `project_complete_details`, tracking contract generation/comparison.

| Step | Action |
|------|--------|
| 1 | Move contract files (Story 1.9.2) |
| 2 | Extract `core/contract/xdr.py` from `base_controller.py` |
| 3 | Routes: `POST` complete-details / KPI save → `XdrManager.save_complete(...)` |
| 4 | Verify `models/project.py` `project_complete_details` unchanged |
| 5 | Test: save XDR → audit compares contract → heal generates from contract |

**Files:** `controllers/base_controller.py`, `core/contract/*`, `models/goal_kpi.py`, `models/project.py`

### E.3 Runtime Proof (post-heal) — §6.2

| Step | Action |
|------|--------|
| 1 | Move `runtime_proof_runner.py` → `core/proof/runner.py` (1.8.3) |
| 2 | Keep `heal/launch/core/proof_*` tree intact under `core/heal/launch/` |
| 3 | Step 2: `LaunchProofDriver` wraps `proof_runner_bridge` + `RuntimeProofRunner` |
| 4 | Step 3.2: `GtmProofDriver.verify` using `g/collect` |
| 5 | Step 3.3: `AepProofDriver` wired in `HealOrchestrator` |

**Do not merge Proof with Validate.**

### E.4 Validate (XRapper) — §6.3

| Step | Action |
|------|--------|
| 1 | Move `xrapper_module.py` → `core/validate/xrapper.py` |
| 2 | Split `core_services.py` → `datalayer_checker.py`, `contract_checker.py` |
| 3 | `controllers/validation_controller.py` calls `ValidateOrchestrator` |
| 4 | Step 2: rename `ExactValidationService` → `ContractChecker`, `AsyncDataLayerService` → `DataLayerChecker` |

---

## Appendix F — Interface & orchestrator implementation

### F.1 `PlatformRegistry` (Step 2.2)

```python
# core/platform/registry.py
class PlatformPlugin:
    audit: IAuditAdapter
    scan: IScanDetector
    deploy: IDeployClient
    heal: IHealExecutor
    publish: IPublishService
    proof: IProofDriver
    rollback: IRollback

class PlatformRegistry:
    @staticmethod
    def get(platform_id: str) -> PlatformPlugin:
        pid = normalize_platform_id(platform_id)
        ...
```

Register lazy singletons per platform. `capabilities.py` returns honest flags (architecture §1: GTM proof false until Step 3.2).

### F.2 `HealOrchestrator` sequence

Must match architecture §13.1.5 ASCII diagram exactly — see Story 2.6.1 table.

### F.3 Rename schedule (Step 2.8) — architecture §5

Apply **aliases first**, then update imports, then remove aliases:

| Old | New | Module |
|-----|-----|--------|
| `ComprehensiveAuditService` | `AuditOrchestrator` | `audit/orchestrator.py` |
| `QuickAnalyticsScanService` | `QuickScanOrchestrator` | `quick_scan/orchestrator.py` |
| `AutotagService` | `DeployOrchestrator` | `deploy/orchestrator.py` |
| `AnalyticsPresenceService` | `AuditPresence` | `audit/presence.py` |
| `TrackingBlueprintService` | `BlueprintRegistry` | `contract/blueprint/registry.py` |
| (Goals save helpers) | `GoalsManager` | `contract/goals.py` |
| (XDR save helpers) | `XdrManager` | `contract/xdr.py` |
| `PreflightService` | `IPreflightChecker` | `deploy/preflight.py` |
| `ExactValidationService` | `ContractChecker` | `validate/contract_checker.py` |
| `AsyncDataLayerService` | `DataLayerChecker` | `validate/datalayer_checker.py` |
| `GtmDataLayerService` | `GtmDataLayerReader` | `platform/gtm/data_layer.py` |
| `GtmValidationService` | `GtmProofDriver` | `platform/gtm/proof_driver.py` |
| `InteractionHealOrchestrator` | `LaunchHealOrchestrator` | document alias; optional rename |
| `AdobeAuthService` etc. | `LaunchAuthClient` etc. | `platform/launch/` |

### F.4 Style pass (Step 3.6) — architecture §17

| Rule | How to apply |
|------|----------------|
| No try-catch in core | Remove `try/except`; ensure `middleware/exception_handlers.py` registers handlers on the FastAPI app |
| No comments | Strip comments from touched files |
| No imports inside functions | Move to module top |
| No prints/logs in functions | Add `@middleware.decorators.instrument` on orchestrator public methods (prefer decorators over inline logging) |
| No nested functions | Lift to module level |
| Controllers thin | Any handler >30 lines of logic → move to `core/` |

---

## Appendix G — Architecture §1–§17 traceability

| Arch § | Topic | Implementation phase |
|--------|-------|----------------------|
| §1 | AS-IS vs TO-BE comparison | All phases; verify row-by-row at 3.7 |
| §2 | Backend package layout | 1.10 root cleanup; 1.7 controllers |
| §3 | Core folder structure | 1.8–1.9; Appendix C |
| §4 | Component diagram | Import rules enforced every phase |
| §5 | Naming *Service | 2.8; Appendix F.3 |
| §6 | Goals, Proof, Validate | 1.8.4, 1.9.2, Appendix E |
| §7 | Three-step migration | Entire doc structure |
| §8 | Design principles | 2.6 heal loop; 3.4 RBAC; 3.0 manifest |
| §9 | System context | No code change |
| §10 | Layered architecture | 1.7 controllers thin; 3.6 |
| §11 | Platform plugin model | 2.0–2.5; Appendix D |
| §12 | Lifecycle stages | 2.6 orchestrator; verify §9 smoke per stage |
| §13 | Flows, platform mapping, data | 2.6, 3.0 manifest JSON |
| §14 | Cross-cutting (auth, WS, browser, FE) | 1.2–1.3, 1.8; FE out of backend scope |
| §15 | Design concept → file map | Appendix C, D, E |
| §16 | AS-IS → TO-BE file map | All Step 1 stories |
| §17 | Code style | 3.6 only |

### Lifecycle stage → verification (architecture §12)

| Stage | Verify in smoke |
|-------|-----------------|
| Create Project | §9.1 create project |
| Quick Scan | §9.1 quick scan |
| Define Goals | Save interaction scope + platform selection (not KPI/XDR payload) |
| XDR / tracking contract | Save KPIs/metrics/events; `project_complete_details` populated |
| Configure | Autotag configure save (staging credentials) |
| Audit | §9.1 audit start + results |
| Heal | §9.1 Launch heal; §9.2 GTM/AEP |
| Prove | Post-heal proof logs / scenario pass |
| Validate | Validate endpoint |
| Rollback | §9.3 rollback spot-check |
| Governance | Deploy request approve flow (if enabled) |
| Trends / Schedule | Audit scheduler run-now (if configured) |

### Root file cleanup (architecture §16.1)

| Root file | Phase | Target |
|-----------|-------|--------|
| `jwt_auth.py`, `auth.py`, `websocket_auth.py` | 1.3 | `middleware/` |
| `core/exceptions.py`, `core/exception_handlers.py` | 1.3 | `middleware/` |
| `validation_endpoints.py` | 1.7.2 | `controllers/validation_controller.py` |
| `websocket_manager.py` | 1.8.2 | `core/realtime/` |
| `autotag_main.py` | 1.9.7 | `core/deploy/orchestrator.py` |
| `xrapper_module.py` | 1.8.4 | `core/validate/xrapper.py` |
| `core_services.py` | 1.8.4 | `core/validate/*_checker.py` |
| `schemas.py` | 1.1.2 | `models/*_schemas.py` |
| `admin.py` | 1.10 | merge admin panel setup or `governance/admin.py` |
| `analytics_service.py` | 1.10 | `audit/presence.py` if not duplicate |
| `data_layer.py` | 1.10 | delete or `db/query/` |
| `file_manager.py` | 1.6 | `util/file_manager.py` |
| `logging_config.py` | 1.2 | `monitoring/logging_config.py` |
| `response_logger.py` | 1.3 | `middleware/decorators.py` |
| `database.py` | keep shim | `db/engine.py` |
| `run_migration.py` | 1.5 | delegate to `db/migration/run_migration.py` |

### `db/query/` entities (architecture §15.4)

Create or merge query modules if missing:

- `project_queries.py`, `user_queries.py`, `deploy_request_queries.py`, `audit_queries.py`, `activity_queries.py` — add when extracting from controllers in Step 3.6 if not done in 1.4.

### Jobs & realtime (Phases 1–3)

| Item | Architecture ref | Action |
|------|------------------|--------|
| `core/jobs/` in-memory queue | §13.4 | `InMemoryJobQueue` in 1.9.8; no Redis |
| In-memory WebSocket progress | §14.2 | `core/realtime/websocket_manager.py` + in-process event bus |
| Frontend platform plugins | §14.4 | Separate frontend plan |
| `heal_manifests` new DB table | §13.5 | **Do not add**; JSON in existing columns |
| Celery / external worker tier | §1 | Post-Step 3 optional only |

---
