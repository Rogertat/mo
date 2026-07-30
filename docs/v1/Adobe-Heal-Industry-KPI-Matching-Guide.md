# Adobe Auto Heal — Industry KPI Matching & Validation Guide

**Version:** 1.0.0  
**Date:** 2026-06-24  
**Audience:** Backend, frontend, product, and QA engineers  
**Related:** [research1.md](./research1.md) · [Adobe-Launch-Auto-Heal-UI-Skeleton.md](./Adobe-Launch-Auto-Heal-UI-Skeleton.md) · [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md)

---

## 1. Purpose

When a user clicks **Auto Heal** on an audit row, the app must answer:

1. Does the **project** have deployable **Define Goals** (saved or auto-selected from **industry KPIs**)?
2. Do those goals pass **prerequisite validation** before Launch deploy?

This document explains **how audit `scenario_id` rows map to industry KPI metrics**, why some heals auto-select (e.g. `rsid_detection`) and others fail (e.g. `page404_error_tagging`), and **what to configure for every interaction type**.

**Important:** Matching uses **scenario registry + trigger + data-layer path roots** — not free-text metric name search (no `"404"` in name required if triggers/paths classify the metric correctly).

---

## 2. End-to-end flow

```mermaid
flowchart TD
  A[User selects FAIL/WARN audit rows] --> B[openHealConfirm]
  B --> C[resolveGoalMetricsForHealValidation]
  C --> D{Saved Define Goals cover rows?}
  D -->|yes| E[Use saved metrics]
  D -->|no| F[loadIndustryGoalMetricSpecs]
  F --> G[GET industry goals / KPIs / relationships]
  G --> H[healRowMatchesMetricSpec per row]
  H --> I{collectAllowedHealMetricIds non-empty?}
  I -->|yes| J[goals_auto_selectable: true]
  I -->|no| K[goals_auto_selectable: false]
  E --> L[validateAdobeHealPrerequisites]
  J --> L
  K --> L
  L --> M{hasBlockers?}
  M -->|yes| N[Blockers dialog / validation-log FAILURE]
  M -->|no| O[Confirm heal → deploy]
```

### Key API calls (industry auto-select)

| Step | Endpoint | Role |
|------|----------|------|
| Project | `GET /api/projects/{id}` | `project_industry_id` |
| Goals | `GET /api/industries/{id}/goals` | Industry goal tree |
| Categories | `POST /api/goals/kpi-categories` | KPI categories per goal |
| KPIs | `POST /api/kpi-categories/kpis` | KPIs per category |
| Metrics | `POST /api/kpis/relationships` | Metrics, events, dimensions, eVars |

### Key code files

| Area | Path |
|------|------|
| Row ↔ metric matching | `frontend/lib/audit-heal-scenario-registry.ts` → `healRowMatchesMetricSpec()` |
| Industry load + auto-select | `frontend/lib/audit-heal-goals-resolver.ts` → `canAutoSelectGoalsForHeal()`, `buildIndustryGoalDetails()` |
| Prerequisite validation | `frontend/lib/audit-adobe-heal-validation.ts` → `validateAdobeHealPrerequisites()` |
| Default mappings (seed) | `frontend/lib/heal-interaction-defaults.ts`, `backend/services/heal_interaction_defaults.py` |
| Filter key → issue type | `backend/services/audit_interaction_filter_defaults.py` |
| Runtime mappings API | `GET /api/heal/interaction-mappings` |
| Validation logging | `backend/services/adobe_heal_validation_logging.py` |

---

## 3. Two matching tiers (why RSID passes but 404 fails)

Not all audit scenarios use the same rules.

### Tier A — Launch infrastructure scenarios (loose)

**Scenario IDs** in `launch_infrastructure_scenario_ids` (see §5).

**Match rule** — only checks pageload on the metric:

```typescript
if (getLaunchInfrastructureScenarioIds().has(scenarioId)) {
  return metric.hasPageloadTrigger === true || metricTriggerTypes(metric).has("pageload")
}
```

- Does **not** require row interaction === metric interaction.
- A **Click** metric with `pageload` trigger (e.g. Internal Campaign Click) **can** match `rsid_detection`.
- Validation: `healSelectionRequiresDataLayerContract()` is **false** when **all** selected scenarios are infrastructure → relaxed Define Goals check.

### Tier B — Business / interaction scenarios (strict)

