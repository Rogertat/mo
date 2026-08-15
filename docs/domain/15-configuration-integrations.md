# Screen: Configuration — Integrations (`/configuration/integrations`)

**Page:** `frontend/app/configuration/integrations/page.tsx`  
**Component:** `frontend/components/configuration/integrations.tsx`  
**Dialogs:** `LaunchIntegrationConnectDialog`, `GtmIntegrationConnectDialog`, `AepIntegrationConnectDialog`, `IntegrationConnectDialog` (generic)  
**APIs:** `fetchIntegrationCatalog`, `fetchIntegrationConnections`, `fetchIntegrationCredentials`, `connectIntegration`, `disconnectIntegration` (`configuration-api`)  
**Entry:** `/configuration` redirects here; GTM OAuth may return with `?openGtmConnect=1`

> Org-level integrations hub. Connect Launch / GTM / AEP (and other catalog apps) once; project Deploy Configure and Audit heal reuse these connections.

**Verification (2026-08-05):** Code-path review of `integrations.tsx` + connect dialogs/wizards + `configuration-api` + `core/configuration/app_integrations.py` (backend `test_app_integrations.py` / AEP cloud setup: 7 passed). Gaps below fixed in app code. No dedicated e2e yet.  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Configuration Integrations `/configuration/integrations`
├── 0. Load catalog + connections
├── 1. Tabs: All / Connected
├── 2. Search catalog
├── 3. Connect / Manage (open dialog)
│   ├── Launch / GTM / AEP specialized dialogs
│   └── Generic marketing dialog
├── 4. Save connect (credentials → connected)
├── 5. Disconnect
├── 6. Connected table (status, last sync, actions)
└── 7. Deep-link open GTM connect (`?openGtmConnect=1`)
```

---

## 0. Load catalog + connections

### Flow

```
UI: React Query
  → GET integration catalog (grouped cards: tag, …)
  → GET integration connections (status per integration id)
  → overlay live connection status onto catalog cards
DB: integration catalog defs; integration_connection (+ encrypted credentials)
```

### Test cases (how it must work)

- ✓ Page must show catalog cards with Available / Connected (or badge text) from live connection status. *(code — overlay `connected` / `pending` / `disabled` onto catalog)*
- ✓ Catalog/connection load failure must not crash the shell; empty/error degrade with toast or empty lists as implemented. *(code — React Query defaults to `[]`; no crash)*
- ✓ After connect/disconnect, catalog and connections queries must refresh so badges update. *(code — `refreshConnectionState` refetch + invalidate)*

---

## 1. Tabs: All / Connected

### Flow

```
UI: Tabs
  → All: browsable catalog cards (optionally filtered)
  → Connected: summary stats + table of active/pending/disabled connections
```

### Test cases (how it must work)

- ✓ All tab must list integrations from the catalog (searchable). *(code — tag + analytics groups)*
- ✓ Connected tab must list only integrations with connected/pending/disabled status (not purely “available”). *(code)*
- ✓ Switching tabs must not clear saved connections. *(code — server state via React Query; tab only flips `view`)*

---

## 2. Search catalog

### Flow

```
UI: search input filters visible cards by name/text
```

### Test cases (how it must work)

- ✓ Search must narrow the All-tab cards without calling connect. *(code — client filter on name/category/desc/id)*
- ✓ No matches must show an empty “try different search” state. *(code — “No integrations found / Try a different search…”)*
- ✓ Clearing search must restore the full (tab-filtered) list. *(code — controlled `query` state)*

---

## 3. Connect / Manage (open dialog)

### Flow

```
UI: Connect (available) or Manage (connected)
  → map display name → integration id (INTEGRATION_NAME_TO_ID)
  → open specialized dialog:
       adobe_experience_platform → AepIntegrationConnectDialog
       gtm → GtmIntegrationConnectDialog
       adobe_launch → LaunchIntegrationConnectDialog
       else → IntegrationConnectDialog + INTEGRATION_FORMS[id]
  → prefetch fetchIntegrationCredentials(id) into form
