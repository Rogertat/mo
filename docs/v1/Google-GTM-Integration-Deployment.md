# Module 2: Google GTM Integration & Deployment

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Parent:** [GTM-Features-Overview.md](./GTM-Features-Overview.md)

---

## 1. Overview and Purpose

This module connects the application to **Google Tag Manager via OAuth**, saves project-level GTM configuration, and **deploys tags programmatically** using the GTM API v2.

It supports:

- **Client-side GTM** (`gtm_deploy_type: "client"`) — full goal-driven deploy (variables, triggers, GA4 tags)
- **Server-side GTM** (`gtm_deploy_type: "server"`) — server container, client, built-ins, single GA4 tag

**Purpose:** Turn XDR Define Goals data layer specs into live GTM container entities and publish a version.

---

## 2. End-to-End Functionality Flow

### A. Connect & Configure

```
AutoTagConfigureForm (defaultDeployOption = "gtm")
    │
    ├─ POST /api/autotag/gtm/oauth/start
    │      → Google consent URL
    │
    ├─ Redirect → /auto-tag/gtm-oauth-callback
    │
    ├─ POST /api/autotag/gtm/oauth/exchange
    │      → refresh_token + access_token
    │
    ├─ POST /gtm/list-accounts
    ├─ POST /gtm/list-containers  (usageContext: web | server)
    ├─ POST /gtm/list-clients     (server only)
    │
    └─ POST /gtm/configure
           → validate OAuth, resolve container/workspace, probe GTM API
           → save AutotagConfigureDB
```

### B. Deploy

```
POST /gtm/trigger-implementation
    │
    ▼
Background: _execute_gtm_implementation_with_db_update()
    │
    ├─ Client (8 steps):
    │     auth → workspace → DLV variables → custom event triggers
    │     → base googtag (All Pages) → GA4 event tags (gaawe)
    │     → create version → publish
    │
    └─ Server (9 steps):
          auth → workspace → server container config → server client
          → built-in vars → custom trigger → sgtmgaaw tag
          → create version → publish
    │
    ▼
GET /implementation-status/{implementation_id}  (UI polls every 3s)
```

### Entity Naming Convention

| Entity | Pattern | Example |
|--------|---------|---------|
| Data layer variable | `AA\|DLV\|{project_key}\|{path}` | `AA\|DLV\|proj1\|form.name` |
| Trigger | `AA\|TRG\|{project_key}\|{event}` | `AA\|TRG\|proj1\|form_start` |
| GA4 event tag | `AA\|TAG\|{project_key}\|{event}\|GA4` | `AA\|TAG\|proj1\|form_start\|GA4` |
| Base Google Tag | `AA\|TAG\|{project_key}\|google_tag_ga4` | All Pages `googtag` |

**Event source:** `build_gtm_event_definitions_from_project_data()` reads `ProjectCompleteDetailsDB.project_data.goals` → events with `datalayer_event_name` + dimension `data_layer_path`.

---

## 3. Operations and Execution Process

| Operation | Description |
|-----------|-------------|
| **OAuth start/exchange** | Short-lived server session (30 min TTL); returns offline refresh token |
| **List accounts/containers** | Populates UI pickers; containers filtered by web vs server |
| **Configure** | Validates creds, resolves or creates container/workspace, saves config |
| **Trigger implementation** | Queues background deploy; returns `implementation_id` |
| **Upsert entities** | Lists existing GTM entities by name; PUT if exists, POST if new |
| **Workspace recovery** | If workspace was published/deleted, auto-resolves or creates new one |
| **Publish** | Creates container version and publishes; saves post-publish workspace ID |
| **Rollback** | Deletes manifest-tracked entities and publishes again |

### Client Deploy Steps (8)

| Step | ID | Action |
|------|-----|--------|
| 1 | `validate_auth` | OAuth refresh token → access token |
| 2 | `verify_workspace` | Validate or create GTM workspace |
| 3 | `create_variable` | Data layer variables (`type: v`) |
| 4 | `create_trigger` | Custom event triggers + All Pages pageview |
| 5 | `create_base_googtag` | Base Google Tag (`type: googtag`) on All Pages |
| 6 | `create_tag` | GA4 event tags (`type: gaawe`) |
| 7 | `create_version` | Container version |
| 8 | `publish_version` | Publish to live |

### Server Deploy Steps (9)

| Step | ID | Action |
|------|-----|--------|
| 1–2 | auth, workspace | Same as client |
| 3 | `configure_server_container` | Verify container + `taggingServerUrls` |
| 4 | `ensure_server_client` | Create/update `gtm_client` |
| 5 | `create_builtin_variable` | Client Name, Visitor Region |
| 6 | `create_custom_trigger` | Server custom trigger |
| 7 | `create_server_ga4_tag` | Single `sgtmgaaw` tag |
| 8–9 | version, publish | Same as client |