Everything **not** in `launch_infrastructure_scenario_ids`, including:

- `page404_error_tagging` (Error page)
- `form_tracking_{n}_{phase}` (Form)
- `button_tracking_summary`, `scroll_depth_tracking`, etc.

**Match rule** — full interaction alignment:

1. Derive **row interaction** from `scenario_id` → issue type → interaction (§4).
2. Derive **metric interaction** from data-layer path roots, then event triggers (§6).
3. **Require** `rowInteraction === metricInteraction`.
4. **Then** require **either**:
   - data-layer path root matches interaction (e.g. `page` for Page Load), **or**
   - metric event `event_trigger_type` is in the allowed set for that interaction.

**Example failure (project 397 / industry 1):**

| Scenario | Tier | Industry has pageload CTA metric? | Match? |
|----------|------|-----------------------------------|--------|
| `rsid_detection` | A (infrastructure) | Yes | Yes → `goals_auto_selectable: true` |
| `page404_error_tagging` | B (Error page → Page Load) | CTA metric = **Click**, not Page Load | No → `goals_auto_selectable: false` |

---

## 4. Interaction taxonomy (all coarse types)

### 4.1 Issue type → heal interaction

From `issue_type_to_interaction` mapping:

| Issue type (audit/heal) | Heal interaction | Requires site data layer push? | Requires strict Define Goals contract? |
|-------------------------|------------------|-------------------------------|--------------------------------------|
| Form | Form | Yes | Yes |
| Button / CTA | Click | Yes | Yes |
| Scroll depth | Scroll | Yes | Yes |
| Internal search | Search | Yes | Yes |
| Error page | Page Load | No | Yes (pageload KPI) |
| Tag presence | Page Load | No | Only if not infrastructure-only |
| Library validation | Page Load | No | Only if not infrastructure-only |
| Tracking stability | Page Load | No | Yes |
| Tag firing behavior | Page Load | No | Only if not infrastructure-only |

`interaction_types_requiring_data_layer`: **Form, Click, Scroll, Search, Video, Hover** — site must push interaction events for heal verification.

### 4.2 Audit filter keys (15) → issue type

UI filter keys map to heal issue types via `filter_key_to_issue_type`:

| Filter key | Issue type | Heal interaction |
|------------|------------|------------------|
| `page_load` | Tag presence | Page Load |
| `form` | Form | Form |
| `scroll` | Scroll depth | Scroll |
| `search` | Internal search | Search |
| `cta` | Button / CTA | Click |
| `text_link` | Button / CTA | Click |
| `hero_banner` | Button / CTA | Click |
| `popup` | Button / CTA | Click |
| `hover` | Hover* | Hover* |
| `click_phone` | Button / CTA | Click |
| `click_whatsapp` | Button / CTA | Click |
| `dropdown` | Button / CTA | Click |
| `logo_home` | Button / CTA | Click |
| `location` | Button / CTA | Click |
| `click_to_top` | Button / CTA | Click |

\*Hover is in filter taxonomy; heal defaults include Hover triggers but fewer seeded `scenario_issue_types` entries.

### 4.3 Scenario ID → issue type (heal registry)

Representative mappings from `scenario_issue_types`:

| scenario_id | Issue type(s) |
|-------------|---------------|
| `adobe_launch`, `aep_alloy_launch`, `adobe_analytics_beacons` | Tag presence |
| `adobe_analytics_js`, `rsid_detection`, `pagename_detection` | Library validation |
| `multiple_report_suite`, `multiple_server_calls` | Tag firing behavior |
| `form_tracking_{n}_{phase}` | Form (via prefix rule) |
| `button_tracking_summary`, `button_click_tracking`, `click_to_phone_tracking`, … | Button / CTA |
| `scroll_depth_tracking` | Scroll depth |
| `page404_error_tagging`, `gtm_error_detection` | Error page |

Form rows use prefix `form_tracking_` → filter key `form`.

---

## 5. Launch infrastructure scenario IDs

These use **Tier A** matching (§3). Seeded list:

```
adobe_launch
aep_alloy_launch
adobe_analytics_beacons
adobe_analytics_js
rsid_detection
pagename_detection
multiple_report_suite
multiple_server_calls
aep_config_id
aep_interact_ee
aep_page_view
gtm_tag_presence
gtm_library_validation
gtm_error_detection
```

