# Auto Heal, Prove Heal & Rollback — Implementation Plan

> **Scope:** Backend closed-loop remediation only — Auto Heal deploy → runtime proof (prove heal) → rollback.
>
> **Out of scope:** Audit Engine detection/classification (separate plan), full UI redesign, Define Goals editor routing, deploy-approvals product redesign.
>
> **Test conventions:** Backend unit/integration tests use `pytest` under `Acclerator-XDR-Web-App/backend/tests/`. Prefer red→green: write failing tests that reproduce each defect before applying the fix.
>
> **Product paths:** `Acclerator-XDR-Web-App/backend/core/heal/`, `core/proof/`, `core/rollback/`, `core/platform/{launch,gtm,aep_websdk}/`, `controllers/autotag_controller.py`.

---

# Part A — Current State, Problems, Impact & Target Design

## A.1 What is currently there (architecture that exists)

TrueMeasure Auto Heal follows this intended spine:

```
Audit FAIL rows selected
  → Frontend audit-auto-heal-service (platform branch)
  → POST /api/autotag/{adobe|gtm|aep}/trigger-implementation
  → HealOrchestrator (facade)
  → Platform HealExecutor (Launch / GTM / AEP)
       → Deploy vendor artifacts (rules, tags, DEs, sendEvent, …)
       → Persist heal manifest (created / updated / prior_state / pre_snapshot)
       → Publish library or container version
  → Optional deferred runtime proof job (if auto_verify / proof_requested)
  → On definitive proof FAIL + rollback_on_fail → RollbackOrchestrator
  → Manual rollback APIs also available per platform
```

### What is already logically sound

| Capability | Where | Why it is correct |
|------------|-------|-------------------|
| Manifest-first rollback | Launch `adobe_heal_history`, GTM heal history, AEP heal manifest | You can only safely undo what was recorded |
| Platform plugins | `PlatformRegistry` + Launch / GTM / AEP heal, proof, publish, rollback | Vendor APIs and artifact models differ; adapters are the right pattern |
| Deferred proof after publish | Launch / GTM / AEP `*_deferred_proof_enabled` + proof job | Runtime proof before the library/version is live is meaningless |
| Inconclusive ≠ auto-rollback | `core/proof/contracts.py::should_auto_rollback` | Avoids rolling back on timeouts / bot blocks / low confidence |
| Launch full vs partial rollback | Option B republish pre-heal library; Option A surgical disable/restore | Full snapshot rollback is safer for full heals; partial needs surgical edits |
| AEP preview + plan fingerprint | `/aep/heal-preview` + drift 409 on trigger | Prevents stale UI plans from deploying |
| Interaction buckets (Launch) | 7 coarse profiles: page_load, click, scroll, form, hover, search, video | Interaction *shape* differs; payload comes from XDR/contract — correct separation |

### How production actually runs today

Production trigger routes (`autotag_controller.py`) hardcode for Adobe, GTM, and AEP:

- `skip_proof: True`
- `skip_publish_proof: True` (where applicable)

So:

1. **Publish and proof are owned inside each platform executor / deferred job**, not by `HealOrchestrator`’s prove → `rollback_on_fail` block.
2. `HealOrchestrator`’s inline prove + rollback-on-fail path (which *does* thread `db` correctly) is **dead for production** Launch/GTM/AEP heals.
3. The live auto-rollback path is `core/proof/orchestrator.py` after a deferred proof job — and that path is broken (see A.2).

---

## A.2 What is wrong, why, and impact

### Defect 1 — Deferred-proof auto-rollback is a silent no-op (P0)

**Where**

- `backend/core/proof/orchestrator.py` — `_default_rollback` builds `scope` with `config_id` / `project_id` / `implementation_id` only — **no `db`**, no full manifest, no `scenario_ids`.
- `backend/core/platform/launch/rollback_executor.py` (and GTM equivalent) — if `scope["db"]` is missing, returns `{ success: False, skipped: True, reason: "missing_db_in_scope" }`.
- Proof result can still set `rolled_back = True` when the callback returns without throwing.

