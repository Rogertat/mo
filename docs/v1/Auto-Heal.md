# Module 3: Auto-Heal

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Parent:** [GTM-Features-Overview.md](./GTM-Features-Overview.md)

---

## 1. Overview and Purpose

**Auto-Heal** closes the loop from **audit findings → business goals → automated GTM deployment**. When audit scenarios fail, the user selects issues and the system:

1. Maps audit categories to industry goals
2. Filters KPIs/metrics by issue type
3. Saves scoped goal configuration to the project
4. Triggers GTM deploy for the relevant tracking

**Purpose:** Fix tracking gaps without manual GTM rule building — "Fix Now" from audit results.

Auto-Heal also supports **Adobe Launch** and **AEP Web SDK** (`audit-auto-heal-service.ts`). This document focuses on the **GTM path**.

---

## 2. End-to-End Functionality Flow

```
Audit Results UI (audit-results-real.tsx)
    │
    ├─ collectHealableIssueEntries()  → FAIL/WARN rows only
    ├─ User selects rows → "Auto Heal Now" or per-row "Fix Now"
    │
    ▼
openHealConfirm()
    → pendingHeal { categories, issueTypes, rowKeys, deployAllGoals? }
    │
    ├─ [Gate] isGtmConfigurationSaved() ?
    │      No  → Connect GTM dialog (see Google-GTM-Integration-Deployment.md)
    │      Yes → proceed
    │
    ▼
runAuditAutoHealDeploy(projectId, categories, issueTypes, "gtm")
    │
    ├─ 1. getGoalNamesFromAuditCategories(categories)
    ├─ 2. Load industry goals → KPI categories → KPIs → relationships
    ├─ 3. Filter metrics by issueTypes (unless deployAllGoals)
    ├─ 4. saveProjectCompleteDetailsAction() → ProjectCompleteDetailsDB
    ├─ 5. getAutotagByProject() → latest AutotagConfigureDB
    └─ 6. POST /gtm/trigger-implementation
              body: { config_id, project_id, issue_types, categories,
                      deploy_all_goals, row_keys }
    │
    ▼
GtmDeployProgressDialog polls GET /implementation-status/{id} every 3s
    │
    ▼
onComplete → saveHealRecordsForBatch() → localStorage audit_heal_records_{projectId}
```

### Alternative Path: Define Goals UI

From Audit Results, users can also navigate to **Define Goals** with query params:

- `autoSelect=true`
- `auditCategories=Form & Engagement Tracking Audit,...`
- `healAll=true` (optional — select all industry goals)

See `frontend/app/xdr/goals/[id]/page.tsx`.

---

## 3. Operations and Execution Process

| Operation | Behavior |
|-----------|----------|
| **Row selection** | Only FAIL/WARN rows; respects Johari filter |
| **Issue type extraction** | Derived from scenario title/category (Form, Button/CTA, Scroll depth, etc.) |
| **Category → goal mapping** | `AUDIT_CATEGORY_TO_GOAL_MAPPING` in `audit-to-goal-mapping.ts` |
| **Metric filtering** | `metricMatchesAuditIssueTypes()` when not `deployAllGoals` |
| **Bulk heal** | Toolbar selects all healable rows; `deployAllGoals: true` deploys full goal catalog |
| **Heal records** | Per-row history in `localStorage`: healed / rolled back, actor, timestamp |
| **Rollback** | GTM-only: `rollbackGtmAutoHealDeploy()` → deletes manifest entities |

### Category → Goal Mapping

| Audit category | Maps to goal |
|----------------|--------------|
| Form & Engagement Tracking Audit | Maximize form/conversion completion |
| Form Tracking (legacy) | Same |
| Interaction Tracking Audit | Increase CTA engagement |
| Button Click Tracking (legacy) | Same |
| Internal Search Audit | Internal search effectiveness |
| Error Detection, Library Validation, Analysis | Form/conversion goal (fallback) |
| Tag Presence Audit, Tracking Stability Audit | CTA engagement goal |

### Issue Type → Metric Patterns

| Issue type | Metric name patterns matched |
|------------|------------------------------|
| Button / CTA | internal campaign click, internal campaign |
| Form | form start, form submit, form complete, form abandon, … |
| Scroll depth | scroll depth, scroll |
| Internal search | search with result, search without result, … |
| Error page | error page, 404, page not found |
| Tag presence | tag presence, presence |
| Library validation | library validation, library |
| Tracking stability | tracking stability, stability |
| Tag firing behavior | tag firing, duplicate, firing behavior |

