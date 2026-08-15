# Adobe Launch Auto-Heal — UI Skeleton (Stages 2–6)

**Version:** 1.0.0  
**Date:** 2026-06-24  
**Scope:** `adobe_launch` Auto Heal user-facing flow  
**Parent:** [Adobe-Launch-Website-Integration.md](./Adobe-Launch-Website-Integration.md) · [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md)

This document sketches **what the user sees** during Adobe Launch Auto Heal for stages **2 → 6** (Connect → Define Goals → Select → Prerequisites → Confirm). Wireframes and sample payloads match the implementation in:

| Area | Primary files |
|------|----------------|
| Audit results + heal dialogs | `frontend/components/audit-results-real.tsx` |
| Blockers dialog | `frontend/components/audit-adobe-heal-blockers-dialog.tsx` |
| Prerequisite validation | `frontend/lib/audit-adobe-heal-validation.ts` |
| Connect copy / labels | `frontend/lib/audit-deploy-connection.ts` |
| Technical fix snippets | `frontend/lib/audit-interaction-utils.ts` |

---

## Stage 2 — Connect Launch (once)

### A. Issue List banner (top of audit results)

**Before connected:**

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Issue List                                                              │
├─────────────────────────────────────────────────────────────────────────┤
│ Connect Adobe Launch to enable Auto Heal.    [ ✨ Connect with Adobe Launch ] │
└─────────────────────────────────────────────────────────────────────────┘
```

**After connected:**

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Adobe Launch is connected. Select individual issues and use            │
│ Auto Heal Now on each row.              [ ✨ Reconfigure Adobe Launch ] │
└─────────────────────────────────────────────────────────────────────────┘
```

Copy comes from `deployConnectBannerText()` and `deployConnectButtonLabel()` in `audit-deploy-connection.ts`.

### B. Connect dialog (modal, ~900px wide)

**Title:** `Connect Adobe Launch for Auto Heal`

```
┌──────────────────────────────────────────────────────────────────┐
│ Connect Adobe Launch for Auto Heal                          [×]   │
├──────────────────────────────────────────────────────────────────┤
│  Step 1: IMS credentials (client_id, client_secret, api_key…)    │
│  Step 2: Property configuration                                  │
│    ▼ Property configuration                                      │
│      Organization ID    [________________________]               │
│      Company ID         [________________________]               │
│      ( ) Use existing Launch property                            │
│      (•) Create new property on deploy                           │
│      Launch property    [ Select a property ▼ ]                  │
│    ▼ Analytics / Report suites                                   │
│      Dev / Staging / Prod report suite IDs                       │
│    ▼ Extensions / Environments / Catalog                         │
│                                                                  │
│                              [ Save configuration ]              │
└──────────────────────────────────────────────────────────────────┘
```

Rendered by `AutoTagConfigureForm` inside a `Dialog` in `audit-results-real.tsx`.

**Saved output (backend):** `AutotagConfigureDB.auto_tag_schema_details` — IMS credentials, `property_id`, `report_suite_dev` / `report_suite_staging` / `report_suite_prod`, etc.

---

## Stage 3 — Define Goals (contract for heal)

Define Goals is **not a separate modal** in the heal flow. It surfaces in two places:

### A. Per-row Technical Fix column (audit table)

```
┌──────────────────┬────────────────────────────────────────────────────┐
│ Technical Fix    │ Step 1: Include this data layer snippet on the      │
│                  │ website (site code or Adobe Launch rule):           │
│                  │                                                     │
│                  │ adobeDataLayer.push({                               │
│                  │   event: "formStart",                               │
│                  │   form: { name: "Loan Application", step: 1 }     │
│                  │ });                                                 │
│                  │                                                     │
│                  │ Step 2: Publish the Launch library…                 │
│                  │ Step 3: Validate in the debugger…                 │
└──────────────────┴────────────────────────────────────────────────────┘
```

If no matching metric: shows `—` (gray italic).

Built by `enrichAuditRow()` → `buildTechnicalFixSnippet()` in `audit-interaction-utils.ts`.

### B. Prerequisite / confirm dialogs (check #2)

**Pass example:**

```
✓ Required data layer values (Define Goals): OK
  Define Goals includes data layer event names and paths for the selected audit rows.
```

**Fail example:**

```
✗ Required data layer values (Define Goals):
  Define Goals metrics are incomplete for Adobe Launch fixes: Form Start, CTA Click.
  Each selected metric needs a datalayer_event_name…
```

---

## Stage 4 — Select issues

### A. Audit results table (per URL, expanded)

Only **FAIL / WARN** rows get a checkbox and **Auto Heal Now**.