**Why it is wrong**

Rollback that claims success (or “rolled_back”) without contacting Adobe/GTM/AEP is a lie. The one path that threads `db` correctly (`HealOrchestrator`) never runs in production because of `skip_proof=True`.

**Impact**

- Enabling `HEAL_PROOF_ROLLBACK_ON_FAIL` does **not** protect production.
- Bad heals can remain live while operators believe they were reverted.
- Highest operational severity in this subsystem.

---

### Defect 2 — Manifest stamped `verified` before proof runs (P0)

**Where**

- `backend/core/heal/launch/core/history.py` — `build_heal_manifest_from_completion` calls `finalize_manifest_for_storage(..., status="verified")` immediately after deploy, before deferred proof.

**Why it is wrong**

Contradicts the canonical lifecycle in `core/heal/verification_status.py` (`PUBLISHED_UNVERIFIED` → `VERIFYING` → `VERIFIED` / `PROOF_FAILED` / …). Also contradicts `HealOrchestrator._record_manifest` guidance: do not default storage to verified without proof.

**Impact**

- Heal history / UI / exports can show “verified” for unpublished-proof or failed-proof heals.
- False confidence; breaks auditability of remediation.

---

### Defect 3 — Two competing prove→rollback owners; production uses the broken one (P0)

**Where**

- Controllers: always `skip_proof=True` → orchestrator prove/rollback skipped.
- Executors: schedule deferred proof; proof job uses broken `_default_rollback`.
- AEP/Launch also have inline prove/rollback branches gated off by `skip_proof`.

**Why it is wrong**

Architecture docs and code comments describe a unified HealOrchestrator closed loop. Reality is a second, incomplete path. Maintainers cannot reason about which contract is live.

**Impact**

- Dead code looks like safety; live code lacks safety.
- Fixes applied to the orchestrator path do not protect production heals.

---

### Defect 4 — Auto-rollback scope is ambiguous / too large (P0/P1)

**Where**

- Launch `execute_adobe_rollback` infers full vs partial from empty `scenario_ids` → can set `include_base=True` and roll Global/base rules.
- Proof `_default_rollback` never forwards `scenario_ids` / `row_keys`.
- GTM scopes by `event_names`; FE often sends all-or-nothing (`includeBase` only). AEP/Launch use `scenario_ids`.

**Why it is wrong**

A single-row proof failure must not become a full-property rollback by default. Cross-platform scope vocabularies are incompatible with no shared contract.

**Impact**

- Blast radius too large after auto-rollback is fixed (Defect 1).
- GTM cannot reliably do partial rollback from the product path.

---

### Defect 5 — Runtime proof can prove the wrong element (P1)

**Where**

- `proof_service.py` metric-match fallback builds contracts **without `element_context`**.
- Click/hover proof drivers fall back to first visible button/link on the page.

**Why it is wrong**

Proof must verify the **healed** control, not an arbitrary interactive element. False PASS/FAIL undermines “prove heal.”

**Impact**

- Heal marked verified on unrelated beacon.
- Or fail when the healed element never fired because the wrong DOM node was exercised.

---

### Defect 6 — Side-effecting proof interactions on live URLs (P1)

**Where**

- Launch proof drivers for form / search / video can `requestSubmit()`, fill real fields, play media against `contract.source_url` (customer staging/prod).

**Why it is wrong**

Proof should assert tracking fired, not create leads, distort analytics, or mutate customer sites.

**Impact**

- Operational / compliance risk every time auto-verify runs Form/Search/Video heals.

---

### Defect 7 — Platform prove/rollback parity gaps (P1/P2)

