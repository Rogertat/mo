# Research 1 — Audit, Crawl Data Flow & Adobe Launch Auto-Heal Validation

**Version:** 1.0.0  
**Date:** 2026-06-24  
**Scope:** Audit purpose and gaps, website data samples through the pipeline, `AdobeHealValidationResult` shape and UI skeleton gaps  
**Related:** [Adobe-Launch-Auto-Heal-UI-Skeleton.md](./Adobe-Launch-Auto-Heal-UI-Skeleton.md) · [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) · [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md)

---

## Table of contents

1. [Why we perform the audit](#1-why-we-perform-the-audit)
2. [Primary purpose and goals](#2-primary-purpose-and-goals)
3. [Website data samples through the pipeline](#3-website-data-samples-through-the-pipeline)
4. [Validation object shape (`AdobeHealValidationResult`)](#4-validation-object-shape-adobehealvalidationresult)
5. [Current implementation gaps](#5-current-implementation-gaps)
6. [How to fix the gaps](#6-how-to-fix-the-gaps)
7. [Target architecture](#7-target-architecture)
8. [Why required data may not be captured during crawl](#8-why-required-data-may-not-be-captured-during-crawl)
9. [Priority action list](#9-priority-action-list)

---

## 1. Why we perform the audit

The audit is a **live health check** for analytics on a website.

The product loads real pages in Playwright, observes network beacons, tag managers, data layer pushes, and simulated user interactions (forms, CTAs, scroll, search, 404 flows), then reports **what works and what is broken** — without modifying GTM, Adobe Launch, or site code.

It answers operational questions such as:

- Is Adobe Launch / GTM / AEP Web SDK present and loading?
- Are page views and business events firing?
- Are forms, CTAs, scroll depth, internal search, and error pages tracked correctly?

The audit is the **Detect** step in the broader loop:

```
Detect (audit) → Define Goals → Auto Heal (deploy) → Verify → Health score improvement
```

---

## 2. Primary purpose and goals

### 2.1 Primary purpose

**Read-only diagnostics.** No Adobe Reactor, GTM API, or CMS changes during audit.

| Mode | Engine | Primary signals |
|------|--------|-----------------|
| Adobe Launch | `AdvancedAnalyticsAuditEngine` (`audit_type=launch`) | `/b/ss/` beacons, Launch script, `_satellite`, AppMeasurement |
| GTM | `AdvancedAnalyticsAuditEngine` (`audit_type=gtm`) | GA4 `/collect`, `dataLayer`, `gtm.js` |
| AEP Web SDK | `AepWebSdkAuditEngine` | `window.alloy`, Edge `/interact` / `/ee`, XDM |

Output: **PASS / WARN / FAIL** scenario rows per URL + weighted health score.

### 2.2 Business goals

| Goal | Outcome |
|------|---------|
| Actionable issue list | Per-URL, per-category failures operators can act on |
| Prioritization | Health score and category weights guide what to fix first |
| Auto Heal input | Selected FAIL/WARN rows drive scoped Launch/GTM deploy |
| Proof of improvement | Post-heal verification and score delta |

### 2.3 Technical goals

| Goal | Implementation |
|------|----------------|
| URL discovery | `url_crawler.crawl_page` for multi-depth audits |
| Per-URL diagnosis | Playwright + platform-specific engines |
| Persistence | `AnalyticsPresenceScenarioDB` rows + audit aggregates |
| Streaming | WebSocket progress + `_persist_completed_url_live()` |
| Heal contract | `scenario_id` → Define Goals metric → `datalayer_event_name` |

### 2.4 End-to-end flow

```
Audit page
  → ComprehensiveAuditService (base_routes.py)
  → Engine per URL (Launch/GTM/AEP)
  → Scenario rows + technical_details
  → audit-results-real.tsx (group by URL → category)
  → (optional) validateAdobeHealPrerequisites → Auto Heal deploy
```

**Key files**

| Area | Path |
|------|------|
| Orchestration | `backend/services/comprehensive_audit_service.py` |
| Launch/GTM engine | `backend/services/advanced_analytics_audit_engine.py` |
| AEP engine | `backend/services/aep_websdk_audit_engine.py` |
| Data layer capture | `backend/services/audit_data_layer_logging.py` |
| Heal validation | `frontend/lib/audit-adobe-heal-validation.ts` |
| Blockers UI | `frontend/components/audit-adobe-heal-blockers-dialog.tsx` |
| Heal deploy | `frontend/lib/audit-auto-heal-service.ts` |

---

## 3. Website data samples through the pipeline

### 3.1 Layer map

| Data | From website? | Where it appears |
|------|---------------|------------------|
| `adobeDataLayer.push({...})` payloads | Yes | Audit logs; post-heal `data_layer_pushes` only |
| Launch script URLs in `evidence` | Yes (DOM/network) | Scenario rows, `urlGroups` |
| `details` / `status` / `scenario_id` | Derived from crawl | API scenarios → validation input |
| `goalMetrics` / `scoped_project_data` | No (Define Goals DB) | Validation + deploy POST |
| `AdobeHealValidationResult` | No (computed in browser) | Blockers + confirm dialogs |

### 3.2 Raw data layer captures (browser hook)

Hook installs on `adobeDataLayer`, `dataLayer`, `digitalData` via `AUDIT_DATA_LAYER_HOOK_SCRIPT` in `audit_data_layer_logging.py`. Each `push()` is copied to `window.__healProofPushes`.

**Example payloads the site pushed:**

```json
[
  { "event": "pageView", "page": { "pageName": "Checkout", "pageType": "checkout" } },
  {
    "event": "formStart",
    "form": { "name": "Loan Application", "step": 1 }
  }
]
```

**Gap:** These are logged and used for post-heal runtime proof — **not** stored on scenario API rows.

### 3.3 Scenario row (backend → frontend API)

```json
{
  "scenario_id": "form_tracking_1_formStart",
  "scenario_title": "Form 1 - Form Start",
  "status": "FAIL",
  "source_url": "https://shop.example.com/checkout",
  "evidence": [],
  "details": "Form 1 did not trigger formStart tracking event",
  "recommendation": "Add event tracking for form interactions"
}
```

**Adobe Launch presence (PASS):**

```json
{
  "scenario_id": "adobe_launch",
  "scenario_title": "Adobe Launch Container",
  "status": "PASS",
  "source_url": "https://shop.example.com/checkout",
  "evidence": ["https://assets.adobedtm.com/launch-EN...-min.js"],
  "details": "Found 1 Launch script(s)",
  "recommendation": "Adobe Launch container is properly configured"
}
```

### 3.4 `urlGroups` (validation input from audit UI)

Built in `audit-results-real.tsx` from `scenariosForDisplay`:

```json
[
  {
    "url": "https://shop.example.com/checkout",
    "allCategories": [
      {
        "category": "Tag Presence Audit",
        "groupStatus": "PASS",
        "iterations": [
          {
            "scenario_id": "adobe_launch",
            "status": "PASS",
            "source_url": "https://shop.example.com/checkout",
            "details": "Found 1 Launch script(s)",
            "evidence": ["https://assets.adobedtm.com/launch-EN...-min.js"]
          }
        ]
      },
      {
        "category": "Form & Engagement Tracking Audit",
        "groupStatus": "FAIL",
        "iterations": [
          {
            "scenario_id": "form_tracking_1_formStart",
            "status": "FAIL",
            "details": "Form 1 did not trigger formStart tracking event"
          }
        ]
      }
    ]
  }
]
```

### 3.5 Heal selection (`pendingHeal`)

```json
{
  "url": "https://shop.example.com/checkout",
  "categories": ["Form & Engagement Tracking Audit"],
  "scenarioIds": ["form_tracking_1_formStart"],
  "rowKeys": [
    "https://shop.example.com/checkout::Form & Engagement Tracking Audit::form_tracking_1_formStart::0"
  ],
  "issueTypes": ["Form"],
  "rows": [
    {
      "category": "Form & Engagement Tracking Audit",
      "scenario_id": "form_tracking_1_formStart",
      "scenario_title": "Form 1 - Form Start",
      "status": "FAIL",
      "details": "Form 1 did not trigger formStart tracking event",
      "evidence": []
    }
  ]
}
```

`row_key` format: `source_url` + `category` + `scenario_id` + `url_index`.

### 3.6 Validation input (`validateAdobeHealPrerequisites`)

```json
{
  "healUrl": "https://shop.example.com/checkout",
  "rows": [ "..." ],
  "scenarioIds": ["form_tracking_1_formStart"],
  "urlGroups": [ "..." ],
  "goalMetrics": [
    {
      "metricId": 1,
      "metricName": "Form Start",
      "eventName": "formStart",
      "dimensions": [{ "name": "Form name", "datalayerPaths": ["form.name"] }],
      "eventPaths": ["form.name"],
      "triggerTypes": ["focus"]
    }
  ],
  "goalsLoaded": true,
  "goalsConfigured": true,
  "goalsAutoSelectable": false
}
```

### 3.7 Deploy POST (`/adobe/trigger-implementation`)

```json
{
  "config_id": 42,
  "project_id": 101,
  "audit_type": "launch",
  "issue_types": ["Form"],
  "categories": ["Form & Engagement Tracking Audit"],
  "scenario_ids": ["form_tracking_1_formStart"],
  "deploy_all_goals": false,
  "row_keys": ["https://shop.example.com/checkout::..."],
  "heal_rows": [
    {
      "scenario_id": "form_tracking_1_formStart",
      "category": "Form & Engagement Tracking Audit",
      "scenario_title": "Form 1 - Form Start"
    }
  ],
  "scoped_project_data": { "goals": [ "..." ] },
  "auto_verify": true,
  "publish_environment": "staging",
  "original_audit_id": 622
}
```

### 3.8 Post-heal runtime proof (website re-sampled)

```json
{
  "scenario_id": "form_tracking_1_formStart",
  "source_url": "https://shop.example.com/checkout",
  "layers": {
    "data_layer_runtime": true,
    "network_beacon": true,
    "payload_mapping": true
  },
  "proof_status": "verified",
  "beacon_urls": ["https://smetrics.example.com/b/ss/..."],
  "data_layer_pushes": [
    { "event": "formStart", "form": { "name": "Loan Application", "step": 1 } }
  ]
}
```

---

## 4. Validation object shape (`AdobeHealValidationResult`)

Defined in `frontend/lib/audit-adobe-heal-validation.ts`.

### 4.1 Type definition

```typescript
export type AdobeHealValidationCheck = {
  id: AdobeHealBlockerId
  label: string
  passed: boolean
  message: string
  urls?: string[]
}

export type AdobeHealValidationResult = {
  checks: AdobeHealValidationCheck[]
  blockers: AdobeHealValidationCheck[]
  hasBlockers: boolean
}
```

Check IDs: `launch_script_missing` · `data_layer_values_missing` · `form_button_data_missing` · `cms_code_changes_required`.

`blockers` = subset of `checks` where `passed === false`.

### 4.2 Why the validation result can be “incomplete”

#### A. Individual checks fail (`passed: false`)

**`data_layer_values_missing`** — many branches in `checkDataLayerValuesDefined()`:

| Cause | Condition |
|-------|-----------|
| Goals still loading | `goalsLoaded === false` |
| No project / industry / goals | `!goalsConfigured && !goalsAutoSelectable` |
| Interaction heal + unsaved goals | `requiresSiteDataLayerPush` + `!goalsConfigured` |
| Launch-only heal | May **pass** with empty goals |
| No deploy-ready metrics | No `datalayer_event_name` in goals tree |
| No row-to-metric match | `scopeMetricsForHealSelection()` empty |
| Incomplete contract | Missing event name and/or data-layer paths |

Contract strictness depends on heal type:

- **Interaction heals** (form, click, scroll): `metricHasAdobeDeployContract` — needs `datalayer_event_name` only.
- **Other heals**: `metricHasHealableDataLayerContract` — needs event name **and** at least one path.

**`launch_script_missing`** — `adobe_launch` / `aep_alloy_launch` scenario is FAIL/WARN on healed URL(s) in `urlGroups`.

**`form_button_data_missing`** — form/button rows where audit `details` show **0 attempts** (no clickable elements), not “clicks happened but tracking failed.”

**`cms_code_changes_required`** — rollup of site-side failures:

- Launch missing → “install the Adobe Launch embed snippet”
- Data layer check failed **and** `healSelectionRequiresSiteDataLayerPush()` → “define and push required data layer values from site code”
- Form/button check failed → “expose form/button markup on the page”
- `urls` copied **only** from `launchCheck.urls`

#### B. Shape lacks structured detail

| Gap | Effect |
|-----|--------|
| No `missingMetrics[]` | Metric names embedded in `message` string (max 3 + `"…"`) |
| Inconsistent `urls` | Only Launch check reliably sets URLs; data layer check never does |
| Confirm dialog strips URLs | Blockers show `check.urls`; confirm shows message or `"OK"` only |
| No cross-check linkage | CMS does not record which upstream checks failed |
| Input may be unresolved | Depends on async `resolveGoalMetricsForHealValidation`, row `scenario_id`, `urlGroups` |

### 4.3 UI skeleton wireframe gaps (Stage 5 §B)

Reference: [Adobe-Launch-Auto-Heal-UI-Skeleton.md](./Adobe-Launch-Auto-Heal-UI-Skeleton.md) lines 212–223.

#### Lines 212–213 — `data_layer_values_missing`

**Wireframe (abbreviated):**

```
✗ Required data layer values (Define Goals)
  Define Goals metrics are incomplete for: Form Start…
```

**Missing vs implementation:**

| Gap | Implementation |
|-----|----------------|
| Truncated metric list | Up to 3 names + `", …"` |
| Missing qualifier | `"for Adobe Launch fixes:"` vs `"in Define Goals for:"` |
| Missing remediation | e.g. *"Each selected metric needs a datalayer_event_name…"* |
| Single narrative | 10+ distinct failure messages (loading, no goals, no match, missing paths, etc.) |
| Richer example elsewhere | Stage 3 §B (lines 109–115) is more complete than blockers sketch |

#### Lines 218–223 — `cms_code_changes_required`

**Wireframe (abbreviated):**

```
✗ CMS / application code changes
  …define and push required data layer values…
  Affected URL(s): https://shop.example.com/checkout
```

**Missing vs implementation:**

| Gap | Implementation |
|-----|----------------|
| Misleading URL line | CMS `urls` come **only** from `launchCheck.urls` |
| Conditional rollup | Data-layer failure in CMS only when `requiresSiteDataLayerPush` |
| Compound failures | Multiple reasons joined with `"; "` |
| Truncated message | Full suffix: *"Auto Heal can update Adobe Launch rules, but the website must be updated…"* |

**Impact on heal flow:**

- Operators may fix wrong Define Goals fields or assume URL-scoped issue when problem is project-level.
- User can **Proceed with Adobe Launch deploy** past blockers even when site prerequisites are unmet.
- Post-deploy verification may fail because site-side work was never done.

---

## 5. Current implementation gaps

### 5.1 Data loss on persistence (P0)

`ComprehensiveAuditService._save_audit_data` and `_persist_completed_url_live` write only:

`scenario_id`, `scenario_title`, `status`, `evidence`, `details`, `recommendation`, `source_url`

DB model also has `interaction_filter_key`, `category`, `ui_details`, `element_metadata` — **not written** on the active path. `comprehensive_category_validator.py` does write them but is not the primary router path.

**Impact:** UI and heal re-infer category/interaction type from `scenario_id` + title.

### 5.2 Data layer payloads not in API (P0)

`_audit_data_layer_pushes` used only for `log_all_scenarios_data_layer_details()` — not in scenario rows or `technical_details` returned to frontend.

### 5.3 Mock fallback on engine failure (P0)

On `AdvancedAnalyticsAuditEngine` exception, service falls back to `_get_comprehensive_audit_data()` (mock). Results can look successful with synthetic data.

### 5.4 Field truncation (P1)

| Field | Limit |
|-------|-------|
| `details` / `recommendation` | 1000 chars |
| `evidence` items | 2000 chars |

Aggregated interaction reports lose tail content; heal checks parse `details` for patterns like `0 attempts`.

### 5.5 Platform and interaction parity (P1)

Per [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md):

- AEP internal search diagnosis partial vs Launch/GTM.
- AEP Auto Heal not audit-scoped.
- Some interaction keys (`dropdown`, `location`, `click_to_top`) weak or absent.
- CTA placement / popup flags often only in evidence strings.

### 5.6 Two “crawl” layers conflated (P1)

| Layer | Role | Limit |
|-------|------|-------|
| URL crawl (`url_crawler`) | Link/sitemap discovery | No analytics |
| Interaction diagnosis (Playwright) | Probes per URL | Heavy, scope-gated, timeout-bound |

### 5.7 Monolithic engines (P2)

`advanced_analytics_audit_engine.py` ~5,800 lines; form, CTA, scroll, GA4, Launch, scoring in one class.

### 5.8 Heal validation disconnected from captures (P2)

`validateAdobeHealPrerequisites` uses Define Goals + audit text, not stored data layer samples.

### 5.9 Interaction scope silent skips (P1)

Narrow `interaction_scope` (e.g. `page_load` only) skips form/CTA/scroll with log lines only — no `NOT_RUN` scenario rows.

---

## 6. How to fix the gaps

| Priority | Issue | Fix |
|----------|--------|-----|
| **P0** | Dropped DB fields | Unify persistence in `ComprehensiveAuditService`: call `apply_interaction_filter_key()`, persist `interaction_filter_key`, `category`, `ui_details`, `element_metadata` in `_save_audit_data` and `_persist_completed_url_live` |
| **P0** | Data layer payloads lost | Add `captured_data_layer_events` (JSON, capped) per scenario or per URL in `technical_details`; expose in API |
| **P0** | Mock fallback | Replace with explicit `analysis_failed` scenario; never mix mock with real audit data |
| **P1** | Truncation | Use `ui_details` (4k) for long text; keep short summary in `details` |
| **P1** | Scope skips | Emit `INFO` / `NOT_RUN` rows when probes skipped |
| **P1** | AEP search | Wire `run_internal_search_probe()` in `AepWebSdkAuditEngine` |
| **P2** | Platform parity | Shared probe interface + Launch/GTM/AEP adapters |
| **P2** | Validation richness | Extend `AdobeHealValidationCheck`: `missingMetrics`, `affectedUrls`, `remediation` |
| **P2** | Heal closed loop | Launch verify + score impact using persisted snapshots |

### 6.1 Extend validation check shape (proposed)

```typescript
export type AdobeHealValidationCheck = {
  id: AdobeHealBlockerId
  label: string
  passed: boolean
  message: string
  urls?: string[]
  missingMetrics?: string[]
  reasons?: string[]
  remediation?: "define_goals" | "install_launch" | "site_data_layer" | "expose_elements"
}
```

Align [Adobe-Launch-Auto-Heal-UI-Skeleton.md](./Adobe-Launch-Auto-Heal-UI-Skeleton.md) §B wireframes and §D JSON with full runtime messages from `checkDataLayerValuesDefined()` and `checkCmsCodeChangesRequired()`.

---

## 7. Target architecture

```mermaid
flowchart TB
  subgraph orchestration [Orchestration]
    CAS[ComprehensiveAuditService]
    CAS --> URLCrawl[URL Discovery]
    CAS --> JobQueue[Per-URL Diagnosis Jobs]
  end

  subgraph diagnosis [Modular diagnosis]
    JobQueue --> ProbeRunner[Interaction Probe Runner]
    ProbeRunner --> Infra[Infrastructure Probes]
    ProbeRunner --> Form[Form Probe]
    ProbeRunner --> CTA[CTA Probe]
    ProbeRunner --> Scroll[Scroll Probe]
    ProbeRunner --> Search[Search Probe]
    ProbeRunner --> DL[Data Layer Collector]
    ProbeRunner --> Net[Network Beacon Collector]
  end

  subgraph platform [Platform adapters]
    Infra --> Launch[Launch]
    Infra --> GTM[GTM]
    Infra --> AEP[AEP]
  end

  ProbeRunner --> ScenarioStore[(Scenario rows + metadata)]
  DL --> ScenarioStore
  Net --> ScenarioStore
  ScenarioStore --> UI[Results UI]
  ScenarioStore --> Heal[Auto Heal + Validation]
```

### Engineering principles

1. **Single persistence module** — all engine-emitted fields survive to DB/API.
2. **Probe-per-interaction** — small modules under `interaction_probes/`; engines orchestrate only.
3. **Platform adapters** — shared contract; differ in beacon parsing and event matching.
4. **Explicit run manifest** — per URL: probes run / skipped / failed, timing, capture counts.
5. **Fail closed** — engine errors → FAIL row, not mock data.
6. **Separate URL discovery from diagnosis** — crawler produces queue; diagnosis jobs retriable.
7. **Observability** — structured logs + optional store for raw beacon/DL samples.
8. **Contract-driven heal** — Define Goals + scenario registry; validation uses structured fields.

### Scalability notes

- Shared browser + isolated context per URL (existing).
- `MAX_CONCURRENT_AUDITS = 6`; make per-URL jobs idempotent.
- Depth tiers: quick = infrastructure; deep = full interactions.
- `BATCH_TIMEOUT_SECONDS = 2400` accommodates long CTA passes — consider scoped runs.

---

## 8. Why required data may not be captured during crawl

“Crawl” = **URL discovery** + **per-page diagnosis**. Missing data can originate at any layer.

### 8.1 URL discovery limitations

| Cause | Effect |
|-------|--------|
| Link-only discovery | SPA routes, deep funnels not in HTML links |
| Auth / paywall / geo | 403, challenge pages, skipped URLs |
| Depth caps | Discovered URLs truncated before diagnosis |
| Crawler optional dep | `crawl4ai` may be unavailable; fallback behavior varies |

**Address:** Manual URL lists, authenticated profiles, SPA route discovery, explicit unreachable-URL rows.

### 8.2 Interaction scope gating

When `interaction_scope` excludes `form`, `cta`, `scroll`, etc., engines skip probes and log only (e.g. *"Skipping form tracking ('form' not in interaction_scope)"*).

**Address:** `NOT_RUN` scenario rows; default broader scope for heal-oriented audits.

### 8.3 Timing and async tracking

- Fixed `wait_for_timeout` may be too short for slow beacons.
- Consent-dependent firing; audit applies consent cookies but not all patterns.
- Scroll analysis reloads page — can affect page_view reconciliation.

**Address:** Event-driven waits for `/b/ss/` or data layer events; configurable timeouts; late-signal reconciliation (`_reconcile_late_detection_signals`).

### 8.4 Anti-bot / challenge interstitials

Challenge pages → WARN or missed tags.

**Address:** Retry, lower concurrency, proxy option, explicit `challenge_detected` scenario.

### 8.5 Data layer hook limitations

- Events before hook install missed (except initial array snapshot).
- Only `adobeDataLayer`, `dataLayer`, `digitalData`.
- Direct assignment (not `push`) not captured.

**Address:** Earlier hook; poll custom globals; persist captures on scenario rows.

### 8.6 Interaction detection gaps

- CTA engine skips menus, some `tel:` links, consent-blocked controls.
- `0 attempts` vs `N attempts` parsed from `details` text for heal validation.
- Weak coverage for `dropdown`, `location`, `hover`, `click_to_top`.

**Address:** Complete probe matrix; persist `element_metadata` (selector, visibility, attempt count).

### 8.7 Platform-specific handling

- GTM vs Launch vs AEP use different beacon parsers.
- AEP search uses classification, not same probe as Launch/GTM.
- Hybrid sites need multiple signal paths.

**Address:** Platform adapter layer; unified scenario IDs with platform-specific evidence.

### 8.8 Data mapping and persistence (common “site sent X but audit doesn’t show it”)

Even when browser captures data:

1. Only **audit logs** may contain it.
2. **`details` truncated** at 1000 chars.
3. **`interaction_filter_key`, `ui_details`, `element_metadata` dropped** on save.
4. Frontend **re-groups** scenarios (aggregated `• Interaction:` expansion).

**Address:** P0 persistence fixes; attach `captured_data_layer_events` per scenario.

### 8.9 Define Goals not linked at audit time

Data layer audit logging compares captures to project goals. No mapped metric → log shows `(not configured)` even if site pushed events.

**Address:** Industry template / auto-select during audit; UI shows observed vs expected events.

---

## 9. Priority action list

| # | Action | Owner area | Effort |
|---|--------|------------|--------|
| 1 | Persist all scenario metadata fields in `ComprehensiveAuditService` | Backend | S |
| 2 | Store capped data layer captures on scenario or URL technical_details | Backend | M |
| 3 | Remove mock fallback; use `analysis_failed` scenario | Backend | S |
| 4 | Add `NOT_RUN` rows for scope-skipped probes | Backend | S |
| 5 | Extend `AdobeHealValidationCheck` + align UI skeleton doc | Frontend + Docs | M |
| 6 | Wire AEP internal search probe | Backend | M |
| 7 | Extract probe runner from monolithic engines | Backend | L |
| 8 | Event-driven beacon waits vs fixed timeouts | Backend | M |

---

## Appendix A — Four prerequisite checks (Stage 5)

| Check ID | Label | Fails when |
|----------|-------|------------|
| `launch_script_missing` | Adobe Launch script on website | `adobe_launch` scenario FAIL/WARN on healed URL |
| `data_layer_values_missing` | Required data layer values (Define Goals) | Metrics lack `datalayer_event_name` or paths (per heal type) |
| `form_button_data_missing` | Form / button data on website | No interactable forms/CTAs where form/button heal selected |
| `cms_code_changes_required` | CMS / application code changes | Any site-side check above failed (conditional rollup) |

Triggered by `openHealConfirm()` → `validateAdobeHealPrerequisites()` in `audit-results-real.tsx`.

---

## Appendix B — Full validation result sample (blockers)

```json
{
  "checks": [
    {
      "id": "launch_script_missing",
      "label": "Adobe Launch script on website",
      "passed": true,
      "message": "Adobe Launch (or alloy via Launch) is detected on the audited page(s)."
    },
    {
      "id": "data_layer_values_missing",
      "label": "Required data layer values (Define Goals)",
      "passed": false,
      "message": "Define Goals metrics are incomplete for Adobe Launch fixes: Form Start. Each selected metric needs a datalayer_event_name. Site data layer pushes are optional."
    },
    {
      "id": "form_button_data_missing",
      "label": "Form / button data on website",
      "passed": true,
      "message": "Forms or buttons were found on the page during audit (tracking may still be misconfigured)."
    },
    {
      "id": "cms_code_changes_required",
      "label": "CMS / application code changes",
      "passed": false,
      "message": "This issue requires CMS or application code changes: define and push required data layer values from site code. Auto Heal can update Adobe Launch rules, but the website must be updated for fixes to take effect."
    }
  ],
  "blockers": [ "checks where passed === false" ],
  "hasBlockers": true
}
```

Note: neither `data_layer_values_missing` nor CMS check (when only data layer failed) includes `urls` in the current implementation.

---

*End of Research 1*