**Not in this list (Tier B):**

- `page404_error_tagging` — Error page business KPI
- `form_tracking_*` — Form phases
- `button_tracking_summary`, `scroll_depth_tracking`, etc.

---

## 6. Metric matching algorithm (`healRowMatchesMetricSpec`)

### 6.1 Derive row interaction (`deriveHealInteractionType`)

Order of resolution:

1. `scenario_issue_types[scenario_id]` → issue type → `issue_type_to_interaction`
2. Else if `form_tracking_*` → **Form**
3. Else category hints (`form`, `scroll`, `search`, `cta`, …)
4. Else if infrastructure scenario → **Page Load**
5. Default → **Page Load**

### 6.2 Derive metric interaction (`deriveMetricInteractionType`)

Order of resolution:

1. First path root match in `path_roots_by_interaction`:

| Interaction | Allowed path roots (first segment) |
|-------------|-----------------------------------|
| Click | `internalcampaign` |
| Form | `form` |
| Search | `searches`, `search` |
| Scroll | `scroll` |
| Video | `video` |
| Page Load | `page` |

2. Else from triggers: `scroll` → Scroll; `focus`/`submit` → Form; `click` without pageload → Click
3. Else `pageload` or `hasPageloadTrigger` → **Page Load**
4. Default → **Page Load**

### 6.3 Allowed triggers per interaction

| Interaction | Allowed `event_trigger_type` values |
|-------------|-----------------------------------|
| Form | focus, submit, click, blur, change, interaction |
| Click | click, interaction |
| Scroll | scroll, pageload, interaction |
| Search | click, submit, pageload, interaction |
| Video | click, pageload, interaction |
| Hover | click, mouseover, interaction |
| Page Load | pageload |

### 6.4 Form phase matching

For `form_tracking_{index}_{phase}`:

| Phase key | Allowed triggers |
|-----------|------------------|
| formstart | focus |
| formsubmit | submit |
| fielderror | click, change |
| formload | pageload, click |
| formabandon | click, blur |

### 6.5 Decision tree (all interactions)

```
scenario_id
│
├─ In launch_infrastructure_scenario_ids?
│    └─ YES → metric has pageload trigger? → MATCH (Tier A)
│
├─ form_tracking_{n}_{phase}?
│    └─ metric triggers match phase table? → MATCH
│
└─ Business scenario (Tier B)
     ├─ rowInteraction === metricInteraction? → NO → FAIL
     └─ YES → path root OR allowed trigger matches? → MATCH / FAIL
```

---

## 7. Prerequisite validation (`validateAdobeHealPrerequisites`)

After matching, four checks run. The **Define Goals** check depends on heal tier:

| Condition | `data_layer_values_missing` behavior |
|-----------|--------------------------------------|
| `!goalsConfigured && !goalsAutoSelectable` | **FAIL** — "No Define Goals are available…" |
| Infrastructure only + auto-select | **PASS** — auto-select Launch/library KPIs |
| Pageload business (e.g. 404) + auto-select | **PASS** — auto-select pageload KPIs |
| Interaction heal + auto-select but unsaved goals | **FAIL** — must save Define Goals with paths |
| Saved goals missing contract | **FAIL** — incomplete metrics message |

Flags:

- `healSelectionRequiresDataLayerContract()` — false only when **every** scenario is infrastructure
- `healSelectionRequiresSiteDataLayerPush()` — true for Form, Click, Scroll, Search, Video, Hover

---

## 8. Industry KPI template — what to configure per interaction

For each industry (e.g. industry `1`), ensure `/api/kpis/relationships` returns metrics that **match Tier B rules** below. Each metric **event** should include:

| Field | Required for deploy |
|-------|---------------------|
| `datalayer_event_name` | Yes |
| `datalayer_path` / `data_layer_path` | Yes for interaction heals; pageload business KPIs |
| `event_trigger_type` | Must match §6.3 / §6.4 |

### 8.1 Page Load — Tag presence / Library / Error page

**Scenarios:** `adobe_launch`, `rsid_detection`, `page404_error_tagging`, `pagename_detection`, …