| Platform | Gap |
|----------|-----|
| **GTM** | Proof largely page-load-passive; click/form heals often unprovable but still called “prove.” Rollback scope not wired per-row from FE. No preview/fingerprint. |
| **AEP** | Stronger proof + preview, but same dead inline prove path and shared deferred-rollback `db` bug. |
| **Launch** | Richest path, but status lie + wrong-element proof + side effects + broken auto-rollback. |

**Impact**

Same product promise (“heal → prove → roll back”) means three different safety levels. Not a coherent remediation lifecycle.

---

## A.3 Suggested changes (summary)

1. **One live closed-loop owner:** deferred proof jobs own prove + auto-rollback for production; orchestrator either delegates to the same helpers or stops advertising a second path.
2. **Make auto-rollback real:** always supply DB + full manifest + surgical scope; never claim rollback on skip.
3. **Honest verification status machine** end-to-end, including restamp after deferred proof.
4. **Shared `RollbackScope`** across Launch / GTM / AEP.
5. **Prove the healed row:** carry `element_context`; safe non-committing proof for form/search/video.
6. **GTM prove honesty:** interaction drivers **or** explicit `UNVERIFIABLE` — never silent “verified.”
7. **Keep deploy logic** — do not rewrite Reactor/GTM/AEP create/update unless a specific deploy bug blocks prove/rollback.

---

## A.4 Why the suggested design is logically and architecturally valid

| Principle | Why it is valid |
|-----------|-----------------|
| Manifest-based undo | Industry-standard for configuration remediation; already partially implemented |
| Prove after publish | Analytics proof is a runtime property of a published library/version |
| Fail closed on rollback inability | Better to surface ERROR than leave bad tags with a green “rolled back” flag |
| Surgical default rollback | Least privilege / least blast radius; full rollback is an explicit operator choice |
| Platform adapters, shared lifecycle | Same states (`PUBLISHED_UNVERIFIED` → … → `ROLLED_BACK`); different I/O — matches existing plugin architecture and Target Logical Architecture intent |
| Observed proof over text heuristics | Aligns with measurement assurance: evidence from beacons/XDM/collect, not CSS class names |
| Inconclusive ≠ rollback | Preserves availability when proof environment is flaky |

This is **not** a greenfield rewrite. It is completing the closed loop the codebase already claims, and removing false signals that make the incomplete loop look complete.

---

## A.5 Architecture diagram — correct vs incorrect

```
                    ┌─────────────────────────────────────┐
                    │  CORRECT (keep)                     │
                    │  Deploy + Manifest + Publish         │
                    │  Platform adapters                  │
                    │  Deferred proof after publish       │
                    │  Inconclusive ≠ auto-rollback       │
                    └──────────────┬──────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│  BROKEN WIRING (must fix)                                        │
│                                                                  │
│  Controllers: skip_proof=True ──► Orchestrator prove/RB  DEAD    │
│                                                                  │
│  Deferred proof FAIL ──► _default_rollback (no db)               │
│       ──► skipped: missing_db_in_scope                           │
│       ──► rolled_back=True (LIE)          ◄── P0                 │
│                                                                  │
│  history.py status="verified" at deploy   ◄── P0                 │
│  Auto-RB without scenario_ids → full blast ◄── P0/P1             │
│  Proof without element_context            ◄── P1                 │
│  Form/search real submit on live URL      ◄── P1                 │
│  GTM prove incomplete / scope mismatch    ◄── P1/P2              │
└──────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│  TARGET (single lifecycle, all platforms)                        │
│                                                                  │
│  APPLY → manifest PUBLISHED_UNVERIFIED                           │
│    → PROVE (contract of healed row)                              │
│         PASS  → VERIFIED                                         │
│         FAIL  → surgical ROLLBACK → ROLLED_BACK                  │
│         INCONCLUSIVE → leave published, flag human               │
│                                                                  │
│  Rollback always: db + full manifest + RollbackScope             │
│  Status never VERIFIED until proof PASS                          │
└──────────────────────────────────────────────────────────────────┘
```

