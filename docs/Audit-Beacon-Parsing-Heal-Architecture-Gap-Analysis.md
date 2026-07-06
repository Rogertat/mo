# Audit Beacon Parsing & Auto-Heal Architecture — Gap Analysis

**Version:** 1.0.0  
**Date:** 2026-07-06  
**Audience:** Backend, frontend, QA, and product engineers  
**Source incident:** `backend/logs/main/application_20260706_144104.log` (Xerabank / project 2011)  
**Related:**
- [tracking-discovery/01-Overview-and-Improved-Flow.md](./tracking-discovery/01-Overview-and-Improved-Flow.md)
- [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md)
- [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)
- [Adobe-Heal-Industry-KPI-Matching-Guide.md](./Adobe-Heal-Industry-KPI-Matching-Guide.md)
- [PageName-Beacon-End-to-End-Modules.md](./PageName-Beacon-End-to-End-Modules.md)
- [tracking-discovery/07-Heal-Deploy-Integration.md](./tracking-discovery/07-Heal-Deploy-Integration.md)

---

## 1. Executive summary

Accelerator XDR’s audit engine **detects** Adobe Launch and Analytics beacons reliably, but the **main audit pipeline still treats beacons as opaque URLs**. Auto-Heal deploys Adobe Launch rules from **Define Goals / industry blueprint KPIs**, not from **parsed, interaction-correlated beacon evidence**.

On **2026-07-06**, a Xerabank session demonstrated this split clearly:

| Stage | Outcome |
|-------|---------|
| Initial audit (`audit_id=44`) | **FAIL** — 37% health, 23 failed scenarios |
| First heal attempt (23 scenarios) | **Blocked** — validation failed (Define Goals + CMS prerequisites) |
| Second heal attempt (4 scenarios) | **Deploy succeeded** — 2 Launch rules, 3 data elements, dev library published |
| Re-audit (`audit_id=45`) | **FAIL** — 35% health (worse), 25 failed scenarios |

**Root cause is architectural, not a single bug:** newer modules (`adobe_analytics_beacon`, `beacon_capture`, `tracking_contract_comparator`, `adobe_heal_contract`) implement the *target* model, but they are **not wired end-to-end** from main audit → stored results → heal deploy.

---

## 2. Incident timeline (from application log)

### 2.1 Sessions and URLs

| Audit ID | Session ID | URL | Health | Passed | Failed |
|----------|------------|-----|--------|--------|--------|
| 43 | `audit_15f74dbd-…` | `https://xerabank.xerago.com/` | 32% | 9 | 23 |
| 44 | `audit_cc6dc3d4-…` | `https://xerabank.xerago.com/products.html` | 37% | 11 | 23 |
| 45 | `audit_3ee6cef6-…` | `https://xerabank.xerago.com/products.html` (re-audit post-heal) | 35% | 8 | 25 |

All diagnosis runs logged `includes_auto_heal=False` until the explicit heal deploy after audit 44.

### 2.2 Heal validation — first attempt (blocked)

**Time:** ~14:54:32  
**Project:** 2011 | **Audit:** 44  
**Scenarios selected:** 23 (hover, CTA, scroll, forms, 404, search, etc.)

```
HEAL_VALIDATION_FAILED
  goals_loaded: true
  goals_configured: false
  goals_auto_selectable: false
  failed_check_ids:
    - data_layer_values_missing
    - cms_code_changes_required
```

| Blocker ID | Message (summary) |
|------------|-------------------|
| `data_layer_values_missing` | No industry Page Load metric for **Error page (404)** heals. Add a 404 Page View KPI with `page.*` paths and pageload trigger in Define Goals or industry template. |
| `cms_code_changes_required` | Site must push required data layer values from CMS/app code. Auto Heal can update Launch rules only; the website must emit the data layer. |

### 2.3 Heal validation — second attempt (passed, narrowed scope)

**Time:** ~14:55:17  
**Scenarios reduced to 4:**

- `form_tracking_1_formStart`
- `form_tracking_2_formStart`
- `page404_error_tagging`
- `internal_search_tracking`

```
HEAL_VALIDATION_PASSED
  goals_configured: false
  goals_auto_selectable: true
```

### 2.4 Auto-Heal deploy (succeeded)

