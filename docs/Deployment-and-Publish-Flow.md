# Deployment & Publish Flow — DEV, STAG, PROD

**Version:** 1.0.0  
**Date:** 2026-06-18  
**Scope:** Application hosting tiers and tag-platform publish flows (Adobe Launch, Google GTM)

---

## How to read this document

This product has **two independent deployment layers**. They use similar words (dev / staging / production) but operate on different systems:

| Layer | What moves | DEV | STAG | PROD |
|-------|------------|-----|------|------|
| **A — Application hosting** | The XDR web app (frontend + FastAPI backend) | `development` | `test` | `production` |
| **B — Tag platform publish** | Analytics tags into Adobe Launch or GTM | Adobe `development` | Adobe `staging` | Adobe `production` / GTM **live** |

There is **no in-repository CI/CD pipeline** (no GitHub Actions, Azure DevOps, Jenkins, Terraform, or Docker Compose definitions). Application promotion across hosting tiers is handled **outside this repo** via environment variables, container runtime config, and external deploy processes.

---

## Design principles (all modules)

These principles apply across every deploy/publish path documented here:

| Principle | Meaning |
|-----------|---------|
| **Instance-agnostic** | The same code path serves every customer. Scope comes from `scenario_id`, `row_keys`, `heal_rows`, Define Goals metrics, and live Reactor/GTM API responses — not from domain names, industry labels, or per-site pattern rules. |
| **Structured identity** | Audit scenarios are keyed by `scenario_id`, `category`, `scenario_title`, and `source_url` from the audit engine. Form scenarios use structured IDs (`form_tracking_{index}_{phase}`) resolved via prefix/split logic in `adobe_heal_scenario_registry.py`. |
| **Metric contract matching** | Deployable artifacts are derived from Define Goals events that expose `datalayer_event_name` and dimension `data_layer_path` / `datalayer_path`. Matching uses interaction type + scenario registry + metric spec keys. |
| **Explicit environment selection** | Adobe Launch publish target (`development`, `staging`, `production`) is chosen by the operator in the heal UI or passed in the API request. The backend normalizes via `normalize_launch_publish_environment()` — only the three canonical stage names are accepted. |
| **No silent scope substitution** | If prerequisites, scoped goals, property configuration, or Reactor publish steps cannot complete, the flow **stops with an explicit error**. The product does not substitute generic rules, alternate properties, or full-catalog deploy when scoped deploy was requested. |
| **Manifest-tracked side effects** | Every entity created or updated during heal is recorded in `deploy_manifest` for rollback and auditability. |

---

## Module index