When `deployAllGoals: true`, `issueTypes` is passed as empty array and all metrics for mapped goals deploy.

---

## 4. Configuration and Setup Details

### Prerequisites

| Prerequisite | Check |
|--------------|-------|
| Project has `project_industry_id` | Required for KPI/goal lookup |
| GTM connected | `isGtmConfigurationSaved()` |
| Industry goals exist for mapped categories | `getGoalNamesFromAuditCategories()` |
| Events have `datalayer_event_name` | Required for GTM tag creation |
| Dimension paths on eVars | Required for GA4 event parameters |

### Connect GTM from Audit Results

- `handleConnectDeploy()` opens `AutoTagConfigureForm` with `defaultDeployOption="gtm"`
- OAuth return URL stored so user returns to audit page after Google consent
- `deployConfigured` state gates the Auto Heal button

### Heal Context (passed to backend)

```json
{
  "issue_types": ["Form"],
  "categories": ["Form & Engagement Tracking Audit"],
  "deploy_all_goals": false,
  "row_keys": [
    "https://example.com/contact::Form & Engagement Tracking Audit::gtm_form_start::0"
  ]
}
```

Stored in deploy manifest under `heal_context` for rollback scoping.

### Heal Records Storage

- **Key:** `audit_heal_records_{projectId}` in browser `localStorage`
- **Not server-synced** — per browser/device only
- **Shape:** `AuditHealRecord` with `implementationId`, `configId`, `history[]`, `rolledBack`

---

## 5. Backend Processing and Data Handling

| Step | Handler |
|------|---------|
| Save scoped goals | Frontend `saveProjectCompleteDetailsAction` → `ProjectCompleteDetailsDB` |
| Resolve config | Latest `AutotagConfigureDB` for project |
| Queue deploy | `trigger_gtm_implementation` → `BackgroundTasks.add_task(_execute_gtm_implementation_with_db_update, ..., heal_context)` |
| Build events | `build_gtm_event_definitions_from_project_data(project_data)` |
| Track entities | `new_deploy_manifest()` + `record_created/updated()` per GTM entity |
| Heal history | `append_gtm_heal_history()` in `auto_tag_schema_details` JSON |
| Activity log | `GTM_DEPLOY_START`, `GTM_ROLLBACK` with issue_types and categories |

### Rollback Flow

From `backend/services/gtm_rollback_service.py`:

1. Load manifest for `implementation_id`
2. `filter_manifest_for_rollback()` — scope by event names; optionally include base googtag
3. Delete tags → triggers → variables in GTM workspace (2.1s pacing between deletes)
4. Publish new container version
5. Mark manifest `rolled_back: true`; update heal history
6. `persist_rollback_state()` with DB retry on transient errors

### Frontend After Deploy Complete

`handleDeployComplete()` in `audit-results-real.tsx`:

1. `saveHealRecordsForBatch()` writes localStorage records
2. Clears row selections
3. Updates heal status cells in the results table

---

## 6. APIs, Services, and Integrations

| Layer | API / Service |
|-------|---------------|
| Frontend orchestration | `runAuditAutoHealDeploy()` in `audit-auto-heal-service.ts` |
| Goal/KPI | `KpiApi`, `getKpiRelationships`, `saveProjectCompleteDetailsAction` |
| Autotag config | `getAutotagByProject()` |
| GTM deploy trigger | `POST /api/autotag/gtm/trigger-implementation` |
| Progress polling | `getImplementationStatus()` every 3s |
| Rollback | `rollbackGtmAutoHealDeploy()` → `POST /api/autotag/gtm/rollback` |
| Status UI | `audit-heal-status-cell.tsx` |

### Cross-Module Integration

```
GTM Analytics Audit (Module 1)  →  categories, issueTypes
XDR Goals API                   →  project_data in ProjectCompleteDetailsDB
GTM Deploy (Module 2)           →  live tags in GTM container
```

### Non-GTM Deploy Paths

When `deployPlatform` is `adobe_launch` or `aep_websdk`:

1. Same goal/KPI resolution and save
2. `updateConfigDirect()` + `triggerDynamicImplementation()` instead of GTM trigger
3. No GTM rollback in current UI

---

## 7. Error Handling and Recovery