**Rate limiting:** GTM API calls use retry on 429 and ~2.1s pacing between mutations (`_gtm_request_with_retry`).

---

## 4. Configuration and Setup Details

### Required Schema Fields (`GtmSchemaDetails`)

| Field | Client | Server | Description |
|-------|--------|--------|-------------|
| `gtm_client_id` | ✓ | ✓ | Google Cloud OAuth client ID |
| `gtm_client_secret` | ✓ | ✓ | OAuth client secret |
| `gtm_refresh_token` | ✓ | ✓ | Offline access token |
| `gtm_account_id` | ✓ | ✓ | GTM account |
| `gtm_container_id` or `gtm_container_name` | ✓ | ✓ | Target container |
| `gtm_workspace_id` or `gtm_workspace_name` | ✓ | ✓ | Editable workspace |
| `gtm_measurement_id` | ✓ | ✓ | GA4 ID (`G-XXXXX`) |
| `gtm_deploy_type` | `"client"` | `"server"` | Deploy mode |
| `gtm_web_container_public_id` | — | ✓ | Web container `GTM-XXXXX` |
| `gtm_server_tagging_url` | — | Optional | Tagging server URL |

### OAuth Scopes

```
https://www.googleapis.com/auth/tagmanager.edit.containerversions
https://www.googleapis.com/auth/tagmanager.edit.containers
https://www.googleapis.com/auth/tagmanager.publish
```

### Frontend Session / Resume Keys

From `frontend/lib/audit-gtm-connection.ts`:

| Key | Purpose |
|-----|---------|
| `gtm_oauth_pending_result` | OAuth result after redirect |
| `GTM_OAUTH_RESUME_STEP2_KEY` | Resume configuration step after OAuth |
| `GTM_OAUTH_RETURN_AUDIT_URL_KEY` | Return to Audit Results after connect |
| `openGtmConnect` URL param | Reopen connect dialog after OAuth |

**Saved config check** (`isGtmConfigurationSaved`): requires client ID, refresh token, measurement ID, container, and workspace.

### Define Goals Prerequisite (Client Deploy)

Each deployable event needs:

- `datalayer_event_name` on the metric event
- Dimension eVars with `data_layer_path` (e.g. `form.name`)

Path normalization in `gtm_deploy_catalog.py` maps legacy paths (e.g. `searches.*` → `search.keyword`).

---

## 5. Backend Processing and Data Handling

### Database Tables

| Store | Contents |
|-------|----------|
| `AutotagConfigureDB.auto_tag_schema_details` | OAuth creds, GTM IDs, deploy type, `gtm_heal_history` |
| `AutotagConfigureDB.implementation_id` | e.g. `gtm_impl_{config_id}_{timestamp}` |
| `AutotagConfigureDB.implementation_results` | JSON: status, steps, progress, `deploy_manifest`, results |
| `AutotagConfigureDB.implementation_logs` | Timestamped SUCCESS/INFO/WARNING/ERROR log lines |
| `AutotagConfigureDB.auto_tag_status` | `implementing` / `completed` / `failed` |
| `ProjectCompleteDetailsDB.project_data` | Goals/KPIs/events that drive tag definitions |

### Deploy Manifest

From `backend/services/gtm_deploy_manifest.py`:

```json
{
  "heal_context": {
    "issue_types": ["Form"],
    "categories": ["Form & Engagement Tracking Audit"],
    "deploy_all_goals": false,
    "row_keys": ["..."]
  },
  "event_names": ["form_start"],
  "created": { "tags": [], "triggers": [], "variables": [] },
  "updated": { "tags": [], "triggers": [], "variables": [] },
  "rolled_back": false,
  "healed_by_email": "user@example.com"
}
```

### Progress Persistence

`_save_gtm_progress()` commits after each step so `GET /implementation-status/{id}` reflects live state.

---

## 6. APIs, Services, and Integrations

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/autotag/gtm/oauth/start` | POST | OAuth consent URL |
| `/api/autotag/gtm/oauth/exchange` | POST | Code → tokens |
| `/api/autotag/gtm/list-accounts` | POST | Account picker |
| `/api/autotag/gtm/list-containers` | POST | Container picker |
| `/api/autotag/gtm/list-clients` | POST | Server clients |
| `/api/autotag/gtm/configure` | POST | Save + connectivity probe |
| `/api/autotag/gtm/trigger-implementation` | POST | Start deploy |
| `/api/autotag/gtm/rollback` | POST | Undo deploy |
| `/api/autotag/implementation-status/{id}` | GET | Poll progress |

### External Integrations

- **Google OAuth2** — `https://oauth2.googleapis.com/token`
- **GTM API v2** — `https://tagmanager.googleapis.com/tagmanager/v2/`

