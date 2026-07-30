# Interaction Crawl & Auto-Heal — Gap Fix Guide

**Version:** 1.0.0  
**Date:** 2026-06-24  
**Audience:** Backend, frontend, and QA engineers  
**Related:** [crawl-flow.md](./crawl-flow.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) · [Auto-Heal.md](./Auto-Heal.md) · [PageName-Beacon-End-to-End-Modules.md](./PageName-Beacon-End-to-End-Modules.md) · [Interaction-Auto-Heal-Subtype-Gap-Fix.md](./Interaction-Auto-Heal-Subtype-Gap-Fix.md) (9 subtypes + page_load close-out)

---

## 1. Purpose

This document explains **how to close the known gaps** between the 15 interaction filter keys and full **crawl/diagnosis** + **auto-heal** support across **Adobe Launch**, **GTM**, and **AEP Web SDK**.

It is the implementation companion to the capability matrix shared in product discussions.

### 1.1 What “crawl” means here

| Layer | Meaning | Platform-specific? |
| --- | --- | --- |
| **URL crawl** | Discover pages (`crawl_page` in `ComprehensiveAuditService`) | No — same for all audit types |
| **Interaction diagnosis** | Run scoped engines/probes on each crawled URL | Yes — per `audit_type` + `interaction_scope` |

### 1.2 What “auto-heal” means here

| Platform | Entry point | Scoped heal? |
| --- | --- | --- |
| **GTM** | `POST /api/autotag/gtm/trigger-implementation` | Yes |
| **Adobe Launch** | `POST /api/autotag/adobe/trigger-implementation` | Yes |
| **AEP Web SDK** | `triggerDynamicImplementation()` → generic AEP flow in `autotag_main.py` | **No** — not audit-scoped |

---

## 2. Current gap summary (15 keys)

| Key | Diagnosis gap | Auto-heal gap |
| --- | --- | --- |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup` | None on Launch/GTM/AEP | AEP: no heal |
| `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top`, `hover` | None on Launch/GTM/AEP | AEP: no heal |
| `form`, `scroll` | None on Launch/GTM/AEP | AEP: no heal |
| `search` | **AEP partial** — see §3 | AEP: no heal |
| `page_load` | None on Launch/GTM/AEP | **Partial** on Launch/GTM — see §4 |

**Totals**

- Diagnosis: **14/15 full**; only `search` on AEP is partial.
- Auto-heal: **0/15 on AEP**; **14/15 on Launch/GTM**; `page_load` partial on Launch/GTM.

---

## 3. Fix P1 — AEP `search` diagnosis parity

### 3.1 Problem

On **Launch** and **GTM**, `AdvancedAnalyticsAuditEngine` calls `run_internal_search_probe()` which:

1. Finds a search control on the page.
2. Types a query and submits.
3. Counts analytics events (`/b/ss/`, GA4 collect, or generic tracking via `beacon_capture`).

On **AEP**, `AepWebSdkAuditEngine` only calls `try_internal_search()` during the detection phase and later classifies search from **`/ee` payload inspection** (`aep_internal_search_classified`). It does **not** emit the same interactive probe row as Launch/GTM.

**Files today**

| File | Role |
| --- | --- |
| `backend/services/aep_websdk_audit_engine.py` | Imports `try_internal_search` only; no `run_internal_search_probe` |
| `backend/services/interaction_probes/internal_search_probe.py` | Full probe; docstring says “GTM, Launch, AEP” but AEP engine does not call it |
| `backend/services/advanced_analytics_audit_engine.py` | Reference implementation — `_run_internal_search_probe()` |

### 3.2 Target behavior

When `search` is in `interaction_scope` (or scope is unrestricted):

1. Run `run_internal_search_probe(page, audit_type="aep_websdk", ...)`.
2. Extend probe validation for AEP to count **`/ee` or `/interact`** search-shaped XDM (mirror `ga4_hits` pattern used for GTM).
3. Persist `interaction_filter_key: "search"` on the scenario row.
4. Keep `aep_internal_search_classified` as a **secondary** infrastructure-style row if desired, or merge evidence into one row.

### 3.3 Implementation steps

**Step 1 — Wire probe in AEP engine**

In `AepWebSdkAuditEngine.run_comprehensive_audit()` (after scroll/CTA, alongside interaction probes):

```python
from services.audit_interaction_scope import internal_search_enabled

