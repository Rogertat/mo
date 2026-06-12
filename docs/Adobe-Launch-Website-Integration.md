# Adobe Launch Website Integration — Complete Guide

**Version:** 1.0.0  
**Date:** 2026-06-12  
**Status:** Active  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

This document explains how **Adobe Launch** connects to a website, how it communicates with **Adobe Analytics**, and how the three independent platform modules in Accelerator XDR work together. It is structured parallel to [GTM-Features-Overview.md](./GTM-Features-Overview.md) and [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md).

> **Instance-agnostic design:** Form tracking, CTA tracking, scroll depth, and other interaction diagnostics are generated **per URL, per detected UI instance, and per interaction phase** at audit runtime. Heal plans, deploy scope, validation messages, and verification must use the **audit row identity** (`scenario_id`, `source_url`, `row_key`, evidence, Define Goals metric bindings) — never a single hardcoded scenario name, form index, or canned data-layer snippet for all pages.

---

## Table of Contents

1. [How Adobe Launch Connects to a Website](#1-how-adobe-launch-connects-to-a-website)
2. [Adobe Launch vs GTM — Conceptual Map](#2-adobe-launch-vs-gtm--conceptual-map)
3. [Module 1 — Adobe Analytics Diagnostics](#module-1--adobe-analytics-diagnostics)
4. [Module 2 — Adobe Launch Integration & Connection](#module-2--adobe-launch-integration--connection)
5. [Module 3 — Adobe Auto-Heal](#module-3--adobe-auto-heal)
6. [Cross-Module End-to-End Journey](#6-cross-module-end-to-end-journey)
7. [Instance-Agnostic Design Rules](#7-instance-agnostic-design-rules)
8. [Related Documentation](#8-related-documentation)

---

## 1. How Adobe Launch Connects to a Website

Adobe Launch is Adobe's **tag management system (TMS)**. It sits between your website and Adobe Analytics the same way GTM sits between your website and GA4 — but the entities, APIs, and runtime objects differ.

### 1.1 Three-Layer Architecture

```mermaid
flowchart TB
  subgraph Site["Website (browser)"]
    HTML[Page HTML / CMS template]
  EMBED[Launch embed script]
    DL[Data layer object<br/>Adobe Client Data Layer or custom]
    SAT["_satellite runtime"]
  end

  subgraph Launch["Adobe Launch (Reactor)"]
    PROP[Property]
    EXT[Extensions]
    DE[Data Elements]
    RULES[Rules + Rule Components]
    ENV[Environments + Libraries]
  end

  subgraph Analytics["Adobe Analytics"]
    RS[Report Suites / RSIDs]
    BEACON["/b/ss/ beacons"]
  end

  HTML --> EMBED
  EMBED --> SAT
  DL --> SAT
  SAT --> RULES
  RULES --> DE
  RULES --> EXT
  EXT -->|AppMeasurement action| BEACON
  BEACON --> RS
  ENV -->|published library| EMBED
```

| Layer | Responsibility | Who configures it |
|-------|----------------|-------------------|
| **Website** | Load Launch script; push business data into the data layer before or when events fire | CMS / front-end developers |
| **Adobe Launch** | Listen for triggers; read data elements; fire Analytics actions; publish changes via libraries | Tag manager / Accelerator XDR deploy |
| **Adobe Analytics** | Receive beacons; store hits in report suites | Analytics admin (RSID setup) |

### 1.2 Website-Side Requirements

For Launch-based tracking to work on a live page, three site-side conditions must be true:

| Requirement | What it means | How diagnostics detect it |
|-------------|---------------|---------------------------|
| **Embed script** | A `<script>` tag loads the published Launch library from `assets.adobedtm.com` | Network request for `launch-*.min.js`; `window._satellite` present |
| **Data layer** | Page code exposes event context (form name, CTA label, search term, etc.) | Interaction engines observe pushes and rule firing evidence in beacons |
| **User interactions** | Forms, buttons, scroll, and navigation actually occur (or are simulated in audit) | CTA/form/scroll engines produce per-instance scenario rows |

The embed script is **environment-specific** (development, staging, production). After a library is built and published in Launch, the environment's script URL is what developers paste into the site template `<head>` or tag manager injection point.

**Example embed (structure only — URL comes from your Launch environment):**

```html
<script src="https://assets.adobedtm.com/{path}/{library-id}.min.js" async></script>
```

Accelerator XDR stores generated head-tag scripts per environment in deploy completion details (`autotag_main.generate_environment_details()`).

### 1.3 Launch Runtime Flow (single page view)

```mermaid
sequenceDiagram
  participant Browser
  participant Launch as Launch (_satellite)
  participant DE as Data Elements
  participant Rule as Rules
  participant AA as Analytics Extension
  participant Server as Adobe Analytics

  Browser->>Launch: Load embed script (published library)
  Launch->>Launch: Initialize extensions
  Browser->>Launch: Page load / DOM ready
  Rule->>Rule: Page Load rule matches
  Rule->>DE: Read pageName, eVars from data layer paths
  Rule->>AA: Set variables + beacon type (page)
  AA->>Server: GET/POST /b/ss/{rsid}/...
  Browser->>Launch: dataLayer.push({ event: "formStart", form: {...} })
  Rule->>Rule: Custom event / direct call rule matches
  Rule->>DE: Read form.* paths for selected instance context
  Rule->>AA: Set link/track vars + events
  AA->>Server: /b/ss/ beacon (link or custom event)
```

### 1.4 Launch Building Blocks

| Launch entity | GTM equivalent | Role |
|---------------|----------------|------|
| **Property** | Container | Top-level workspace bound to one or more domains |
| **Extension** | Tag template / community template | Adds capabilities (Analytics, Client Data Layer, Plugins) |
| **Data element** | Variable | Reads a value from the data layer, DOM, or cookie |
| **Rule** | Tag + trigger combined | "When X happens, do Y" — conditions + actions |
| **Rule component** | Trigger part or tag part | Event (condition) or action under a rule |
| **Environment** | Container version target | Dev / staging / prod library endpoint |
| **Library** | Container version | Built bundle of rules published to an environment |

### 1.5 How Launch Talks to Adobe Analytics

The **Adobe Analytics extension** (AppMeasurement) is installed on the Launch property. Rule actions of type Analytics:

1. Set **eVars**, **props**, and **events** from data element values.
2. Choose beacon type: **page** (s.t) or **link** (s.tl / custom link).
3. Send the hit to the configured **report suite IDs** (dev / staging / prod per environment).

Diagnostics confirm Analytics communication by capturing **`/b/ss/`** network requests and validating RSID, pageName, and event variables in the beacon URL or POST body.

**This is not the same as AEP Web SDK**, which sends XDM to Edge (`/ee`, `/interact`) via `window.alloy`. This guide focuses on the **Adobe Launch + Analytics** path (`audit_type: launch` / `adobe_launch`).

---

## 2. Adobe Launch vs GTM — Conceptual Map

| Concern | GTM (this platform) | Adobe Launch (this platform) |
|---------|---------------------|------------------------------|
| **Connect UI** | `AutoTagConfigureForm` (`defaultDeployOption="gtm"`) | `AutoTagConfigureForm` (`defaultDeployOption="adobe"`) |
| **Auth** | Google OAuth refresh token | Adobe IMS client credentials + access token |
| **Saved config check** | `isGtmConfigurationSaved()` | `isAdobeLaunchConfigurationSaved()` |
| **Deploy API** | GTM API v2 | Adobe Reactor API (`reactor.adobe.io`) |
| **Site embed** | `GTM-XXXXX` container snippet | Launch environment `launch-*.min.js` script |
| **Data contract** | `dataLayer.push({ event, ... })` | Adobe Client Data Layer or compatible object |
| **Deploy output** | Variables, triggers, tags, publish version | Data elements, rules, build library, publish environment |
| **Audit signals** | GA4 hits, `googletagmanager.com` | `/b/ss/` beacons, `_satellite`, Launch script |
| **Auto-Heal** | `gtm_deploy_catalog` → GTM entities | `adobe_heal_plan` → Reactor rules/elements |
| **Rollback** | `gtm_rollback_service` (production) | `adobe_rollback_service` (partial) |

Both platforms share the same **outcome loop**: detect issues → plan fixes from Define Goals → deploy to the tag manager → verify on the same URLs → improve health score. See [Adobe-Features-Overview.md](./Adobe-Features-Overview.md).

---

## Module 1 — Adobe Analytics Diagnostics

**Purpose:** Read-only analysis of live pages. No Adobe API calls. No Launch changes.

**Detailed reference:** [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md)

### 1.1 Functionality Flow

```
Audit Page
    │
    ├─ User selects "Adobe Launch"
    ├─ User selects depth (quick / standard / deep)
    │
    ▼
POST audit start  →  audit_type: "launch"
    │
    ▼
ComprehensiveAuditService
    ├── URL crawl (normalized, deduplicated)
    ├── Concurrent per-URL Playwright tasks
    ├── WebSocket progress streaming
    └── Live persist after each URL completes
    │
    ▼
AdvancedAnalyticsAuditEngine (per URL)
    ├── Detect Launch + Analytics presence
    ├── CTA tracking analysis
    ├── Form tracking analysis (per form instance, per phase)
    ├── Scroll depth analysis
    ├── 404 error page analysis
    ├── Reconcile late signals from interaction phases
    └── Generate scenario rows + weighted health score
    │
    ▼
Audit Results UI (audit-results-real.tsx)
    └── Group by URL → PRD category → scenario rows
```

### 1.2 Operations

| Operation | Description |
|-----------|-------------|
| **Launcher detection** | Entry URL scanned for Adobe vs GTM before audit |
| **Presence detection** | Launch script, `_satellite`, `/b/ss/` beacons, AppMeasurement globals |
| **Library validation** | RSID, pageName, duplicate server calls, multiple report suites |
| **Interaction simulation** | CTA clicks, form focus/submit/error per detected form instance |
| **Scroll milestones** | 25 / 50 / 75 / 100 % depth events |
| **404 probe** | Synthetic not-found navigation on base URL |
| **Scoring** | PRD-weighted category scores → overall health score |
| **Live results** | Scenarios written per URL before full audit completes |

### 1.3 Configuration

| Setting | Location | Effect |
|---------|----------|--------|
| Audit type | Audit page | Routes to `AdvancedAnalyticsAuditEngine` when `launch` |
| Audit depth | Quick / Standard / Deep | Crawl breadth |
| Project + URL | Audit start payload | Scope of pages |
| Johari filter | Audit Results | FAIL / WARN / PASS visibility |

**No Adobe credentials required** for diagnostics.

### 1.4 Backend Handling

| Component | File | Role |
|-----------|------|------|
| Orchestrator | `comprehensive_audit_service.py` | Crawl, concurrency, persist |
| Engine | `advanced_analytics_audit_engine.py` | Launch + Analytics detection |
| CTA engine | `cta_tracking_engine.py` | Button/link interaction tests |
| Form engine | `form_tracking_engine.py` | Per-form, per-phase simulations |
| Scroll engine | `scroll_depth_analyzer.py` | Scroll milestone validation |
| 404 engine | `page404_tracking_engine.py` | Error page tagging |

### 1.5 Scenario Row Shape (instance identity)

Each diagnostic result is a **first-class row** identified by audit metadata — not inferred from a global template:

```json
{
  "scenario_id": "form_tracking_2_formStart",
  "scenario_title": "Form Start Tracking",
  "status": "FAIL",
  "evidence": [],
  "details": "No formStart beacon observed for form index 2",
  "recommendation": "Deploy a Launch rule for the formStart event with form context from the data layer",
  "source_url": "https://example.com/apply",
  "url_index": 1,
  "category": "Form & Engagement Tracking Audit"
}
```

**Instance-agnostic rule:** `scenario_id` + `source_url` + `row_key` uniquely identify what failed. A page with three forms produces **separate rows per form per phase**. Heal and verify must target exactly the rows the user selected.

### 1.6 Real-Time Usage Example — Diagnostics

1. User runs an **Adobe Launch** audit on `https://bank.example.com/apply`.
2. Engine detects Launch script (PASS `adobe_launch`) but form 2 start tracking fails.
3. Audit Results shows:
   - `form_tracking_1_formStart` → PASS
   - `form_tracking_2_formStart` → FAIL
4. Health score reflects Form & Engagement category weight.
5. User selects only the FAIL row for form 2 — not form 1.

---

## Module 2 — Adobe Launch Integration & Connection

**Purpose:** Authenticate with Adobe IMS, save project Launch configuration, and deploy rules/data elements/extensions to an existing or new Launch property via the Reactor API.

**GTM parallel:** [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md)

### 2.1 Functionality Flow

#### A. Connect & Configure

```
Audit Results → "Connect with Adobe Launch"
    │
    ▼
Dialog: deployConnectDialogTitle("adobe_launch")
    → "Connect Adobe Launch for Auto Heal"
    │
    ▼
AutoTagConfigureForm (defaultDeployOption="adobe", connectOnly=true)
    │
    ├─ Step 1 — Credentials
    │     Client ID, Client Secret (Adobe IMS API key)
    │     POST /api/adobe/auth/token/dynamic → access token
    │
    ├─ Step 2 — Adobe Launch Configuration (`AdobeLaunchConfigureSection`)
    │     Property: create new OR select existing (Reactor list)
    │     Adobe Analytics: dev / staging / prod report suites
    │     Extensions: required list + live status from Reactor
    │     Environments: library URLs + embed script per stage
    │     Data elements & rules: preview from Define Goals
    │     POST /adobe/reactor/properties/{id}/launch-setup-summary
    │
    └─ POST /api/autotag → save AutotagConfigureDB
          isAdobeLaunchConfigurationSaved() → deployConfigured = true
```

#### B. Deploy (manual or via Auto-Heal)

```
POST /api/autotag/dynamic-implementations
    │
    ▼
Background: execute_autotag_implementation_with_db_update()
    │
    ▼
autotag_main.execute_implementation()
    │
    ├─ 1 auth          → Adobe IMS access token
    ├─ 2 property      → Create new OR use existing property_id from config
    ├─ 3 extensions    → Analytics, Client Data Layer, Common Plugins, Core
    ├─ 4 data_elements → From Define Goals eVar data_layer_path values
    ├─ 5 rules         → From Define Goals metric events + triggers
    ├─ 6 environments  → Dev / staging / prod + embed script URLs
    └─ 7 library_build → (Auto-Heal only) Build + publish staging library
    │
    ▼
GET /api/autotag/implementation-status/{implementation_id}
    (UI polls deploy progress)
```

### 2.2 Launch Entity Lifecycle

```mermaid
flowchart LR
  A[Define Goals<br/>metrics + eVars + datalayer_event_name] --> B[extract_data_elements]
  A --> C[extract_rules]
  B --> D[Reactor: Data Elements<br/>Client Data Layer extension]
  C --> E[Reactor: Rules<br/>events + Analytics actions]
  F[Extensions<br/>Analytics RSIDs] --> E
  D --> E
  E --> G[Library Build]
  G --> H[Publish to Environment]
  H --> I[Website loads new library]
```

### 2.3 Extensions Installed

| Extension | Purpose |
|-----------|---------|
| **Adobe Analytics** | AppMeasurement — sends `/b/ss/` beacons to configured report suites |
| **Adobe Client Data Layer** | Reads `data_layer_path` values for data elements |
| **Common Analytics Plugins** | Scroll reach and other Analytics plugins |
| **Core** | Built-in Launch core (always present on property) |

Extension package IDs and settings are applied in `autotag_main` and `autotag_routes.create_single_extension()`. Analytics extension settings include dev/staging/prod report suite IDs from saved configuration.

### 2.4 Data Elements

Data elements are extracted from **Define Goals** (`extract_data_elements()`):

- Source: each eVar's `data_layer_path` list under KPI dimensions.
- Delegate: Client Data Layer extension (`path` setting).
- Naming: `{counter}|{evar_scope}|{dimension_name}` (e.g. `01|Global|FormName`).

| Define Goals field | Launch data element |
|--------------------|---------------------|
| `dimension_name` | Display name / eVar mapping label |
| `evar_name` | Maps to Analytics eVar in rule actions |
| `data_layer_path` | Client Data Layer path (e.g. `form.name`, `search.keyword`) |
| `event_scope` from parent metric event | Scope segment in element name |

**Instance-agnostic rule:** Paths come from the **matched Define Goals metric** for the selected audit row — not from a single global path list.

### 2.5 Rules

Rules are extracted from **Define Goals** (`extract_rules()`):

| Define Goals field | Launch rule behavior |
|--------------------|----------------------|
| `datalayer_event_name` | Custom event / direct call key the rule listens for |
| `event_trigger_type` | `Pageload` → page load rule; others → link/custom event rule |
| `event_scope` | Scope segment in rule name |
| `metric_name` | Rule display name and link tracking name |
| Associated eVars | Analytics action variable mappings |

Naming: `{counter}|{event_scope}|{trigger_type}|Adobe Analytics|{metric_name}`

Rule components created per rule:

1. **Event** — page load, click, custom event (from `datalayer_event_name`).
2. **Condition** — optional scope checks.
3. **Action** — Adobe Analytics set variables + beacon.

### 2.6 Environments & Website Embed

After environments are created or reused, `generate_environment_details()` produces:

| Output | Use |
|--------|-----|
| `library_download_url` | Published script URL for each stage |
| `head_tag_scripts[stage]` | Ready-to-paste `<script>` for CMS |
| `script_sources` | Minified / full URLs from Reactor meta |

**Critical:** Deploying rules in Launch does **not** inject the script into the website. Developers must place the environment embed in the site template. Diagnostics `adobe_launch` scenario stays FAIL until the embed is live.

### 2.7 Configuration & Setup Details

#### Required saved fields (`isAdobeLaunchConfigurationSaved`)

| Field group | Fields |
|-------------|--------|
| IMS | `client_id`, `client_secret`, `organization_id`, `company_id` |
| Launch property | `property_id` or `property_name` / `selected_existing_property` |
| Analytics | `report_suite_dev`, `report_suite_staging`, `report_suite_prod` |

Stored in `AutotagConfigureDB.auto_tag_schema_details`.

#### Adobe IMS authentication

| Item | Value |
|------|-------|
| Token endpoint | `POST /api/adobe/auth/token/dynamic` |
| Credentials payload | `api_key`, `client_secret`, `ims`, `scopes` |
| Reactor headers | `Authorization: Bearer`, `X-Api-Key`, `X-Gw-Ims-Org-Id` |

Default scopes (from configure form):  
`AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles`

#### Define Goals prerequisite for deploy

Each deployable metric event needs:

- `datalayer_event_name` — event key the site pushes and the rule listens for.
- eVar `data_layer_path` entries — paths the data elements read.

Without these, `extract_rules()` produces rules with empty `event_key` and deploy cannot fire on user interactions.

### 2.8 Backend Processing

| Store | Contents |
|-------|----------|
| `AutotagConfigureDB.auto_tag_schema_details` | IMS creds, property ID, report suites |
| `AutotagConfigureDB.implementation_id` | e.g. `adobe_impl_{config_id}_{timestamp}` |
| `AutotagConfigureDB.implementation_results` | Step progress, `deploy_manifest`, environment scripts |
| `AutotagConfigureDB.implementation_logs` | Timestamped SUCCESS / INFO / WARNING / ERROR |
| `ProjectCompleteDetailsDB.project_data` | Define Goals that drive `extract_*` methods |

### 2.9 APIs and External Integrations

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/adobe/auth/token/dynamic` | POST | IMS access token |
| `/api/adobe/reactor/companies/{id}/properties/list` | GET | Property picker |
| `/api/adobe/companies/{id}/properties/dynamic` | POST | Create property |
| `/api/autotag` | POST | Save configuration |
| `/api/autotag/dynamic-implementations` | POST | Start Launch deploy |
| `/api/autotag/implementation-status/{id}` | GET | Poll progress |
| `/api/autotag/adobe/rollback` | POST | Rollback heal entities |

| External API | Base URL |
|--------------|----------|
| Adobe IMS | `ims-na1.adobelogin.com` |
| Adobe Reactor | `https://reactor.adobe.io` |

### 2.10 Real-Time Usage Examples — Integration

#### Example A — First-Time Adobe Connect from Audit Results

1. User sees FAIL rows; banner says "Connect Adobe Launch to enable Auto Heal."
2. Clicks **Connect with Adobe Launch** → dialog title matches Adobe (not GTM).
3. Enters Adobe IMS Client ID and Client Secret → authenticates.
4. Selects company, existing Launch property, enters three report suite IDs.
5. Saves → `deployConfigured = true` → Auto Heal enabled.

#### Example B — Deploy After Define Goals

Define Goals contains:

- Metric **Form Start** → `datalayer_event_name: "formStart"`, eVar path `form.name`
- Metric **CTA Click** → `datalayer_event_name: "ctaClick"`, eVar path `cta.label`

Deploy creates:

- Data element `01|Form|FormName` → path `form.name`
- Rule `01|Form|click|Adobe Analytics|Form Start` → listens for `formStart`
- Data element `02|Global|CTALabel` → path `cta.label`
- Rule `02|Global|click|Adobe Analytics|CTA Click` → listens for `ctaClick`
- Analytics extension with RSIDs per environment

User adds staging embed script to site template. On next page load, `_satellite` loads the new library.

#### Example C — Site Data Layer Push (developer action)

When the user focuses the second form on the page, front-end code pushes instance-specific context:

```javascript
adobeDataLayer.push({
  event: "formStart",
  form: {
    name: "mortgage-application",
    step: "1",
    index: 2
  }
});
```

Launch rule for **Form Start** reads `form.name` and `form.step` via data elements, then fires the Analytics beacon. Diagnostics re-audit validates `form_tracking_2_formStart` for that URL.

---

## Module 3 — Adobe Auto-Heal

**Purpose:** Close the loop from audit FAIL/WARN rows → scoped Launch deploy → verify → health score improvement.

**Detailed reference:** [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)

### 3.1 Functionality Flow

```mermaid
flowchart TB
  A[Audit Results: select FAIL/WARN rows] --> B[validateAdobeHealPrerequisites]
  B -->|blockers| C[AuditAdobeHealBlockersDialog]
  B -->|ok| D[Heal confirm dialog]
  D --> E[runAuditAutoHealDeploy]
  E --> F[saveProjectCompleteDetailsAction<br/>scoped goals]
  F --> G[POST /dynamic-implementations<br/>heal_context + existing property]
  G --> H[build_adobe_deploy_plan<br/>scope rules + elements]
  H --> I[execute_implementation<br/>Reactor upsert + library publish]
  I --> J[runAdobePostHealVerification<br/>re-audit row_keys]
  J --> K[persistAdobeHealVerification<br/>score delta + heal record]
```

### 3.2 Operations

| Operation | Description |
|-----------|-------------|
| **Prerequisite validation** | Four dynamic checks from audit rows + Define Goals (`audit-adobe-heal-validation.ts`) |
| **Goal scoping** | `scope_project_data_for_heal()` keeps only metrics matching selected `issue_types` / `scenario_ids` |
| **Deploy plan** | `build_adobe_deploy_plan()` — scoped data elements and rules |
| **Property reuse** | Auto-Heal uses connected `property_id` (does not create a new property) |
| **Library publish** | Build + publish staging library so rules go live |
| **Manifest tracking** | `adobe_deploy_manifest.py` records created rules/elements for rollback |
| **Post-heal verify** | `runAdobePostHealVerification()` re-audits healed URLs |
| **Score delta** | `audit-heal-score-delta.ts` compares before/after category scores |
| **Rollback** | `rollbackAdobeAutoHealDeploy()` removes manifest entities |

### 3.3 Prerequisite Checks (site vs Launch)

Before heal proceeds, the UI evaluates **per-URL** checks from live audit data:

| Check ID | Label | Fails when |
|----------|-------|------------|
| `launch_script_missing` | Adobe Launch script on website | `adobe_launch` scenario FAIL/WARN on healed URL |
| `data_layer_values_missing` | Required data layer values | Define Goals metrics lack `datalayer_event_name` or `data_layer_path` for selected issues |
| `form_button_data_missing` | Form / button data on website | Audit found no interactable forms or CTAs on page |
| `cms_code_changes_required` | CMS / application code changes | Any site-side check above failed |

**Instance-agnostic rule:** Messages include the **specific URLs and scenario evidence** from the audit — not a generic "fix your site" string.

### 3.4 Heal Plan (scoped, per selection)

`build_adobe_deploy_plan(project_data, heal_context)` inputs:

| Input | Source |
|-------|--------|
| `scenario_ids` | Selected audit rows |
| `row_keys` | Stable row identity for verify |
| `issue_types` | Form, Button/CTA, Scroll depth, etc. |
| `source_url` | Per-row URL from audit |
| `deploy_all_goals` | Optional full-catalog deploy flag |

Output drives **only** the data elements and rules needed for the selected scenarios. Form heal uses the audit row's **scenario identity** and matched Define Goals metric — scoped to that form instance and interaction phase, not all forms on the page.

### 3.5 Deploy Steps (Auto-Heal path)

| Step | Auto-Heal behavior |
|------|-------------------|
| auth | IMS token from saved config |
| property | **Use existing** connected property |
| extensions | Ensure Analytics, Client Data Layer, Plugins present |
| data_elements | Create scoped elements from heal plan |
| rules | Create scoped rules; skip global page rule if property already configured |
| environments | Reuse existing environments |
| library_build | Build + publish staging library |

### 3.6 Verification & Score

| Step | Module / file |
|------|---------------|
| Re-audit healed URLs | `audit-adobe-heal-verify.ts` |
| Patch audit view with after-status | `applyAdobeHealVerificationToAuditView()` |
| Persist verification record | `persistAdobeHealVerification()` → backend `/adobe/heal-verification` |
| Score delta banner | `audit-heal-score-delta.ts` |
| Heal record storage | `audit-heal-records.ts` (`adobe_heal_history`) |

Comparison per row:

| Before | After | Result |
|--------|-------|--------|
| FAIL | PASS | Verified |
| FAIL | FAIL | Fix failed — show new evidence |
| WARN | PASS | Verified |
| FAIL | WARN | Partial — site or data layer may still need updates |

### 3.7 Backend Handling

| File | Role |
|------|------|
| `adobe_heal_plan.py` | Scope goals; map scenarios → issue types; build plan |
| `adobe_deploy_manifest.py` | Track entities for rollback |
| `adobe_rollback_service.py` | Delete manifest rules/elements; rebuild library |
| `adobe_heal_history.py` | Persist heal history on config |
| `autotag_main.py` | Reactor create/update + library publish |
| `autotag_routes.py` | `/dynamic-implementations`, `/adobe/rollback`, `/adobe/heal-verification` |

### 3.8 Real-Time Usage Example — Auto-Heal

1. Audit on `https://shop.example.com/checkout` shows:
   - `button_click_tracking` → FAIL on "Complete Purchase" CTA
   - `form_tracking_1_formSubmit` → PASS
2. User connects Adobe Launch (Module 2).
3. User selects only `button_click_tracking` row → **Auto Heal Now**.
4. Validation passes: Launch script present; Define Goals has CTA metric with `datalayer_event_name: "ctaClick"`.
5. Deploy creates CTA rule + data elements only (not form rules).
6. Library published to staging; site already has staging embed.
7. Verify re-audits checkout URL → CTA scenario PASS.
8. UI shows **Healed ✓ Verified** and score delta for Interaction Tracking category.

---

## 6. Cross-Module End-to-End Journey

| Step | Module | User action | System outcome |
|------|--------|-------------|----------------|
| 1 | Diagnostics | Run Adobe Launch audit | Scenario rows with FAIL/WARN/PASS per URL and instance |
| 2 | Integration | Connect Adobe Launch (once per project) | IMS + property + report suites saved |
| 3 | Auto-Heal | Select specific FAIL rows → Auto Heal Now | Scoped plan → Reactor deploy → library publish |
| 4 | Integration | (site team) Ensure embed + data layer on page | Launch loads; events push instance context |
| 5 | Auto-Heal | Automatic verify | Re-audit selected `row_keys`; update heal record |
| 6 | Diagnostics | (optional) Full re-audit | Confirm health score improvement |
| 7 | Auto-Heal | Rollback (optional) | Remove manifest entities; heal cleared |

```mermaid
flowchart LR
  M1[Module 1<br/>Diagnostics] --> M2[Module 2<br/>Connect + Deploy]
  M2 --> M3[Module 3<br/>Auto-Heal]
  M3 --> M1
```

---

## 7. Instance-Agnostic Design Rules

These rules apply across all three modules. They replace hardcoded scenario names, single-form assumptions, and copy-paste data-layer snippets.

| Rule | Implementation |
|------|----------------|
| **Row identity** | Use `row_key` = `source_url` + `category` + `scenario_id` + `url_index` for selection, heal, verify, and rollback |
| **Form instances** | Each detected form produces independent scenario rows per interaction phase; heal targets only selected rows |
| **Metric binding** | Resolve Define Goals metrics via `findMatchingGoalMetric(row)` and `metricMatchesAuditIssueTypes()` — keyed on audit row category and issue type |
| **Data layer snippets** | Technical fix copy is generated per selected row from the matched metric's `datalayer_event_name` and `data_layer_path` list |
| **Deploy scope** | `build_adobe_deploy_plan()` filters `extract_rules` / `extract_data_elements` output by heal context — never deploy the full catalog when user selected one row |
| **Verify scope** | Re-audit only URLs and `scenario_ids` in the heal record |
| **No silent defaults** | Empty `datalayer_event_name` yields empty event key in rules (logged); deploy does not invent event names |
| **Site vs Launch** | Launch deploy fixes Reactor config; CMS embed and `dataLayer.push` remain site-team responsibilities when prerequisite checks fail |

---

## 8. Related Documentation

| Document | Content |
|----------|---------|
| [Adobe-Features-Overview.md](./Adobe-Features-Overview.md) | Module index and capability matrix |
| [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) | Module 1 deep dive |
| [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) | Module 3 deep dive |
| [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) | Launch-first roadmap and gaps |
| [GTM-Features-Overview.md](./GTM-Features-Overview.md) | GTM equivalent three-module set |
| [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md) | GTM connect + deploy parallel |

---

## Document Review Notes

| Area | Status | Notes |
|------|--------|-------|
| Website embed flow | Documented | Matches `generate_environment_details()` output |
| Connect UI routing | Documented | `defaultDeployOption="adobe"` from `deployOptionForAuditType()` |
| Reactor deploy pipeline | Documented | Matches `execute_implementation()` Launch branch |
| Instance-agnostic heal | Documented | Aligns with `adobe_heal_plan.py` + `audit-adobe-heal-validation.ts` |
| AEP Web SDK | Out of scope | Separate audit type (`aep_websdk`); not covered in this Launch guide |
| Regex / pattern parsing | Excluded | Per request — instance identity uses audit row fields and heal context keys |