---

# Part B — Phase-Wise Implementation Plan

## Guiding rules for implementers

1. **Do not rewrite heal deploy** unless a phase explicitly requires a surgical change to wire proof/rollback.
2. **Red → green:** each phase lists tests that fail on current code before the fix.
3. **Platform order within a phase:** Launch first (richest path + clearest bugs), then GTM, then AEP (same contracts, fewer net-new behaviors).
4. **Ship P0 before uncapping any “auto-rollback on proof fail” feature flags in production.**

---

## Phase 0 — Fixtures, Status Vocabulary Lock & Baseline Tests

### Problem
Defects were found by code review; production cannot enable rollback-on-fail safely without a regression harness.

### Changes

**0.1 Canonical status contract doc-in-code**

- Treat `backend/core/heal/verification_status.py` as the single vocabulary: `DEPLOYING`, `PUBLISHED_UNVERIFIED`, `VERIFYING`, `VERIFIED`, `PROOF_FAILED`, `PROOF_INCONCLUSIVE`, `ROLLBACK_PENDING`, `ROLLED_BACK`.
- Add a short module docstring mapping: when each state is written, by which component (executor vs proof job vs rollback).

**0.2 Fixtures — `backend/tests/fixtures/heal/`**

- `launch_heal_manifest_completed.json` — created/updated rules/DEs + `publish.pre_snapshot` + heal_context with `scenario_ids`
- `gtm_heal_manifest_completed.json` — created/updated tags/triggers + `pre_snapshot.version_id`
- `aep_heal_manifest_completed.json` — created/updated + scenario_ids
- `proof_fail_payload.json` / `proof_pass_payload.json` / `proof_inconclusive_payload.json`
- `heal_row_click_with_element_context.json` / `heal_row_click_metric_match_no_context.json`

**0.3 Fake platform clients**

- Mock Adobe Reactor / GTM API / AEP Tags clients that record `disable_rule`, `restore_de`, `delete_tag`, `republish` calls for assertion in integration tests.

### Tests

- `backend/tests/test_heal_verification_status_vocab.py` — normalize aliases; assert unknown raw status maps safely.
- Fixture load smoke tests.

### Acceptance criteria

- Fixtures load; vocabulary tests pass; subsequent phases’ defect tests are written against these fixtures and **fail on current code**.

---

## Phase 1 — Make Auto-Rollback Real (P0)

### Problem
Deferred proof auto-rollback silently no-ops without `db` / full manifest.

### Changes

**1.1 Fix `_default_rollback` — `backend/core/proof/orchestrator.py`**

```python
# Required behavior (illustrative):
async def _default_rollback(req: ProofRequest, proof: Dict[str, Any]) -> Any:
    with get_db_session() as db:
        manifest = load_heal_manifest_for_implementation(
            db,
            platform=req.platform,
            config_id=req.config_id,
            implementation_id=req.implementation_id,
        )
        if not manifest:
            raise RollbackUnavailableError("manifest_not_found")
        scope = {
            "db": db,
            "config_id": req.config_id,
            "project_id": req.project_id,
            "implementation_id": req.implementation_id,
            "scenario_ids": list(req.scenario_ids or []),
            "row_keys": list(req.row_keys or []),
            "include_base": False,  # surgical default
        }
        return await RollbackOrchestrator().rollback_async(
            platform=req.platform,
            manifest=manifest,
            scope=scope,
        )
```

**1.2 ProofRequest fields**

- Ensure `ProofRequest` / `build_*_proof_request` adapters (`core/proof/adapters.py`) carry `scenario_ids` / `row_keys` from heal_context into the job.

**1.3 Honest `rolled_back` flag**

- Set `result.rolled_back = True` **only if** rollback return indicates actual success (`success is True` and not `skipped`).
- If skipped / missing db / missing manifest: `rolled_back = False`, `verification_status` stays `PROOF_FAILED` (or `ROLLBACK_PENDING` then fail), evidence includes `rollback_error`.

