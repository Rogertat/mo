# Auto-Heal — Completion Work Breakdown Structure (WBS)

**Version:** 1.0.0
**Date:** 2026-06-24
**Scope:** Finish and harden Auto-Heal end-to-end — Adobe Launch (Analytics) path to production-grade, achieve frontend/rollback parity, and build the AEP Web SDK heal path behind a switch.
**Owner:** _TBD_
**Status legend:** ✅ Done · 🟡 Partial · 🔴 Gap · 🔒 Blocked (credentials) · 🆕 New build

> **How this WBS was derived:** by reading the live code, not just the docs. Key finding to act on first: **the code is ahead of the documentation.** The integrity-modules doc (`docs/Adobe-Launch-Auto-Heal-Integrity-Modules.md`, dated 2026-06-16) labels Modules 4, 6, 8, 13 as "Gap/Partial," but those validators/proof functions are now **implemented, wired, and unit-tested** in code. Plan from this WBS, not from that doc's status column (WP 9.1 fixes the doc).
>
> Line numbers (e.g. `~L216`) are **approximate anchors** — they drift as the large files change. Trust the **file + function name**.

---

## 1. Executive summary

Auto-Heal closes the loop **FIND → FIX → CHECK → UNDO**: the app scans a site, finds broken analytics tracking, rebuilds the missing tracking inside Adobe automatically, proves the fix works by re-testing, and can roll it back.

| Platform | State today | This WBS brings it to |
|---|---|---|
| **Google GTM** | ✅ Most complete (deploy + rollback + records) | (reference baseline — not in scope except parity) |
| **Adobe Launch (Analytics)** | 🟡 Core works; ~6 integrity gaps; UX partial | ✅ Production-grade, verified, full UX + rollback |
| **AEP Web SDK** | 🔴 Detection only; heal not built; 🔒 API 403 | 🆕 Built behind a mock switch, flips on when entitled |

**Effort estimate:** ~**94 person-days** (≈ 18–20 weeks for 1 engineer; ≈ 7–9 weeks for a 3-person squad). Ranges and assumptions in §9.

**Critical path (testable today with current Adobe Tags keys):** WP 1 → WP 2.1 (RSID) → WP 3.1 (atomic update) → WP 4 (proof + score) → WP 5.1 (status UX) → WP 7 (rollback) → WP 8 (QA).

---

## 2. Verified current state (truth table)

Status = what's actually in the code now (verified by call-sites + tests), **not** the doc's column.

| # | Integrity module | Doc says | **Verified in code** | Files (primary) |
|---|---|---|---|---|
| 1 | Send Beacon assembly | Implemented | ✅ Builder + gates wired | `services/adobe_launch_rule_components.py` |
| 2 | **RSID validation** | Gap | 🔴 Only empty-RSID skip; **no Adobe API existence/access check** | `autotag_main.py`, `routers/autotag_routes.py` |
| 3 | Extension revision skip | Partial | 🟡 `prepare_launch_resources_for_library` present | `autotag_main.py` |
| 4 | Runtime `/b/ss/` beacon | Gap | ✅ **Captures `/b/ss/`, parses `events=`/`vN=`** (ahead of doc) | `services/adobe_heal_runtime_proof.py` |
| 5/5b | Data-layer runtime | Gap | 🟡 Captured but `requires_data_layer_runtime=False` for Launch (non-blocking by design) | `services/adobe_heal_runtime_proof.py` |
| 6 | Data-element dependency | Gap | ✅ **`validate_data_element_dependencies` wired + tested** (ahead of doc) | `services/adobe_launch_rule_components.py` |
| 7 | Event-trigger validation | Gap | 🟡 Structural chain enforced; runtime trigger partial | `adobe_launch_rule_components.py`, runtime proof |
| 8 | Analytics var mapping | Partial | ✅ **`validate_analytics_mapping_completeness` wired + tested** (ahead of doc) | `services/adobe_launch_rule_components.py` |
| 9 | **Safe rule update** | Gap | 🟡 Validates new chain in-memory before replace; **atomicity not guaranteed** | `autotag_main.py` `refresh_rule_components` |
| 10 | Host validation | Partial | 🟡 Existence checked; **host health/expiry not** | `autotag_main.py` |
| 11 | **Env consistency drift** | Gap | 🔴 **No drift comparison** | `autotag_main.py` |
| 12 | Duplicate resource dedup | Partial | 🟡 `merge_launch_library_resource_ids` present | `autotag_main.py` |
| 13 | Analytics collection proof | Gap | ✅ **`derive_analytics_proof_status` multi-layer verdict** (ahead of doc) | `services/adobe_heal_runtime_proof.py` |
| 14 | Manifest & doc alignment | Partial | 🟡 Backend preview/manifest done; **frontend preview not wired** | `adobe_deploy_manifest.py`, `routers/autotag_routes.py` |
| — | **AEP Web SDK heal** | P6 | 🔴🔒 Detection only; heal path skips scope; API 403 | `aep_websdk_audit_engine.py`, `autotag_main.py` |
| — | **Adobe heal UX/records parity** | — | 🟡 Records localStorage-first; status cell GTM-centric | `frontend/lib/audit-heal-records.ts`, `components/audit-results-real.tsx` |