| Scenario group | Matching tier | Industry KPI requirement |
|----------------|---------------|--------------------------|
| Infrastructure (`rsid_detection`, `adobe_launch`, …) | A | Any metric with **pageload** trigger |
| Error page (`page404_error_tagging`) | B | Metric classified as **Page Load**: `page.*` paths **or** pageload trigger; **not** `internalcampaign.*` (Click) |
| Pagename / RSID (if not infra-only heal) | B | Same as Page Load |

**Example metric (404):**

```json
{
  "metric_name": "404 Page View",
  "events": [{
    "event_trigger_type": "pageload",
    "datalayer_event_name": "errorPageView",
    "datalayer_path": ["page.pageType", "page.requestedUrl"]
  }]
}
```

### 8.2 Form

**Scenarios:** `form_tracking_1_formStart`, `form_tracking_1_formSubmit`, …

| Requirement | Value |
|-------------|--------|
| Path roots | `form.*` (e.g. `form.name`, `form.step`) |
| Triggers | Match phase: formStart → **focus**, formSubmit → **submit**, etc. |
| `datalayer_event_name` | e.g. `formStart`, `formSubmit` |

### 8.3 Click / CTA

**Scenarios:** `button_tracking_summary`, `click_to_phone_tracking`, `cta_interaction_*`, …

| Requirement | Value |
|-------------|--------|
| Path roots | `internalcampaign.*` (e.g. `internalCampaign.ctatext`) |
| Triggers | **click** or **interaction** |
| `datalayer_event_name` | e.g. `internalcampaignClick` |

**Note:** Pageload on a Click metric helps **infrastructure** heals only; it does **not** make that metric valid for **Page Load** business rows (interaction type stays Click).

### 8.4 Scroll depth

**Scenarios:** `scroll_depth_tracking`, `aep_scroll_depth_tracking`

| Requirement | Value |
|-------------|--------|
| Path roots | `scroll.*` |
| Triggers | **scroll** (or pageload per mapping) |
| `datalayer_event_name` | e.g. `scrollDepth` |

### 8.5 Internal search

**Scenarios:** `internal_search_tracking`, `aep_internal_search_classified`

| Requirement | Value |
|-------------|--------|
| Path roots | `search.*` or `searches.*` |
| Triggers | click, submit, pageload, or interaction |
| `datalayer_event_name` | e.g. `internalSearch` |

### 8.6 Video / Hover

| Interaction | Path roots | Triggers |
|-------------|------------|----------|
| Video | `video.*` | click, pageload, interaction |
| Hover | (none seeded) | click, mouseover, interaction |

Ensure industry templates include metrics if those audit probes are in scope.

---

## 9. Per-interaction quick reference matrix

| Interaction | Example scenario_id | Path roots | Triggers | Site DL push? | Infra tier? |
|-------------|-------------------|------------|----------|---------------|-------------|
| Page Load (infra) | `rsid_detection` | any + pageload | pageload | No | **A** |
| Page Load (404) | `page404_error_tagging` | `page` | pageload | No | **B** |
| Form | `form_tracking_1_formStart` | `form` | focus | Yes | B |
| Click | `button_tracking_summary` | `internalcampaign` | click | Yes | B |
| Scroll | `scroll_depth_tracking` | `scroll` | scroll | Yes | B |
| Search | `internal_search_tracking` | `search` / `searches` | click/submit | Yes | B |
| Video | video scenarios | `video` | click/pageload | Yes | B |
| Hover | `gtm_hover_tracking` | — | mouseover/click | Yes | B |

---

## 10. How to fix auto-select failures

### 10.1 Operator workflow (project-level)

1. Open **Define Goals** for the project.
2. Add metrics per §8 for the failing `scenario_id` interaction.
3. Set `datalayer_event_name`, paths, and trigger types on events/dimension eVars.
4. **Save** → `goals_configured: true`.
5. Retry Auto Heal.

### 10.2 Data / industry admin workflow

1. Confirm `project_industry_id` is set on the project.
2. In industry KPI admin, add or update metrics in `/api/kpis/relationships` response shape.
3. Verify with browser network tab during Auto Heal:
   - `goals_auto_selectable` should become `true` in `POST /api/autotag/adobe/heal/validation-log` summary.
4. Re-run heal for the scenario.

### 10.3 Engineering / mapping workflow

1. **New scenario_id** → add to `scenario_issue_types` in `heal_interaction_defaults.py` + seed DB `heal_interaction_mappings`.
2. **Infrastructure scenario** → add to `launch_infrastructure_scenario_ids` only if Tier A loose matching is intended.
3. **New path convention** → extend `path_roots_by_interaction`.
4. Add unit tests in `frontend/tests/lib/audit-heal-scenario-registry.test.ts` mirroring real metric specs.