**1.4 Fail loud in platform rollback executors**

- Launch / GTM / AEP `revert*`: missing `db` when required → raise (or return non-success without being treated as completed rollback). Prefer raise in the proof path so errors surface in logs/job status.
- Do not change successful manual rollback API behavior when callers already pass `db`.

**1.5 Manifest loader helper**

- Add `core/heal/manifest_store.py` (or extend existing history modules) with `load_heal_manifest_for_implementation(db, platform, config_id, implementation_id)` for Launch (`adobe_heal_history`), GTM, AEP.

### Unit tests — `backend/tests/test_proof_auto_rollback.py`

- `test_default_rollback_opens_db_and_loads_manifest` *(fails before fix)*
- `test_rolled_back_false_when_missing_db_scope` *(fails before fix — today can claim rolled_back)*
- `test_inconclusive_never_calls_rollback` (existing policy lock)
- `test_scenario_ids_forwarded_to_rollback_scope` *(fails before fix)*

### Integration tests — `backend/tests/test_proof_rollback_launch_integration.py`

- Mock Reactor: heal manifest present → proof FAIL → assert disable/republish APIs called.
- Same pattern stubs for GTM (`test_proof_rollback_gtm_integration.py`) and AEP.

### Acceptance criteria

- Enabling rollback-on-fail with a definitive PROOF_FAILED actually invokes platform revert with a DB session.
- No code path sets `rolled_back=True` on a skipped rollback.

---

## Phase 2 — Honest Verification Status Lifecycle (P0)

### Problem
Heal history is stamped `verified` at deploy time; deferred proof completion does not reliably restamp storage.

### Changes

**2.1 Stop hardcoding verified — `backend/core/heal/launch/core/history.py`**

- `build_heal_manifest_from_completion`: default status / `verification_status` = `PUBLISHED_UNVERIFIED` (or `VERIFYING` if `proof_job_id` already scheduled in the same write).
- Never pass `status="verified"` unless proof already PASSed in the same call (should not happen at deploy completion).

**2.2 Restamp on proof job completion — `core/proof/orchestrator.py` + persistence**

- On VERIFIED / PROOF_FAILED / PROOF_INCONCLUSIVE / ROLLED_BACK: update the heal history / manifest record for that `implementation_id` / `config_id`.
- Use `core/heal/verification_status.py` helpers only.

**2.3 Align GTM and AEP storage**

- Same vocabulary when writing GTM heal history and AEP heal manifest completion details.
- Grep for `status=\"verified\"` under `core/heal/` and `core/platform/` and eliminate unverified defaults.

**2.4 HealOrchestrator storage**

- Keep existing PUBLISHED_UNVERIFIED correction logic; ensure it remains consistent when orchestrator *does* run proof (tests / non-production callers).

### Unit tests — `backend/tests/test_heal_manifest_status_lifecycle.py`

- `test_launch_manifest_after_deploy_is_published_unverified` *(fails before fix)*
- `test_proof_pass_restamps_verified`
- `test_proof_fail_restamps_proof_failed`
- `test_rollback_success_restamps_rolled_back`

### Acceptance criteria

- No heal history entry is `VERIFIED` without a recorded proof PASS.
- Deferred proof completion updates durable storage, not only an ephemeral background-task return dict.

---

## Phase 3 — Unified Rollback Scope Contract (P0/P1)

### Problem
Empty `scenario_ids` can trigger full Launch rollback; GTM uses different keys; proof jobs do not pass scope.

### Changes

**3.1 Introduce `RollbackScope` — `backend/core/rollback/scope.py`**

```python
# Conceptual shape (interfaces preferred over enums):
{
  "scenario_ids": [...],
  "row_keys": [...],
  "event_names": [...],      # optional; GTM may derive from scenarios
  "include_base": False,     # default False
  "full_rollback": False,    # explicit; never inferred from empty lists alone
}
```