**Genuine remaining work** = Modules **2, 11** (true gaps) · **9, 10, 14, 5b/7** (finish partials) · **AEP heal** (new) · **frontend parity + server-sync** · **doc realignment**.

---

## 3. Scope

**In scope:** Adobe Launch heal correctness/robustness; runtime proof completeness; health-score integrity; frontend heal UX + records server-sync; Adobe rollback parity; AEP Web SDK heal (mock-switched); testing; observability; doc realignment; secret hygiene.

**Out of scope:** Re-building the GTM path (reference only); editing customer websites (heal cannot change site HTML/data layer — surfaced as guidance); the AEP entitlement request itself (org/admin action — see `docs/AEP-Build-Now-Strategy.md`).

**Assumptions:** Adobe Tags/Launch (Reactor) keys work today; a throwaway test Launch property is available for QA; AEP heal can be built but not run for real until the AEP API entitlement + sandbox are granted.

---

## 4. Target architecture (representation)

```mermaid
flowchart TB
  subgraph FE["Frontend (Next.js)"]
    A1["Audit Results table<br/>audit-results-real.tsx"]
    A2["Blockers dialog<br/>audit-adobe-heal-blockers-dialog.tsx"]
    A3["Heal confirm + PREVIEW (WP5.2)<br/>send-beacon-preview"]
    A4["Status cell<br/>audit-heal-status-cell.tsx"]
    A5["Heal records (+server sync WP5.3)<br/>audit-heal-records.ts"]
  end
  subgraph API["Backend API (FastAPI) routers/autotag_routes.py"]
    B1["/adobe/trigger-implementation"]
    B2["/adobe/heal/send-beacon-preview"]
    B3["/adobe/heal/runtime-proof"]
    B4["/adobe/heal-impact"]
    B5["/adobe/heal-verification"]
    B6["/adobe/rollback"]
  end
  subgraph CORE["Heal core (services + autotag_main.py)"]
    C0["PRE-DEPLOY GATES<br/>RSID(WP2.1) · Host(WP2.2) · EnvDrift(WP2.3)"]
    C1["Plan: build_adobe_deploy_plan<br/>adobe_heal_plan.py"]
    C2["Assemble: build_rule_component_payloads<br/>adobe_launch_rule_components.py"]
    C3["Safe update (WP3.1): refresh_rule_components"]
    C4["Publish: publish_launch_library_to_staging"]
    C5["Manifest: adobe_deploy_manifest.py"]
    C6["Proof: adobe_heal_runtime_proof.py /b/ss/"]
    C7["Score: adobe_heal_impact.py + _calculate_weighted_score"]
    C8["Rollback: adobe_rollback_service.py"]
  end
  subgraph EXT["External"]
    R["Adobe Reactor / IMS / Analytics API"]
    W["Customer website (headless re-test)"]
  end
  A1-->A2-->A3-->B1
  A3-->B2
  B1-->C0-->C1-->C2-->C3-->C4-->C5
  C4-->R
  B3-->C6-->W
  B4-->C7
  B6-->C8-->R
  C6-->A4
  C7-->A5
```

---

## 5. WBS tree (representation)