```
┌────────────┬───────┬──────────┬───────────┬──────────────┬─────────────┬────────┬──────────────┬─────────────┐
│Interaction │ Error │ Metadata │ Issue Type│ Detail       │ Technical   │ Select │ Auto Heal    │ Heal Status │
│ Type       │       │          │           │              │ Fix         │        │              │             │
├────────────┼───────┼──────────┼───────────┼──────────────┼─────────────┼────────┼──────────────┼─────────────┤
│ Form       │ Form  │ form #1  │ FAIL      │ formStart    │ Step 1: …   │ [✓]    │ Auto Heal Now│ —           │
│            │ start │          │           │ not tracked  │             │        │              │             │
├────────────┼───────┼──────────┼───────────┼──────────────┼─────────────┼────────┼──────────────┼─────────────┤
│ Click      │ CTA   │ Complete │ WARN      │ click not    │ Step 1: …   │ [ ]    │ Auto Heal Now│ —           │
│            │       │ Purchase │           │ in beacon    │             │        │              │             │
├────────────┼───────┼──────────┼───────────┼──────────────┼─────────────┼────────┼──────────────┼─────────────┤
│ Page load  │ RSID  │ …        │ PASS      │ …            │ —           │   -    │      -       │ —           │
└────────────┴───────┴──────────┴───────────┴──────────────┴─────────────┴────────┴──────────────┴─────────────┘
```

### B. Toolbar (when rows are selectable)

```
[ Select All ]  [ Auto Heal All ]     Search: [________________]
```

If Launch is not connected, checkboxes and heal buttons are **disabled** with tooltip:

`Connect Adobe Launch to enable Auto Heal`

### C. Internal selection payload (`pendingHeal` shape)

Captured when the user clicks **Auto Heal Now**, **Auto Heal All**, or selects rows then heals:

```json
{
  "url": "https://shop.example.com/checkout",
  "categories": ["Form Tracking"],
  "scenarioIds": ["form_tracking_1_formStart"],
  "rowKeys": [
    "https://shop.example.com/checkout::Form Tracking::form_tracking_1_formStart::0"
  ],
  "issueTypes": ["Form"],
  "rows": [
    {
      "category": "Form Tracking",
      "scenario_id": "form_tracking_1_formStart",
      "scenario_title": "Form start not tracked",
      "status": "FAIL",
      "details": "…",
      "evidence": ["…"]
    }
  ]
}
```

`row_key` format: `source_url` + `category` + `scenario_id` + `url_index`.

---

## Stage 5 — Prerequisite check

Triggered by `openHealConfirm()` → `validateAdobeHealPrerequisites()` before the confirm dialog (or blockers dialog if `hasBlockers`).

### A. Loading state (brief modal)

```
┌────────────────────────────────────────┐
│ Preparing Auto Heal                    │
│                                        │
│  ⟳ Checking prerequisites and goal     │
│    mappings…                           │
└────────────────────────────────────────┘
```

### B. Blockers dialog (if any check fails)

Shown **before** the confirm dialog when `validation.hasBlockers === true`.

**Component:** `AuditAdobeHealBlockersDialog`

```
┌──────────────────────────────────────────────────────────────────┐
│ ⚠ Site prerequisites missing for Auto Heal                       │
├──────────────────────────────────────────────────────────────────┤
│ Adobe Launch Auto Heal can deploy rules and data elements, but   │
│ the following checks must pass on the website…                   │
│                                                                  │
│ ┌────────────────────────────────────────────────────────────┐ │
│ │ ✓ Adobe Launch script on website                           │ │
│ │   Adobe Launch is detected on the audited page(s).         │ │
│ │                                                            │ │
│ │ ✗ Required data layer values (Define Goals)                │ │
│ │   Define Goals metrics are incomplete for: Form Start…     │ │
│ │                                                            │ │
│ │ ✓ Form / button data on website                            │ │
│ │   Forms or buttons were found on the page during audit.    │ │
│ │                                                            │ │
│ │ ✗ CMS / application code changes                           │ │
│ │   This issue requires CMS or application code changes:     │ │
│ │   define and push required data layer values from site     │ │
│ │   code. Auto Heal can update Adobe Launch rules, but the   │ │
│ │   website must be updated…                                 │ │
│ │   Affected URL(s): https://shop.example.com/checkout       │ │
│ └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│              [ Close ]    [ Proceed with Adobe Launch deploy ]   │
└──────────────────────────────────────────────────────────────────┘
```

### C. Four prerequisite checks

| Check ID | Label | Fails when |
|----------|-------|------------|
| `launch_script_missing` | Adobe Launch script on website | `adobe_launch` scenario FAIL/WARN on healed URL |
| `data_layer_values_missing` | Required data layer values (Define Goals) | Metrics lack `datalayer_event_name` or data-layer paths |
| `form_button_data_missing` | Form / button data on website | No interactable forms/CTAs where form/button heal selected |
| `cms_code_changes_required` | CMS / application code changes | Any site-side check above failed |

### D. Validation result shape (`AdobeHealValidationResult`)