Rules:

- Auto-rollback from proof: `full_rollback=False`, `include_base=False`, must include scenario/row identifiers from the proof request when available.
- Empty scenario list + `full_rollback=False` → no-op or error (“nothing in scope”), **not** full property rollback.
- Explicit `full_rollback=True` or operator API flag required for Option B / include_base full undo.

**3.2 Launch — `execute_adobe_rollback`**

- Remove silent inference that empty `scenario_ids` ⇒ full/`include_base=True` for auto-rollback callers.
- Keep operator/manual full rollback behind explicit flags (document the API params on `/adobe/rollback`).

**3.3 GTM — map scenarios → event_names**

- In `GtmRollback` / `execute_gtm_rollback`, accept `scenario_ids`/`row_keys` and resolve to `event_names` via heal_context / manifest metadata.
- Update FE `rollbackGtmAutoHealDeploy` / autotag API client later if needed; backend must accept scope even if FE still sends only `includeBase` (document interim).

**3.4 AEP**

- Already scenario-scoped; ensure proof auto-rollback uses the same `RollbackScope` object.

**3.5 Wire ProofRequest → RollbackScope** in Phase 1 helpers (complete any leftover gaps).

### Unit tests — `backend/tests/test_rollback_scope.py`

- `test_empty_scenario_ids_does_not_imply_full_launch_rollback` *(fails before fix)*
- `test_auto_rollback_default_include_base_false`
- `test_gtm_scenario_ids_map_to_event_names`
- `test_explicit_full_rollback_flag_required_for_include_base`

### Acceptance criteria

- Proof-driven rollback is surgical by default on all three platforms.
- Full rollback is intentional and explicit.

---

## Phase 4 — Single Closed-Loop Owner (remove dead ambiguity)

### Problem
Orchestrator prove/rollback and deferred-job prove/rollback disagree; controllers always skip orchestrator proof.

### Changes

**4.1 Decide and document the production contract**

**Chosen contract (this plan):**

- Production heals: **deferred proof jobs** own prove + auto-rollback (Phases 1–3).
- `HealOrchestrator` may still expose `_prove` / `rollback_on_fail` for tests and non-production callers, but must call the **same** shared helpers as the proof job (`run_proof` + shared rollback helper), not a divergent implementation.

**4.2 Controllers**

- Keep `skip_proof=True` on trigger routes **only if** executors schedule deferred proof when `auto_verify` / `proof_requested` is set (current intent).
- Add an assert/log metric: if `auto_verify` and deferred proof was not scheduled (env flags off), return / persist `PUBLISHED_UNVERIFIED` with reason `proof_not_scheduled` — never imply verifying.

**4.3 Remove or gate dead inline paths**

- AEP `plugin_heal_executor` inline prove/rollback: either delete, or call shared helpers when `run_proof=True` and `skip_proof` is not set — no third behavior.
- Launch closed-loop `InteractionHealOrchestrator` mid-deploy rollback handlers: register real handlers **or** remove aspirational `_attempt_rollback` that always no-ops.

**4.4 Capabilities honesty — `capabilities.py`**

- Split or document: `proof_deferred`, `proof_inline`, `rollback_on_proof_fail` so callers do not assume synchronous prove.

### Tests — `backend/tests/test_heal_closed_loop_contract.py`

- `test_production_config_skip_proof_still_schedules_deferred_when_auto_verify`
- `test_orchestrator_and_proof_job_share_rollback_helper`
- `test_auto_verify_without_env_flags_leaves_published_unverified`

### Acceptance criteria

- One rollback implementation used by production proof failure.
- Code and capabilities matrix describe the same reality.

---

## Phase 5 — Prove the Healed Interaction (P1)