search_scenarios = (
    await self._run_internal_search_probe(url)
    if internal_search_enabled(scope_runner, audit_logger)
    else []
)
if search_scenarios:
    scenario_results.extend(search_scenarios)
```

Add `_run_internal_search_probe()` mirroring `AdvancedAnalyticsAuditEngine._run_internal_search_probe`, passing `audit_type="aep_websdk"`.

**Step 2 — AEP-specific hit counting in probe**

In `internal_search_probe.py`, add an AEP branch:

```python
if audit == "aep_websdk":
    # Option A: pass pre-captured /ee URLs from engine network listener
    # Option B: use count_tracking_during (already counts /ee via beacon_capture)
    tracking_count = await count_tracking_during(page, _search)
```

Optionally add `aep_ee_hits_before` / `aep_ee_hits` parameters and a helper `count_search_aep_ee_hits()` using the same rules as `_looks_like_internal_search()` in `aep_websdk_audit_engine.py`.

**Step 3 — Scenario id mapping**

Ensure `audit_interaction_filter_defaults.py` maps the probe scenario to `search`:

```text
internal_search_tracking → search   # already seeded
aep_internal_search_classified → search   # already seeded
```

**Step 4 — Tests**

| Test | File (suggested) |
| --- | --- |
| Scoped AEP audit with `interaction_scope=["search"]` runs probe | `backend/tests/test_aep_internal_search_probe.py` |
| Out-of-scope search skipped | `backend/tests/test_audit_interaction_scope_emit.py` |
| `interaction_filter_key == "search"` on emitted row | same |

**Step 5 — Capabilities API**

Update `SUPPORTED_KEYS_BY_AUDIT_TYPE` / `GET /api/diagnosis/capabilities` so `search` on `aep_websdk` reports `supported: true` only after Step 1–2 ship.

### 3.4 Acceptance criteria

- [ ] AEP audit with `search` scoped produces an interactive search scenario (not only passive `/ee` classification).
- [ ] FAIL when search UI exists but no search analytics fires; PASS when `/ee` search event fires after probe.
- [ ] Excel export and results UI show `Site Search` / `search` filter key.

---

## 4. Fix P1 — `page_load` auto-heal closed loop (Launch & GTM)

### 4.1 Problem

`page_load` maps to **infrastructure** scenarios (`adobe_launch`, `rsid_detection`, `pagename_detection`, `gtm_tag_presence`, etc.). Auto-heal today can:

- Deploy Launch rules / GTM tags for **interaction** metrics (form, CTA, scroll).
- Surface **data-layer guidance** for some infrastructure rows.

It does **not** reliably complete: **data layer → Launch/GTM rule → Send Beacon / GA4 hit → published container → verified PASS**.

See [PageName-Beacon-End-to-End-Modules.md § Module 8](./PageName-Beacon-End-to-End-Modules.md#module-8-auto-heal-selection--infrastructure-scenarios).

### 4.2 Root causes (code)

| Cause | Location |
| --- | --- |
| Infrastructure scenarios not in `interaction_requires_rules` the same way as Click/Form | `heal_interaction_defaults.py` |
| `heal_selection_requires_tracking_rules()` may return false for infrastructure-only selection | `adobe_heal_plan.py` / `audit-heal-scenario-registry.ts` |
| Heal plan may not inject **pageload metric** + **global rule** + **Send Beacon** when healing `pagename_detection` alone | `adobe_heal_plan.py`, `autotag_main.py` |
| GTM infrastructure heal limited to tag/variable deploy — not full site embed | `gtm_deploy_catalog.py`, site CMS out of scope |

### 4.3 Target behavior

When user selects a **`page_load`** / infrastructure FAIL row:

1. **Plan** includes the minimum deploy set:
   - Pageload metric from Define Goals (or prompt user to add one).
   - Global pageload rule (Launch) or page_view tag (GTM).
   - Send Beacon / GA4 configuration so analytics actually fires.
2. **Prerequisite check** fails fast if Launch/GTM snippet missing on audited URL.
3. **Verify** re-runs infrastructure scenarios on same `row_keys` / `source_url`.
4. **Score delta** stored on heal record.

### 4.4 Implementation steps

**Step 1 — Infrastructure heal policy**

Add explicit policy in `adobe_heal_plan.py`:

```python
def infrastructure_heal_requires_pageload_metric(heal_context) -> bool:
    """True when any selected scenario_id is in launch_infrastructure_scenario_ids."""
