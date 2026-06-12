# Adobe Launch — Priority Implementation Guide

**Version:** 1.1.0  
**Date:** 2026-06-11  
**Status:** Active  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

> **Dynamic responses only:** Validation, heal plans, deploy scope, verify results, and user messages must be **computed per audit row, URL, form index, and phase** — not static templates. See [Adobe-Auto-Heal.md §1.1](./Adobe-Auto-Heal.md#11-dynamic-vs-static-response-model).

---

## 1. Why Adobe Launch First

**Adobe Launch is the default audit type** (`adobe_launch` → backend `audit_type: launch`). Most of the diagnostics and deploy stack is built around it:

| Layer | Launch | AEP Web SDK |
|-------|--------|-------------|
| Audit engine | `AdvancedAnalyticsAuditEngine` | `AepWebSdkAuditEngine` (separate) |
| Primary signals | `/b/ss/` beacons, Launch script, `_satellite` | `alloy`, Edge `/ee`, XDM |
| Deploy path | `autotag_main.execute_implementation()` (Launch branch) | Separate AEP branch |
| Auto-Heal maturity | Partial — deploy exists, closed loop incomplete | Not started for heal |

**Priority rule:** Close the full outcome loop for **Adobe Launch** (detect → plan → fix → verify → score) before investing in AEP Web SDK Auto-Heal.

```mermaid
flowchart LR
  subgraph NOW["Ship first"]
    L[Adobe Launch loop]
  end
  subgraph LATER["Defer"]
    A[AEP Web SDK heal]
  end
  L --> A
```

---

## 2. What Works Today (Launch)

### 2.1 Diagnostics (Detect) — production-ready

```
Audit page → "Adobe Launch" → ComprehensiveAuditService (audit_type: launch)
    → AdvancedAnalyticsAuditEngine
    → FAIL/WARN/PASS scenarios + weighted health score
    → Audit Results UI
```

**Scenario areas checked on each URL:**

| Area | Example `scenario_id` values |
|------|------------------------------|
| Tag presence | `adobe_launch`, `adobe_analytics_beacons`, `adobe_analytics_js` |
| Library config | `rsid_detection`, `pagename_detection`, `multiple_report_suite` |
| Interactions | `button_click_tracking`, `form_tracking_*`, `scroll_depth_tracking` |
| Errors | `page404_error_tagging` |
| Firing behavior | `multiple_server_calls` |

Full detail: [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) (Launch sections).

### 2.2 Connect Adobe Launch — works

From Audit Results → **Connect Adobe Launch** → `AutoTagConfigureForm` (`defaultDeployOption="adobe"`).

Configuration is saved when `isAdobeLaunchConfigurationSaved()` returns true:

| Field group | Required fields |
|-------------|-----------------|
| IMS | `client_id`, `client_secret`, `organization_id`, `company_id` |
| Launch | `property_id` or `property_name` |
| Analytics | `report_suite_dev`, `report_suite_staging`, `report_suite_prod` |

Stored in `AutotagConfigureDB`.

### 2.3 Deploy engine (Fix) — backend exists; heal wiring incomplete

`autotag_main.execute_implementation()` for **Launch** runs six steps:

| Step | Action |
|------|--------|
| 1 | Adobe IMS authentication |
| 2 | Launch property creation (or from config) |
| 3 | Extensions — Analytics, Common Plugins, Client Data Layer |
| 4 | Data elements from XDR / Define Goals |
| 5 | Rules from XDR metrics/events |
| 6 | Environments (dev/staging/prod) + embed scripts |

Auto Heal from audit today calls:

`runAuditAutoHealDeploy()` → `triggerDynamicImplementation()` → `POST /api/autotag/dynamic-implementations`

The **Reactor deploy logic exists**; gaps are in **how heal invokes it** and **what happens after deploy**.

---

## 3. What Does Not Work Yet (Launch Auto-Heal Gaps)

| Gap | Impact |
|-----|--------|
| **Full deploy, not scoped heal** | Selecting one form issue may deploy **all** XDR rules, not only the form scenario |
| **May create new property** | `dynamic-implementations` can create a **new** config/property instead of updating the connected one |
| **No heal status on rows** | `handleDeployComplete` saves heal records only for GTM (`deployPlatform === "gtm"`) |
| **No auto verify** | User must manually re-run audit to confirm fixes |
| **No score delta** | Before/after health score not stored on heal record |
| **No rollback** | Unlike GTM, cannot undo a Launch heal from the UI |
| **Site embed** | If `adobe_launch` FAIL (no snippet on page), heal can create rules but **cannot** edit CMS — someone must add the embed script |

Until P0–P1 are implemented, treat **Diagnostics as production** and **Launch Auto-Heal as experimental**.

---

## 3.1 Dynamic response requirements (all heal outputs)

Every Auto-Heal output must be **dynamic** — derived from live context, not hardcoded.

| Output | Dynamic source | Must NOT be static |
|--------|----------------|-------------------|
| Prerequisite checks | `urlGroups` + `adobe_launch` status per URL; Define Goals metrics; row `evidence` | Same pass/fail message for every project |
| Heal plan | Selected `scenario_ids`, `row_keys`, parsed form phase | Deploy all XDR rules every time |
| Technical fix snippet | `findMatchingGoalMetric(row)` per selected row | One generic `dataLayer.push` for all forms |
| Deploy manifest | Scoped actions list from plan | Full property + all goals |
| Verify result | Re-audit same `scenario_id` + URL | “Healed” without checking that row |
| Score delta | PRD categories affected by healed scenarios | Fixed +N points |

### Dynamic form types (all phases)

Launch audit generates **one scenario per form per phase**:

| Phase | `scenario_id` pattern | Heal deploys (target) |
|-------|----------------------|------------------------|
| Form start | `form_tracking_{n}_formStart` | Focus/click rule + form start metric from Define Goals |
| Form submit | `form_tracking_{n}_formSubmit` | Submit rule + form complete/submit metric |
| Field error | `form_tracking_{n}_fieldError` | Validation/error rule + error eVars |
| Form load | `form_tracking_{n}_formLoad` (target) | Page load / form load event |
| Form abandon | `form_tracking_{n}_formAbandon` (target) | Abandonment rule + abandon metric |

`{n}` = 1-based index of visible form on page (from `form_tracking_engine.py`). Selecting heal on form 2 must not change form 1 rules unless form 1 rows are also selected.

---

## 3.2 Site Prerequisite Validation (implemented — partial dynamic)

Before Adobe Launch Auto Heal proceeds, the UI runs **four site prerequisite checks** and shows a popup when any fail.

| Check ID | Label | When it fails |
|----------|-------|----------------|
| `launch_script_missing` | Adobe Launch script on website | `adobe_launch` scenario is **FAIL** or **WARN** on the URL being healed |
| `data_layer_values_missing` | Required data layer values (Define Goals) | Define Goals has no metrics, or selected KPIs lack `datalayer_event_name` / `data_layer_path` |
| `form_button_data_missing` | Form / button data on website | Audit could not find clickable CTAs or forms (e.g. `button_tracking_summary`, “0 attempts”) |
| `cms_code_changes_required` | CMS / application code changes | Derived when any of the above fail — site code or CMS must be updated before verify can pass |

**User flow:**

1. User selects issues → **Auto Heal Now**
2. If any check fails → **Site prerequisites missing** popup lists ✗ items with guidance
3. User chooses **Close** (cancel) or **Proceed with Adobe Launch deploy** (Adobe rules only)
4. Heal confirm dialog shows the same four checks with ✓ / ✗

**Implementation:**

| File | Role |
|------|------|
| `frontend/lib/audit-adobe-heal-validation.ts` | `validateAdobeHealPrerequisites()` |
| `frontend/components/audit-adobe-heal-blockers-dialog.tsx` | Missing-prerequisites popup |
| `frontend/components/audit-results-real.tsx` | Runs validation in `openHealConfirm` for `adobe_launch` |

---

## 4. Target End-to-End Flow (Launch)

```mermaid
flowchart TB
  subgraph WORKS["Works today"]
    A1[Run Adobe Launch audit]
    A2[See FAIL/WARN + health score]
    A3[Connect Adobe Launch IMS + property + RSIDs]
  end

  subgraph PARTIAL["Partial today"]
    B1[Select issues → Auto Heal Now]
    B2[Deploy rules/DEs via autotag_main]
    B3[Progress dialog polls status]
  end

  subgraph NEEDED["Must add for Launch priority"]
    C1[Scoped heal: only failed scenarios]
    C2[Use existing property — no new property each heal]
    C3[Library build + publish to staging]
    C4[Re-audit healed URLs]
    C5[Show Healed + score delta on row]
  end

  A1 --> A2 --> A3 --> B1 --> B2 --> B3
  B3 --> C1 --> C2 --> C3 --> C4 --> C5
```

**Outcome (same as GTM, Launch-specific mechanics):**

1. **Detect** — audit finds e.g. `form_tracking_2_formStart` FAIL on `/contact`  
2. **Plan** — parse form `2` + phase `formStart` → match Form Start metric → paths `form.name`, etc.  
3. **Fix** — upsert **only** that rule + data elements on **existing** property → build library → publish staging  
4. **Verify** — re-audit same URL → expect `/b/ss/` with form start event  
5. **Score** — Form & Engagement category improves → health score increases  

---

## 5. Prerequisites Before Launch Heal Can Succeed

| Prerequisite | Why |
|--------------|-----|
| **Define Goals completed** | Rules and data elements come from `ProjectCompleteDetailsDB` — events need `datalayer_event_name`, dimensions need `data_layer_path` |
| **Adobe connected** | IMS + property + three report suites in `AutotagConfigureDB` |
| **Launch on the website** | `launch-*.min.js` on page; presence scenarios stay FAIL until CMS is updated |
| **Data layer on site** | Rules read `form.name`, etc.; if the site never pushes `dataLayer`, rules fire but beacons lack data |
| **Project industry** | Heal maps audit categories → industry goals (same pattern as GTM) |

---

## 6. Launch Issue → Fix Mapping

| Audit failure | What Launch heal should deploy | What the site must do |
|---------------|-------------------------------|------------------------|
| `adobe_analytics_beacons` / page load | Page Load rule + Analytics extension | Launch loaded; RSID correct |
| `form_tracking_{n}_formStart` | Focus/click rule for form *n* + start event/eVars | `dataLayer.push` with `formStart` for that form |
| `form_tracking_{n}_formSubmit` | Submit rule for form *n* | `dataLayer.push` with submit/complete event |
| `form_tracking_{n}_fieldError` | Error rule for form *n* | `dataLayer.push` with validation/error fields |
| `button_click_tracking` | Click rule + link tracking / events | CTA click pushes event or link vars |
| `scroll_depth_tracking` | Scroll plugin + milestone rules | Scroll events in beacon |
| `rsid_detection` | Analytics extension RSID config | Match production suite |
| `pagename_detection` | Page Load sets `pageName` | From data layer or URL |
| `adobe_launch` FAIL | Output staging embed URL | **Dev/CMS adds snippet** — heal alone cannot fix |
| `multiple_server_calls` | Rule conditions / dedupe | Often needs manual review |

---

## 7. Implementation Roadmap (Launch Only)

| Priority | Deliverable | Outcome enabled |
|----------|-------------|-----------------|
| **P0** | `POST /api/autotag/adobe/trigger-implementation` using **existing** `config_id` + `heal_context` | Heal the connected property; stop duplicate configs |
| **P0** | **Scoped deploy** — filter `extract_rules()` / `extract_data_elements()` by `scenario_ids` + `issue_types` | Fix only what failed |
| **P0** | **Library build + publish** after rule/DE upsert | Rules take effect in staging/prod |
| **P1** | Heal records + status cell for `adobe_launch` (mirror GTM) | User sees "Healed" on the row |
| **P1** | Auto **re-audit** healed URLs after deploy | Verify without manual step |
| **P2** | Before/after health score on heal record | Prove score improved |
| **P3** | Rollback manifest (optional) | Safe undo |
| **Later** | AEP Web SDK scoped heal | Separate engine — after Launch loop is closed |

**Do not prioritize yet:** AEP schema/dataset heal, GTM-parity rollback for all scenarios, server-side GTM.

API and manifest design: [Adobe-Auto-Heal.md §12–15](./Adobe-Auto-Heal.md).

---

## 8. Manual Launch Loop (Until P0–P1 Ship)

Use this workflow when Auto-Heal closed loop is not yet available:

1. Run **Adobe Launch** audit → note FAIL rows and URLs.  
2. **Connect Adobe Launch** (property + RSIDs).  
3. Complete **Define Goals** for failing categories (form, CTA, scroll, etc.).  
4. Either **Auto Heal Now** (expect possible full deploy) or run deploy from **Auto-Tag / Configure**.  
5. In Adobe Launch UI: confirm rules/data elements → **build library** → **publish** to staging/prod.  
6. Ensure **Launch embed** is on the site (from environment scripts in `completion_details`).  
7. **Re-run audit** on same URLs → confirm scenarios PASS and score increased.

---

## 9. Worked Example (Launch Only)

**Problem:** `/contact` — `form_tracking_1_formStart` FAIL (form index 1), health score 48.

| Step | Action |
|------|--------|
| **Detect** | Form engine simulated form 1; no `formStart` in `/b/ss/` beacons |
| **Plan** | Parse `form_index=1`, `phase=formStart` → match Form Start metric → `datalayer_event_name: formStart`, paths from Define Goals |
| **Fix** | Upsert only DEs + focus rule for form 1 start on **existing** property → publish staging library |
| **Site** | Launch on page; dynamic snippet e.g. `dataLayer.push({ event: 'formStart', form: { name: 'contact', step: '1' } })` |
| **Verify** | Re-audit `/contact` → **only** `form_tracking_1_formStart` must PASS (form 2 unchanged if not selected) |
| **Score** | Form & Engagement category recalculated → overall e.g. 48 → 65 |

---

## 10. Capability Summary

| Layer | Adobe Launch status |
|-------|---------------------|
| **Audit / Diagnostics** | Production — use now |
| **Connect + credentials** | Works |
| **Deploy engine (`autotag_main`)** | Works for full Launch property setup |
| **Auto-Heal closed loop** | Not production-ready — needs scoped heal, existing property, publish, verify, UI status |

**Focus first on:** scoped heal on **existing property** → **library publish** → **auto re-audit** → **heal status + score on UI**.

---

## Key Source Files

| File | Role |
|------|------|
| `frontend/lib/audit-auto-heal-service.ts` | Heal orchestration (`triggerDynamicImplementation` for Adobe) |
| `frontend/lib/audit-deploy-connection.ts` | `isAdobeLaunchConfigurationSaved()` |
| `frontend/lib/audit-adobe-heal-validation.ts` | Site prerequisite checks before Adobe heal |
| `frontend/components/audit-adobe-heal-blockers-dialog.tsx` | Missing-prerequisites popup |
| `frontend/components/audit-results-real.tsx` | Heal UI; GTM-only heal records today |
| `frontend/components/auto-tag-configure-form.tsx` | Adobe Launch connection |
| `backend/autotag_main.py` | Launch deploy engine (`execute_implementation`) |
| `backend/routers/autotag_routes.py` | `dynamic-implementations`, `trigger-implementation` |
| `backend/services/advanced_analytics_audit_engine.py` | Launch diagnostics |

---

## Related Documentation

- [Adobe-Features-Overview.md](./Adobe-Features-Overview.md) — Platform index
- [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) — Phase 1 (Detect) detail
- [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) — Full outcome loop design
- [Auto-Heal.md](./Auto-Heal.md) — GTM Auto-Heal (UI pattern reference)