**Time:** 14:55:41 – 14:58:33  
**Implementation:** `adobe_impl_1141_1783329941`  
**Property:** `PRc6170cf953a6444f8e8fae7561233711`

| Asset type | Count | Names (from log) |
|------------|-------|------------------|
| Data elements | 3 | `01\|Global\|FormName` → `form.name`, `02\|Global\|FormCategory` → `form.category`, `03\|Global\|SearchKeyword` → `search.keyword` |
| Rules | 2 | `01\|Global\|Focus\|Adobe Analytics\|Form Interaction`, `02\|Global\|Click\|Adobe Analytics\|Site Search` |
| Launch library | 1 | `Auto Heal 20260706092616` (development env) |

**Not deployed:** hover, CTA, scroll, phone, menu, image click, and 15+ other failed scenario types.

### 2.5 Re-audit regression signals

After heal publish, re-audit `audit_3ee6cef6` showed:

- **0 beacons** detected in early post-navigation window (then 5 total later)
- **CTA:** 0/4 successful interactions (`cta_successful_interactions: 0`)
- **Scroll:** FAIL (`scroll_result: FAIL`)
- **Form:** 1/2 scenarios passed (partial improvement only)
- **Interaction probes:** widespread `missing_tracking` on hover/CTA

This suggests the new library may have disrupted existing tagging, or new rules do not align with what the site actually fires.

---

## 3. Target architecture (7 phases)

The following is the **recommended end-state** for audit + heal. Each phase is compared to the current codebase in §4.

```mermaid
flowchart TB
    subgraph detect [Phase 1–2: Detection & Parsing]
        N[Navigate] --> L[Detect all Launch libraries]
        L --> B[Capture all /b/ss/ beacons]
        B --> P[Parse query string]
        P --> S[Store structured beacon JSON]
    end

    subgraph correlate [Phase 3–5: Correlation]
        I[User interaction] --> DL[Data layer push]
        DL --> R[Launch rule fires]
        R --> B2[Beacon captured]
        B2 --> C[Canonical interaction record]
    end

    subgraph heal [Phase 6–7: Heal]
        C --> G[Gap vs expected contract]
        G --> D[Deploy Launch/GTM from evidence]
        D --> V[Runtime proof + re-audit]
    end

    detect --> correlate --> heal
```

### 3.1 Phase 1 — Fix Adobe detection engine

**Today (simplified):**

```text
Navigate → Detect Launch script → Detect beacon URL → Done
```

**Target:**

```text
Navigate → Detect every Launch library → Capture every beacon → Parse every beacon
         → Associate beacon with library → Store structured result
```

**Target storage shape (per beacon):**

```json
{
  "library": "launch-18f0ce98e9c3-development",
  "library_url": "https://assets.adobedtm.com/.../launch-....min.js",
  "reportSuite": "1234",
  "pageName": "Products & Services — Xera Bank",
  "events": ["event1", "Page Load: Page Load"],
  "eVars": { "v1": "...", "v2": "Newsletter" },
  "props": { "c1": "..." },
  "pe": "lnk_o",
  "pev2": "Form Interaction",
  "g": "https://xerabank.xerago.com/products.html",
  "timestamp": "2026-07-06T09:31:20.833Z",
  "raw_url": "https://1234.112.2o7.net/b/ss/..."
}
```

### 3.2 Phase 2 — Parse Adobe beacon query string

Extract at minimum:

| Parameter family | Examples | Use |
|------------------|----------|-----|
| Page | `pageName`, `gn`, `g` | Page identity |
| Events | `events`, `pe`, `pev1`, `pev2` | Event + link tracking |
| Variables | `v1`–`v255` (eVars), `c1`–`c75` (props) | Dimension mapping |
| Commerce | `products`, `purchaseID` | E-commerce |
| Campaign | `campaign`, `ch` | Marketing |
| Suite | RSID in `/b/ss/{rsid}/` path | Report suite |

### 3.3 Phase 3 — Map interactions to beacons

**Target chain:**

```text
Click #loginBtn → window.dataLayer.push → Launch rule → /b/ss/ beacon → parsed JSON → scenario result
```

**Target scenario attachment:**

```json
{
  "interaction": "button_click",
  "selector": "#loginBtn",
  "beacon": {
    "events": ["event10"],
    "eVar1": "Login",
    "pe": "lnk_o",
    "pev2": "Login CTA"
  }
}
```