```

When true, `build_adobe_deploy_plan()` must:

- Include pageload metric if missing (or return 400 with actionable message).
- Set `skip_global_rule=False` when healing pagename/rsid/beacon failures.

**Step 2 — Send Beacon chain**

Follow [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md):

- Every infrastructure heal that should produce `/b/ss/` must include Send Beacon in the published rule set.
- Use `POST /api/autotag/adobe/preview-send-beacon-heal` (existing) in QA before enabling auto-deploy.

**Step 3 — GTM page_load path**

For `gtm_tag_presence`, `gtm_library_validation`, `ga4_page_view_coverage`:

- Map `page_load` filter key → issue types `Tag presence`, `Library validation` (already in `audit_interaction_filter_defaults.py`).
- Ensure `gtm/trigger-implementation` scopes tags to selected `scenario_ids` / `issue_types`, not full container redeploy.

**Step 4 — Frontend**

In `audit-results-real.tsx`:

- Show infrastructure-specific heal copy when `interaction_filter_key === "page_load"`.
- Block heal when `adobe_launch` / GTM container not detected on page (`audit-adobe-heal-validation.ts`).

**Step 5 — Verify + score**

Reuse existing Launch verify path (`auto_verify: true` on `adobe/trigger-implementation`):

- Patch scenarios via `adobe_heal_impact.patch_scenarios_for_heal`.
- Persist `before_health_score` / `after_health_score` on heal history.

### 4.5 Acceptance criteria

- [ ] Healing `pagename_detection` alone deploys pageload rule + Send Beacon when a pageload metric exists.
- [ ] Clear error when pageload metric missing (no silent no-op publish).
- [ ] Post-heal verify moves infrastructure row FAIL → PASS when beacon fires.
- [ ] GTM `page_load` failures can deploy scoped GA4/GTM fixes with rollback.

---

## 5. Fix P2 — AEP Web SDK auto-heal (all 15 keys)

### 5.1 Problem

`runAuditAutoHealDeploy()` in `frontend/lib/audit-auto-heal-service.ts`:

- **Launch** → `adobe/trigger-implementation` with `heal_context`, `scoped_project_data`, `auto_verify`.
- **GTM** → `gtm/trigger-implementation`.
- **AEP** → `triggerDynamicImplementation()` — **full generic AEP autotag**, no `heal_context`, no per-row scope.

In `autotag_main.py`:

```python
if is_heal_deploy and not use_aep_websdk_flow:
    # build_adobe_deploy_plan, manifest, scoped goals ...
```

**AEP flow explicitly skips scoped heal planning.**

### 5.2 Target architecture

```mermaid
flowchart LR
  A[Audit FAIL rows] --> B[resolve interaction_filter_key]
  B --> C[filter_key_to_issue_type]
  C --> D[aep_heal_plan.build_aep_deploy_plan]
  D --> E[Scoped XDM datatypes + Launch/WebSDK rules]
  E --> F[AEP API publish]
  F --> G[Re-audit /ee verify]
  G --> H[Heal score delta]
