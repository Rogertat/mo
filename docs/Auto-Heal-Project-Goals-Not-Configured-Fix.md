# Auto-Heal: Project Goals Not Configured — Technical Fix Guide

**Version:** 1.0.0
**Date:** 2026-06-30
**Scope:** Adobe Auto-Heal prerequisite failures — `goals_configured: false`, `goals_auto_selectable: false`, `data_layer_values_missing`, `cms_code_changes_required`
**Applies to:** Auto-Heal for GTM, Adobe Launch, and AEP Web SDK deploy paths

---

## 1. Symptom

Audit results page → user selects failing rows (e.g. `button_click_tracking`, `hover_interaction_tracking`, `hover_animation_tracking`) → clicks **Auto Heal** → validation log emitted by `backend/services/adobe_heal_validation_logging.py:36-60` shows:

```
HEAL_VALIDATION_FAILED project_id=3 summary={
  goals_loaded: true,
  goals_configured: false,
  goals_auto_selectable: false,
  failed_check_ids: ['data_layer_values_missing', 'cms_code_changes_required'],
  scenario_ids: ['button_click_tracking', 'hover_interaction_tracking', 'hover_animation_tracking']
}
```

Auto-Heal halts before any deploy is triggered. No Launch/GTM/AEP rules are written.

---

## 2. Why It Happens

Auto-Heal cannot pick the right metrics to deploy unless it can resolve a **goal contract** for the project. The contract is the per-scenario list of:

- `datalayer_event_name` (e.g. `internalcampaignClick`)
- `datalayer_path` (e.g. `internalCampaign.ctatext`)
- `event_trigger_type` (e.g. `click`, `mouseover`)

It tries three sources, in this order:

| # | Source | Flag | File / Endpoint |
|---|--------|------|-----------------|
| 1 | **Saved Define Goals** for the project | `goals_configured` | `project_complete_details.project_data` → `extractGoalMetricsFromProject()` in `frontend/lib/define-goals-contract.ts:141` |
| 2 | **Industry KPI catalog** auto-select | `goals_auto_selectable` | `GET /api/industries/{id}/goals` + `POST /api/kpis/relationships`, matched against scenario in `canAutoSelectGoalsForHeal()` (`frontend/components/audit-results-real.tsx:2635-2638`) |
| 3 | *(future)* Goal Generator from audit contracts | — | Not yet wired |

Only **one** of flags 1 or 2 must be `true` for the goal resolution stage to succeed. Even when both succeed, the **runtime checks** still run:

| Runtime check | When it fires | File |
|---|---|---|
| `data_layer_values_missing` | The audit hook observed zero `dataLayer.push` events whose shape matches the resolved contract | `backend/services/audit_data_layer_hook.py` + `frontend/lib/audit-adobe-heal-validation.ts:194-283` |
| `cms_code_changes_required` | Expected `datalayer_event_name` / `datalayer_path` keys are absent from observed pushes | Same |

If project 3 has `goals_configured: false` **and** `goals_auto_selectable: false`, no contract exists, so `data_layer_values_missing` is also reported as failed.

`cms_code_changes_required` is independent — it depends on whether the **site** is pushing the expected data layer keys during the audit crawl.

---

## 3. End-to-End Flow

```mermaid
flowchart TD
    A[User clicks Auto Heal] --> B[evaluateHealPrerequisites]
    B --> C{goals_configured OR goals_auto_selectable?}
    C -- No --> X[Stop, log HEAL_VALIDATION_FAILED]
    C -- Yes --> D{audit data layer captured pushes?}
    D -- No --> E[fail data_layer_values_missing]
    D -- Yes --> F{pushes match expected datalayer_event_name + paths?}
    F -- No --> G[fail cms_code_changes_required]
    F -- Yes --> H[proceed to Launch/GTM/AEP deploy]

    subgraph goals [Goal resolution - two sources]
        S1[ProjectCompleteDetails.project_data.goals] --> S2[extractGoalMetricsFromProject]
        S3[Industry catalog via /api/industries/id/goals then /api/kpis/relationships] --> S4[canAutoSelectGoalsForHeal]
        S2 --> S1f[goalsConfigured]
        S4 --> S2f[goalsAutoSelectable]
    end
```

---

## 4. The Two Goal Sources — How They Work

### 4.1 Source 1: Saved Define Goals (`goals_configured`)

