# Module 2: Adobe Auto-Heal

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

---

## 1. Overview and Purpose

**Adobe Auto-Heal** is the remediation loop that turns diagnostic FAIL/WARN rows into deployed Adobe tracking configuration (Launch rules, data elements, extensions — or AEP schemas/datasets for Web SDK).

### Current product state

| Area | Status |
|------|--------|
| **Diagnostics** | Production-ready ([Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md)) |
| **Adobe connection UI** | Available via `AutoTagConfigureForm` (`adobe` / `websdk` deploy options) |
| **Heal orchestration (frontend)** | `runAuditAutoHealDeploy()` supports Adobe Launch and AEP Web SDK |
| **Deploy engine (backend)** | `autotag_main.execute_implementation()` — full property/AEP flow |
| **Heal records + rollback UI** | **GTM only** today (`deployPlatform === "gtm"` gates) |
| **Scoped heal context** | **GTM only** (`heal_context` on trigger); Adobe deploys full XDR config |
| **Audit → Adobe entity mapping** | Shared goal mapping; no per-scenario deploy manifest |

**In practice:** Adobe supports **Diagnostics** end-to-end. Auto-Heal **code paths exist** but are not at GTM parity. The sections below document **what works today** and a **target design** to reach GTM-level Auto-Heal.

**Purpose (target):** From Audit Results, select failed scenarios → automatically create or update only the Launch rules / data elements (or AEP XDM fields) needed to fix those issues — without manual Reactor work.

---

## 2. End-to-End Functionality Flow

### 2A. Current flow (as implemented)

```
Audit Results UI
    │
    ├─ User selects FAIL/WARN rows
    ├─ deployPlatform = adobe_launch | aep_websdk (from audit type)
    │
    ▼
openHealConfirm() → pendingHeal { categories, issueTypes, rowKeys }
    │
    ├─ [Gate] isAdobeLaunchConfigurationSaved() | isAepWebSdkConfigurationSaved()
    │      No  → AutoTagConfigureForm (Connect Adobe Launch / AEP)
    │
    ▼
runAuditAutoHealDeploy()
    │
    ├─ 1. getGoalNamesFromAuditCategories(categories)
    ├─ 2. Load industry goals → KPIs → relationships
    ├─ 3. Filter metrics by issueTypes (metricMatchesAuditIssueTypes)
    ├─ 4. saveProjectCompleteDetailsAction() → ProjectCompleteDetailsDB
    ├─ 5. getAutotagByProject() → latest AutotagConfigureDB
    ├─ 6. updateConfigDirect() — sync credentials + XDR to config
    └─ 7. triggerDynamicImplementation()  → POST /dynamic-implementations
              │
              ▼
         execute_autotag_implementation_with_db_update()
              │
              ▼
         autotag_main.execute_implementation()
              ├── Adobe Launch: auth → property → extensions → data elements → rules → environments
              └── AEP Web SDK: auth → tenant → datatypes → field group → schema → dataset
    │
    ▼
GtmDeployProgressDialog (generic) polls GET /implementation-status/{id}
    │
    ▼
handleDeployComplete() — **skips heal records when deployPlatform ≠ gtm**
```

### 2B. Target flow (design — GTM parity)

```
Audit Results → runAuditAutoHealDeploy()
    │
    ▼
POST /api/autotag/adobe/trigger-implementation   (new dedicated endpoint)
    body: {
      config_id, project_id,
      issue_types, categories, deploy_all_goals, row_keys,
      audit_type: "launch" | "aep_websdk",
      scenario_ids: ["form_tracking_start", ...]   // NEW
    }
    │
    ▼
Background: execute_scoped_adobe_heal(implementation_id, config_id, heal_context)
    │
    ├─ Load ProjectCompleteDetails + existing property_id from config
    ├─ build_adobe_deploy_plan(heal_context) → rules/elements OR AEP modules only
    ├─ Upsert Reactor rules/DEs (Launch) OR patch AEP artifacts (Web SDK)
    ├─ Create library + build (Launch) OR validate dataset (AEP)
    ├─ Record adobe_deploy_manifest (created/updated entity IDs)
    └─ Publish / approve (environment-specific)
    │
    ▼
UI: saveHealRecordsForBatch() for Adobe + rollback via manifest
```

---

## 3. Operations and Execution Process

### 3.1 Shared heal selection (works today)

