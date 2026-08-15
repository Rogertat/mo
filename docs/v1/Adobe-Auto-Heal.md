# Module 2: Adobe Auto-Heal

**Version:** 1.3.0  
**Date:** 2026-06-11  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

> **Launch first:** This module is being delivered **Adobe Launch before AEP Web SDK**. P0–P4 below apply to `adobe_launch` only; AEP scoped heal is P6+. See [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) for gaps, prerequisites, issue→fix mapping, and manual workflow.

> **Dynamic responses required:** Every Auto-Heal answer (validation, plan, deploy scope, verify result, score delta, user messaging) **must be computed from live audit + project context** — never from fixed templates. See [§1.1 Dynamic vs static response model](#11-dynamic-vs-static-response-model).

---

## 1. Overview and Purpose

**Adobe Auto-Heal** closes the loop from audit findings to verified tracking improvements on live pages. The **final outcome** is the same as GTM Auto-Heal:

1. **Detect** tracking issues on pages
2. **Fix** them by deploying the right Adobe configuration
3. **Verify** fixes by re-checking the same pages
4. **Improve** the weighted health score automatically

Adobe uses a **different implementation** than GTM (Launch rules / data elements / library publish, or AEP schema + alloy — not GTM tags). The mechanism differs; the result does not.

### Current product state


| Outcome step    | Status                                                                                            |
| --------------- | ------------------------------------------------------------------------------------------------- |
| **Detect**      | Production — [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md)                   |
| **Plan**        | Partial — category → goal mapping exists; per-scenario deploy plan not built                      |
| **Fix**         | Partial — `autotag_main.execute_implementation()` deploys full XDR; not scoped to selected issues |
| **Verify**      | Manual — user re-runs audit; no automated post-heal check                                         |
| **Score delta** | Manual — compare audits; no before/after stored on heal record                                    |



| Area                | Status                                                      |
| ------------------- | ----------------------------------------------------------- |
| Adobe connection UI | `AutoTagConfigureForm` (`adobe` / `websdk`)                 |
| Heal orchestration  | `runAuditAutoHealDeploy()` → `triggerDynamicImplementation` |
| Heal records in UI  | GTM only today (`deployPlatform === "gtm"`)                 |
| Rollback            | Not implemented for Adobe                                   |


---

## 1.1 Dynamic vs static response model

**Rule:** Adobe Launch Auto-Heal must produce **dynamic responses** for every phase. A dynamic response is built at runtime from the **selected audit rows**, **URL**, **scenario evidence**, and **Define Goals** data for that project. Static responses (same message, same deploy scope, same rules for every user) are **not acceptable** for production heal.

### What must be dynamic (all question types)


| Question / output        | Dynamic inputs                                                     | Dynamic output (must vary per heal)                                    |
| ------------------------ | ------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| **What is wrong?**       | `scenario_id`, `status`, `evidence`, `details`, `source_url`       | Per-row FAIL/WARN text and category from audit engine                  |
| **Can we heal now?**     | `adobe_launch` per URL, Define Goals metrics, form/button evidence | Per-URL prerequisite check messages (`audit-adobe-heal-validation.ts`) |
| **What will we deploy?** | `scenario_ids`, `issue_types`, `categories`, XDR goals             | Scoped rules + data elements only for failed metrics                   |
| **What data layer?**     | `findMatchingGoalMetric()` per row                                 | Technical fix snippet with correct `eventName` + paths                 |
| **Did it work?**         | Same `row_keys` + `scenario_ids` re-audited                        | Before/after status per scenario + URL                                 |
| **Did score improve?**   | PRD categories touched by healed scenarios                         | Category-level and overall score delta                                 |


### Static behavior today (must be replaced)


| Area                     | Static / wrong today                           | Dynamic target                                          |
| ------------------------ | ---------------------------------------------- | ------------------------------------------------------- |
| Deploy scope             | Full XDR catalog via `dynamic-implementations` | Only artifacts for selected `scenario_ids`              |
| Property                 | Always creates new Launch property             | Reuse `property_id` from connected config               |
| Form examples in docs/UI | Generic `form_tracking_start`                  | Actual ID `form_tracking_{n}_{phase}` from form engine  |
| Validation popup         | Same four labels; messages vary partially      | Full message + URL list from audit rows                 |
| Heal confirm copy        | Generic GTM-oriented text                      | Platform + issue-type-specific bullets                  |
| Verify                   | User manually re-runs whole audit              | Re-audit only `row_keys` URLs + target scenarios        |
| Score                    | Manual compare between audits                  | Stored `before_status` / `after_status` per heal record |


### Dynamic form handling (all form types)

Form diagnostics are **per form instance** and **per phase**, not one global “form” row.

**Launch audit — scenario ID pattern** (`form_tracking_engine.py`):

```
form_tracking_{formIndex}_{phase}
```


| Phase           | Beacon / event signal                         | Example `scenario_id`           | Define Goals metric patterns                                          |
| --------------- | --------------------------------------------- | ------------------------------- | --------------------------------------------------------------------- |
| **formStart**   | `formStart`, `form_start`, `pe=lnk_o`         | `form_tracking_1_formStart`     | form start, form interact                                             |
| **formSubmit**  | `formSubmit`, `form_submit`, submit in events | `form_tracking_2_formSubmit`    | form submit, form complete                                            |
| **fieldError**  | validation / field error in beacon or XDM     | `form_tracking_1_fieldError`    | form validation, form error                                           |
| **formLoad**    | (target — page load of form)                  | `form_tracking_{n}_formLoad`    | form load                                                             |
| **formAbandon** | (target — abandon signal)                     | `form_tracking_{n}_formAbandon` | for |



| `scenario_id`                | What it validates                                        |
| ---------------------------- | -------------------------------------------------------- |
| `aep_form_start_tracking`    | Alloy `/ee` XDM on simulated formStart (per forms found) |
| `aep_form_submit_classified` | Form submit events in XDM                                |


**Dynamic heal plan for forms** (target `build_adobe_deploy_plan`):

1. Parse `formIndex` and `phase` from `scenario_id` (regex: `form_tracking_(\d+)_(.+)`).
2. Match phase → Define Goals metric via `metricMatchesAuditIssueTypes()` + phase keywords (start / submit / error / abandon).
3. Deploy **only** data elements for paths referenced by that metric (e.g. `form.name`, `form.step`, `form.errorMessage`).
4. Deploy **only** the rule(s) for that `datalayer_event_name` and trigger (focus/click for start, submit for complete, error for validation).
5. Re-verify **only** the same `form_tracking_{n}_{phase}` on the same `source_url`.

```json
{
  "scenario_id": "form_tracking_2_formStart",
  "source_url": "https://bank.example.com/apply",
  "parsed": { "form_index": 2, "phase": "formStart" },
  "matched_metric": {
    "metric_name": "Form Start",
    "datalayer_event_name": "formStart",
    "data_layer_paths": ["form.name", "form.step"]
  },
  "actions": [
    { "type": "data_element", "path": "form.name" },
    { "type": "data_element", "path": "form.step" },
    { "type": "rule", "trigger": "focus", "event": "formStart", "scope": "form_index_2" }
  ]
}
```

**Multiple forms on one page:** Each visible form gets its own index (`1`, `2`, `3`…). Heal selection on `form_tracking_2_formStart` must **not** deploy rules for form 1 or 3 unless those rows are also selected.

### Dynamic response pipeline (target)

```mermaid
flowchart LR
  A[Selected audit rows] --> B[Parse scenario_id + URL + evidence]
  B --> C[Match Define Goals metrics]
  C --> D[build_adobe_deploy_plan]
  D --> E[Scoped Reactor upsert]
  E --> F[Re-audit same row_keys]
  F --> G[Dynamic verify + score delta]
```



---

## 2. The Outcome Loop

```mermaid
flowchart LR
  A[1. Detect] --> B[2. Plan]
  B --> C[3. Fix]
  C --> D[4. Verify]
  D --> E[5. Score improves]
  E -.->|optional rollback| C
```




| Phase      | Question answered  | Adobe mechanism                                 | GTM mechanism (for comparison) |
| ---------- | ------------------ | ----------------------------------------------- | ------------------------------ |
| **Detect** | What is wrong?     | Playwright + `/b/ss/` or alloy `/ee` XDM        | Playwright + GA4 hits          |
| **Plan**   | What to deploy?    | Rules + data elements from XDR + `scenario_ids` | Tags + triggers from goals     |
| **Fix**    | Make tracking fire | Library build + publish to environment          | GTM version publish            |
| **Verify** | Did it work?       | Re-audit same URLs / scenarios                  | Same                           |
| **Score**  | Did we improve?    | Same PRD weighted formula                       | Same                           |


**Site prerequisite (both platforms):** The page must load the tag manager (Launch/alloy or GTM) and push a **data layer** (or XDM-compatible object). Auto-Heal fixes **Adobe configuration**; it does not edit the CMS HTML unless embed guidance is provided as a separate step.

---

## 3. Phase 1 — Detect Issues (production)

Diagnostics is documented in [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md). Summary:

1. User runs **Adobe Launch** or **AEP Web SDK** audit on one or more URLs.
2. Playwright captures beacons, scripts, and interaction evidence.
3. Interaction engines test forms, CTAs, scroll, and 404 pages.
4. Each check becomes a **scenario** (`scenario_id`, PASS/WARN/FAIL, evidence, recommendation).
5. Scenarios roll into **PRD categories** and a **weighted health score**.

**Heal input:** FAIL/WARN rows on Audit Results — dynamic `scenario_id` per URL (e.g. `form_tracking_1_formStart`, `button_click_tracking`, `aep_page_view`). Never assume a single static form scenario name.

---

## 4. Phase 2 — Plan Fixes

When the user selects issues and clicks **Auto Heal Now**:

### 4.1 Map audit → business goals (implemented)

From `audit-to-goal-mapping.ts`:

```
Audit category "Form & Engagement Tracking Audit"
  → industry goal (form/conversion)
  → KPIs / metrics / events / data_layer_path from Define Goals
```

`issueTypes` (Form, Button/CTA, Scroll depth, …) filter metrics via `metricMatchesAuditIssueTypes()` unless `deployAllGoals: true`.

### 4.2 Map scenarios → Adobe artifacts (target)


| Diagnostic signal      | Fixed when page shows             | Launch action                                 | AEP Web SDK action                  |
| ---------------------- | --------------------------------- | --------------------------------------------- | ----------------------------------- |
| No beacons / page load | Page load beacon or page view XDM | Page Load rule + Analytics extension          | alloy `sendEvent` page view         |
| Form start missing     | Form start in beacon/XDM          | Focus/click rule + eVar/event from data layer | Form datatype + `formStart` in rule |
| CTA not tracked        | Click with link/CTA context       | Click rule + eVars                            | `web.webInteraction` XDM            |
| Scroll depth missing   | Milestone scroll events           | Scroll plugin + rules 25/50/75/100%           | Scroll events in XDM                |
| 404 not tracked        | Event on error page               | Conditional page load rule                    | 404 `sendEvent`                     |
| Missing RSID           | Correct suite in beacon           | Analytics extension RSID config               | Datastream ID in alloy config       |
| Duplicate beacons      | Single fire per action            | Rule conditions / dedupe                      | Dedupe alloy send rules             |
| No Launch on page      | Launch script loads               | **Embed guidance** + property/env setup       | alloy embed via Launch              |


### 4.3 Heal plan object (target)

```json
{
  "urls": ["https://site.com/apply"],
  "scenario_ids": ["form_tracking_1_formStart"],
  "row_keys": ["https://site.com/apply::Form & Engagement Tracking Audit::form_tracking_1_formStart::0"],
  "issue_types": ["Form"],
  "property_id": "PR...",
  "form_context": {
    "form_index": 1,
    "phase": "formStart",
    "matched_metric": "Form Start"
  },
  "actions": [
    { "type": "data_element", "path": "form.name" },
    { "type": "rule", "trigger": "focus", "event": "formStart" },
    { "type": "library_build", "environment": "staging" }
  ]
}
```

Built by `build_adobe_deploy_plan(project_data, heal_context)` — **filters** `extract_rules()` and `extract_data_elements()` by `scenario_ids`, parsed form phase, and `issue_types`. Output differs for every selection.

---

## 5. Phase 3 — Fix Issues (deploy)

### 5.1 Adobe Launch fix pipeline (target)

```mermaid
sequenceDiagram
  participant UI as Audit Results
  participant API as Auto-Heal API
  participant AT as autotag_main
  participant IMS as Adobe IMS
  participant RX as Reactor API

  UI->>API: Heal selected issues
  API->>AT: execute_scoped_adobe_heal()
  AT->>IMS: Access token
  AT->>RX: Ensure extensions (Analytics, Plugins, Data Layer)
  AT->>RX: Create/update data elements
  AT->>RX: Create/update rules (scoped by plan)
  AT->>RX: Create library + build
  AT->>RX: Publish to staging or prod
  AT-->>UI: implementation_id + manifest
```




| Issue type           | Launch actions                                                                                                                |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Page load / presence | Analytics extension; Page Load rule (pageName, eVars); RSIDs                                                                  |
| Form                 | **Dynamic per** `form_tracking_{n}_{phase}` — data elements + rules for matched phase only (start / submit / error / abandon) |
| CTA                  | Click rules; link tracking; CTA eVars                                                                                         |
| Scroll               | Common Analytics Plugins; scroll reach events                                                                                 |
| 404                  | Rule on URL/title match; custom event                                                                                         |


After **library build + publish**, the live site picks up changes on next page load (per environment).

**Naming conventions** (`autotag_main.py`):

- Rules: `{auto-increment}|{event_scope}|{event_trigger_type}|Adobe Analytics|{event_name}`
- Data elements: `{auto-increment}|{evar_scope}|{dimension_name}`

### 5.2 AEP Web SDK fix pipeline (target)

```mermaid
sequenceDiagram
  participant AT as autotag_main
  participant AEP as AEP Schema API
  participant RX as Launch alloy

  AT->>AEP: Ensure datatypes (form, search, webInteraction)
  AT->>AEP: Update field group + Web Event Schema if needed
  AT->>AEP: Ensure dataset
  AT->>RX: Update alloy rules to sendEvent with correct XDM
  AT->>RX: Library build + publish
```



**Outcome:** `/ee` payloads contain XDM fields diagnostics expect.

### 5.3 Full deploy today (current code path)

`runAuditAutoHealDeploy()` → `triggerDynamicImplementation()` → `execute_implementation()`:

**Adobe Launch (6 steps):** auth → property → extensions → data elements → rules → environments  

**AEP Web SDK (6 steps):** auth → tenant_id → datatypes → fieldgroup → schema → dataset  

This deploys the **full XDR catalog**, not only failed scenarios. Target heal should use **existing property** and **scoped plan**.

### 5.4 Current implementation flow

```
Audit Results → runAuditAutoHealDeploy()
    ├─ saveProjectCompleteDetailsAction()
    ├─ updateConfigDirect()
    └─ POST /dynamic-implementations
         → execute_autotag_implementation_with_db_update()
         → autotag_main.execute_implementation()
GtmDeployProgressDialog polls GET /implementation-status/{id}
handleDeployComplete() — skips heal records when deployPlatform ≠ gtm
```

---

## 6. Phase 4 — Verify Fixes

Verification means **re-run diagnostics on the same pages** and compare scenarios — not trusting the deploy API alone.

### 6.1 Verification flow (target)

```mermaid
flowchart TB
  H[Heal deploy completed] --> V1{Auto verification?}
  V1 -->|Yes| V2[Re-audit healed URLs only]
  V1 -->|No| V3[User re-runs audit manually]
  V2 --> V4[Compare scenario status before vs after]
  V3 --> V4
  V4 --> V5{Target scenarios PASS?}
  V5 -->|Yes| V6[Mark Healed + verified]
  V5 -->|No| V7[Mark partial/failed + show evidence]
  V6 --> V8[Store health score delta]
```



### 6.2 Comparison rules


| Before | After re-audit | Heal result                                    |
| ------ | -------------- | ---------------------------------------------- |
| FAIL   | PASS           | Verified                                       |
| FAIL   | FAIL           | Fix failed — show new evidence                 |
| WARN   | PASS           | Verified                                       |
| FAIL   | WARN           | Partial — may need data layer or embed on site |


### 6.3 Verification modes


| Mode                  | Description                                                  | Use case                     |
| --------------------- | ------------------------------------------------------------ | ---------------------------- |
| **Targeted re-check** | Re-run only engines for healed `scenario_ids` on healed URLs | Fast feedback after deploy   |
| **Full re-audit**     | Same audit type and depth as original                        | Sign-off and score reporting |
| **Scheduled**         | Re-audit after N minutes                                     | Allow Launch/CDN propagation |


### 6.4 Heal verification record (target)

```json
{
  "scenario_id": "form_tracking_1_formStart",
  "url": "https://site.com/apply",
  "form_index": 1,
  "phase": "formStart",
  "before_status": "FAIL",
  "after_status": "PASS",
  "before_health_score": 52,
  "after_health_score": 71,
  "implementation_id": "adobe_impl_...",
  "verified_at": "2026-06-11T12:00:00Z"
}
```

### 6.5 Pre-publish validation (deploy-time)


| Step         | Launch                                          | AEP Web SDK                      |
| ------------ | ----------------------------------------------- | -------------------------------- |
| Build        | Reactor library build — fail on compiler errors | Schema validation                |
| Publish      | Deploy to staging (or prod per policy)          | Sandbox dataset check (optional) |
| Post-publish | Trigger re-audit for `row_keys` URLs            | Same                             |


**Today:** Verification is **manual** (user re-runs audit from Audit page). **Target:** Auto-trigger in `handleDeployComplete` for Adobe.

---

## 7. Phase 5 — Health Score Improvement

> **Architecture (canonical):** [Adobe-Heal-Health-Score-Architecture.md](./Adobe-Heal-Health-Score-Architecture.md) — weighted health score, heal impact on the original audit scenario set, verification as evidence only.

Health score uses the **same PRD weighted formula** as diagnostics (`_calculate_weighted_score`):


| PRD category                     | Weight | Example scenarios                                |
| -------------------------------- | ------ | ------------------------------------------------ |
| Tag Presence Audit               | 1.5×   | `adobe_launch`, `adobe_analytics_beacons`        |
| Library Validation               | 1.4×   | `rsid_detection`, `pagename_detection`           |
| Interaction Tracking Audit       | 1.2×   | `button_click_tracking`                          |
| Form & Engagement Tracking Audit | 1.2×   | `form_tracking_`*, `scroll_depth_tracking`       |
| Error Detection                  | 1.3×   | `page404_error_tagging`                          |
| Tag Firing Behavior              | 1.3×   | `multiple_server_calls`, `multiple_report_suite` |



| Status        | Points |
| ------------- | ------ |
| PASS          | 1.0    |
| WARN          | 0.5    |
| FAIL / ORPHAN | 0.0    |


When healed scenarios flip **FAIL → PASS**, their categories gain points and **overall health score rises**.

### Example score impact


| Scenario                    | Category          | Before   | After      |
| --------------------------- | ----------------- | -------- | ---------- |
| `form_tracking_1_formStart` | Form & Engagement | FAIL (0) | PASS (1.0) |
| `button_click_tracking`     | Interaction       | FAIL (0) | PASS (1.0) |
| `adobe_launch`              | Tag Presence      | PASS     | PASS       |


**UI target:** Show **Health score 52 → 71 (+19)** and per-row **Healed ✓ Verified** with before/after status.

---

## 8. End-to-End User Journey (target)

**Scenario:** Form start not tracked on `/contact-us` (Adobe Launch audit).


| Step          | What happens                                                                                            |
| ------------- | ------------------------------------------------------------------------------------------------------- |
| 1. **Detect** | Audit → `form_tracking_1_formStart` **FAIL** on `/apply` → user selects that row                        |
| 2. **Plan**   | Parse form index `1` + phase `formStart` → match "Form Start" metric → dynamic plan: DEs + 1 focus rule |
| 3. **Fix**    | Upsert rule on existing property → library build → publish staging                                      |
| 4. **Verify** | Auto re-audit `/contact-us` → form engine sees `/b/ss/` with form start → **PASS**                      |
| 5. **Score**  | Form & Engagement category improves; overall score ↑; row shows **Healed and verified**                 |


**If Launch snippet missing:** Heal returns embed code + environment URL; verification runs after snippet is on the page.

---

## 9. Adobe vs GTM — Same Outcome, Different Mechanism


| Concern                  | GTM Auto-Heal             | Adobe Auto-Heal                         |
| ------------------------ | ------------------------- | --------------------------------------- |
| Config container         | GTM workspace             | Launch property + library               |
| Deploy unit              | Tag, trigger, variable    | Rule, data element, extension settings  |
| Publish                  | GTM container version     | Launch library build + environment      |
| Proof of fix             | GA4 hit / dataLayer event | `/b/ss/` beacon or `/ee` XDM            |
| Score engine             | PRD weighted              | Same PRD weighted                       |
| Cannot fix via API alone | GTM snippet on page       | Launch/alloy embed + data layer on page |


You do **not** need identical rollback/manifest patterns to GTM unless desired. You **do** need: scoped deploy, heal records, automated verification, and score delta.

---

## 10. Detection → Remediation Mapping

### 10.1 Adobe Launch


| scenario_id                       | Issue type         | Remediation (Launch)                                                 |
| --------------------------------- | ------------------ | -------------------------------------------------------------------- |
| `adobe_launch`                    | Tag presence       | Embed guidance + property/env; cannot inject CMS via API             |
| `adobe_analytics_beacons`         | Tag presence       | Analytics extension + page load rule                                 |
| `adobe_analytics_js`              | Library validation | Analytics extension + library build                                  |
| `rsid_detection`                  | Library validation | Extension report suites from config                                  |
| `pagename_detection`              | Library validation | Page Load rule — pageName from data layer or URL                     |
| `multiple_report_suite`           | Tag firing         | WARN-only — human review                                             |
| `multiple_server_calls`           | Tag firing         | Dedupe rules / conditions                                            |
| `button_click_tracking`           | Button / CTA       | Click rule + eVars/events from XDR                                   |
| `form_tracking_{n}_formStart`     | Form               | Focus/click rule + form start event/eVars                            |
| `form_tracking_{n}_formSubmit`    | Form               | Submit rule + form complete event/eVars                              |
| `form_tracking_{n}_fieldError`    | Form               | Error/validation rule + error eVars                                  |
| `form_tracking_{n}_`* (any phase) | Form               | **Dynamic** — phase parsed from `scenario_id`, not a static rule set |
| `scroll_depth_tracking`           | Scroll depth       | Scroll plugin + milestone rules                                      |
| `page404_error_tagging`           | Error page         | 404 pageload / custom event rule                                     |


### 10.2 AEP Web SDK


| scenario_id                      | Remediation (AEP)                                 |
| -------------------------------- | ------------------------------------------------- |
| `aep_alloy_launch`               | Verify alloy in Launch; embed guidance if missing |
| `aep_config_id`                  | Validate datastream ID in alloy config            |
| `aep_page_view`                  | `sendEvent` page view XDM                         |
| `aep_click_tracking_classified`  | `web.webInteraction` from data layer              |
| `aep_form_start_tracking`        | Form datatype + `formStart` in rule               |
| `aep_internal_search_classified` | Search datatype + search events                   |
| `aep_scroll_depth`               | Scroll milestone XDM events                       |
| `aep_duplicate_events`           | Dedupe alloy send rules                           |
| `page404_error_tagging`          | 404 `sendEvent` with error page XDM               |


---

## 11. Configuration and Setup

### Adobe Launch (`isAdobeLaunchConfigurationSaved`)


| Field                                                           | Purpose                |
| --------------------------------------------------------------- | ---------------------- |
| `client_id`, `client_secret`                                    | Adobe IMS              |
| `organization_id`, `company_id`                                 | Reactor API            |
| `property_id` or `property_name`                                | Target Launch property |
| `report_suite_dev`, `report_suite_staging`, `report_suite_prod` | Analytics RSIDs        |


### AEP Web SDK (`isAepWebSdkConfigurationSaved`)


| Field                              | Purpose                       |
| ---------------------------------- | ----------------------------- |
| IMS credentials + org/company      | Authentication                |
| `property_id` or `property_name`   | Launch property hosting alloy |
| `x_sandbox_name` or `sandbox_name` | AEP sandbox                   |


### Define Goals prerequisite

- Events with `datalayer_event_name`, `event_trigger_type`, `datalayer_path`
- Dimensions with eVar data layer paths
- AEP: `aep_xdm_path` where applicable

---

## 12. APIs and Target Design

### Current APIs


| Endpoint                                      | Role in heal                                      |
| --------------------------------------------- | ------------------------------------------------- |
| `POST /api/autotag/configure`                 | Save Adobe connection                             |
| `POST /api/autotag/dynamic-implementations`   | **Current** heal trigger (creates new config row) |
| `POST /api/autotag/trigger-implementation`    | Manual deploy with existing `config_id`           |
| `GET /api/autotag/implementation-status/{id}` | Progress polling                                  |


### Target API: `POST /api/autotag/adobe/trigger-implementation`

```python
class AdobeTriggerImplementationRequest(BaseModel):
    config_id: int
    project_id: int
    audit_type: str  # "launch" | "aep_websdk"
    issue_types: List[str] = []
    categories: List[str] = []
    scenario_ids: List[str] = []
    deploy_all_goals: bool = False
    row_keys: List[str] = []
    auto_verify: bool = True  # trigger post-heal re-audit
```

Handler: queue `execute_scoped_adobe_heal_with_db_update(..., heal_context)` → on success optionally queue verification job for `row_keys` URLs.

### Target deploy manifest

```json
{
  "heal_context": {
    "issue_types": ["Form"],
    "scenario_ids": ["form_tracking_1_formStart"],
    "row_keys": ["..."]
  },
  "platform": "adobe_launch",
  "property_id": "PRxxx",
  "created": { "rules": [], "data_elements": [] },
  "verification": {
    "before_health_score": 52,
    "after_health_score": 71,
    "scenario_results": [{ "scenario_id": "form_tracking_1_formStart", "before": "FAIL", "after": "PASS" }]
  }
}
```

### Frontend changes (target)


| File                                   | Change                                                    |
| -------------------------------------- | --------------------------------------------------------- |
| `audit-auto-heal-service.ts`           | Pass `scenario_ids`; call `/adobe/trigger-implementation` |
| `audit-results-real.tsx`               | `handleDeployComplete` for Adobe; show score delta        |
| `audit-heal-status-cell.tsx`           | Healed / verified / failed states                         |
| `openHealConfirm`                      | Collect `scenario_ids` from selected rows                 |
| `audit-adobe-heal-validation.ts`       | Site prerequisite checks before Adobe heal                |
| `audit-adobe-heal-blockers-dialog.tsx` | Popup when Launch / data layer / CMS checks fail          |


---

## 13. Error Handling and Recovery


| Failure                                  | Current                                       | Target                                    |
| ---------------------------------------- | --------------------------------------------- | ----------------------------------------- |
| Launch script not on site                | **Popup** — `launch_script_missing` check     | Same + embed guidance in heal record      |
| Data layer paths missing in Define Goals | **Popup** — `data_layer_values_missing` check | Same                                      |
| No forms/buttons on page                 | **Popup** — `form_button_data_missing` check  | Same                                      |
| CMS / app code changes required          | **Popup** — `cms_code_changes_required` check | Same                                      |
| Adobe not connected                      | Error before deploy                           | Same                                      |
| No goals/metrics                         | Error before deploy                           | Same                                      |
| IMS / Reactor failure                    | Step ERROR in progress                        | Same + manifest partial state             |
| Heal without property                    | May create new property                       | Block — use existing property             |
| Fix did not verify                       | Not detected                                  | Mark heal **failed**; show after evidence |
| Regression after heal                    | N/A                                           | Optional rollback via manifest            |


---

## 14. Usage Examples

### Example A — Diagnostics only (today)

1. Audit → `form_tracking_1_formStart` **FAIL** on a specific URL
2. User fixes Launch manually
3. Re-runs audit → **PASS**

### Example B — Heal without verification (today)

1. Connect Adobe Launch → select FAIL row → Auto Heal Now
2. Full deploy runs via `dynamic-implementations`
3. **Gap:** no heal record, no auto verify, may over-deploy

### Example C — Full outcome loop (target)

1. Select `form_tracking_1_formStart` FAIL on `/apply` (only that form index + phase)
2. Scoped heal deploys form start rule only
3. Auto re-audit → **PASS**
4. UI: **Healed ✓ Verified**, score 52 → 71

### Example D — AEP Web SDK (target)

1. `aep_form_start_tracking` FAIL
2. Heal updates form datatype + alloy rule
3. Re-audit validates `/ee` XDM contains form fields → **PASS**

---

## 15. Implementation Roadmap (Launch-first)

**Scope:** P0–P4 = **Adobe Launch** (`adobe_launch`). Defer AEP until Launch closed loop ships.


| Phase  | Deliverable                                                                      | Outcome enabled                        | Platform    |
| ------ | -------------------------------------------------------------------------------- | -------------------------------------- | ----------- |
| **P0** | `POST /adobe/trigger-implementation` + `heal_context` on existing `config_id`    | Reliable fix trigger                   | Launch      |
| **P0** | Scoped deploy — filter rules/DEs by `scenario_ids` + `issue_types`               | Fix only what failed                   | Launch      |
| **P0** | `build_adobe_deploy_plan` — parse `form_tracking_{n}_{phase}` for all form types | Dynamic form heal (start/submit/error) | Launch      |
| **P0** | Library build + publish after rule/DE upsert                                     | Rules live in staging/prod             | Launch      |
| **P1** | Heal records + status cell for `adobe_launch`                                    | Visible heal state                     | Launch      |
| **P1** | Auto post-heal re-audit for `row_keys` URLs                                      | **Verify**                             | Launch      |
| **P2** | Before/after scenario + health score on heal record                              | **Score delta**                        | Launch      |
| **P3** | Optional rollback manifest                                                       | Safe undo                              | Launch      |
| **P6** | AEP scoped module deploy                                                         | Web SDK parity                         | AEP (later) |


Full Launch priority guide: [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md).

---

## 16. Dependencies and Limitations

- Adobe IMS technical account with Reactor (+ AEP for Web SDK)
- Launch/alloy must load on site; data layer must match XDR paths
- Tag presence failures may require CMS embed before verify can PASS
- Multi-RSID / duplicate beacon issues often need human review (WARN)
- Hybrid Launch + GTM: healing Adobe does not fix GTM issues

---

## Related Documentation

- [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) — Launch-first roadmap, gaps, manual workflow
- [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) — Phase 1 (Detect)
- [Adobe-Features-Overview.md](./Adobe-Features-Overview.md) — Platform index
- [Auto-Heal.md](./Auto-Heal.md) — GTM Auto-Heal (reference for UI patterns)