```mermaid
mindmap
  root((Auto-Heal<br/>Completion))
    1.0 Foundation
      1.1 Verify code vs doc
      1.2 Feature-flag scaffold
      1.3 Test property + fixtures
      1.4 Regression baseline
    2.0 Pre-Deploy Gates
      2.1 RSID validation (GAP)
      2.2 Host health
      2.3 Env consistency (GAP)
    3.0 Deploy & Publish
      3.1 Atomic rule update
      3.2 Ext revision + dedup
      3.3 DE + mapping + props
      3.4 Publish robustness
    4.0 Verify & Proof
      4.1 Beacon payload assert
      4.2 Data-layer/trigger proof
      4.3 Proof verdict rules
      4.4 Score integrity
    5.0 Frontend UX
      5.1 Adobe status cell
      5.2 Preview before deploy
      5.3 Server-sync records
      5.4 Score delta banner
      5.5 Blockers polish
    6.0 AEP Web SDK Heal
      6.1 Honor heal scope
      6.2 XDM heal deploy
      6.3 AEP runtime proof
      6.4 AEP rollback
      6.5 Mock switch + tests
    7.0 Rollback
      7.1 Partial-failure handling
      7.2 Adobe rollback UI
      7.3 record_rule_components
    8.0 Testing & QA
    9.0 Docs / Observability / Rollout
```

---

## 6. Detailed work packages

> Each package: **Goal · Files & functions · Tasks · Acceptance criteria · Depends on · Priority · Est (person-days)**. Priority: P0 (correctness, testable now) · P1 (robustness/UX) · P2 (AEP/blocked or nice-to-have).

### 1.0 Foundation & verification — *Est 5d*

**1.1 Re-verify each module against code (truth table)** — `P0` · 1.5d
- Files: `services/adobe_launch_rule_components.py`, `autotag_main.py`, `routers/autotag_routes.py`, `services/adobe_heal_runtime_proof.py`, `services/adobe_heal_plan.py`.
- Tasks: confirm call-sites for `validate_rules_send_beacon_readiness` (`autotag_main.py ~L7317`, `autotag_routes.py ~L5404`), `validate_data_element_dependencies` (`~L7328 / ~L5408`), `validate_analytics_mapping_completeness` (`~L7335 / ~L5417`), `verify_heal_rules_send_beacon_components` (`~L7369`). Produce the corrected status table (feeds WP 9.1).
- AC: a checked-in truth table; every "✅ verified" claim has a file:function reference + a passing test name.

**1.2 Heal feature-flag scaffold** — `P0` · 1d
- Files: `backend/env_defaults.py`, heal config module, frontend `lib/audit-auto-heal-service.ts`.
- Tasks: introduce flags `HEAL_RSID_VALIDATION`, `HEAL_ATOMIC_RULE_UPDATE`, `HEAL_DATALAYER_PROOF_BLOCKING`, `AEP_HEAL_ENABLED` (default off). Allows shipping each module "dark."
- AC: each new module guarded by a flag; defaults preserve today's behavior.

**1.3 Throwaway test Launch property + fixtures** — `P0` · 1.5d
- Files: `backend/tests/fixtures/heal-*`, `backend/AEP Wed SDK API Collection.postman_collection.json` (reference), a short `docs/Heal-Test-Setup.md`.
- Tasks: provision a non-client Launch property; capture Reactor fixture payloads; document never-use-client-property safety (25 production properties exist).
- AC: integration tests can target a safe property; no client property referenced anywhere.

**1.4 Regression baseline** — `P0` · 1d
- Files: `backend/tests/test_adobe_launch_rule_components.py`, `frontend/tests/lib/audit-adobe-heal-*.test.ts`.
- Tasks: run + record current green tests as the baseline gate for all later WPs.
- AC: CI command documented; baseline green.

---

### 2.0 Pre-deploy gates — *Est 11d*

**2.1 Module 2 — RSID validation (TRUE GAP)** — `P0` · 5d
- Files: **new** `backend/services/adobe_rsid_validation.py`; wire into `routers/autotag_routes.py` `trigger_adobe_implementation` (`~L5509`) and `autotag_main.py` `execute_implementation` before the rules step (`~L7300`).
- Tasks: call Adobe Analytics/Admin API to confirm `report_suite_dev/staging/prod` exist and are accessible to the IMS org; fail-closed with explicit per-environment errors; do **not** silently skip or fall back to Web SDK.
- AC: typo RSID → HTTP 400 listing the bad suite; all-empty RSID on an Analytics heal → explicit "report suite required" error; valid RSIDs → proceed. Behind `HEAL_RSID_VALIDATION`.

**2.2 Module 10 — Host health validation (PARTIAL)** — `P1` · 2d
- Files: `autotag_main.py` `validate_launch_publish_readiness` / `verify_launch_heal_publish_readiness`.
- Tasks: extend beyond "host id exists" to GET the host resource and check status/availability; include host + environment names (from Reactor) in errors.
- AC: staging env with invalid/expired host → blocked before library build with a clear message.