Same as GTM — from `audit-results-real.tsx`:

| Operation | Behavior |
|-----------|----------|
| Row eligibility | FAIL/WARN only (`isHealableAuditStatus`) |
| Category → goal | `AUDIT_CATEGORY_TO_GOAL_MAPPING` |
| Issue type → metrics | `AUDIT_ISSUE_TYPE_TO_METRIC_PATTERNS` |
| Bulk heal | Toolbar **Auto Heal Now** with `deployAllGoals: true` |

### 3.2 Adobe Launch deploy (backend — full deploy today)

`execute_implementation()` steps when **not** AEP Web SDK:

| Step | ID | Adobe API action |
|------|-----|----------------|
| 1 | `auth` | IMS JWT → access token |
| 2 | `property` | Create Launch property (`reactor.adobe.io`) |
| 3 | `extensions` | Analytics, Common Plugins, Client Data Layer |
| 4 | `data_elements` | From XDR dimensions / data layer paths |
| 5 | `rules` | From XDR metrics/events (pageload, click, custom) |
| 6 | `environments` | Dev / staging / prod embed codes |

Naming conventions (from `autotag_main.py`):

- Properties: `{auto-increment}|{domain}|{platform}`
- Rules: `{auto-increment}|{event_scope}|{event_trigger_type}|Adobe Analytics|{event_name}`
- Data elements: `{auto-increment}|{evar_scope}|{dimension_name}`

### 3.3 AEP Web SDK deploy (backend — full deploy today)

| Step | ID | AEP API action |
|------|-----|----------------|
| 1 | `auth` | IMS token |
| 2 | `tenant_id` | Schema registry tenant |
| 3 | `datatypes` | Form / search / webInteraction modules from goals |
| 4 | `fieldgroup` | Tenant field group |
| 5 | `schema` | Web Event Schema |
| 6 | `dataset` | Dataset bound to schema |

Module detection: `_detect_aep_modules_from_goals(config_data)` — form, search, webInteraction flags.

### 3.4 Gaps vs GTM Auto-Heal

| GTM capability | Adobe today |
|----------------|-------------|
| `heal_context` on trigger | Not passed |
| Deploy manifest for rollback | Not implemented |
| Per-row heal status in UI | Disabled (`handleDeployComplete` GTM-only) |
| Rollback API | None |
| Scoped deploy (only failed scenarios) | Full XDR deploy |
| Use existing property (no new property) | Partial — configure form can select existing property; dynamic path may create new config row |

---

## 4. Configuration and Setup Details

### Adobe Launch (`isAdobeLaunchConfigurationSaved`)

Required in `auto_tag_schema_details`:

| Field | Purpose |
|-------|---------|
| `client_id`, `client_secret` | Adobe IMS OAuth |
| `organization_id`, `company_id` | Reactor API headers |
| `property_id` or `property_name` | Target Launch property |
| `report_suite_dev`, `report_suite_staging`, `report_suite_prod` | Analytics extension RSIDs |

### AEP Web SDK (`isAepWebSdkConfigurationSaved`)

| Field | Purpose |
|-------|---------|
| `client_id`, `client_secret`, `organization_id`, `company_id` | IMS |
| `property_id` or `property_name` | Launch property hosting alloy |
| `x_sandbox_name` or `sandbox_name` | AEP sandbox |

### Define Goals prerequisite

Same as GTM — heal deploy reads `ProjectCompleteDetailsDB.project_data`:

- KPI metrics with events (`event_name`, `event_trigger_type`, `datalayer_path`)
- Dimensions with eVars / data layer paths
- For AEP: `aep_xdm_path` on events where applicable

### Connection UI

- `AutoTagConfigureForm` with `defaultDeployOption="adobe"` or `"websdk"`
- Opened from Audit Results **Connect Adobe Launch** / **Connect AEP Web SDK**
- Reconfigure when already connected (no GTM-style disconnect for Adobe)

---

## 5. Backend Processing and Data Handling

### Current data path

| Store | Role in heal |
|-------|--------------|
| `ProjectCompleteDetailsDB.project_data` | Scoped goals saved by heal |
| `AutotagConfigureDB` | Credentials, property, RSIDs, implementation progress |
| `implementation_results` / `implementation_logs` | Step progress (shared with GTM polling endpoint) |

### Dynamic implementation quirk