### 3.4 Phase 4 — Multiple Launch libraries

Log showed three Launch containers from different Adobe org segments. Target model:

```json
{
  "launchLibraries": [
    { "url": ".../launch-18f0....min.js", "propertyHint": "4fa03d1212c6/69b3eaeeb7ce" },
    { "url": ".../launch-7f68937d....min.js", "propertyHint": "4fa03d1212c6/040e774de1b7" },
    { "url": ".../launch-fd4df52d....min.js", "propertyHint": "de3a66fdc88b/5d6e16334639" }
  ]
}
```

Each beacon should reference which library context was active when it fired (best-effort via load order + `_satellite` state).

### 3.5 Phase 5 — Data layer correlation

**Target chain:**

```text
User click → dataLayer.push({ event, ... }) → Launch rule → Adobe beacon
```

**Target stored object:**

```json
{
  "interaction": "form",
  "dataLayer": {
    "event": "formStart",
    "formSelector": "#newsletterForm"
  },
  "analytics": {
    "events": ["Form Interaction"],
    "eVars": { "v2": "Newsletter" }
  }
}
```

### 3.6 Phase 6 — Interaction timeline

Single per-page artifact for diagnosis and replay:

```json
{
  "page": "https://xerabank.xerago.com/products.html",
  "timeline": [
    { "step": 1, "type": "page_load", "beacon": { "pageName": "...", "events": ["Page Load"] } },
    { "step": 2, "type": "form_focus", "dataLayer": { "event": "formStart" }, "beacon": { "pev2": "Form Interaction" } },
    { "step": 3, "type": "cta_click", "selector": "a.btn-primary", "beacon": null, "gap": "missing_tracking" }
  ]
}
```

### 3.7 Phase 7 — Canonical interaction model for Auto-Heal

**Target heal input (per failed row):**

```json
{
  "interaction": "button_click",
  "selector": "#loginBtn",
  "interaction_filter_key": "cta",
  "gap_code": "missing_tracking",
  "dataLayer": {
    "event": "internalcampaignClick",
    "internalCampaign": { "ctatext": "Search", "category": "Header" }
  },
  "adobe": {
    "pageName": "Home",
    "events": ["event10"],
    "eVars": { "v1": "Login" },
    "props": {},
    "pe": "lnk_o"
  },
  "expected_contract": { },
  "observed_contract": { }
}
```

From this single object, the system can generate:

- Adobe data elements and rules
- GTM variables, triggers, and tags
- Runtime proof expectations

---

## 4. Current implementation vs target (code map)

### 4.1 Summary matrix

| Phase | Module exists? | Wired in main audit? | Wired in heal deploy? | Gap severity |
|-------|----------------|----------------------|------------------------|--------------|
| 1 Detection | Yes | Partial | N/A | Medium |
| 2 Beacon parsing | **Yes** (`adobe_analytics_beacon.py`) | **No** (URLs only) | **No** | **High** |
| 3 Interaction ↔ beacon | **Yes** (prescriptive probes) | **No** (probes only) | Partial | **High** |
| 4 Multi Launch | Partial (URL list) | Partial | No | Medium |
| 5 Data layer | **Yes** (hook) | Partial (page-level) | Partial | High |
| 6 Timeline | **No** | No | No | Medium |
| 7 Canonical JSON | **Yes** (contracts) | Prescriptive rows only | Goals-first | **Critical** |

### 4.2 Phase 2 — Parser exists but is not persisted

**File:** `backend/services/adobe_analytics_beacon.py`

- `parse_ss_beacon()` — extracts `pageName`, `events`, `pe`, `pev2`, `evars`, `raw_params`
- `classify_ss_beacon()` — page view (`s.t`) vs link (`s.tl`)
- **Missing from parser:** `props` (c1–c75), `products`, `campaign`, `server`, full RSID normalization

**Main audit still logs truncated URLs:**

**File:** `backend/services/advanced_analytics_audit_engine.py`

- `_record_live_ss_beacon()` — stores URL list, RSID regex, pageName regex
- Request handler logs: `Adobe Analytics beacon detected: {url[:100]}...`
- `_analyze_multiple_server_calls()` — uses `classify_ss_beacon` internally but output is not the system of record

**Beacon capture step stores URL samples only:**