```

### Test cases (how it must work)

- ✓ Connect/Manage must open the correct dialog for Launch, GTM, and AEP. *(code — id branch in render)*
- ✓ Unmapped integrations must show “not available yet” (or equivalent) rather than a broken dialog. *(code — toast when missing from `INTEGRATION_NAME_TO_ID`)*
- ✓ Manage on an already-connected integration must prefill existing credentials when the API returns them. *(code — `fetchIntegrationCredentials` → `initialValues`; secrets via `savedSecrets`)*
- ✓ Failed credential prefetch must still open the dialog with empty/default fields. *(code — catch → `setMarketingValues({})`)*

---

## 4. Save connect

### Flow

```
UI: dialog Connect / Save
  → connectIntegration(integrationId, credentials)
  → toast success/failure
  → refresh connections + catalog; refresh credential form values
Backend: validate credentials; upsert connection status=connected; store secrets
DB: integration_connection; encrypted credential store
```

### Test cases (how it must work)

- ✓ Valid credentials must mark the integration Connected and update Connected-tab counts. *(code + backend upsert `status=connected`; UI refresh)*
- ✓ Invalid credentials / API errors must keep prior status and show a destructive toast; dialog should stay open for retry. *(code — `onConnectMarketing` throws on failure; Launch/GTM/AEP wrappers only close after successful `onConnect`; wizards skip setSaved/success toast)*
- ✓ Double-submit while connecting must be blocked (`isSubmitting` / wizard `isBusy`). *(code — parent guard + wizard busy disable; generic dialog `disabled={isSubmitting}`)*
- ✓ Successful org-level connect must be visible to later Deploy Configure / Audit heal platform-status checks. *(code — `fetchPlatformIntegrationStatus` / `platform_connection_status`)*

---

## 5. Disconnect

### Flow

```
UI: Disconnect from dialog or Connected table row
  → disconnectIntegration(integrationId)
  → toast; refresh connections
  → clear local credential form values on dialog path
DB: connection removed or status cleared; credentials wiped per backend rules
```

### Test cases (how it must work)

- ✓ Disconnect must remove Connected status from the hub after success. *(code + backend `clear_credentials` + `disconnected`; overlay drops Connected badge)*
- ✓ Failed disconnect must leave the connection Connected and show an error. *(code — catch toast; no status mutate on throw)*
- ✓ After disconnect, Connect must be available again on the All tab. *(code — badge Available + Connect CTA)*
- ✓ Disconnecting org credentials must be understood as impacting project heal/deploy until reconnected (downstream screens should require Connect again). *(code — platform-status / heal gates read org connection)*

---

## 6. Connected table

### Flow

```
UI: Connected tab table
  → name, status (Healthy/Pending/Disabled), last synced
  → Manage → open dialog
  → Disconnect → onDisconnect(key)
  → stats: active / total listed / pending / disabled counts
```

### Test cases (how it must work)

- ✓ Table rows must reflect connection status and lastUpdated when provided. *(code — health label + formatted `lastSynced`)*
- ✓ Manage and Disconnect actions must target the correct integration key. *(code — Manage by `r.name` → id map; Disconnect by `r.key`)*
- ✓ Counts must match the filtered connected list. *(code — active / length / pending / disabled from same `connectedIntegrations`)*
- ✓ Table rows are sorted by lastUpdated (newest first; name tie-break). *(code — sort in `connectedIntegrations` useMemo)*

---

## 7. Deep-link `?openGtmConnect=1`

### Flow

```
UI: on mount if openGtmConnect=1
  → strip query param from URL
  → openMarketingDialog("Google Tag Manager")
Used after GTM OAuth callback return from integrations flow
```

### Test cases (how it must work)

- ✓ Returning from GTM OAuth with this query must auto-open the GTM connect dialog. *(code — mount effect + OAuth callback navigate)*
- ✓ Query param must be removed so refresh does not reopen the dialog forever. *(code — `history.replaceState` strips param)*
- ✓ Pending OAuth refresh token (from callback session) must be consumable by the GTM dialog/configure path to finish connect. *(code — `gtm_oauth_pending_result` + `readOAuthPendingRefreshToken(…, integrationMode)`)*

---

## Cross-cutting

### Test cases (how it must work)

- ✓ This hub is **org/app-level**; project-specific property/container binding still happens on Deploy Configure (`/deploy/configure/:id`) and Audit connect-only. *(code — integration credentials vs project AutotagConfigure)*
- ✓ Onboarding Platform step reuses the same catalog/connect APIs — behavior here and there should stay consistent for Launch/GTM/AEP. *(code — `platform-step.tsx` shares APIs/dialogs)*
- ✓ `/configuration` alone must land on this integrations screen (redirect). *(code — `configuration/page.tsx` → Navigate integrations)*