`POST /dynamic-implementations` creates a **new** `AutotagConfigureDB` row per call, while heal first uses `getAutotagByProject()` latest config. Target design should use **`POST /trigger-implementation`** with existing `config_id` + heal context (mirroring GTM).

### Target: Adobe deploy manifest (design)

```json
{
  "heal_context": {
    "issue_types": ["Form"],
    "categories": ["Form & Engagement Tracking Audit"],
    "scenario_ids": ["form_tracking_start"],
    "deploy_all_goals": false,
    "row_keys": ["..."]
  },
  "platform": "adobe_launch",
  "property_id": "PRxxx",
  "environment_id": "ENxxx",
  "created": {
    "rules": [{ "id": "RLxxx", "name": "...", "event_name": "formStart" }],
    "data_elements": [{ "id": "DExxx", "name": "...", "path": "form.name" }],
    "extensions": []
  },
  "updated": { "rules": [], "data_elements": [] },
  "library_build_id": "LBxxx",
  "rolled_back": false
}
```

---

## 6. APIs, Services, and Integrations

### Current APIs

| Endpoint | Used by heal? | Notes |
|----------|---------------|-------|
| `POST /api/autotag/configure` | Connect flow | Saves config |
| `POST /api/autotag/dynamic-implementations` | **Yes** (Adobe heal) | Creates new config + starts deploy |
| `POST /api/autotag/trigger-implementation` | Manual autotag | Uses existing config_id; no heal_context |
| `GET /api/autotag/implementation-status/{id}` | Progress polling | Shared |
| `POST /api/autotag/extensions/create-all` | Configure wizard | Extension setup |

### External integrations

| System | API base | Heal usage |
|--------|----------|------------|
| Adobe IMS | `ims-na1.adobelogin.com` | OAuth token |
| Adobe Launch / Reactor | `reactor.adobe.io` | Properties, extensions, rules, DEs, environments, libraries |
| AEP Schema Registry | Platform APIs | Datatypes, schemas, field groups |
| AEP Catalog | Platform APIs | Datasets |

### Key backend services

| Service | File |
|---------|------|
| Implementation orchestration | `backend/autotag_main.py` |
| Route layer | `backend/routers/autotag_routes.py` |
| Extension creation | `create_single_extension`, `EXTENSION_CONFIGS` |

---

## 7. Detection Logic → Remediation Mapping (Design)

This is the core of Adobe Auto-Heal: map **diagnostic scenario_id** + **issue types** to **concrete Launch/AEP artifacts**.

### 7.1 Adobe Launch mapping table

| scenario_id (Diagnostics) | Issue type | Root cause | Remediation (Launch) |
|---------------------------|------------|------------|----------------------|
| `adobe_launch` | Tag presence | No Launch snippet | **Cannot auto-fix on site** — requires CMS embed; heal can create property + environments and output embed code |
| `adobe_analytics_beacons` | Tag presence | No `/b/ss/` | Install Analytics extension + page load rule |
| `adobe_analytics_js` | Library validation | No `s` object | Analytics extension + library build |
| `rsid_detection` | Library validation | Missing RSID | Configure extension report suites from config |
| `pagename_detection` | Library validation | Missing pageName | Page Load rule: Set Variables — `pageName` from data layer or URL |
| `multiple_report_suite` | Tag firing | Multiple RSIDs | WARN-only heal — document; do not auto-change RSID without review |
| `multiple_server_calls` | Tag firing | Duplicate beacons | Add rule conditions / suppress duplicate pageload rules |
| `button_click_tracking` | Button / CTA | Missing click tracking | Create Click rule + AA Set Variables (eVars/events) from XDR |
| `form_tracking_*` | Form | Missing form events | Create rules: form start, submit, error from `form_tracking_engine` expected events |
| `scroll_depth_tracking` | Scroll depth | Missing scroll events | Plugin + scroll reach rules at 25/50/75/100% |
| `page404_error_tagging` | Error page | No 404 event | Custom pageload rule on 404 page pattern |

### 7.2 AEP Web SDK mapping table