### Supporting Services

| Service | Role |
|---------|------|
| `gtm_deploy_catalog.py` | Build event definitions from XDR project data |
| `gtm_workspace_utils.py` | Workspace resolve/create/publish |
| `gtm_rollback_service.py` | Delete manifest entities and republish |
| `gtm_deploy_manifest.py` | Entity tracking for rollback |

---

## 7. Error Handling and Recovery

| Mechanism | Behavior |
|-----------|----------|
| **Rate limiting** | `_gtm_request_with_retry()` — 429 retry with backoff, 2.1s pacing |
| **Workspace recovery** | Published/deleted workspace → `resolve_or_create_deploy_workspace()` |
| **Post-publish workspace** | New default workspace ID saved to config for next deploy |
| **Compiler errors** | WARNING logged on `compilerError=true`; publish attempted anyway |
| **Rollback** | `execute_gtm_rollback()` deletes manifest entities, publishes new version |
| **DB persist retries** | Rollback uses fresh session + 3 retries for transient MySQL errors |

Failed deploy: step marked `error`, `auto_tag_status = "failed"`, error in `implementation_results.error`.

---

## 8. Real-Time Usage Examples

### Example A — First-Time GTM Connect from Audit Results

1. User sees FAIL rows but Auto-Heal is disabled
2. Clicks **Connect GTM** → `AutoTagConfigureForm` opens
3. Enters Google OAuth client ID/secret → Google redirect → refresh token returned
4. Selects account, web container, workspace, enters `G-ABC123`
5. `POST /gtm/configure` succeeds → `deployConfigured = true`
6. Auto-Heal button becomes active

### Example B — Client Deploy After Define Goals

1. Define Goals has event `form_start`, dimension path `form.name`
2. User triggers deploy (manual or via Auto-Heal)
3. Engine creates:
   - Variable: `AA|DLV|...|form.name`
   - Trigger: custom event `form_start`
   - Tag: `gaawe` with `formName` → `{{AA|DLV|...|form.name}}`
   - Base tag: `googtag` on All Pages
4. Version created and published
5. `GtmDeployProgressDialog` shows 8 steps completing; progress hits 100%

### Example C — Re-Deploy (Idempotent Upsert)

1. Same project healed again for CTA tracking
2. Existing `AA|TRG|...|cta_click` found → PUT update instead of duplicate POST
3. New version published with updated parameters

### Example D — Rollback After Bad Deploy

1. User rolls back from Audit Results heal status cell
2. `POST /gtm/rollback` with `implementation_id`
3. Backend deletes manifest entities, publishes new version
4. Row shows "Rolled back"; Auto-Heal available again

---

## 9. Logs, Monitoring, and Debugging

| Source | Use |
|--------|-----|
| `implementation_logs` in DB | Step-by-step SUCCESS/INFO/WARNING/ERROR |
| `GtmDeployProgressDialog` | 3s polling of `/implementation-status/{id}` |
| Backend `logger.info` | Server client creation, publish paths |
| GTM container UI | Verify entities named `AA|*` |
| Activity log | `GTM_DEPLOY_START`, `GTM_ROLLBACK` |

### Common Errors

| Error | Cause | Fix |
|-------|-------|-----|
| "No deployable GTM events found" | Define Goals missing `datalayer_event_name` or paths | Complete Define Goals with events |
| 401 on configure | Invalid/expired refresh token | Re-run OAuth consent |
| Workspace limit exceeded | 3 workspaces already in container | Delete unused GTM workspaces |
| Publish failed | GTM compiler errors in workspace | Fix in GTM UI, retry |

---

## 10. Dependencies, Limitations, and Edge Cases

### Dependencies

- Valid Google Cloud project with Tag Manager API enabled
- GTM account permissions (edit + publish)
- XDR goals saved in `ProjectCompleteDetailsDB` for client deploy

### Limitations

- Client deploy requires completed Define Goals with data layer event names
- Server deploy does **not** use goal catalog — single GA4 forwarding tag only
- GTM API rate limits require ~2s pacing between mutations
- Maximum 3 workspaces per container (GTM platform limit)

### Edge Cases

- Published workspace becomes read-only → auto-create/switch workspace
- `deploy_all_goals` rollback may include base googtag (`include_base=true`)
- Path normalization: `searches.*` → `search.keyword`; defaults for Form Name, etc.
- `GtmRollbackDbSaveError`: GTM rollback succeeded but app DB save failed — user warned, heal available again
