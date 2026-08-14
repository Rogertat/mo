---
name: AEP Tag System Class
overview: Introduce a dedicated `backend/services/aep_tag_system/` package with a protocol interface and a concrete `AepTagSystem` class exposing `audit`, `auto_heal`, and `rollback_autoheal`. The class will compose existing AEP audit/heal/rollback modules rather than reimplement them, and existing routers/services will delegate through thin adapters.
todos:
  - id: scaffold-package
    content: Create backend/services/aep_tag_system/ with protocol.py, types.py, system.py, auditor.py, healer.py, rollback.py
    status: pending
  - id: implement-audit
    content: Implement audit() composing AepWebSdkAuditEngine + scenario normalization + optional DB persistence helper
    status: pending
  - id: implement-heal
    content: Implement auto_heal() composing build_aep_heal_plan + run_aep_heal_fix via injectable TagsClient
    status: pending
  - id: implement-rollback
    content: Implement rollback_autoheal() wrapping run_aep_heal_rollback with typed request/result
    status: pending
  - id: wire-callers
    content: Delegate ComprehensiveAuditService (aep_websdk) and autotag_routes (/aep/trigger-implementation, /aep/rollback) to AepTagSystem
    status: pending
  - id: add-tests
    content: Add backend/tests/aep_tag_system/ unit tests with MockTagsClient and fixture Edge payloads
    status: pending
  - id: frontend-note
    content: Verify audit/page.tsx allows aep_websdk selection and audit-auto-heal-service routes to /api/autotag/aep/* endpoints
    status: pending
isProject: false
---

# AEP Tag Auditing & Fixing System

## Goal

Create a **standalone backend package** with:

1. **Interface** — contract for audit / auto-heal / rollback
2. **Implementation** — `AepTagSystem` composing today’s proven logic
3. **Adapters** — wire existing HTTP + DB flows to the new class

No behavioral rewrite: extract and unify entry points.

---

## Package layout (new folder)

```
backend/services/aep_tag_system/
  __init__.py
  protocol.py          # IAepTagSystem (Protocol)
  types.py             # dataclasses: AuditRequest/Result, HealRequest/Result, RollbackRequest/Result
  auditor.py           # audit() composition
  healer.py            # auto_heal() composition
  rollback.py          # rollback_autoheal() composition
  system.py            # AepTagSystem — implements protocol, delegates to auditor/healer/rollback
```

---

## Interface (`protocol.py`)

Use `typing.Protocol` (matches [`backend/services/quick_scan/cookies.py`](backend/services/quick_scan/cookies.py) / [`adobe_preflight.py`](backend/services/adobe_preflight.py) style).

```python
class IAepTagSystem(Protocol):
    async def audit(self, request: AepAuditRequest) -> AepAuditResult: ...
    async def auto_heal(self, request: AepHealRequest) -> AepHealResult: ...
    async def rollback_autoheal(self, request: AepRollbackRequest) -> AepRollbackResult: ...
```

**Shared types** (`types.py`):

| Type | Key fields |
|------|------------|
| `AepAuditRequest` | `url`, `project_id`, `audit_session_id`, `interaction_scope?`, `db: Session`, `audit_logger?`, `shared_browser/context?` |
| `AepAuditResult` | `scenario_results[]`, `health_score`, `overall_status`, `technical_details`, `audit_id?` |
| `AepHealRequest` | `config_id`, `project_id`, `property_id`, `heal_context` (scenario_ids, row_keys, heal_rows), `tags_client?`, `publish_environment` |
| `AepHealResult` | `status`, `manifest`, `implementation_id?`, `deployed_fixes[]`, `errors[]` |
| `AepRollbackRequest` | `config_id`, `manifest`, `scenario_ids?` (partial), `tags_client?` |
| `AepRollbackResult` | `status`, `manifest`, `removed_resources[]` |

Status vocabulary stays **`PASS` / `WARN` / `FAIL` / `ORPHAN` / `INFO`** on scenarios; UI maps `FAIL` → Dark Data, `WARN` → Mistracked (unchanged).

---

## Method 1: `audit()`

### What it does

Accept a URL, run Playwright + Edge network capture (`/ee/.../vN/(interact|collect)`), probe CTAs/interactions, return scenarios missing valid link-click (or interaction-specific) XDM, persist to DB.

### Compose from existing code

```mermaid
flowchart TD
  auditFn["AepTagSystem.audit()"] --> engine["AepWebSdkAuditEngine.run_comprehensive_audit()"]
  engine --> detect["_detect_aep_websdk()"]
  engine --> pipeline["run_interaction_pipeline(build_aep_interaction_specs)"]
  pipeline --> cta["cta_tracking_engine.run_cta_tracking_analysis_with_page()"]
  cta --> xdm["aep_xdm_utils: is_aep_tracking_url, describe_aep_cta_miss_reason"]
  auditFn --> persist["ComprehensiveAuditService._persist_url_scenarios_live / _save_audit_data"]
  persist --> db["AnalyticsPresenceScenarioDB"]
```

| Existing module | Role |
|-----------------|------|
| [`backend/services/aep_websdk_audit_engine.py`](backend/services/aep_websdk_audit_engine.py) | Orchestrator: browser, `/ee` listener, infrastructure scenarios |
| [`backend/services/cta_tracking_engine.py`](backend/services/cta_tracking_engine.py) | CTA click loop, PASS/WARN/FAIL verdict (~2891–2945), `gap_code` stamping |
| [`backend/services/aep_xdm_utils.py`](backend/services/aep_xdm_utils.py) | URL match, XDM parse, Dark Data miss reasons |
| [`backend/services/audit_pipeline/presets.py`](backend/services/audit_pipeline/presets.py) | `build_aep_interaction_specs` — forms, scroll, probes, search |
| [`backend/services/comprehensive_audit_service.py`](backend/services/comprehensive_audit_service.py) | DB persistence, live streaming, `audit_type="aep_websdk"` branch (~2011) |
| [`backend/models.py`](backend/models.py) | `AnalyticsPresenceAuditDB`, `AnalyticsPresenceScenarioDB` |

### `auditor.py` responsibilities

1. Instantiate `AepWebSdkAuditEngine(db, shared_browser, shared_context)` (same as today).
2. Call `run_comprehensive_audit(url, audit_logger, interaction_filter_keys=...)`.
3. Return normalized `AepAuditResult` (scenario list + scores).
4. Optionally call a **persistence helper** extracted from `ComprehensiveAuditService._save_audit_data` so `audit()` can save when `request.persist=True`.

**Verdict rules (unchanged):**

- **FAIL (Dark Data)** — CTA clicked, no qualifying `web.webinteraction.linkClicks` + `linkClicks.value=1` in click window
- **WARN (Mistracked)** — partial/wrong XDM, page-view-only on non-navigating click
- **PASS** — full link-click contract met

### Integration point

[`comprehensive_audit_service.py`](backend/services/comprehensive_audit_service.py) `audit_type_val == "aep_websdk"` block (~2011) becomes:

```python
from services.aep_tag_system.system import AepTagSystem
result = await AepTagSystem(db).audit(AepAuditRequest(...))
```

---

## Method 2: `auto_heal()`

### What it does

For healable audit rows (`heal_supported=True`, recipe in `AEP_HEAL_RECIPES`), create or update Reactor rules via the Tags API when that fixes the gap.

### Compose from existing code

```mermaid
flowchart TD
  healFn["AepTagSystem.auto_heal()"] --> plan["aep_heal_plan.build_aep_heal_plan()"]
  plan --> recipes["AEP_HEAL_RECIPES + stamp_heal_supported"]
  healFn --> deploy["aep_heal_setup.run_aep_heal_fix()"]
  deploy --> tags["TagsClient (MockTagsClient / RealTagsClient)"]
  tags --> reactor["autotag_main.AutotagService → reactor.adobe.io"]
  deploy --> manifest["adobe_deploy_manifest → completion_details.aep_heal_manifest"]
  healFn -. optional .-> orch["AepHealOrchestrator.execute() deploy→proof→rollback"]
```

| Existing module | Role |
|-----------------|------|
| [`backend/services/aep_heal_plan.py`](backend/services/aep_heal_plan.py) | Recipe resolution, scoped rule names, `build_aep_heal_plan` |
| [`backend/services/aep_heal_setup.py`](backend/services/aep_heal_setup.py) | `run_aep_heal_fix` — DE + rule + rule_components + library publish |
| [`backend/services/tags_client.py`](backend/services/tags_client.py) | Reactor transport boundary (injectable) |
| [`backend/services/websdk_rules.py`](backend/services/websdk_rules.py) | Rule/DE payload builders |
| [`backend/services/websdk_publish.py`](backend/services/websdk_publish.py) | Library build/publish helpers |
| [`backend/services/aep_heal_orchestrator.py`](backend/services/aep_heal_orchestrator.py) | Optional closed-loop: deploy → runtime proof → auto-rollback on fail |
| [`backend/routers/autotag_routes.py`](backend/routers/autotag_routes.py) | `POST /api/autotag/aep/trigger-implementation` (~6117) |

### `healer.py` responsibilities

1. Load heal rows from `heal_context` (same shape as current `AepTriggerImplementationRequest`).
2. `build_aep_heal_plan(config, heal_context)` → ordered fixes.
3. `merge_aep_heal_manifest` + `run_aep_heal_fix(client, plan, manifest, opts)`.
4. Return `AepHealResult` with updated manifest.
5. **Phase 2 (optional flag):** `rollback_on_fail=True` → delegate to `AepHealOrchestrator.execute()` (currently test-only; wire behind `AEP_HEAL_CLOSED_LOOP=true`).

**Heal decision (unchanged):** only scenarios with a recipe in `AEP_HEAL_RECIPES` and `heal_supported != false`; Tier-1 adds new rule+DE, Tier-2 corrects firing (mock-only live today).

### Integration point

[`autotag_routes.py`](backend/routers/autotag_routes.py) `trigger_aep_implementation` background task calls `AepTagSystem(db).auto_heal(...)` instead of inline `execute_implementation` AEP branch.

---

## Method 3: `rollback_autoheal()`

### What it does

Reverse a prior AEP heal deploy: strip resources from library, republish, delete created rules/DEs, restore Tier-2 corrections.

### Compose from existing code

| Existing module | Role |
|-----------------|------|
| [`backend/services/aep_heal_setup.py`](backend/services/aep_heal_setup.py) | `run_aep_heal_rollback` (~L390+) |
| [`backend/services/adobe_deploy_manifest.py`](backend/services/adobe_deploy_manifest.py) | Manifest read/write, `rolled_back` flags |
| [`backend/routers/autotag_routes.py`](backend/routers/autotag_routes.py) | `POST /api/autotag/aep/rollback` (~6274) |

### `rollback.py` responsibilities

Thin wrapper around `run_aep_heal_rollback(client, manifest, scenario_ids?, property_id, publish_environment)` returning `AepRollbackResult`.

**Scopes (unchanged):** full manifest rollback vs per-scenario partial rollback.

### Integration point

[`autotag_routes.py`](backend/routers/autotag_routes.py) `aep/rollback` delegates to `AepTagSystem.rollback_autoheal(...)`.

---

## `AepTagSystem` class (`system.py`)

```python
class AepTagSystem:
    def __init__(self, db: Session, tags_client: TagsClient | None = None): ...

    async def audit(self, request: AepAuditRequest) -> AepAuditResult:
        return await self._auditor.run(request)

    async def auto_heal(self, request: AepHealRequest) -> AepHealResult:
        return await self._healer.run(request)

    async def rollback_autoheal(self, request: AepRollbackRequest) -> AepRollbackResult:
        return await self._rollback.run(request)
```

Inject `TagsClient` for testability (`MockTagsClient` default via `get_tags_client()`).

---

## Tests (backend)

Add under `backend/tests/aep_tag_system/`:

| Test file | Coverage |
|-----------|----------|
| `test_audit_verdicts.py` | PASS/WARN/FAIL mapping using fixture Edge payloads (reuse patterns from [`test_prescriptive_probe.py`](backend/tests/test_prescriptive_probe.py)) |
| `test_auto_heal_mock.py` | `MockTagsClient` — plan → deploy → manifest |
| `test_rollback_mock.py` | full + partial rollback manifest transitions |
| `test_system_integration.py` | `AepTagSystem` end-to-end with mocks |

---

## Frontend note (what to update for AEP)

Most AEP plumbing already exists; the new backend class does **not** require new UI concepts. Ensure these surfaces stay aligned:

| Area | File | Action |
|------|------|--------|
| Audit type selection | [`frontend/components/audit-platform-picker.tsx`](frontend/components/audit-platform-picker.tsx), [`url-list-audit-dialog.tsx`](frontend/components/url-list-audit-dialog.tsx) | Confirm `aep_websdk` is in `allowedTypes` wherever audits are started (some pages default to `adobe_launch` only — e.g. [`audit/page.tsx`](frontend/app/audit/page.tsx) lines 99–100) |
| Audit API | [`frontend/lib/audit-api.ts`](frontend/lib/audit-api.ts) | No change if audit still uses `audit_type: "aep_websdk"` on existing comprehensive-audit endpoint |
| Results table | [`frontend/components/audit-results-real.tsx`](frontend/components/audit-results-real.tsx) | Already reads scenarios via `getAuditScenarios`; Issue Type = Johari label from `status` |
| Deploy connection | [`frontend/lib/audit-deploy-connection.ts`](frontend/lib/audit-deploy-connection.ts) | Already handles `aep_websdk` → `isAepWebSdkConfigurationSaved` |
| Auto Heal service | [`frontend/lib/audit-auto-heal-service.ts`](frontend/lib/audit-auto-heal-service.ts) | Confirm heal calls `POST /api/autotag/aep/trigger-implementation` (not Launch route) when `deployPlatform === "aep_websdk"` |
| Rollback UI | [`frontend/components/audit-results-real.tsx`](frontend/components/audit-results-real.tsx) | Confirm rollback uses `POST /api/autotag/aep/rollback` for AEP heals |
| Configure form | [`frontend/components/auto-tag-configure-form.tsx`](frontend/components/auto-tag-configure-form.tsx) | Web SDK property + datastream + publish environment (prerequisite for Auto Heal) |
| Heal channel labels | [`frontend/lib/audit-heal-channel.ts`](frontend/lib/audit-heal-channel.ts) | Consider renaming "Launch heal" → "Tags heal" for AEP rows (cosmetic; not blocking) |

**No new frontend API contract** unless you add dedicated routes (not recommended — keep existing `/api/autotag/aep/*` and comprehensive audit endpoints).

---

## Migration strategy

1. **Add package** — interface + types + thin wrappers (no caller changes).
2. **Switch callers** — `ComprehensiveAuditService` + `autotag_routes` delegate to `AepTagSystem`.
3. **Extract persistence** — small helper from `ComprehensiveAuditService` so `audit()` owns save semantics.
4. **Optional** — wire `AepHealOrchestrator` behind env flag for closed-loop auto-heal.
5. **Deprecate** — mark direct `run_aep_heal_fix` / engine imports in routers as internal; public surface = `IAepTagSystem`.

---

## Out of scope (explicit)

- Rewriting Playwright CTA logic (stays in `cta_tracking_engine.py`)
- Live Tier-2 `correct_firing_rule` (still mock-only)
- Launch Analytics heal (`launch_auto_heal/`) — separate system
- New DB tables — reuse `analytics_presence_*` + `completion_details.aep_heal_manifest`