| scenario_id | Remediation (AEP) |
|-------------|-------------------|
| `aep_alloy_launch` | Verify Launch rule loads alloy; output embed guidance if missing on site |
| `aep_config_id` | Validate datastream ID in alloy config extension |
| `aep_page_view` | `sendEvent` web.webpagedetails.pageViews on view |
| `aep_click_tracking_classified` | XDM `web.webInteraction` on click from data layer |
| `aep_form_start_tracking` | Form module datatype + `formStart` in XDM |
| `aep_internal_search_classified` | Search datatype fields + search event mapping |
| `aep_scroll_depth` | Scroll milestone events in XDM |
| `aep_duplicate_events` | Rule/event deduplication in Launch alloy config |
| `page404_error_tagging` | Custom 404 `sendEvent` with error page XDM |

### 7.3 Validation after heal (design)

| Step | Launch | AEP Web SDK |
|------|--------|-------------|
| 1. Library build | Reactor `libraries` + `build` API — fail fast on compiler errors | Schema validation API |
| 2. Staging publish | Deploy to staging environment | Sandbox dataset ingestion test (optional) |
| 3. Re-audit hook | Trigger targeted re-audit for `row_keys` URLs | Same |
| 4. Pass criteria | Previously FAIL scenarios → PASS | Same |

---

## 8. Target Implementation Design (Detailed)

### 8.1 New API: `POST /api/autotag/adobe/trigger-implementation`

Mirror `GtmTriggerImplementationRequest`:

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
```

Handler responsibilities:

1. Validate config + project match (same as GTM)
2. Set `implementation_id = f"adobe_impl_{config_id}_{timestamp}"`
3. Queue `execute_scoped_adobe_heal_with_db_update(..., heal_context)`
4. Log `ADOBE_HEAL_DEPLOY_START` with issue_types, categories, scenario_ids

### 8.2 Scoped deploy engine

```
execute_scoped_adobe_heal()
    │
    ├─ auth (IMS)
    ├─ resolve property_id from config (do NOT create new property on heal)
    ├─ ensure extensions installed (idempotent)
    ├─ plan = build_adobe_deploy_plan(project_data, heal_context)
    │       filter rules/elements by scenario_ids + issue_types
    ├─ for each planned data element: POST or PUT reactor API
    ├─ for each planned rule: POST or PUT reactor API
    ├─ create library + add resources + build
    ├─ publish to staging (or prod per config flag)
    ├─ manifest = record all created/updated IDs
    └─ save manifest to implementation_results + adobe_heal_history on schema
```

`build_adobe_deploy_plan()` should reuse:

- `autotag_service.extract_data_elements(xdr_config)`
- `autotag_service.extract_rules(xdr_config)`
- New filter: `filter_xdr_by_heal_context(plan, issue_types, scenario_ids)`

### 8.3 Frontend changes

| File | Change |
|------|--------|
| `audit-auto-heal-service.ts` | Call `/adobe/trigger-implementation` with `scenario_ids` derived from selected rows |
| `audit-results-real.tsx` | `handleDeployComplete` — save heal records for `adobe_launch` and `aep_websdk` |
| `audit-heal-status-cell.tsx` | Show healed/rolled back for Adobe |
| `audit-heal-records.ts` | No change (platform-agnostic storage) |
| New: `adobe-deploy-progress-dialog.tsx` | Optional rename; reuse polling |

### 8.4 Rollback (design)

`POST /api/autotag/adobe/rollback`

1. Load `adobe_deploy_manifest` by `implementation_id`
2. Delete created rules, data elements (reverse dependency order)
3. Build + publish library without deleted resources
4. Mark manifest `rolled_back: true`
5. Mirror `gtm_rollback_service.py` patterns (fresh DB session, retries)

**Limitation:** Cannot rollback Analytics extension RSID changes without snapshot — manifest should store prior extension settings when updating.

### 8.5 Scenario ID extraction (frontend)

Extend `openHealConfirm` to collect:

```typescript
scenario_ids: rowsForTypes
  .map((r) => r.scenario_id)
  .filter(Boolean)