| Failure | Handling |
|---------|----------|
| No industry on project | Error: "Project industry is required to auto-select goals for Auto Heal." |
| No mapped goals | Error: "No goals mapped for the selected audit categories." |
| No matching metrics for issue types | Error lists issue types |
| GTM not connected | Error: "GTM configuration not found. Connect GTM before Auto Heal." |
| Deploy failure | Progress dialog shows ERROR log; step marked `error` |
| Rollback partial failure | Returns deleted entities + errors list; may still publish version |
| DB save after rollback | `GtmRollbackDbSaveError` — GTM rolled back but app state save failed |

### Rollback Scope

| Mode | What gets deleted |
|------|-------------------|
| Default | Event-specific tags, triggers, variables from manifest `created` |
| `include_base=true` | Also removes base `googtag` and All Pages trigger |
| `deploy_all_goals` heal | Rollback auto-sets `include_base=true` |

---

## 8. Real-Time Usage Examples

### Example A — Single Form Issue

1. GTM audit **FAIL**: `gtm_form_start` on `/contact-us`
2. User clicks **Fix Now** on that row
3. Confirm dialog: issue type **Form**, category **Form & Engagement Tracking Audit**
4. `runAuditAutoHealDeploy` maps to conversion goal, filters form metrics only
5. Saves goal config → triggers GTM deploy
6. Progress dialog: 8 steps → completed
7. Row shows **Healed** with timestamp; localStorage record saved

### Example B — Bulk Heal Across URLs

1. User selects 5 FAIL rows (forms + CTAs) across 3 URLs
2. Clicks toolbar **Auto Heal Now** with `deployAllGoals: true`
3. All mapped goals deploy (not filtered by single issue type)
4. One `implementation_id` covers the batch
5. All selected rows marked healed on success

### Example C — Blocked Heal (GTM Not Connected)

1. User selects FAIL row, clicks Auto Heal
2. Error: *"GTM configuration not found. Connect GTM before Auto Heal."*
3. User connects GTM (Module 2), retries heal

### Example D — Full Verify Loop

1. **Audit** → `gtm_form_start` FAIL
2. **Auto-Heal** → deploys `form_start` tag + publishes GTM
3. Site team ensures `dataLayer.push({ event: 'form_start', form: { name: '...' } })`
4. **Re-run audit** → `gtm_form_start` PASS

### Example E — Rollback

1. User clicks rollback on healed row in status cell
2. `rollbackGtmAutoHealDeploy(projectId, configId, implementationId)`
3. Backend deletes manifest entities, publishes container
4. `recordHealRollback()` clears active heal; **Auto Heal Now** shown again on row

---

## 9. Logs, Monitoring, and Debugging

| Location | What to check |
|----------|---------------|
| Browser console | `runAuditAutoHealDeploy` errors (goal/metric mapping) |
| `GtmDeployProgressDialog` | Step list + ERROR messages |
| `implementation_logs` in DB | Full deploy trace |
| `deploy_manifest` in results | Which entities were created |
| `audit_heal_records_{projectId}` | localStorage heal history |
| `gtm_heal_history` in schema | Server-side heal audit trail |
| Activity log | `GTM_DEPLOY_START`, `GTM_ROLLBACK` with issue_types/categories |

### Debug Checklist (Heal "Does Nothing" on Site)

1. Was container version **published**? (step 8 must complete)
2. Do site `dataLayer` pushes use the **same event names** as Define Goals?
3. Was the correct **measurement ID** configured?
4. For scoped heal — were metrics filtered out by `issueTypes`?
5. Is GTM snippet actually on the page? (Auto-Heal does not inject it)

---

## 10. Dependencies, Limitations, and Edge Cases

### Dependencies

- [GTM Analytics Audit](./GTM-Analytics-Audit.md) for issue discovery
- [Google GTM Integration & Deployment](./Google-GTM-Integration-Deployment.md) for remediation
- XDR/KPI database (industry goals, metrics, events, data layer paths)
- User authentication for deploy/rollback endpoints

### Limitations

- Auto-Heal **deploys GTM tags**; it does not inject GTM snippet into website CMS
- GTM rollback is **GTM-only** in current UI (`deployPlatform !== "gtm"` skips rollback)
- Heal records are **browser localStorage** — not synced across devices/users
- `deployAllGoals: true` deploys full goal catalog, not just the failed scenario's single event

### Edge Cases

- User heals without Define Goals events → backend error "No deployable GTM events found"
- Re-heal same row after rollback → new `implementation_id`, history appended
- OAuth interrupted mid-connect → session resume via `peekGtmOAuthResumeStep2()`
- Adobe/AEP audit types use `triggerDynamicImplementation()` — same Auto-Heal UI, different backend
- Admin actor display normalized to "Admin User" in heal history (`audit-heal-records.ts`)