### 10.4 Read validation logs

```
HEAL_VALIDATION_FAILED ... goals_auto_selectable: false ... scenario_ids: ['page404_error_tagging']
```

| Log field | Meaning |
|-----------|---------|
| `goals_configured: false` | No saved Define Goals |
| `goals_auto_selectable: false` | Industry KPI catalog had **no matching metric** for selected scenario(s) |
| `failed_check_ids: ['data_layer_values_missing']` | Define Goals / industry contract check failed |

Audit session log (`[Validation] FAILURE`) mirrors the same payload in `payload_samples.summary`.

---

## 11. Troubleshooting guide

### Symptom: RSID passes, 404 fails (same project)

| Check | Action |
|-------|--------|
| 404 not in `launch_infrastructure_scenario_ids` | Expected — use Tier B Page Load metric |
| Industry only has Click + pageload metrics | Add Page Load metric with `page.*` paths |
| CTA metric has pageload but `internalcampaign` paths | Matches RSID (Tier A), not 404 (Tier B) |

### Symptom: Form heal fails auto-select

| Check | Action |
|-------|--------|
| Metric has `form.*` paths? | Add to industry template |
| `event_trigger_type` matches phase? | formStart needs **focus** |
| Goals saved without paths? | Save Define Goals with interaction paths |

### Symptom: Button / CTA fails

| Check | Action |
|-------|--------|
| Metric classified as Page Load? | Use `internalcampaign.*` paths |
| Missing `datalayer_event_name`? | Add on event in relationships API |

### Symptom: All heals fail with "No Define Goals"

| Check | Action |
|-------|--------|
| `project_industry_id` null? | Set industry on project |
| Industry has zero goals? | Seed goals for industry |
| `canAutoSelectGoalsForHeal` throws? | Check API errors (caught → false) |

---

## 12. Validation vs matching — do not confuse

| Concept | About the website? | About industry/project config? |
|---------|-------------------|-------------------------------|
| Audit `page404_error_tagging` row | Yes — 404 tracking tested on site | No |
| `goals_auto_selectable` | No | Yes — KPI catalog match |
| `launch_script_missing` check | Yes — Launch on site | No |
| `data_layer_values_missing` check | No | Yes — Define Goals contract |

---

## 13. Tests to copy when adding KPIs

See `frontend/tests/lib/audit-heal-scenario-registry.test.ts`:

- Error page + pageload metric → matches `page404_error_tagging`
- Infrastructure RSID → matches any pageload metric
- Form start → focus trigger + `form.*` paths
- Click-to-phone → Internal Campaign Click pattern

See `frontend/tests/lib/audit-adobe-heal-validation.test.ts` for prerequisite pass/fail cases.

---

## 14. Optional product improvements

| Gap | Suggested change |
|-----|------------------|
| Misleading error when 404 has no industry KPI | Message: "No industry Page Load metric for Error page — add 404 Page View in Define Goals" |
| `page404` vs `gtm_error_detection` inconsistency | `gtm_error_detection` is infrastructure; `page404_error_tagging` is not — document or align |
| Hover / Video sparse seeds | Add `scenario_issue_types` + industry templates |
| Name-based fallback | Not used today; matching is intentional trigger/path only |

---

## 15. Summary diagram (all interactions)

```
                    INDUSTRY KPI CATALOG
                            │
         ┌──────────────────┼──────────────────┐
         │                  │                  │
    TIER A            TIER B              TIER B
  (infrastructure)  (Page Load)      (Form/Click/Scroll/Search/…)
         │                  │                  │
  rsid_detection      page404_error     form_tracking_*
  adobe_launch        pagename*         button_tracking_*
  gtm_tag_presence    (non-infra)       scroll_depth_*
         │                  │                  │
  Match: pageload     Match: Page Load    Match: same interaction
  trigger only        + page paths        + path roots OR
                      OR pageload         allowed triggers
         │                  │                  │
         └──────────────────┴──────────────────┘
                            │
                 collectAllowedHealMetricIds
                            │
              goals_auto_selectable true/false
                            │
                 validateAdobeHealPrerequisites
```

---

*End of guide*