### Problem
Metric-match contracts omit `element_context`; click/hover proof can hit the wrong DOM node; form/search/video can mutate live sites.

### Changes

**5.1 Carry element context — Launch proof contract build**

- `backend/core/heal/launch/proof_service.py` (and contract bridge): when falling back to Define-Goals metric match, copy `element_context` / `placement_id` / selector from the heal row / audit scenario evidence into the runtime proof contract.
- Persist these fields on heal_rows at heal trigger time if missing (from audit scenario payload).

**5.2 Click / hover drivers — `backend/core/heal/launch/core/proof_drivers/scripts.py`**

- If selector/`placement_id` missing: proof status = `PROOF_INCONCLUSIVE` or fail with explicit reason `missing_element_context` — **do not** generic-click first button for a PASS.
- Optional: allow generic click only under an explicit test flag, never for production auto-verify.

**5.3 Safe side-effect mode**

- Form / search: prefer dispatching events / `preventDefault` submit interception so dataLayer/beacon can fire without committing navigation/lead.
- Video: play with muted/local element only; no requirement to leave media playing.
- Config flag `HEAL_PROOF_ALLOW_SIDE_EFFECTS` default **false**.

**5.4 GTM prove honesty**

- If event is not page-load-provable and no interaction driver exists: return `PROOF_INCONCLUSIVE` / `UNVERIFIABLE`, not PASS.
- Plan follow-on (Phase 6) for GTM click/form drivers; do not block Phase 5 Launch safety.

### Unit tests — `backend/tests/test_heal_proof_element_context.py`

- `test_metric_match_contract_includes_element_context` *(fails before fix)*
- `test_missing_element_context_does_not_generic_click_pass` *(fails before fix)*
- `test_form_proof_default_non_committing`

### Integration — `backend/tests/test_heal_proof_click_targets_selector.py`

- Local fixture HTML with two buttons; healed selector is button B; assert proof interaction hits B.

### Acceptance criteria

- No production auto-verify PASS from generic first-button fallback.
- Form/search proof does not submit leads by default.

---

## Phase 6 — Platform Parity Completions (P1/P2)

### Problem
GTM/AEP/Launch share the lifecycle verbally but not in prove/rollback/preview capability.

### Changes

**6.1 GTM interaction proof (optional drivers) or permanent UNVERIFIABLE policy**

- Minimum for this phase: document and enforce policy from 5.4 in `GtmProofDriver`.
- Stretch: add click/form proof drivers mirroring Launch bucket scripts (behind the same side-effect flag).

**6.2 GTM rollback API + FE scope**

- Backend: accept `scenario_ids` / `row_keys` on `/gtm/rollback`.
- Frontend (`audit-auto-heal-service.ts`): when issuing rollback, pass healed scenario identifiers (backend-only plan may stub API tests first).

**6.3 GTM preview / fingerprint (parity with AEP)**

- Extract or mirror AEP preview fingerprint pattern for GTM heal plan; trigger returns 409 on drift.
- Can be a later sub-phase if P0 capacity is constrained — mark as **6.3 optional** but specify interface so it is not forgotten.

**6.4 AEP**

- Confirm Phase 1–3 apply; remove dead inline prove branch or wire to shared helpers (Phase 4).
- Keep fingerprint gate as the reference implementation.

**6.5 Launch**

- Confirm Option B only when `full_rollback=True`; Option A for surgical proof failures.

### Tests

- `backend/tests/test_gtm_proof_unverifiable_non_pageload.py`
- `backend/tests/test_gtm_rollback_scenario_scope.py`
- `backend/tests/test_aep_heal_closed_loop_status.py`
- Optional: `test_gtm_heal_preview_fingerprint_drift_409`

### Acceptance criteria

- All three platforms write the same verification_status vocabulary.
- GTM never reports VERIFIED for interactions it did not execute.
- Surgical rollback works for GTM when scenario/event scope is provided.

---