```

Mirror the Launch pattern:

| Launch artifact | AEP equivalent (new) |
| --- | --- |
| `adobe_heal_plan.py` | `aep_heal_plan.py` |
| `adobe_deploy_manifest.py` | `aep_deploy_manifest.py` |
| `POST /adobe/trigger-implementation` | `POST /aep/trigger-implementation` |
| `adobe_heal_history` in schema | `aep_heal_history` |
| `rollbackAdobeAutoHealDeploy` | `rollbackAepAutoHealDeploy` |

### 5.3 Per interaction key — AEP heal deliverable

| Key | AEP heal must deploy | Verify signal |
| --- | --- | --- |
| `page_load` | Alloy config, datastream, base `sendEvent` page view | `/ee` page view XDM |
| `form` | Form XDM datatype + `sendEvent` rules per form phase | `/ee` form events |
| `scroll` | Scroll milestone XDM + rule | `/ee` scroll events |
| `search` | Search XDM + rule | `/ee` `internal_search` / `siteSearch` |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup` | Web interaction XDM + click rules | `/ee` link/button events |
| `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top`, `hover` | Targeted rules from Define Goals | `/ee` after probe actions |

Reuse module detection in `autotag_main.py` (`_detect_aep_modules_from_goals`) but drive it from **heal_context** instead of all goals.

### 5.4 Implementation phases

#### Phase A — API shell (no UI)

1. Add `AepTriggerImplementationRequest` schema (mirror `AdobeTriggerImplementationRequest`).
2. Add `POST /api/autotag/aep/trigger-implementation` in `autotag_routes.py`.
3. Create `aep_heal_plan.py`:
   - `build_aep_deploy_plan(config_data, heal_context)`
   - `apply_scoped_goals_to_xdr_config()`
   - `validate_heal_deploy_project_data()`
4. In `execute_implementation()`, when `is_heal_deploy and use_aep_websdk_flow`:
   - Build scoped plan (do not deploy all datatypes).
   - Write `aep_deploy_manifest` for rollback.

#### Phase B — Frontend wiring

1. `audit-auto-heal-service.ts`: branch `deployPlatform === "aep_websdk"` to new endpoint (not `triggerDynamicImplementation`).
2. `audit-results-real.tsx`: enable heal buttons, progress dialog, rollback for AEP (today `isRowActiveHealReadyForRollback` excludes AEP).
3. `audit-deploy-connection.ts`: `isAepWebSdkConfigurationSaved()` already exists — gate UI on it.

#### Phase C — Verify & history

1. Post-heal re-audit: scoped `interaction_scope` from healed `interaction_filter_key`s.
2. Compare `/ee` counts and scenario status (reuse `adobe_heal_runtime_proof` patterns for Alloy).
3. Store `aep_heal_history` on `AutotagConfigureDB.auto_tag_schema_details`.

#### Phase D — Capabilities honesty

Update `audit_diagnosis_capabilities.py` to distinguish:

- `diagnosis_supported`
- `heal_supported`

Until Phase C ships, return `heal_supported: false` for all AEP keys.

### 5.5 Key files to create or extend

| File | Action |
| --- | --- |
| `backend/services/aep_heal_plan.py` | **Create** |
| `backend/services/aep_deploy_manifest.py` | **Create** |
| `backend/services/aep_rollback_service.py` | **Create** (mirror `gtm_rollback_service.py`) |
| `backend/routers/autotag_routes.py` | Add `/aep/trigger-implementation`, `/aep/rollback` |
| `backend/autotag_main.py` | Scoped heal branch for `use_aep_websdk_flow` |
| `frontend/lib/audit-auto-heal-service.ts` | AEP heal + rollback |
| `frontend/components/audit-results-real.tsx` | AEP heal UI parity |
| `backend/tests/test_aep_heal_plan.py` | **Create** |

### 5.6 Acceptance criteria

- [ ] Selecting one AEP form FAIL row deploys only form-related XDM/rules.
- [ ] Heal does not create a new AEP property unless explicitly configured.
- [ ] Rollback removes manifest-tracked entities.
- [ ] Verify updates row status and health score.
- [ ] All 15 keys have `heal_supported: true` in capabilities API when metrics exist.

---

## 6. Cross-cutting fixes (recommended)

### 6.1 Capabilities API truthfulness

**Today:** `audit_diagnosis_capabilities.py` marks all 15 keys `supported: true` for every platform.

**Fix:** Split flags:

```json
{
  "key": "search",
  "diagnosis_supported": true,
  "heal_supported": false,
  "notes": "AEP heal not implemented"
}
```

Expose `GET /api/diagnosis/capabilities?audit_type=aep_websdk` and consume in `interaction-scope-picker.tsx` to disable unsupported chips.