**File:** `backend/services/audit_step_tracker.py` → `log_beacon_capture_step()`

```python
payload_samples={"beacon_samples": samples, "beacon_count": len(beacon_urls)}
# samples = truncated URL strings, not parsed objects
```

### 4.3 Phase 3 — Correlation only in prescriptive mode

**Files:**

| File | Role |
|------|------|
| `backend/services/interaction_probes/beacon_capture.py` | Captures beacons + DL pushes during an action |
| `backend/services/interaction_probes/prescriptive_probe.py` | `capture_tracking_during` → `compare(expected, observed)` |
| `backend/services/tracking_contract_comparator.py` | Gap codes: `missing_tracking`, `missing_datalayer`, etc. |

**Not unified:** `form_tracking_engine.py`, `cta_tracking_engine.py`, and main detection run as separate pipelines. Form engine stores `snippet` + raw URL, not structured parse output on the scenario row.

### 4.4 Phase 4 — Launch libraries

**File:** `backend/services/advanced_analytics_audit_engine.py`

- Collects `launch_scripts: []` (deduped URLs)
- Sets `adobe_launch: bool` from script count + `_satellite`
- **No** per-library metadata, property ID resolution, or beacon attribution

### 4.5 Phase 5 — Data layer

**Files:**

| File | Role |
|------|------|
| `backend/services/audit_data_layer_hook.py` | Injects hook; pushes to `window.__healProofPushes` |
| `backend/services/advanced_analytics_audit_engine.py` | Installs hook; merges pushes at page level |
| `backend/services/audit_data_layer_logging.py` | End-of-audit scenario ↔ DL mapping via Define Goals |

**Gaps:**

- Per-click DL logging is not in the main application log (only aggregated scenario audit at end)
- First products audit skipped DL capture: *"no Define Goals metrics with datalayer_event_name"*
- Site pushes `formStart` / `pageLoad`; heal deployed rules for `Form Interaction` / `Site Search` — **event name mismatch**

### 4.6 Phase 6 — Timeline

No `timeline` structure in codebase. Audit steps are separate: `page_load`, `interaction_detection`, `beacon_capture`, `data_layer_capture`, `validation`.

### 4.7 Phase 7 — Heal input model

**Contract stack (built, partially used):**

| File | Role |
|------|------|
| `backend/services/tracking_contract_generator.py` | `TrackingContract` from blueprint + element |
| `backend/services/tracking_contract_comparator.py` | Expected vs observed |
| `backend/services/adobe_heal_contract.py` | `enrich_scoped_project_data_with_contracts()` |
| `backend/services/goal_generator_from_observed.py` | Goals from observed DL on heal rows |
| `backend/services/adobe_heal_plan.py` | `validate_heal_deploy_project_data()` — **Define Goals gate** |

**Heal deploy path (actual):**

```text
project_data.goals (Define Goals / industry auto-select)
    → scope_project_data_for_heal()
    → validate_heal_deploy_project_data()
    → autotag_main.execute_implementation()
    → Adobe Reactor rules from KPI tree
```

**Not the primary path:**

```text
audit scenario rows (expected_contract + observed_contract + parsed beacons)
    → goal_generator_from_observed
    → evidence-driven rule deploy
```

**API entry:** `POST /api/autotag/adobe/trigger-implementation` (`backend/routers/autotag_routes.py`)

---

## 5. Why Auto-Heal did not fix the audit (detailed)

### 5.1 Prerequisite gates (by design)

Auto-Heal validation intentionally blocks when:

1. **Define Goals not configured** (`goals_configured: false`) and industry templates cannot auto-select for the full scenario set (`goals_auto_selectable: false`).
2. **404 / infrastructure heal** requires a pageload metric with `datalayer_event_name` — missing for `page404_error_tagging`.
3. **CMS / data layer** issues require site-side changes — Auto-Heal cannot push `form.name`, `search.keyword`, etc. from Launch alone.

These are logged via `backend/services/adobe_heal_validation_logging.py` (`heal.validation` logger).

### 5.2 Narrow heal scope

| Metric | Full failure set | Heal scope |
|--------|------------------|------------|
| Failed scenarios | 23–25 | 4 selected |
| Launch rules created | — | 2 |
| Data elements | — | 3 |

~19 interaction categories were never addressed by deploy.