## Phase 7 — Observability, Activity Log & Regression Gate

### Problem
Silent skips and false statuses are hard to detect in production.

### Changes

**7.1 Structured logging / activity**

- Log events: `heal_deploy_complete`, `proof_scheduled`, `proof_finished`, `rollback_started`, `rollback_succeeded`, `rollback_skipped`, `rollback_failed` with platform, config_id, implementation_id, scenario_ids, verification_status.
- Activity log category deploy: record real rollback outcomes (not HEAL_ORCHESTRATOR-only).

**7.2 Metrics (optional but recommended)**

- Counters: proof_pass / proof_fail / proof_inconclusive / rollback_success / rollback_skip / rollback_error.

**7.3 Regression suite — `backend/tests/test_heal_rollback_regression_suite.py`**

Golden matrix:

| Case | Expected |
|------|----------|
| Deploy only, no auto_verify | PUBLISHED_UNVERIFIED, no proof job |
| Deploy + auto_verify + PASS | VERIFIED |
| Deploy + auto_verify + FAIL + rollback_on_fail | PROOF_FAILED then ROLLED_BACK; mock vendor revert called |
| Deploy + FAIL + rollback_on_fail but DB down | PROOF_FAILED, rolled_back=False, error evidence |
| INCONCLUSIVE | no rollback |
| Click heal without element_context | not VERIFIED via generic click |

**7.4 CI**

- Add new test modules to backend CI; no external Adobe/Google — mocks only.

### Acceptance criteria

- Operators can tell from logs/DB whether rollback actually ran.
- Regression suite fails if silent skip or premature VERIFIED returns.

---

## Phase execution order & dependencies

```
Phase 0  Fixtures & vocabulary
   │
   ├─► Phase 1  Auto-rollback real          ─┐
   ├─► Phase 2  Honest status lifecycle     ─┼─► production-safe closed loop
   ├─► Phase 3  RollbackScope                ─┘
   │
   ├─► Phase 4  Single owner / dead-path cleanup  (after or with 1–3)
   │
   ├─► Phase 5  Proof element targeting & safe interactions
   │
   ├─► Phase 6  GTM/AEP/Launch parity
   │
   └─► Phase 7  Observability & regression gate
```

Phases 1–3 are the minimum shippable correctness package. Do **not** enable `HEAL_PROOF_ROLLBACK_ON_FAIL` in production until Phase 1 + 2 + 3 pass their integration tests.

---

## Explicitly out of this plan

- Rewriting Launch/GTM/AEP deploy rule/tag creation logic from scratch
- Audit Engine click→hover misclassification (see `TAG_DIAGNOSTICS_FIX_IMPLEMENTATION_PLAN.md`)
- Large-crawl freeze / depth caps
- Full Approvals UX
- Define Goals editor router remount

---

## Risk notes

- **Phase 1** will start *actually* rolling back failed heals when the flag is on — ensure staging validation before production flag enablement.
- **Phase 2** may change UI labels from “verified” to “published unverified” for existing in-flight semantics; communicate that this is truthfulness, not a product regression.
- **Phase 5** may increase `PROOF_INCONCLUSIVE` rates until element_context is populated on heal rows — better than false VERIFIED.
- **Phase 6.3** (GTM preview) is the largest additive feature; ship after P0 closed loop if capacity is limited.

---

## What a developer accomplishes by executing this plan

They make Auto Heal’s closed loop **true**: after a heal deploys, proof results honestly update status, and a definitive proof failure triggers a **real**, surgically scoped vendor rollback with a loaded manifest and DB session — never a silent skip marked as success. Launch, GTM, and AEP share one verification and rollback-scope contract while keeping platform-specific deploy adapters. Proof exercises the healed control safely (no generic wrong-element PASS, no default live form submits). Finally, a regression suite and structured logs lock the behavior so “heal → prove → roll back on fail” remains trustworthy as the code evolves.