### 6.2 Out-of-scope filtering by `interaction_filter_key`

**Today:** `filter_out_of_scope_interaction_scenarios()` still uses scenario-id lists for some paths.

**Fix:** Filter exclusively by persisted `interaction_filter_key` vs `interaction_scope` (see [Interaction-Engine-Architecture.md §14](./Interaction-Engine-Architecture.md#14-implementation-status-code-vs-document)).

### 6.3 Heal mapping completeness

Ensure `heal_interaction_mappings` includes `filter_key_to_issue_type` for all 15 keys (seed in `audit_interaction_filter_defaults.py` + `heal_interaction_defaults.py`).

| Filter key | Issue type |
| --- | --- |
| `page_load` | Tag presence |
| `form` | Form |
| `scroll` | Scroll depth |
| `search` | Internal search |
| `hover` | Hover |
| All other click/nav/location keys | Button / CTA |

---

## 7. Implementation priority

| Priority | Gap | Effort | User impact |
| --- | --- | --- | --- |
| **P1** | AEP `search` diagnosis parity (§3) | Small (1–2 days) | AEP search audits match Launch/GTM |
| **P1** | `page_load` heal closed loop (§4) | Medium (3–5 days) | Infrastructure heal actually fixes beacons |
| **P2** | AEP auto-heal Phase A–B (§5) | Large (2–3 sprints) | Full triple-platform heal |
| **P2** | Capabilities API split (§6.1) | Small | UI stops over-promising |
| **P3** | Out-of-scope filter by key (§6.2) | Medium | Correct scoped audit results |

**Recommended order:** §3 → §4 → §6.1 → §5 (phased) → §6.2

---

## 8. Test plan (QA checklist)

### 8.1 Diagnosis

For each of the 15 keys, on each platform:

1. Start audit with **only that key** in `interaction_scope`.
2. Confirm `ran_engines` in `technical_details` includes expected gate.
3. Confirm no unrelated interaction scenarios in results.
4. Confirm `interaction_filter_key` populated on scenario rows.

### 8.2 Auto-heal (Launch/GTM)

For each key except `page_load`:

1. Connect platform in Auto-Tag.
2. Ensure Define Goals has matching metric.
3. Select one FAIL row → Auto Heal.
4. Confirm deploy manifest only includes scoped entities.
5. Roll back → entities removed.

### 8.3 Auto-heal (`page_load`)

1. Fail `pagename_detection` with pageload metric in goals.
2. Heal → verify pageload rule + Send Beacon published.
3. Re-audit → PASS on beacon + pagename.

### 8.4 AEP (after §3 + §5)

Same as 8.1–8.3 with `audit_type=aep_websdk` and `/ee` verification.

---

## 9. Reference — engine gates per key

| Key | `engine_gate` | Engine / probe |
| --- | --- | --- |
| `page_load` | `infrastructure_audit` | Tag presence, RSID, alloy, GTM |
| `form` | `form_tracking` | `form_tracking_engine` |
| `scroll` | `scroll_depth` | Scroll depth analyzer |
| `search` | `internal_search` | `internal_search_probe` |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup` | `cta_tracking` | CTA engine (heavy) |
| `click_phone`, `click_whatsapp` | `cta_tracking` | `phone_whatsapp_probe` |
| `dropdown` | `dropdown_probe` | `dropdown_probe` |
| `location` | `location_probe` | `location_probe` |
| `click_to_top` | `click_to_top_probe` | `click_to_top_probe` |
| `hover` | `hover_probe` | `hover_probe` |

Scope gating: `backend/services/audit_interaction_scope.py`  
Seed keys: `backend/services/audit_interaction_filter_defaults.py`

---

## 10. Document maintenance

Update this guide when:

- `GET /api/diagnosis/capabilities` ships with `heal_supported`.
- `AepWebSdkAuditEngine` wires `run_internal_search_probe`.
- `POST /aep/trigger-implementation` ships.
- Infrastructure heal verify closes the pagename/beacon loop.

**Owner:** Platform / Diagnose squad  
**Last reviewed:** 2026-06-24