### 5.3 Template deploy vs observed traffic

| Site emits (from log) | Heal deployed |
|----------------------|---------------|
| `formStart` on focus | Rule: `Form Interaction` on Focus |
| `pageLoad` | No dedicated page-load heal in this scope |
| `search` event (when present) | Rule: `Site Search` on Click |
| CTA / hover / scroll | No rules |

Without **observed beacon → deploy** wiring, heal reproduces **blueprint intent**, not **live analytics payloads**.

### 5.4 Parser not in the feedback loop

Because parsed beacons are not stored on scenario rows:

- Heal cannot infer: “recreate `pe=lnk_o`, `pev2=Form Interaction`, `v2=Newsletter`”
- Comparator gaps remain generic (`missing_tracking`) without Adobe field-level diff
- Re-audit cannot diff structured before/after heal

### 5.5 Possible post-publish regression

Re-audit showed **0 beacons** immediately after navigation. Without a timeline + parsed diff, root cause is ambiguous:

- New Launch library broke existing rules
- Rule trigger mismatch (Focus vs `formStart`)
- Timing / consent / library load order
- Multiple conflicting Launch containers on one page

---

## 6. Data flow diagrams

### 6.1 Current production flow

```mermaid
flowchart LR
    subgraph audit [Main Audit]
        A1[Navigate] --> A2[Log beacon URL]
        A2 --> A3[Interaction probes]
        A3 --> A4[Scenario PASS/FAIL]
        A4 --> A5[beacon_samples: URL strings]
    end

    subgraph heal [Auto-Heal]
        H1{Validation}
        H2[Define Goals / industry KPI]
        H3[autotag deploy]
        H4[Re-audit]
    end

    A5 -.->|not consumed| H2
    A4 --> H1
    H1 -->|pass| H2 --> H3 --> H4
```

### 6.2 Target flow

```mermaid
flowchart LR
    subgraph audit [Enhanced Audit]
        B1[Navigate] --> B2[Parse + store beacons]
        B2 --> B3[Interact + capture DL + beacon]
        B3 --> B4[Canonical row JSON]
        B4 --> B5[Timeline per page]
    end

    subgraph heal [Evidence-Driven Heal]
        C1[Read rows + contracts]
        C2[Generate goals from observed]
        C3[Deploy Launch/GTM]
        C4[Runtime proof]
        C5[Re-audit diff]
    end

    B4 --> C1
    B5 --> C5
    C1 --> C2 --> C3 --> C4 --> C5
```

---

## 7. Implementation priority (recommended)

### P0 — Unblock heal correctness (1–2 sprints)

| # | Task | Primary files | Outcome |
|---|------|---------------|---------|
| 1 | Persist `parse_ss_beacon()` output on every `/b/ss/` hit | `advanced_analytics_audit_engine.py`, `audit_step_tracker.py` | Structured beacon store |
| 2 | Extend parser: `props`, RSID, `g`, `products` | `adobe_analytics_beacon.py` | Full AA payload model |
| 3 | Attach parsed beacon + DL to prescriptive scenario rows in DB/API | `prescriptive_audit_fields.py`, scenario persistence | Heal rows carry evidence |
| 4 | Pass `heal_rows` with contracts into `trigger-implementation` | Frontend + `autotag_routes.py` | `enrich_scoped_project_data_with_contracts` used |
| 5 | When `goals_configured=false`, call `goal_generator_from_observed` | `adobe_heal_plan.py`, `adobe_heal_contract.py` | Deploy from observed, not only template |

### P1 — Correlation & libraries (2–3 sprints)

| # | Task | Primary files | Outcome |
|---|------|---------------|---------|
| 6 | Use `capture_tracking_during` in CTA/form/scroll engines | `cta_tracking_engine.py`, `form_tracking_engine.py` | Unified interaction capture |
| 7 | `launchLibraries[]` with property hints | `advanced_analytics_audit_engine.py` | Multi-container support |
| 8 | Page-level interaction timeline | New: `audit_interaction_timeline.py` | Single diagnosis artifact |
| 9 | Wire `auto_verify` + `adobe_heal_runtime_proof` post-deploy | `autotag_routes.py`, `adobe_heal_runtime_proof.py` | Automatic heal verification |

### P2 — Product & ops