```

Pass through `runAuditAutoHealDeploy` → backend heal_context.

---

## 9. Error Handling and Recovery

### Current

| Failure | Behavior |
|---------|----------|
| Adobe not connected | Error from `runAuditAutoHealDeploy` |
| No goals/metrics | Error before deploy |
| IMS auth failure | Step `auth` → ERROR in progress dialog |
| Reactor API 429/5xx | Step fails; `auto_tag_status = failed` |
| Partial rule creation | Today: entire implementation may fail mid-flow |

### Target

| Mechanism | Behavior |
|-----------|----------|
| Idempotent upsert | Match rules/DEs by naming convention before POST |
| Compiler errors | Surface Reactor build errors in `implementation_logs` |
| Heal without property | Block with message: connect property first |
| Rollback | Manifest-based delete + rebuild library |
| Re-audit verification | Optional auto-trigger audit for healed URLs |

---

## 10. Real-Time Usage Examples

### Example A — Diagnostics only (today — primary path)

1. User runs **Adobe Launch** audit → `form_tracking_start` **FAIL**
2. User reads recommendation in Audit Results
3. Manually updates Launch rules in Adobe UI
4. Re-runs audit → **PASS**

### Example B — Heal attempt (current partial path)

1. User connects Adobe Launch in Audit Results
2. Selects form FAIL row → **Auto Heal Now**
3. System saves scoped goals → `triggerDynamicImplementation`
4. Progress dialog shows: auth → property → extensions → rules…
5. **Gap:** row does not show "Healed"; no rollback; may create broad deploy beyond single issue

### Example C — Target scoped heal (design)

1. User selects `form_tracking_start` FAIL on `/apply`
2. Heal sends `scenario_ids: ["form_tracking_start"]`, `issue_types: ["Form"]`
3. Engine upserts only form start rule + related data elements on **existing** property
4. Library built and published to staging
5. UI marks row **Healed**; user re-audits → **PASS**
6. If wrong: **Rollback** removes manifest rules

### Example D — AEP Web SDK heal (design)

1. `aep_form_start_tracking` FAIL
2. Heal ensures form datatype + field group refs exist
3. Updates alloy Launch rules to send `formStart` XDM
4. Re-audit validates `/ee` payloads contain form fields

---

## 11. Logs, Monitoring, and Debugging

| Location | Current | Target |
|----------|---------|--------|
| `implementation_logs` | Adobe deploy steps | + per-rule create/PUT lines |
| Activity log | `ADOBE_DEPLOY_START`, `ADOBE_DEPLOY_COMPLETE` | + `ADOBE_HEAL_DEPLOY_START`, `ADOBE_ROLLBACK` |
| `autotag_main` logger | Extension/rule IDs | + manifest JSON |
| Reactor UI | Manual verification | Compare `AA\|*` naming (align with GTM `AA\|TRG\|` pattern) |

**Debug checklist (current):**

1. Confirm `isAdobeLaunchConfigurationSaved` passes
2. Check `dynamic-implementations` response for `implementation_id`
3. Poll `/implementation-status/{id}` — which step failed?
4. Verify IMS credentials not expired
5. Confirm report suites match site RSID expectations

---

## 12. Dependencies, Limitations, and Edge Cases

### Dependencies

- Adobe IMS technical account with Reactor + AEP permissions
- Existing Launch property (target heal) or permission to create (current full deploy)
- XDR Define Goals with event/dimension mappings
- Site must load Launch / alloy (heal cannot inject CMS snippets)

### Limitations

- **Diagnostics-only** is the supported production workflow today for issue discovery
- Full property deploy on heal is heavy — not suitable per-row quick fix
- No Adobe rollback in UI
- AEP heal requires sandbox permissions (`SMS-2010-403` avoided by current tenant_id flow)
- Multi-suite / duplicate beacon issues often need human judgment (WARN, not auto-fix)

### Edge cases

- Hybrid Launch + GTM site: heal one platform does not fix the other
- `deploy_all_goals: true` deploys entire goal catalog (same as GTM)
- Challenge pages during diagnostics do not imply heal will fix presence — embed still required
- Form heal when page has no forms: diagnostics omits form scenarios; heal should no-op with clear message

---

## 13. Implementation Roadmap (Suggested)

| Phase | Deliverable |
|-------|-------------|
| **P0** | `POST /adobe/trigger-implementation` + heal_context; use existing `config_id` |
| **P1** | `build_adobe_deploy_plan` — filter rules/DEs by scenario_ids |
| **P2** | Heal records + status cell for Adobe in Audit Results |
| **P3** | `adobe_deploy_manifest` + rollback API |
| **P4** | Post-heal re-audit trigger for selected URLs |
| **P5** | AEP scoped module deploy (datatype/schema delta only) |

Use [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md) and [Auto-Heal.md](./Auto-Heal.md) (GTM) as the reference patterns for manifest, rollback, and progress persistence.