Define Goals UI (`/xdr/goals/[projectId]`) reads the industry catalog, lets the user pick goals → KPI categories → KPIs → metrics, then **saves** the selection to `project_complete_details.project_data` via `POST /projects/{id}/complete-details` (`backend/routers/mapping_routes.py:1951+`).

Auto-Heal reads it back via `GET /projects/{id}/complete-details` (`backend/routers/mapping_routes.py:2079-2131`) and walks:

```
goals[].kpi_categories[].kpis[].metrics[].events[]
```

For each event with a non-empty `datalayer_event_name`, it produces a `GoalMetricSpec` (`frontend/lib/define-goals-contract.ts:141-217`).

**Important:** events without `datalayer_event_name` are **silently dropped** (line 195: `if (!eventName) continue;`). Saved goals with no `eventName` produce zero specs and `goals_configured` resolves to `false` even though a `goals[]` array exists.

The flag itself is set at `frontend/components/audit-results-real.tsx:1076-1077`:
```ts
goalsConfigured: hasGoalsContainer && goals.length > 0
```

### 4.2 Source 2: Industry Catalog Auto-Select (`goals_auto_selectable`)

If nothing is saved, Auto-Heal can fall back to the **industry template** loaded via:

1. `GET /api/industries/{project_industry_id}/goals` → `backend/routers/mapping_routes.py:2757-2773`
2. `POST /api/goals/kpi-categories` → `mapping_routes.py:167-249`
3. `POST /api/kpi-categories/kpis` → `mapping_routes.py:454+`
4. `POST /api/kpis/relationships` → `mapping_routes.py:2375+`

The auto-select matcher (`canAutoSelectGoalsForHeal`) tries to map each failing audit scenario to a KPI whose metric events have an `event_trigger_type` matching the scenario type (e.g. `click` for `button_click_tracking`, `mouseover` for hover).

This branch is currently wired only inside `audit-results-real.tsx:2614-2666`. The standalone helper `loadProjectGoalsState()` in `frontend/lib/audit-heal-goals-resolver.ts:617-631` **hard-codes** `goalsAutoSelectable: false`:

```ts
return {
  goalsConfigured,
  goalsAutoSelectable: false,   // <-- hard-coded; auto-select path is not invoked here
  goalMetricsPayload: res,
}
```

So any flow that calls `loadProjectGoalsState()` (e.g. the simple initial-load state) will **always** report auto-select as unavailable. The real auto-select only happens during the full Auto-Heal run inside `audit-results-real.tsx`.

---

## 5. Prerequisites Checklist

For each project that should Auto-Heal successfully, confirm:

| # | Check | Where | Required state |
|---|-------|-------|----------------|
| 1 | Project has an **industry** assigned | `projects.project_industry_id` (`backend/models.py:134`) | NOT NULL |
| 2 | At least one **goal → industry** mapping exists | `map_goal_industry` (`backend/models.py:583-604`) | ≥1 row for that industry, `is_active=1` |
| 3 | The goal chain has KPIs → Metrics → **Events** with `datalayer_event_name` | `events` + `map_metric_event` (`backend/models.py:313-346, 423-434`) | Event names match the scenarios you want to heal |
| 4 | Events have **`event_trigger_type`** matching the scenario (`click`, `mouseover`, etc.) | `events.event_trigger_type` | Matches `button_click_tracking`, `hover_*` |
| 5 | For **button click**: site pushes the event on click | `window.dataLayer.push({event, internalCampaign:{ctatext}})` | Observed by `__healProofPushes` (`backend/services/audit_data_layer_hook.py:13,30-50`) |
| 6 | For **hover**: site pushes the event on `mouseover` | Same hook | Same |
| 7 | Define Goals **saved** for project (optional but recommended) | `project_complete_details.project_data.goals` | `goals.length > 0` and at least one metric has `datalayer_event_name` |

If **only** checks 1-4 are met and 5-6 fail, Auto-Heal will report `cms_code_changes_required` (which is the expected outcome — it tells the dev team what to ship).
If **only** checks 5-6 are met, Auto-Heal cannot resolve any contract and fails on `data_layer_values_missing` (because the contract is empty).

---

## 6. Step-by-Step Fix Path (Project 3, xerabank.xerago.com)

### Step 1 — Confirm project setup

Verify `projects.id=3` has `project_industry_id` set. Use the project settings UI or:

```sql
SELECT id, project_title, project_domain_url, project_industry_id
FROM projects
WHERE id = 3;
```