```json
{
  "checks": [
    {
      "id": "launch_script_missing",
      "label": "Adobe Launch script on website",
      "passed": true,
      "message": "Adobe Launch (or alloy via Launch) is detected…"
    },
    {
      "id": "data_layer_values_missing",
      "label": "Required data layer values (Define Goals)",
      "passed": false,
      "message": "Define Goals metrics are incomplete…"
    },
    {
      "id": "form_button_data_missing",
      "label": "Form / button data on website",
      "passed": true,
      "message": "Forms or buttons were found…"
    },
    {
      "id": "cms_code_changes_required",
      "label": "CMS / application code changes",
      "passed": false,
      "message": "This issue requires CMS or application code changes: …",
      "urls": ["https://shop.example.com/checkout"]
    }
  ],
  "blockers": [],
  "hasBlockers": true
}
```

`blockers` = subset of `checks` where `passed === false`.

---

## Stage 6 — Confirm heal

If checks pass (or the user proceeds past blockers), the **confirm dialog** opens.

**Title:** `Auto Heal selected issues`

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Auto Heal selected issues                                                │
├──────────────────────────────────────────────────────────────────────────┤
│ You selected: Form.                                                      │
│ We will auto-select related goals and deploy Adobe Launch configuration  │
│ for the selected issue.                                                  │
│                                                                          │
│ ┌─ SITE PREREQUISITE CHECKS ──────────────────────────────────────────┐ │
│ │ ✓ Adobe Launch script on website: OK                               │ │
│ │ ✓ Required data layer values (Define Goals): OK                    │ │
│ │ ✓ Form / button data on website: OK                                  │ │
│ │ ✓ CMS / application code changes: OK                               │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│                                                                          │
│ ┌─ PUBLISH LIBRARY TO ───────────────────────────────────────────────┐ │
│ │ [ Staging ▼ ]                                                        │ │
│ │ Staging is the default for heal deploys. Use when the site loads     │ │
│ │ the staging Launch embed.                                            │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│                                                                          │
│ ┌─ WHAT WE WILL FIX ──────────────────────────────────────────────────┐ │
│ │ • Track the full form journey (start → error → submit)…              │ │
│ │ • Capture form context (form name/step/error reason)…                │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│                                                                          │
│ [ Show technical fix ]              [ Cancel ]  [ Proceed ]              │
└──────────────────────────────────────────────────────────────────────────┘
```

### Publish library to (Adobe Launch only)

| Value | Label | Helper text (summary) |
|-------|-------|------------------------|
| `development` | Development | Dev build only — fastest for dev embed |
| `staging` | Staging | **Default** — site loads staging embed |
| `production` | Production | Full approval flow — live production embed |

### Show technical fix (expanded)

```
┌─ TECHNICAL FIX (FROM DEFINE GOALS) ─────────────────────────────────────┐
│ Step 1: Include this data layer snippet on the website…                 │
│                                                                         │
│ adobeDataLayer.push({ event: "formStart", form: { … } });               │
│                                                                         │
│ Step 2: Publish the Launch library / AppMeasurement build.              │
│ Step 3: Validate in the debugger or network tab.                        │
└─────────────────────────────────────────────────────────────────────────┘
```

**What we will fix** bullets come from `getHealExplanationBullets(issueTypes)` — e.g. Form, Button / CTA, Scroll depth, Internal search.

**Footer actions:** `Cancel` · `Proceed` (disabled while `healDeploying`; label becomes `Starting deploy…`).

---

## End-to-end flow (stages 2–6)

```mermaid
flowchart TD
  S2[Stage 2: Connect Launch banner + dialog] --> S4[Stage 4: Select FAIL/WARN rows]
  S3[Stage 3: Define Goals in Technical Fix column] -.-> S5
  S4 --> S5[Stage 5: Preparing → validation / blockers]
  S5 -->|hasBlockers| B[Blockers dialog]
  B -->|Proceed with Adobe Launch deploy| S6
  S5 -->|no blockers| S6[Stage 6: Confirm heal dialog]
  S6 -->|Proceed| Deploy[GtmDeployProgressDialog — deploy + publish]
```

---

## Quick reference

| Stage | UI surface | Primary output |
|-------|------------|----------------|
| **2 Connect** | Banner + `Connect Adobe Launch for Auto Heal` dialog | Saved IMS + property + report suites |
| **3 Define Goals** | **Technical Fix** column + validation check #2 | `datalayer_event_name` + data-layer paths per metric |
| **4 Select** | Checkbox column + `Auto Heal Now` / `Auto Heal All` | `scenario_ids`, `row_keys`, `rows` |
| **5 Prerequisites** | `Preparing Auto Heal` → optional **Blockers** dialog | Four checks with ✓/✗ + URL lists |
| **6 Confirm** | `Auto Heal selected issues` dialog | Scoped goals + publish env + **Proceed** |

---

## Related docs

- Deploy steps after confirm: [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md)
- Full integration journey: [Adobe-Launch-Website-Integration.md](./Adobe-Launch-Website-Integration.md) (Module 3)
- Product overview: [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)