| # | Module | Primary responsibility |
|---|--------|------------------------|
| **0** | [Application Hosting & Environment Configuration](#module-0-application-hosting--environment-configuration) | Where the XDR app runs; API URL resolution; backend DB profile |
| **1** | [Adobe Launch — Full Auto-Tag Deploy](#module-1-adobe-launch--full-auto-tag-deploy) | Greenfield Launch property setup from Define Goals (no library publish) |
| **2** | [Adobe Launch — Auto-Heal Deploy & Library Publish](#module-2-adobe-launch--auto-heal-deploy--library-publish) | Scoped heal on connected property + publish to dev/staging/production |
| **3** | [Google GTM — Deploy & Publish](#module-3-google-gtm--deploy--publish) | OAuth connect, entity upsert, publish container version to live |
| **4** | [Rollback — Adobe & GTM](#module-4-rollback--adobe--gtm) | Manifest-driven entity deletion + republish |
| **5** | [Deploy Progress, Status & Dashboard](#module-5-deploy-progress-status--dashboard) | Polling, resume, completion gates, dashboard counts |
| **6** | [Post-Heal Verification](#module-6-post-heal-verification) | Re-audit, score delta, runtime proof |

```mermaid
flowchart TB
  subgraph hosting [Layer A — App Hosting]
    M0[Module 0<br/>Environment Config]
  end
  subgraph tags [Layer B — Tag Publish]
    M1[Module 1<br/>Adobe Full Deploy]
    M2[Module 2<br/>Adobe Heal + Publish]
    M3[Module 3<br/>GTM Deploy + Publish]
    M4[Module 4<br/>Rollback]
    M5[Module 5<br/>Progress & Status]
    M6[Module 6<br/>Verification]
  end
  M0 --> M1
  M0 --> M2
  M0 --> M3
  M2 --> M6
  M3 --> M6
  M2 --> M4
  M3 --> M4
  M1 --> M5
  M2 --> M5
  M3 --> M5
```

---

# Module 0: Application Hosting & Environment Configuration

## 0.1 Purpose

Configure which backend API the frontend calls and how the FastAPI service connects to its database, based on the **application hosting tier** (local, development, test, production).

This module does **not** publish tags. It only routes UI traffic to the correct API instance.

## 0.2 Functionality flow

```mermaid
flowchart LR
  Browser[Browser loads SPA] --> Detect[detectEnvironment]
  Detect --> Runtime{window.__ENV__.API_URL?}
  Runtime -->|yes| Normalize[normalizeApiBaseUrl]
  Runtime -->|no| Vite{VITE_API_URL?}
  Vite -->|yes| Normalize
  Vite -->|no| Hostname[Hostname / VITE_APP_ENVIRONMENT]
  Hostname --> Config[ENVIRONMENT_CONFIGS tier]
  Normalize --> API[FastAPI /api/*]
  Config --> API
```

### API URL resolution priority

1. `window.__ENV__.API_URL` — injected at container start from `frontend/public/env.template.js` via `frontend/docker-entrypoint.sh`
2. `VITE_API_URL` — build-time or local dev override
3. `VITE_APP_ENVIRONMENT` — explicit tier name (`local`, `development`, `test`, `production`)
4. Hostname heuristics in `detectEnvironment()` (`frontend/lib/api-config.ts`)

### Application tier mapping

| Tier key | Typical frontend host | API base (default) | Backend `ENVIRONMENT` |
|----------|----------------------|--------------------|-----------------------|
| `local` | `localhost` / `127.0.0.1` | `http://localhost:8000/api` | `development` |
| `development` | hosts containing `tagkpidev`, `devxelera`, `dev-xelera` | `https://tagkpidev-api.xerago.com/api` | `development` |
| `test` (STAG) | hosts containing `tagkpitest`, `testxelera`, `test-xelera` | `https://tagkpitest-api.xerago.com/api` | `test` |
| `production` | hosts containing `xelera` (excluding dev/test substrings) | `https://xelera-api.xerago.com/api` | `production` |

> **Naming note:** The application middle tier is called **`test`**, not `staging`. Adobe Launch uses **`staging`** for its middle publish stage. These are different systems.

## 0.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Local dev start** | Developer | `npm run dev` (root `package.json`) or `start-servers.ps1` — backend port 8000, frontend port 3000 |
| **Backend profile selection** | Ops / `start_backend.py` | `--env development\|test\|production` sets `USE_SQLITE`, `DEBUG`, `LOG_LEVEL` |
| **Container frontend deploy** | Ops | Static build + nginx; `docker-entrypoint.sh` writes `env.js` from `API_URL` / `VITE_API_URL` |
| **Connectivity smoke test** | QA | `test-environments.js` probes `/health`, `/api/validation/status`, `/docs` per tier |

## 0.4 Configurations

### Frontend runtime (`frontend/docker-entrypoint.sh`)

| Variable | Purpose |
|----------|---------|
| `API_URL` | Primary runtime API base (highest priority for `env.js`) |
| `VITE_API_URL` | Used when `API_URL` is unset |
| `.env` in container web root | Loaded key-by-key; does not override existing process env |

### Backend (`env.example`, `backend/scripts/start_backend.py`)

| Profile | `USE_SQLITE` | `DEBUG` | Database |
|---------|--------------|---------|----------|
| `development` | `true` | `true` | SQLite |
| `test` | `true` | `false` | SQLite |
| `production` | `false` | `false` | MySQL (`DATABASE_URL`, pool settings) |

Additional production requirements: `SECRET_KEY`, `JWT_SECRET_KEY`, `CORS_ORIGINS` aligned with deployed frontend origins.

### Autotag API base

`API_CONFIG.AUTOTAG_API_BASE` resolves to `{pythonRoot}/api/autotag` so autotag routes always hit the Python service directly, even when `BASE_URL` points at a gateway that does not forward newer paths.

## 0.5 Backend handling

- `backend/scripts/start_backend.py` — environment detection and uvicorn launch
- `backend/database.py` — connection pool sizing when `ENVIRONMENT=production`
- `frontend/lib/api-config.ts` — all client-side URL resolution

## 0.6 Real-time usage example

**Scenario:** Developer runs locally; QA validates the test tier.

1. Developer opens `http://localhost:3000` → `detectEnvironment()` returns `local` → API calls go to `http://localhost:8000/api`.
2. QA opens `https://tagkpitest.xerago.com` → tier `test` → API calls go to `https://tagkpitest-api.xerago.com/api`.
3. Container deploy sets `API_URL=https://tagkpidev-api.xerago.com/api` → `env.js` overrides hostname detection regardless of build-time values.

---

# Module 1: Adobe Launch — Full Auto-Tag Deploy

## 1.1 Purpose

Create or configure an Adobe Launch property, extensions, data elements, rules, and environments from **Define Goals** on a new or existing project. This is the **greenfield** path from the Auto-Tag Configure form.

**Important:** Full deploy **does not publish a Launch library**. Steps 0–5 complete in Reactor; there is no `library_build` step unless `heal_context` is present (`is_heal_deploy`).

## 1.2 Functionality flow

```mermaid
flowchart TB
  Form[AutoTagConfigureForm] --> Update[updateConfigDirect]
  Update --> Trigger[POST /dynamic-implementations]
  Trigger --> BG[Background: execute_autotag_implementation_with_db_update]
  BG --> Exec[execute_implementation steps 0–5]
  Exec --> Done[auto_tag_status = completed]
  Form --> Nav[Navigate /deploy/process/:projectId]
  Nav --> Poll[Poll implementation-status]
```

### Step sequence (full deploy, 6 steps)

| Step | ID | Action |
|------|-----|--------|
| 0 | `authenticate` | IMS token exchange |
| 1 | `create_property` | Create or resolve Launch property |
| 2 | `create_extensions` | Install required extensions |
| 3 | `create_data_elements` | Data elements from Define Goals |
| 4 | `create_rules` | Rules from Define Goals metrics/events |
| 5 | `create_environments` | Development, staging, production environments + head tag scripts |

No step 6 (`library_build`) runs on this path.

## 1.3 Operations

| Operation | Endpoint | Description |
|-----------|----------|-------------|
| **Save config** | `POST /api/autotag/update-config-direct` | Persist credentials + schema |
| **Trigger deploy** | `POST /api/autotag/dynamic-implementations` | Queue background implementation |
| **Alternate trigger** | `POST /api/autotag/trigger-implementation` | Trigger by `config_id` + `project_id` |
| **Poll status** | `GET /api/autotag/implementation-status/{id}` | Step progress (~3s interval in UI) |
| **Resume active** | `GET /api/autotag/active-implementations` | Find in-flight deploys |

## 1.4 Configurations

| Field | Storage | Required |
|-------|---------|----------|
| IMS credentials (`client_id`, `client_secret`, `api_key`, `ims_org`, `company_id`) | `autotag_configure.auto_tag_schema_details` | Yes |
| Report suite IDs | `report_suite_dev`, `report_suite_staging`, `report_suite_prod` | Yes for Analytics path |
| Define Goals | `project_complete_details.project_data` | Yes |
| Embed environment preference | `auto_tag_schema_details` (for script display) | Optional at configure time |

Report suite fields map to Adobe Launch environment stages:

| Launch stage | Config field |
|--------------|--------------|
| Development | `report_suite_dev` |
| Staging | `report_suite_staging` |
| Production | `report_suite_prod` |

## 1.5 Backend handling

| File | Role |
|------|------|
| `backend/routers/autotag_routes.py` | `POST /dynamic-implementations` (~line 1805) |
| `backend/autotag_main.py` | `execute_implementation()` — steps 0–5 |
| `backend/routers/autotag_routes.py` | `execute_autotag_implementation_with_db_update()` — DB status updates, activity log `ADOBE_DEPLOY_COMPLETE` |

### Database state (`autotag_configure`)

| Column | Values during deploy |
|--------|---------------------|
| `auto_tag_status` | `pending` → `implementing` → `completed` / `failed` |
| `implementation_id` | e.g. `dynamic_impl_{config_id}_{uuid}` |
| `implementation_results` | JSON: steps, current_step, status |
| `environment_details` | Head tag scripts per Launch environment |
| `head_tag_scripts` | Embed snippets for dev/staging/prod |

## 1.6 Real-time usage example

**Scenario:** New web project with Adobe Analytics, full catalog deploy.

1. User completes Define Goals → opens Auto-Tag Configure → enters IMS credentials and three report suite IDs.
2. Clicks deploy → frontend calls `triggerDynamicImplementation()` with `report_suite_dev`, `report_suite_staging`, `report_suite_prod`.
3. Backend returns `implementation_id` → UI navigates to `/deploy/process/{projectId}?implementationId=...`.
4. Poll shows steps 0–5 completing; on success `environment_details` contains embed scripts for each Launch environment.
5. Operator copies the **development** embed script to a dev site, **staging** to pre-prod, **production** to live — manually, outside this app. No library is auto-published.

---

# Module 2: Adobe Launch — Auto-Heal Deploy & Library Publish

## 2.1 Purpose

Fix selected audit FAIL/WARN rows on an **already-connected** Launch property, then **build and publish** a Launch library to `development`, `staging`, or `production`.

This is the only path that executes `publish_launch_library()` (step 6: `library_build`).

## 2.2 Functionality flow

```mermaid
flowchart TB
  Audit[Audit Results — select FAIL/WARN rows] --> Validate[validateAdobeHealPrerequisites]
  Validate -->|blockers| Block[AuditAdobeHealBlockersDialog]
  Validate -->|ok| Confirm[Heal confirm + publish environment selector]
  Confirm --> Heal[runAuditAutoHealDeploy]
  Heal --> API[POST /adobe/trigger-implementation]
  API --> BG[execute_autotag_implementation_with_db_update]
  BG --> Steps[execute_implementation steps 0–5 + 6]
  Steps --> Publish[publish_launch_library target_environment]
  Publish --> History[append_adobe_heal_history]
  History --> Poll[GtmDeployProgressDialog]
  Poll --> Verify[Optional: heal-verification / runtime-proof]
```

### Adobe Reactor publish sequence by target

Defined in `backend/autotag_main.py` → `publish_launch_library()`:

| Target (`publish_environment`) | Reactor operations | Artifact URL from |
|-------------------------------|-------------------|-------------------|
| `development` | Release prerequisite envs → create library → assign resources → **dev build** | Development build |
| `staging` | Above + **submit** → **staging build** | Staging build |
| `production` | Above + **approve** → **production build** | Production build |

Prerequisite stages are computed by `launch_publish_prerequisite_stages()` in `backend/services/adobe_launch_integrity.py`:

| Target | Environments that must exist with hosts |
|--------|----------------------------------------|
| `development` | `development` |
| `staging` | `development`, `staging` |
| `production` | `development`, `staging`, `production` |

Readiness is validated by `validate_launch_publish_readiness()` before any Reactor publish call. Missing environments or unassigned hosts produce an explicit 400 error — the flow does not proceed.

### Heal deploy steps (7 total)

| Step | ID | Action |
|------|-----|--------|
| 0–4 | Same as Module 1 | Auth, reuse property, extensions, data elements, rules (scoped) |
| 5 | `create_environments` | List existing environments (create only if absent) |
| 6 | `library_build` | `publish_launch_library(target_environment=...)` |

## 2.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Prerequisite validation** | Frontend | Four dynamic checks from live audit + Define Goals (`audit-adobe-heal-validation.ts`) |
| **Publish environment selection** | Operator | Dropdown: Development / Staging / Production (`ADOBE_LAUNCH_EMBED_ENVIRONMENTS`) |
| **Trigger heal** | Backend | `POST /api/autotag/adobe/trigger-implementation` |
| **Pre-flight checks** | Backend | Property access, publish readiness, RSID validation when Analytics rules in scope |
| **Scoped plan** | Backend | `build_adobe_deploy_plan()` limits rules/DEs to selected scenarios |
| **Publish** | Backend | `publish_launch_library()` with manifest-scoped resources |
| **Heal history** | Backend | `append_adobe_heal_history()` in `auto_tag_schema_details` JSON |
| **Preview (dry run)** | Backend | `POST /adobe/heal/send-beacon-preview` — no Adobe API calls |
| **Rollback** | Backend | `POST /adobe/rollback` — see Module 4 |

## 2.4 Configurations

### Publish environment sources

| Source | Default | Normalization |
|--------|---------|---------------|
| UI heal dialog (`audit-results-real.tsx`) | Operator selects; initial state `production` | Passed as `publishEnvironment` |
| API `AdobeTriggerImplementationRequest` | `publish_environment: "staging"` | `normalize_launch_publish_environment()` |
| `audit-auto-heal-service.ts` | Sends `options.publishEnvironment` or `"production"` | Backend normalizes to canonical stage |

Canonical values: `development`, `staging`, `production` (`LAUNCH_PUBLISH_STAGES`).

### Required configuration for Analytics heal

| Check | Enforced by |
|-------|-------------|
| All three RSIDs present when Analytics rules in scope | `validate_report_suites_required_for_analytics_heal()` |
| RSIDs match Launch Analytics extension accounts | `validate_configured_report_suites_on_launch_property()` |
| Launch environments exist with hosts | `validate_launch_publish_readiness()` |

### `heal_context` payload (instance-agnostic scope)

```json
{
  "issue_types": ["Form", "Button / CTA"],
  "categories": ["Form Tracking"],
  "scenario_ids": ["form_tracking_1_formStart"],
  "deploy_all_goals": false,
  "row_keys": ["https://customer.example/apply::Form Tracking::form_tracking_1_formStart::0"],
  "heal_rows": [
    {
      "scenario_id": "form_tracking_1_formStart",
      "category": "Form Tracking",
      "scenario_title": "Form start not tracked"
    }
  ],
  "publish_environment": "staging",
  "auto_verify": true
}
```

All selection fields come from the operator's audit row selection and live project payload — not from hardcoded site lists.

## 2.5 Backend handling

| File | Role |
|------|------|
| `backend/routers/autotag_routes.py` | `POST /adobe/trigger-implementation` (~line 5480) |
| `backend/services/adobe_heal_plan.py` | `build_adobe_deploy_plan()`, scoped goals |
| `backend/services/adobe_deploy_manifest.py` | Entity manifest for rollback |
| `backend/services/adobe_launch_integrity.py` | Stage normalization, RSID gates, prerequisite stages |
| `backend/autotag_main.py` | `publish_launch_library()`, `execute_implementation()` heal branch |
| `backend/services/adobe_heal_history.py` | Persist heal runs in schema JSON |

### Skip publish when no changes

If `publish_launch_library()` resolves zero publishable resources, it returns:

```json
{
  "skipped": true,
  "reason": "no_publishable_changes",
  "environment": "staging"
}
```

Step 6 still completes; operator sees an informational message rather than a failed build.

## 2.6 Real-time usage examples

### Example A — Publish to staging (pre-prod site)

1. Audit finds form tracking FAIL on `https://bank.example/apply`.
2. Operator selects the row → prerequisites pass → chooses **Staging** in publish environment dropdown.
3. `POST /adobe/trigger-implementation` with `publish_environment: "staging"`.
4. Backend scopes rules to `form_tracking_1_formStart` via `scenario_ids`.
5. Steps 0–5 upsert scoped data elements and rules on the connected property.
6. Step 6 runs dev build → submit → staging build; `library_url` points to staging artifact.
7. Operator updates the site's staging embed script (already pointing at staging environment) — beacon fires on next page load.

### Example B — Publish to production (live site)

1. Same heal selection; operator chooses **Production**.
2. Backend validates all three Launch environments have hosts (`validate_launch_publish_readiness` for `production`).
3. Step 6 runs full chain: dev build → submit → staging build → **approve** → production build.
4. `library_url` is the production artifact URL.
5. Live site using the production embed receives the updated library after Akamai/SFTP propagation.

### Example C — Development-only validation

1. Operator chooses **Development** for fastest iteration.
2. Only the development environment build runs; no submit/approve steps.
3. Dev embed script on a local/staging URL loads the new library for QA before promoting via a later heal to staging or production.

---

# Module 3: Google GTM — Deploy & Publish

## 3.1 Purpose

Connect to Google Tag Manager via OAuth, upsert variables/triggers/tags from Define Goals, and **publish a container version to live**.

GTM does **not** have Adobe-style dev/staging/production library stages in this product. Environment selection is:

| Dimension | Values |
|-----------|--------|
| Deploy topology | `gtm_deploy_type: "client"` (8 steps) or `"server"` (9 steps) |
| Publish target | Container **live** environment (single publish) |

## 3.2 Functionality flow

### A. Connect & configure

```mermaid
flowchart LR
  Form[AutoTagConfigureForm] --> OAuth[POST /gtm/oauth/start]
  OAuth --> Callback[/auto-tag/gtm-oauth-callback]
  Callback --> Exchange[POST /gtm/oauth/exchange]
  Exchange --> List[POST /gtm/list-accounts, /list-containers, /list-clients]
  List --> Configure[POST /gtm/configure]
```

### B. Deploy & publish

```mermaid
flowchart TB
  Trigger[POST /gtm/trigger-implementation] --> BG[_execute_gtm_implementation_with_db_update]
  BG --> Client[Client: 8 steps] 
  BG --> Server[Server: 9 steps]
  Client --> Publish[create_version → publish_version]
  Server --> Publish
  Publish --> Live[GTM container live]
```

### Client deploy steps (8)

| Step | ID | Action |
|------|-----|--------|
| 1 | `validate_auth` | OAuth refresh → access token |
| 2 | `verify_workspace` | Validate or create workspace |
| 3 | `create_variable` | Data layer variables (`AA\|DLV\|{project_key}\|{path}`) |
| 4 | `create_trigger` | Custom event triggers + All Pages pageview |
| 5 | `create_base_googtag` | Base Google Tag on All Pages |
| 6 | `create_tag` | GA4 event tags (`AA\|TAG\|{project_key}\|{event}\|GA4`) |
| 7 | `create_version` | Container version |
| 8 | `publish_version` | Publish to **live** |

### Server deploy steps (9)

Adds server container config, server client, built-in variables, custom trigger, and `sgtmgaaw` tag before version/publish.

Event definitions for client deploy come from `build_gtm_event_definitions_from_project_data()` — events must have `datalayer_event_name` and dimensions with `data_layer_path`. Empty catalog raises an explicit error; no generic tag substitution.

## 3.3 Operations

| Operation | Endpoint |
|-----------|----------|
| OAuth start | `POST /api/autotag/gtm/oauth/start` |
| OAuth exchange | `POST /api/autotag/gtm/oauth/exchange` |
| List accounts/containers/clients | `POST /api/autotag/gtm/list-*` |
| Save configuration | `POST /api/autotag/gtm/configure` |
| Disconnect | `DELETE /api/autotag/gtm/disconnect/{project_id}` |
| Trigger deploy | `POST /api/autotag/gtm/trigger-implementation` |
| Rollback | `POST /api/autotag/gtm/rollback` |

OAuth scopes include `tagmanager.publish`.

## 3.4 Configurations

| Field | Client | Server |
|-------|--------|--------|
| `gtm_client_id`, `gtm_client_secret`, `gtm_refresh_token` | ✓ | ✓ |
| `gtm_account_id`, `gtm_container_id`, `gtm_workspace_id` | ✓ | ✓ |
| `gtm_measurement_id` | ✓ | ✓ |
| `gtm_deploy_type` | `"client"` | `"server"` |
| `gtm_web_container_public_id` | — | ✓ |
| `gtm_server_tagging_url` | — | Optional |

## 3.5 Backend handling

| File | Role |
|------|------|
| `backend/routers/autotag_routes.py` | GTM routes, `_execute_gtm_implementation_with_db_update()` |
| `backend/services/gtm_deploy_catalog.py` | Event definitions from Define Goals |
| `backend/services/gtm_workspace_utils.py` | Workspace resolve/create, publish, post-publish workspace ID |
| `backend/services/gtm_deploy_manifest.py` | Rollback manifest |

After publish, workspace ID may rotate; `finalize_deploy_workspace_after_publish` persists the new editable workspace.

## 3.6 Real-time usage example

**Scenario:** Client-side GTM heal after audit FAIL on `purchase` event.

1. Project has GTM OAuth connected and `gtm_deploy_type: "client"`.
2. Audit heal triggers `POST /gtm/trigger-implementation` with scoped `heal_context` (issue types, scenario IDs).
3. Backend builds event list from Define Goals for `purchase` only.
4. Steps 3–6 upsert `AA|DLV|...`, `AA|TRG|...`, `AA|TAG|...` entities (PUT if name exists, POST if new).
5. Step 8 publishes container version → **live** GTM container serves updated tags immediately.
6. `GtmDeployProgressDialog` polls until `isImplementationDeployComplete()` returns true.

---

# Module 4: Rollback — Adobe & GTM

## 4.1 Purpose

Reverse a heal deploy by deleting manifest-tracked entities and republishing the tag platform so the live/staging/dev library reflects the removal.

## 4.2 Functionality flow

### Adobe rollback

```mermaid
flowchart LR
  UI[Rollback confirm] --> API[POST /adobe/rollback]
  API --> Manifest[Load deploy_manifest from heal history]
  Manifest --> Publish[publish_launch_rollback to same publish_environment]
  Publish --> Delete[Delete manifest rules + data elements]
  Delete --> Mark[mark_adobe_manifest_rolled_back]
```

### GTM rollback

```mermaid
flowchart LR
  UI[Rollback confirm] --> API[POST /gtm/rollback]
  API --> Delete[Delete manifest tags/triggers/variables]
  Delete --> Version[create_version → publish_version]
```

## 4.3 Operations

| Platform | Endpoint | Key behavior |
|----------|----------|--------------|
| Adobe | `POST /api/autotag/adobe/rollback` | Republish to **same** `publish_environment` stored in heal context |
| GTM | `POST /api/autotag/gtm/rollback` | Delete scoped entities → publish live |

Activity log actions: `ADOBE_ROLLBACK`, `GTM_ROLLBACK`.

## 4.4 Configurations

Rollback requires the original `implementation_id` and manifest stored in `auto_tag_schema_details` → `adobe_heal_history` / `gtm_heal_history`.

## 4.5 Backend handling

| File | Role |
|------|------|
| `backend/services/adobe_rollback_service.py` | `execute_adobe_rollback()` |
| `backend/services/gtm_rollback_service.py` | `execute_gtm_rollback()` |
| `frontend/components/gtm-rollback-progress-dialog.tsx` | Progress UI |

## 4.6 Real-time usage example

Operator rolls back a staging heal that added a form tracking rule:

1. Confirms rollback in audit UI for the healed scenario.
2. `POST /adobe/rollback` with `implementation_id` from heal history.
3. Backend reads `publish_environment: "staging"` from stored heal context.
4. Creates rollback library, deletes manifest entities, publishes to staging.
5. Staging embed no longer includes the healed rule after build completes.

---

# Module 5: Deploy Progress, Status & Dashboard

## 5.1 Purpose

Surface in-flight and completed deploy state to the UI and dashboard without requiring WebSockets.

## 5.2 Functionality flow

```mermaid
sequenceDiagram
  participant UI as Frontend
  participant API as GET /implementation-status/{id}
  participant DB as autotag_configure
  loop Every ~3 seconds
    UI->>API: Poll status
    API->>DB: Read implementation_results
    API-->>UI: steps[], status, implementation_finalized
  end
  UI->>UI: isImplementationDeployComplete()
```

## 5.3 Operations

| Operation | Endpoint / file | Description |
|-----------|-----------------|-------------|
| Poll status | `GET /api/autotag/implementation-status/{id}` | Current step, logs, results |
| Extended poll | `POST /api/autotag/poll-implementation-status/{id}` | Script metadata |
| Completion check | `frontend/lib/implementation-deploy-status.ts` | All steps `completed`, `implementation_finalized === true`, no `running`/`pending`/`error` |
| Process page | `frontend/app/auto-tag/process/[id]/page.tsx` | Step viewer at `/deploy/process/:id` |
| Progress dialog | `frontend/components/gtm-deploy-progress-dialog.tsx` | Shared Adobe + GTM heal progress |
| Active implementations | `GET /api/autotag/active-implementations` | Resume interrupted deploys |
| Dashboard count | `GET /api/dashboard/deploy-status/configurations` | Count of `auto_tag_status = "completed"` with active goals |

## 5.4 Configurations

Polling interval is ~3 seconds in `GtmDeployProgressDialog` (frontend convention, not server-pushed).

## 5.5 Backend handling

State machine centralized in `autotag_configure`:

| Field | Content |
|-------|---------|
| `implementation_results` | JSON: `status`, `current_step`, `total_steps`, `steps[]`, `implementation_finalized` |
| `implementation_logs` | Timestamped log lines |
| `auto_tag_status` | Top-level: `implementing`, `completed`, `failed` |
| `deployment_status`, `library_id`, `build_id` | Populated after library publish (heal path) |

## 5.6 Real-time usage example

User triggers GTM deploy and closes the browser tab:

1. On return, `GET /active-implementations` finds `status: "running"`.
2. UI reopens `GtmDeployProgressDialog` with the same `implementation_id`.
3. Polling resumes until `isImplementationDeployComplete()` is true or a step reports `error`.

---

# Module 6: Post-Heal Verification

## 6.1 Purpose

Confirm that a heal deploy improved audit outcomes and that runtime beacons/data layer behave as expected.

## 6.2 Functionality flow

```mermaid
flowchart LR
  HealComplete[Heal deploy completed] --> AutoVerify{auto_verify?}
  AutoVerify -->|yes| ReAudit[Re-run audit on healed URLs]
  ReAudit --> Persist[POST /adobe/heal-verification]
  HealComplete --> Proof[POST /adobe/heal/runtime-proof]
  Proof --> DL[Data layer + /b/ss/ collection]
```

## 6.3 Operations

| Operation | Endpoint | Description |
|-----------|----------|-------------|
| Auto verification | Triggered when `auto_verify: true` in heal request | Frontend re-audits and computes score delta |
| Persist verification | `POST /api/autotag/adobe/heal-verification` | Stores before/after scores, row results |
| Runtime proof | `POST /api/autotag/adobe/heal/runtime-proof` | Browser proof for data layer + Analytics beacon |
| Beacon preview | `POST /api/autotag/adobe/heal/send-beacon-preview` | Dry-run component chain (no Adobe API) |

## 6.4 Configurations

`AdobeHealRuntimeProofRequest.library_build_skipped` — when step 6 returned `skipped: true`, proof adjusts expectations accordingly.

## 6.5 Backend handling

| File | Role |
|------|------|
| `frontend/lib/audit-auto-heal-service.ts` | `runAdobePostHealVerification()` |
| `frontend/lib/audit-adobe-heal-proof.ts` | Runtime proof client |
| `backend/routers/autotag_routes.py` | Verification and proof endpoints |

Activity log: `ADOBE_HEAL_VERIFY`.

## 6.6 Real-time usage example

After production heal with `auto_verify: true`:

1. Deploy dialog closes on completion.
2. Frontend re-runs audit on healed URL only.
3. Score improves from 62 → 78 → banner shows "+16".
4. `POST /adobe/heal-verification` persists delta linked to `implementation_id`.
5. Optional runtime proof confirms `form_start` in `dataLayer` and `/b/ss/` request with expected eVars.

---

# Cross-module reference

## API endpoint index (deploy / publish)

All autotag routes under `/api/autotag` unless noted.

| Method | Path | Module |
|--------|------|--------|
| POST | `/dynamic-implementations` | 1 — Adobe full deploy |
| POST | `/trigger-implementation` | 1 — Adobe full deploy (alt) |
| POST | `/adobe/trigger-implementation` | 2 — Adobe heal + publish |
| POST | `/adobe/heal/send-beacon-preview` | 2 — Heal preview |
| POST | `/adobe/heal/runtime-proof` | 6 — Runtime proof |
| POST | `/adobe/heal-verification` | 6 — Verification persist |
| POST | `/adobe/rollback` | 4 — Adobe rollback |
| POST | `/gtm/configure` | 3 — GTM setup |
| POST | `/gtm/trigger-implementation` | 3 — GTM deploy + publish |
| POST | `/gtm/rollback` | 4 — GTM rollback |
| GET | `/implementation-status/{id}` | 5 — Poll status |
| GET | `/active-implementations` | 5 — Resume |
| GET | `/api/dashboard/deploy-status/configurations` | 5 — Dashboard |

## Database tables

| Table | Deploy-related usage |
|-------|---------------------|
| `autotag_configure` | Primary state: `implementation_id`, `implementation_results`, `auto_tag_status`, `environment_details`, `library_id`, `build_id`, `head_tag_scripts` |
| `project_complete_details` | Define Goals source (`project_data.goals`) |
| `activity_logs` | `category: "deploy"` — `GTM_DEPLOY_START`, `ADOBE_HEAL_START`, `ADOBE_HEAL_COMPLETE`, `ADOBE_ROLLBACK`, `GTM_ROLLBACK` |
| Schema JSON in `autotag_configure` | `adobe_heal_history`, `gtm_heal_history`, `deploy_manifest` |

## Environment naming cheat sheet

| Concept | DEV | STAG | PROD |
|---------|-----|------|------|
| XDR app hosting tier | `development` | `test` | `production` |
| Adobe Launch publish stage | `development` | `staging` | `production` |
| Adobe report suite config key | `report_suite_dev` | `report_suite_staging` | `report_suite_prod` |
| GTM publish target | — | — | **live** (single) |

## Related documentation

| Document | Focus |
|----------|-------|
| [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) | Deep dive on heal modules 1–3 |
| [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md) | GTM OAuth, steps, entity naming |
| [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) | Auto-Heal product overview |
| [Auto-Heal.md](./Auto-Heal.md) | Cross-platform heal concepts |

## Test & validation scripts

| Script | Purpose |
|--------|---------|
| `backend/scripts/test_launch_publish_flow_curl.py` | Launch library publish curl test |
| `backend/scripts/test_launch_environment_release_curl.py` | Environment release validation |
| `backend/scripts/run_publish_e2e_test.py` | End-to-end publish smoke |
| `backend/scripts/test_adobe_heal_trigger_curl.py` | Heal trigger API test |
| `test-environments.js` | App tier connectivity probe |

---

## Document review notes

This document was generated from a full codebase review (2026-06-18). Key findings validated:

1. **Two layers** — App hosting (`development` / `test` / `production`) is separate from Adobe Launch publish stages (`development` / `staging` / `production`).
2. **Full Adobe deploy does not publish libraries** — Only the heal path (`heal_context` set) runs `library_build` / `publish_launch_library()`.
3. **GTM publishes to live only** — No dev/stag/prod library chain; `gtm_deploy_type` splits client vs server topology.
4. **No in-repo CI/CD** — Application promotion is external; runtime config (`api-config.ts`, `docker-entrypoint.sh`, `env.example`) defines tier behavior.
5. **Instance-agnostic scope** — All deploy/heal selection uses structured audit IDs and Define Goals contracts; no per-customer pattern rules are part of the publish pipeline.
6. **Explicit errors over silent substitution** — Missing RSIDs, environments, hosts, or scoped goals stop the flow with actionable messages from `adobe_launch_integrity.py` and heal validation modules.