**2.3 Module 11 — Environment consistency drift (TRUE GAP)** — `P1` · 4d
- Files: **new** `backend/services/adobe_env_consistency.py`; uses `list_property_environments` + extension inventory; surface in `trigger_adobe_implementation`.
- Tasks: compare extension package versions + host assignments across dev/staging/prod on the same property; report any difference; policy flag warn-vs-block.
- AC: extension version drift (e.g. dev 1.9.3 vs staging 1.8.0) → reported with names/versions; consistent property → proceeds.

---

### 3.0 Deploy assembly & publish hardening — *Est 11d*

**3.1 Module 9 — Atomic/safe rule update (PARTIAL)** — `P0` · 4d
- Files: `autotag_main.py` `refresh_rule_components` (`~L2699`, validates payloads in-memory at `~L2739` via `validate_rule_components_from_payloads`).
- Tasks: refactor from delete-then-create to **create-new-then-delete-old** (or temp-rule swap); on any component POST failure, delete the new partial components and leave the old rule untouched; re-raise.
- AC: simulated Send-Beacon POST failure mid-refresh → old rule chain intact in Reactor; explicit error returned. Behind `HEAL_ATOMIC_RULE_UPDATE`.

**3.2 Modules 3 & 12 — Extension revision + dedup edge cases (PARTIAL)** — `P1` · 3d
- Files: `autotag_main.py` `prepare_launch_resources_for_library`, `merge_launch_library_resource_ids`, `launch_extension_revision_is_upstream_baseline`.
- Tasks: handle `dirty:false` + `revision_number:0` with an existing revision chain (don't treat as brand-new); final `set()` dedupe per resource type; log dropped duplicates.
- AC: re-heal of same rule → appears once in library POST; "already upstream" build error eliminated for the known case; unit tests in `test_adobe_launch_library.py`.

**3.3 Modules 6 & 8 — Confirm wiring + add props mapping (MOSTLY DONE)** — `P1` · 2d
- Files: `services/adobe_launch_rule_components.py` (`validate_data_element_dependencies`, `validate_analytics_mapping_completeness`, `build_set_variables_tracker_properties`).
- Tasks: add `props[]` mapping support (events + eVars already covered); expand tests for prop completeness; confirm both gates run on both entry paths.
- AC: a metric defining props with a missing prop mapping → deploy blocked; tests added to `test_adobe_launch_rule_components.py`.

**3.4 Publish robustness** — `P1` · 2d
- Files: `autotag_main.py` `publish_launch_library_to_staging`, `extract_launch_build_failure_details`.
- Tasks: surface Reactor build-failure detail into the `library_build` step; ensure idempotent re-heal returns `skipped: no_publishable_changes` (not error); handle live-library-occupies-slot (409) with actionable message.
- AC: forced build failure → readable error in step; no-op re-heal → skipped, not failed.

---

### 4.0 Verification & runtime proof — *Est 11d*

**4.1 Module 4 — Beacon payload assertion completeness (MOSTLY DONE)** — `P0` · 2d
- Files: `services/adobe_heal_runtime_proof.py` `run_runtime_proof_for_contract` (`~L416`), `build_runtime_proof_contracts` (`~L291`), `SS_BEACON_PATH_RE`.
- Tasks: assert the configured `event_id` appears in `events=`; assert each contracted eVar appears as `vN=`; missing eVar → `partial` with the eVar named.
- AC: beacon with `events=` but missing `v10=` → `partial`; full payload → `verified`.

**4.2 Modules 5b & 7 — Data-layer + event-trigger proof policy** — `P1` · 4d
- Files: `services/adobe_heal_runtime_proof.py` (contract `requires_data_layer_runtime`, `~L327`); frontend `lib/audit-adobe-heal-proof.ts` `combineVerificationWithProofStatus`, `downgradeVerifiedWithoutProof`.
- Tasks: capture client data-layer pushes during the re-test; add a **policy flag** to decide blocking vs informational (today Launch is intentionally non-blocking — make that an explicit, configurable decision); name the missing event/path in results.
- AC: site never pushes the event → result reflects it per policy (`partial`/`failed`), with the event name surfaced. Behind `HEAL_DATALAYER_PROOF_BLOCKING`.

**4.3 Module 13 — Proof verdict rules** — `P1` · 2d
- Files: `services/adobe_heal_runtime_proof.py` `derive_analytics_proof_status` (`~L193`).
- Tasks: align verdict matrix to the documented table (all layers → `verified`; audit improved but no `/b/ss/` → `failed`; `/b/ss/` but missing eVars → `partial`; library build failed → `failed`).
- AC: table-driven unit tests for each verdict row.

**4.4 Score integrity** — `P0` · 3d
- Files: `services/adobe_heal_impact.py` `compute_heal_impact` (`~L91`) / `patch_scenarios_for_heal` (`~L72`); `services/advanced_analytics_audit_engine.py` `_calculate_weighted_score`; endpoint `/adobe/heal-impact` (`~L5755`).
- Tasks: guarantee "after" score = `_calculate_weighted_score(patched original scenarios)`, **never** the re-audit's global score; per-category deltas; fail-loud "score unavailable" rather than guess.
- AC: acceptance test reproducing the documented 45→72 (+27) example; no path uses re-audit global score as "after."

---

### 5.0 Frontend heal UX parity & records — *Est 12d*

**5.1 Adobe heal status cell parity** — `P0` · 3d
- Files: `frontend/components/audit-heal-status-cell.tsx`, `components/audit-results-real.tsx` (heal logic), `lib/audit-heal-records.ts`.
- Tasks: render Healed/Verified/Partial/Failed + timestamp + actor for `platform === "adobe_launch"` (currently GTM-centric); show rollback affordance.
- AC: an Adobe heal shows full lifecycle states in the row, at parity with GTM.

**5.2 Module 14 — Preview before deploy** — `P1` · 3d
- Files: `components/audit-results-real.tsx` `openHealConfirm`; **new** preview component; backend `/adobe/heal/send-beacon-preview` (`~L5367`, already implemented).
- Tasks: call the preview endpoint from the confirm dialog; render the planned component chain per rule; block confirm if `ready === false`.
- AC: confirm dialog shows the Event→SetVars→SendBeacon→ClearVars plan; a rule missing `event_id` blocks with guidance to Define Goals.

**5.3 Server-sync heal records** — `P1` · 3d
- Files: `lib/audit-heal-records.ts` (`mergeAdobeHealRecordsFromBackend`), backend `services/adobe_heal_history.py` (`append_adobe_heal_history`, `load_adobe_heal_history_entry`); endpoint `/adobe/heal-verification` (`~L5800`).
- Tasks: persist + read heal records server-side so history survives across devices/users (today localStorage-first under `audit_heal_records_{projectId}`); merge without losing active local heals.
- AC: heal performed on browser A is visible on browser B for the same project/user.

**5.4 Score-delta banner + per-row deltas** — `P1` · 2d
- Files: `lib/audit-heal-score-delta.ts` (`formatHealthScoreDeltaLine`), `components/audit-results-real.tsx`.
- Tasks: show "Health score 52 → 71 (+19)" banner post-verify + per-row category deltas.
- AC: banner + per-row delta render after a verified heal.

**5.5 Blockers dialog polish** — `P2` · 1d
- Files: `components/audit-adobe-heal-blockers-dialog.tsx`, `lib/audit-adobe-heal-validation.ts`.
- Tasks: tighten copy for the 4 checks (launch_script_missing, data_layer_values_missing, form_button_data_missing, cms_code_changes_required); clarify "proceed anyway" consequences.
- AC: each blocker states the exact site-side action needed.

---

### 6.0 AEP Web SDK heal (behind a switch) — *Est 21d · 🔒 cannot run for real until entitlement*

**6.1 Honor heal scope on AEP path** — `P2` · 3d
- Files: `autotag_main.py` `_is_aep_websdk_flow` (`~L6669`), `execute_implementation` AEP branch.
- Tasks: stop ignoring `heal_context` on the AEP path; apply the same scoped-goal selection used by Launch.
- AC: AEP heal touches only selected scenarios (mock-verified).

**6.2 XDM heal deploy modules** — `P2` · 8d
- Files: **new** `backend/services/aep_websdk_heal.py`; reference `services/aep_websdk_audit_engine.py`; mock layer per `docs/AEP-Build-Now-Strategy.md`.
- Tasks: build Web SDK "send event" rule equivalents mapping goals → XDM paths (`events.aep_xdm_path`); datastream wiring; gate all real calls behind `AEP_HEAL_ENABLED` + mock responses.
- AC: against mocks, a goal produces a valid XDM send-event plan; zero real `platform.adobe.io` calls when flag off.

**6.3 AEP runtime proof** — `P2` · 4d
- Files: `services/adobe_heal_runtime_proof.py` (generalize beacon regex beyond `/b/ss/` to `/ee` `/interact`); `services/aep_websdk_audit_engine.py`.
- Tasks: capture Edge Network (`adobedc.net`) requests + parse XDM payload for the contracted event.
- AC: against a Web SDK test page, proof detects the `/ee` call (or mock).

**6.4 AEP rollback** — `P2` · 4d
- Files: `services/adobe_rollback_service.py` (extend) or **new** `aep_rollback_service.py`; `adobe_deploy_manifest.py`.
- Tasks: manifest + delete for Web SDK entities; parity with Launch rollback shape.
- AC: AEP heal entities removed and manifest marked rolled back (mock).

**6.5 Mock switch + tests** — `P2` · 2d
- Files: env flags, `backend/tests/test_aep_websdk_heal.py` (new).
- Tasks: end-to-end mock test of AEP heal→proof→rollback; document the one-line flip when entitlement arrives.
- AC: full AEP mock suite green; flip procedure documented.

---

### 7.0 Rollback completeness — *Est 7d*

**7.1 Partial-failure handling** — `P1` · 3d
- Files: `services/adobe_rollback_service.py` `execute_adobe_rollback` (`~L204`), `_delete_manifest_entities` (`~L71`); `adobe_heal_history.py` `mark_adobe_manifest_rolled_back` (`~L289`).
- Tasks: re-publish verification after deletes; DB retry on transient errors; raise `AdobeRollbackDbSaveError` cleanly (Adobe undone but DB save failed) and surface to UI.
- AC: simulated mid-rollback failure → returns `deleted` + `errors`; state reconciled on retry.

**7.2 Adobe rollback UI parity** — `P1` · 2d
- Files: `components/audit-heal-status-cell.tsx`, `lib/audit-auto-heal-service.ts` (rollback functions, `includeBase`).
- Tasks: rollback button + progress for `adobe_launch` (parity with GTM); `include_base` auto-set when issue types empty (infra heals).
- AC: user rolls back an Adobe heal from the row; row returns to pre-heal state.

**7.3 Record full component chain in manifest (Module 14)** — `P2` · 2d
- Files: `services/adobe_deploy_manifest.py` (`record_rule_components`), `autotag_main.py` after `create_rule_components`; uses `inspect_rule_send_beacon_structure`.
- Tasks: store delegate ids + orders + settings per rule so rollback inspection shows the exact deployed chain.
- AC: heal history shows the full component chain that was deployed.

---

### 8.0 Testing & QA — *Est 10d (runs across all phases)*

| Sub | Focus | Files | Pri |
|---|---|---|---|
| 8.1 | Unit tests for every new validator/service | `backend/tests/test_adobe_*`, `test_aep_websdk_heal.py` | P0 |
| 8.2 | Integration vs Reactor (throwaway property) | `backend/tests/` integration suite | P0 |
| 8.3 | E2E heal → verify → rollback on a test site | `frontend/tests/`, Playwright | P1 |
| 8.4 | Negative paths: typo RSID, missing DE, no beacon, build fail, mid-fail rollback | both | P0 |

- AC: each WP ships with tests; negative cases assert fail-closed behavior; E2E green on the test property.

---

### 9.0 Docs, observability & rollout — *Est 6d*

**9.1 Realign integrity-modules doc to code (DOC-LAG FIX)** — `P0` · 1.5d
- Files: `docs/Adobe-Launch-Auto-Heal-Integrity-Modules.md` (status table + "Accuracy vs code" note).
- Tasks: update Modules 4, 6, 8, 13 to ✅; mark 9/10/14 partials accurately; link to WP IDs.
- AC: doc status column matches WP 1.1 truth table.

**9.2 Observability** — `P1` · 1.5d
- Files: `backend/logging_config.py`, activity-log emit sites; `services/adobe_heal_history.py`.
- Tasks: structured logs + activity events for heal start/verify/rollback with `scenario_ids`, `issue_types`, verdicts.
- AC: a heal is fully traceable in logs from trigger to verdict.

**9.3 Feature-flag rollout + runbook** — `P1` · 2d
- Files: `docs/Heal-Rollout-Runbook.md` (new), `env_defaults.py`.
- Tasks: staged enablement order (RSID → atomic update → proof → UX → AEP); rollback/runbook per flag.
- AC: documented enable order with verification step per flag.

**9.4 Secret hygiene** — `P0` · 1d
- Files: `backend/env_defaults.py` (hardcoded SMTP creds at `~L28–32`), untracked `docs/AEP-Implementation-Credentials-*`, temp scripts.
- Tasks: move secrets to `.env`; rotate the Adobe client secret + SMTP password used in testing; ensure secrets are git-ignored.
- AC: no secrets in source or tracked docs; rotated credentials confirmed working.

---

## 7. Dependency graph (representation)

```mermaid
flowchart LR
  W1[1.0 Foundation] --> W21[2.1 RSID]
  W1 --> W31[3.1 Atomic update]
  W1 --> W44[4.4 Score]
  W21 --> W41[4.1 Beacon assert]
  W31 --> W41
  W41 --> W43[4.3 Verdicts]
  W42[4.2 DL/Trigger] --> W43
  W43 --> W51[5.1 Status cell]
  W44 --> W54[5.4 Score banner]
  W31 --> W71[7.1 Rollback]
  W51 --> W72[7.2 Rollback UI]
  W22[2.2 Host] --> W34[3.4 Publish]
  W23[2.3 Env drift] --> W34
  W52[5.2 Preview] --> W51
  W53[5.3 Server sync] --> W51
  W1 --> W61[6.x AEP heal]
  W41 --> W63[6.3 AEP proof]
  W_all[All WPs] --> W8[8.0 Testing]
  W8 --> W9[9.0 Docs/Rollout]
```

---

## 8. Sequencing (representation)

```mermaid
gantt
  title Auto-Heal Completion — phased (1-engineer baseline)
  dateFormat  YYYY-MM-DD
  axisFormat  %m-%d
  section Phase 0 Foundation
  1.0 Foundation            :a1, 2026-07-01, 5d
  section Phase 1 Launch correctness (P0)
  2.1 RSID                  :a2, after a1, 5d
  3.1 Atomic update         :a3, after a1, 4d
  4.1 Beacon assert         :a4, after a2, 2d
  4.4 Score integrity       :a5, after a1, 3d
  5.1 Status cell           :a6, after a4, 3d
  section Phase 2 Robustness + UX (P1)
  2.2/2.3 Host+EnvDrift      :b1, after a3, 6d
  3.2-3.4 Publish hardening  :b2, after b1, 7d
  4.2/4.3 Proof policy       :b3, after a4, 6d
  5.2-5.4 Preview/sync/banner:b4, after a6, 8d
  7.0 Rollback              :b5, after a3, 7d
  section Phase 3 AEP (P2, mock)
  6.0 AEP heal (switched)    :c1, after b3, 21d
  section Continuous
  8.0 Testing               :d1, 2026-07-06, 80d
  9.0 Docs/Observability     :d2, after b4, 6d
```

---

## 9. Effort rollup

| WP | Name | Priority | Est (days) |
|---|---|---|---|
| 1.0 | Foundation & verification | P0 | 5 |
| 2.0 | Pre-deploy gates (RSID, host, env drift) | P0–P1 | 11 |
| 3.0 | Deploy & publish hardening | P0–P1 | 11 |
| 4.0 | Verification & proof | P0–P1 | 11 |
| 5.0 | Frontend UX & records | P0–P2 | 12 |
| 6.0 | AEP Web SDK heal (mock) | P2 🔒 | 21 |
| 7.0 | Rollback completeness | P1–P2 | 7 |
| 8.0 | Testing & QA | P0–P1 | 10 |
| 9.0 | Docs / observability / rollout | P0–P1 | 6 |
| | **Total** | | **94** |

**Calendar (estimates):** 1 engineer ≈ 18–20 weeks · 3-engineer squad ≈ 7–9 weeks (AEP track 6.x can run parallel since it's mock-isolated). **Testable-today slice (Phases 0–1, Launch P0):** ≈ 22 days.

---

## 10. Traceability (module → WP → files)

| Integrity module / area | Work package(s) | Primary file(s) |
|---|---|---|
| M1 Send Beacon | (done) 3.3 hardening | `adobe_launch_rule_components.py` |
| M2 RSID | **2.1** | `adobe_rsid_validation.py` (new), `autotag_routes.py`, `autotag_main.py` |
| M3 Ext revision | 3.2 | `autotag_main.py` |
| M4 Beacon network | 4.1 | `adobe_heal_runtime_proof.py` |
| M5/5b Data layer | 4.2 | `adobe_heal_runtime_proof.py`, `audit-adobe-heal-proof.ts` |
| M6 DE dependency | 3.3 | `adobe_launch_rule_components.py` |
| M7 Event trigger | 4.2 | runtime proof + registry |
| M8 Var mapping | 3.3 | `adobe_launch_rule_components.py` |
| M9 Safe update | **3.1** | `autotag_main.py` `refresh_rule_components` |
| M10 Host | 2.2 | `autotag_main.py` |
| M11 Env consistency | **2.3** | `adobe_env_consistency.py` (new) |
| M12 Dedup | 3.2 | `autotag_main.py` |
| M13 Proof verdict | 4.3 | `adobe_heal_runtime_proof.py` |
| M14 Manifest/preview | 5.2, 7.3 | `adobe_deploy_manifest.py`, `audit-results-real.tsx` |
| Score integrity | 4.4 | `adobe_heal_impact.py`, `advanced_analytics_audit_engine.py` |
| Frontend parity | 5.1, 5.3, 5.4, 7.2 | `audit-heal-records.ts`, `audit-heal-status-cell.tsx`, `audit-results-real.tsx` |
| AEP heal | 6.1–6.5 | `aep_websdk_heal.py` (new), `aep_websdk_audit_engine.py`, `autotag_main.py` |
| Rollback | 7.1–7.3 | `adobe_rollback_service.py`, `adobe_deploy_manifest.py` |
| Doc/secret | 9.1, 9.4 | `Adobe-Launch-Auto-Heal-Integrity-Modules.md`, `env_defaults.py` |

---

## 11. Risk register

| # | Risk | Likelihood | Impact | Mitigation | WP |
|---|---|---|---|---|---|
| R1 | Testing touches a live client property (25 production sites) | Med | High | Throwaway property only; never reference client props | 1.3, 8.2 |
| R2 | AEP entitlement never granted | Med | Med | AEP track is mock-isolated; ship Launch independently | 1.2, 6.x |
| R3 | Non-atomic rule update corrupts a live rule | Med | High | WP 3.1 create-then-delete + flag; restore on failure | 3.1 |
| R4 | "Verified" without real data collection (false positive) | Med | High | Payload assertion (4.1) + verdict rules (4.3) | 4.x |
| R5 | Doc-vs-code drift causes duplicate/wasted work | High | Med | WP 1.1 truth table + WP 9.1 doc realign first | 1.1, 9.1 |
| R6 | Secrets in repo/docs leaked | High | High | WP 9.4 rotate + .env + git-ignore | 9.4 |
| R7 | Reactor rate limits during deploy/rollback | Low | Med | Existing ~1.2s pacing; backoff on 429 | 7.1 |
| R8 | Heal can't fix site-side gaps (no Launch / no data-layer push) | High | Med (expected) | Blockers dialog + guidance; not a heal failure | 5.5 |

---

## 12. Definition of Done

A module/WP is **Done** when:
1. Code behind a feature flag (default-safe) with explicit fail-closed errors.
2. Unit + negative tests pass; integration test green on the throwaway property.
3. No silent fallback (no guessed tokens, no default RSID, no full-catalog deploy when scoped heal requested).
4. Manifest records every created/updated entity for rollback.
5. Frontend reflects the real state (Healed/Verified/Partial/Failed + score delta).
6. Logs/activity events emitted; doc status updated.

**Program-level Done:** A user can scan → heal an Adobe Launch tracking gap → see it **proved** (beacon + payload + audit delta) with a correct score delta → and **roll it back** — all visible in the UI and traceable in logs; AEP heal passes the full mock suite and is one flag away from real.

---

## 13. Open questions / assumptions to confirm

1. **AEP scope now or later?** This WBS builds AEP heal behind a switch (P2). If AEP entitlement is far off, defer 6.x and save ~21d.
2. **Data-layer proof policy (4.2):** block heal as "failed" when the site never pushes, or keep informational? Default proposed: informational for Launch (matches current `requires_data_layer_runtime=False`), flag-controllable.
3. **Heal records storage:** keep localStorage as cache with server as source of truth (proposed in 5.3), or server-only?
4. **Team size / target date** drives the calendar in §9 — confirm to finalize sequencing.
5. **Env-drift policy (2.3):** warn vs hard-block on extension version mismatch?

> Answer Q1–Q5 and I can convert this WBS into a sprint-loaded backlog (tickets per sub-WP with the file references inlined).