| # | Task | Status | Outcome |
|---|------|--------|---------|
| 10 | Document required Define Goals for 404 heal | **Done** (§8 + below) | Fewer `data_layer_values_missing` blocks |
| 11 | UI: show CMS blocker vs Launch-healable gaps | **Done** | Row pills + split blocker dialog |
| 12 | Heal scope warning when &lt; 50% of failures selected | **Done** | Toolbar + confirm + validation logs |

**P2 implementation (2026-07-06):**

- `frontend/lib/audit-heal-channel.ts` — per-row **Launch heal** / **CMS fix** / **CMS + Launch** labels
- `frontend/lib/audit-heal-scope.ts` — coverage warning when partial selection &lt; 50%
- `frontend/lib/audit-adobe-heal-validation.ts` — `siteBlockers` vs `launchBlockers` partition
- `frontend/components/audit-adobe-heal-blockers-dialog.tsx` — two-section prerequisite UI
- `backend/services/adobe_heal_validation_logging.py` — logs `heal_scope`, `site_blocker_ids`, `launch_blocker_ids`

#### Define Goals for 404 heal (P2-10)

Add a **Page View** metric before healing `page404_error_tagging`:

| Field | Value |
|-------|--------|
| Metric name | Error page (404) Page View |
| `event_trigger_type` | Page Load / Pageload |
| `datalayer_event_name` | `pageLoad` or site-specific pageload event |
| `data_layer_path` | `page.*` (or paths your 404 template pushes) |
| Interaction filter | `page_load` / infrastructure |

Without this KPI, validation returns `data_layer_values_missing` and heal cannot create a pageload rule for 404 infrastructure scenarios.

---

## 8. Xerabank session — actionable checklist

For project **2011** / `xerabank.xerago.com/products.html`:

- [ ] **Define Goals:** Add metrics with `datalayer_event_name` for form, search, and **404 Page View** (pageload, `page.*` paths).
- [ ] **CMS:** Ensure site pushes `form.name`, `form.category`, `search.keyword` (or align blueprint to actual `formStart` event names).
- [ ] **Heal scope:** Either fix prerequisites and heal all failing categories, or accept partial heal (form + search only).
- [ ] **Launch:** Verify dev library `Auto Heal 20260706092616` does not conflict with existing containers; confirm triggers match `formStart` not generic `Form Interaction`.
- [ ] **Re-audit:** Compare parsed beacon diff before/after heal once P0 parsing is implemented.

---

## 9. Key code references

| Concern | Path |
|---------|------|
| Beacon parse/classify | `backend/services/adobe_analytics_beacon.py` |
| Main audit engine | `backend/services/advanced_analytics_audit_engine.py` |
| Per-interaction capture | `backend/services/interaction_probes/beacon_capture.py` |
| Prescriptive compare | `backend/services/interaction_probes/prescriptive_probe.py` |
| Contract compare | `backend/services/tracking_contract_comparator.py` |
| Heal validation gate | `backend/services/adobe_heal_plan.py` |
| Heal + contracts merge | `backend/services/adobe_heal_contract.py` |
| Goals from observed | `backend/services/goal_generator_from_observed.py` |
| Heal validation logs | `backend/services/adobe_heal_validation_logging.py` |
| Runtime proof | `backend/services/adobe_heal_runtime_proof.py` |
| Data layer hook | `backend/services/audit_data_layer_hook.py` |
| Adobe heal API | `backend/routers/autotag_routes.py` (`/adobe/trigger-implementation`) |

---

## 10. Glossary

| Term | Meaning |
|------|---------|
| **Define Goals** | Project KPI/metric configuration (`project_data.goals`) used by audit DL logging and heal deploy |
| **Prescriptive mode** | Audit mode using `TrackingBlueprint` + `expected_contract` / `observed_contract` |
| **Heal row** | A failed audit scenario row selected for Auto-Heal, with `scenario_id`, `gap_code`, contracts |
| **`goals_auto_selectable`** | Validation flag: industry/blueprint can supply metrics without saved Define Goals |
| **`cms_code_changes_required`** | Blocker: site must implement data layer pushes; Launch-only heal insufficient |
| **Runtime proof** | Post-deploy browser verification via `adobe_heal_runtime_proof.py` |

---

## 11. Revision history

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-06 | Engineering | Initial gap analysis from `application_20260706_144104.log` and architecture review |