If `project_industry_id` is NULL, set it to the **Banking** industry (id=1, per `backend/routers/base_routes.py:734-752`).

### Step 2 — Confirm industry catalog has Click / Hover KPIs

Hit `GET /api/industries/1/goals`. If it returns goals, walk each via `POST /api/kpis/relationships` and inspect `events[].event_trigger_type` for `click` / `mouseover`.

If none exist, an **admin** must seed at minimum:

```
Goal: "Engagement Tracking" (or reuse an existing Banking goal)
 └── KPI Category: "CTA & Interaction Tracking"
      ├── KPI: "Internal Campaign Click"
      │     └── Metric → Event: datalayer_event_name="internalcampaignClick",
      │                                     datalayer_path=["internalCampaign","ctatext"],
      │                                     event_trigger_type="click"
      └── KPI: "Hover Engagement"
            └── Metric → Event: datalayer_event_name="hoverInteraction",
                                          datalayer_path=["interaction","name"],
                                          event_trigger_type="mouseover"
```

Insert mapping rows: `map_goal_industry` (goal ↔ Banking), `map_kpi_metric` (KPI ↔ Metric), `map_metric_event` (Metric ↔ Event). Seed order matches the chain in `backend/models.py:162-479`.

### Step 3 — Configure Define Goals for project 3

UI path: `XDR → Goals / Define Goals → project 3`. Pick the Click and Hover KPIs, **Save**.

Or directly via API:

```http
POST /api/projects/3/complete-details
Content-Type: application/json

{
  "project_title": "Banking App Optimization",
  "project_data": {
    "goals": [
      {
        "id": 100,
        "name": "Engagement Tracking",
        "kpi_categories": [
          {
            "id": 200,
            "name": "CTA & Interaction Tracking",
            "kpis": [
              {
                "id": 301,
                "name": "Internal Campaign Click",
                "metrics": [
                  {
                    "id": 401,
                    "name": "CTA Clicks",
                    "events": [
                      {
                        "id": 501,
                        "datalayer_event_name": "internalcampaignClick",
                        "datalayer_path": ["internalCampaign", "ctatext"],
                        "event_trigger_type": "click",
                        "adobe_analytics_name": "event10"
                      }
                    ]
                  }
                ],
                "dimensions": []
              },
              {
                "id": 302,
                "name": "Hover Engagement",
                "metrics": [
                  {
                    "id": 402,
                    "name": "Hover Events",
                    "events": [
                      {
                        "id": 502,
                        "datalayer_event_name": "hoverInteraction",
                        "datalayer_path": ["interaction", "name"],
                        "event_trigger_type": "mouseover",
                        "adobe_analytics_name": "event11"
                      }
                    ]
                  }
                ],
                "dimensions": []
              }
            ]
          }
        ]
      }
    ]
  }
}
```

After this, `project_complete_details.project_data.goals.length > 0` and at least one metric has a non-empty `datalayer_event_name`, so `extractGoalMetricsFromProject()` (`frontend/lib/define-goals-contract.ts:141`) returns ≥1 `GoalMetricSpec` and `goals_configured` becomes `true`.

### Step 4 — Website data layer pushes (CMS / app code)

The audit hook (`backend/services/audit_data_layer_hook.py`) clones every `window.dataLayer.push(...)` into `window.__healProofPushes`. The hook also hooks `_satellite.track(...)`. The site **must** push the same event names and paths that are in Define Goals.

For **button click**:

```javascript
// Pushed by the CTA component on click
window.dataLayer = window.dataLayer || [];
window.dataLayer.push({
  event: "internalcampaignClick",
  internalCampaign: {
    ctatext: "Apply Now",
    campaignId: "spring-2026"
  }
});
```

For **hover**:

```javascript
// Pushed on mouseover
window.dataLayer.push({
  event: "hoverInteraction",
  interaction: {
    name: "hero-banner",
    element: "cta-button"
  }
});
```

If the site uses `_satellite.track`, the hook covers it too (`audit_data_layer_hook.py:84-99`).

Until the site pushes these, `cms_code_changes_required` will continue to fail.

### Step 5 — Retry Auto Heal

1. Open audit results for `https://xerabank.xerago.com/`.
2. Select the failing rows (Dark Data / Mistracked) for the same scenarios.
3. Click **Auto Heal** (or per-row **Fix Now**).

Expected new log (`backend/services/adobe_heal_validation_logging.py:36-60`):

```
HEAL_VALIDATION_OK project_id=3 summary={
  goals_loaded: true,
  goals_configured: true,
  goals_auto_selectable: false,
  failed_check_ids: []
}
```

or, if catalog-only:

```
HEAL_VALIDATION_OK project_id=3 summary={
  goals_loaded: true,
  goals_configured: false,
  goals_auto_selectable: true,
  failed_check_ids: []
}
```

---

## 7. Diagnosing a Recurring Failure

After re-running, the log shows which checks failed. Map them to action:

| Log value | Meaning | Fix |
|-----------|---------|-----|
| `goals_configured: false` | Define Goals not saved **or** saved metrics have no `datalayer_event_name` | Re-run Step 3 — verify saved payload via `GET /api/projects/3/complete-details` and confirm every metric has at least one event with `datalayer_event_name` |
| `goals_auto_selectable: false` | Industry catalog has no matching KPI for the scenario | Re-run Step 2 — add goal/KPI/event with the right `event_trigger_type` |
| `failed_check_ids: ['data_layer_values_missing']` | Saved contract exists but site is not pushing it | Re-run Step 4 — ship the data layer push |
| `failed_check_ids: ['cms_code_changes_required']` | Site pushes some keys but not all the expected paths | Compare the saved `datalayer_path` (`define-goals-contract.ts:141`) with what `__healProofPushes` actually captured |

---

## 8. Quick Reference — Code Map

| Concern | File | Lines |
|---------|------|-------|
| Industry goals endpoint | `backend/routers/mapping_routes.py` | 2757-2773 |
| KPI relationships endpoint | `backend/routers/mapping_routes.py` | 2375+ |
| Save Define Goals | `backend/routers/mapping_routes.py` | 1951+ |
| Read Define Goals | `backend/routers/mapping_routes.py` | 2079-2131 |
| Extract goal metrics | `frontend/lib/define-goals-contract.ts` | 141-217 |
| Project state loader | `frontend/lib/audit-heal-goals-resolver.ts` | 617-631 |
| Auto-Heal orchestration | `frontend/components/audit-results-real.tsx` | 2614-2666 |
| Prerequisite validator | `frontend/lib/audit-adobe-heal-validation.ts` | 194-283 |
| Validation log writer | `backend/services/adobe_heal_validation_logging.py` | 16-101 |
| Data layer hook | `backend/services/audit_data_layer_hook.py` | 1-129 |
| Validation log endpoint | `backend/routers/autotag_routes.py` | 5782-5810 |
| Models (industry, goals, KPIs, events) | `backend/models.py` | 86-105, 162-479, 564-604 |
| Industries seed | `backend/routers/base_routes.py` | 734-752 |

---

## 9. Common Pitfalls

1. **Saved goals, no `datalayer_event_name`** — `extractGoalMetricsFromProject` drops them silently. Every saved metric must have ≥1 event with a non-empty `datalayer_event_name`.
2. **Wrong `event_trigger_type`** — `canAutoSelectGoalsForHeal` only matches events whose trigger aligns with the scenario (`click` for button click, `mouseover` for hover). Storing `event_trigger_type="interaction"` on a button event will not match `button_click_tracking`.
3. **Project industry NULL** — `GET /api/industries/null/goals` 404s; the entire chain returns empty.
4. **`loadProjectGoalsState` returns `goalsAutoSelectable: false` always** — this is a known limitation; auto-select only kicks in during the full Auto-Heal run. Don't use `loadProjectGoalsState` to decide whether the project can be healed at all.
5. **Site pushes with different keys** — `cms_code_changes_required` fires when expected `datalayer_path` keys are missing in observed pushes, even if the event name matches. Match paths exactly (case-sensitive).
6. **Hook installed after first push** — `audit_data_layer_hook.py:49` calls `captureExisting(target)` to back-fill, but only for arrays present at install time. Late-defined `adobeDataLayer` is handled by the property setter at lines 52-78; ensure the audit re-runs `__healProofResyncLayers()` if needed.

---

## 10. Related Documents

- [Auto-Heal.md](./Auto-Heal.md) — full Auto-Heal architecture
- [Adobe-Heal-Industry-KPI-Matching-Guide.md](./Adobe-Heal-Industry-KPI-Matching-Guide.md) — industry KPI matching rules
- [Interaction-Auto-Heal-Category-Implementation-Plan.md](./Interaction-Auto-Heal-Category-Implementation-Plan.md) — interaction categories
- [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) — interaction taxonomy