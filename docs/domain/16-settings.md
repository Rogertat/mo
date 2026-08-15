# Screen: Settings (`/settings`)

**Page:** `frontend/app/settings/page.tsx`  
**Tabs via `?tab=`:** `integrations` (default), `users`, `heal_mappings`, `white_labeling`, `activity`, `password`  
**Also:** `/settings/white-labeling` redirects to `/settings?tab=white_labeling`  
**Role gates:** Admin-only tabs — Users, Heal mappings, White-labeling. Non-admins get Integrations, Activity, Password (and are bounced off admin tabs).

---

## Branch tree

```
Settings `/settings?tab=`
├── 0. Tab navigation + role gate
├── 1. Users (admin)
│   ├── List / search / filter / paginate
│   ├── Create user
│   ├── Edit user (incl. password/role/status)
│   ├── Activate / deactivate
│   └── Delete / bulk delete
├── 2. Integrations
│   ├── SSO details (display)
│   ├── Web Proxy enable/save entries
│   └── Inactive Pixel Archive enable/save
├── 3. Heal interaction mappings (admin)
├── 4. White-labeling (admin)
├── 5. Activity log
└── 6. Change own password (non-admin primary; available path)
```

---

## 0. Tab navigation + role gate

### Flow

```
UI: sidebar tab buttons → setSettingsTab + sync ?tab= (integrations clears tab param)
  → read role from stored user
  → if non-admin on users|heal_mappings|white_labeling → force integrations
DB: n/a (client gate; APIs also enforce)
```

### Test cases (how it must work)

- Default tab without `?tab=` must be Integrations.
- Valid `?tab=` values must open that tab; invalid values fall back to Integrations.
- Non-admins must not see or remain on Users / Heal mappings / White-labeling.
- Admins must see all admin tabs.
- Switching tabs must not lose unsaved work without user action (dialogs stay closed unless opened).

---

## 1. Users (admin)

### Flow

```
UI: getUsers({ search, status, role, page, pageSize })
  → Create: addUser({ name, email, role, password, … })
  → Edit: updateUser / setUserStatus
  → Delete: deleteUser (single + bulk; skip self)
Backend: /users CRUD + status
DB: users table (hashed password, role, active flag)
```

### Test cases (how it must work)

- Admin must list users with search, status filter, role filter, and pagination.
- Create requires matching passwords (≥ 8 chars as UI validates) and unique/valid email; success refreshes the list.
- Edit must update name/email/role/status and optional password when confirm matches.
- Activate/deactivate must flip status without deleting the user.
- Delete must require confirm; admin must not bulk-delete themselves (self skipped).
- Failed API calls must toast errors and leave prior table data consistent.
- Non-admins must not reach this tab’s APIs via UI.

---

## 2. Integrations (settings)

### Flow

```
UI sections:
  SSO — display entry point / issuer / ACS (informational; not the Configuration hub)
  Web Proxy:
    → getWebProxyIntegrationSettings
    → enable/disable + edit proxy entries
    → updateWebProxyIntegrationSettings(enabled, entries)
  Inactive Pixel Archive:
    → getInactivePixelArchiveSettings
    → enable/disable + retention days
    → updateInactivePixelArchiveSettings(enabled, days)
Backend: /settings/integrations/web-proxy, /inactive-pixel-archive
DB: settings rows for proxy + archive policy
```

### Test cases (how it must work)

- Web Proxy save must persist enabled flag and entry list; reload must show database-backed values.
- Disabling Web Proxy must save disabled state without requiring invalid entries.
- Invalid proxy entries must be rejected or surfaced before corrupting saved config.
- Inactive Pixel Archive must clamp/validate retention days and persist enablement.
- Failed saves must toast error and not claim success.
- SSO panel is display/config surface as implemented — changing display fields without a save API must not pretend SSO was updated server-side if no save exists.

---

## 3. Heal interaction mappings (admin)

### Flow

```
UI: HealInteractionMappingsSettings
  → fetchHealInteractionMappingsPayload()
  → edit interaction → trigger CSV mappings (+ Adobe-oriented sections as UI provides)
  → saveHealInteractionMappingsPayload(payload)
Backend: heal interaction config API (instance-wide)
DB: heal_interaction_mappings (or equivalent config store)
Effect: Audit heal scenario registry uses these mappings after reload
```

### Test cases (how it must work)

- Admin must load current mappings on open.
- Save must persist instance-wide and toast success.
- Invalid rows (empty interaction keys, malformed triggers) must be blocked or clearly errored.
- Failed save must keep the editor editable with prior draft still visible.
- After save, subsequent Audit heal classification must be able to load the new mappings (cache refresh / reload path).

---

## 4. White-labeling (admin)

### Flow

```
UI: WhiteLabelingSettings
  → fetchWhiteLabelConfig
  → edit brand/product names, colors, assets
  → uploadWhiteLabelAsset(key, file)
  → Save mutation → persist config; apply theme
  → Discard → revert draft to last saved
Backend: white-label config + asset upload endpoints
DB/storage: white_label config + asset files/URLs
Effect: login/app chrome via WhiteLabelProvider
```

### Test cases (how it must work)

- Admin must load existing white-label config into the editor.
- Save must persist and apply theme (login logo/background/colors as configured).
- Discard must restore the last saved config and drop unsaved draft edits.
- Asset upload must update the corresponding asset URL on success; failure must toast without wiping other fields.
- Non-admins must not access this tab.
- Deep-link `/settings?tab=white_labeling` (or `/settings/white-labeling` redirect) must open this tab for admins.

---

## 5. Activity log

### Flow

```
UI: SettingsActivityLog
  → GET /activity (search, pagination)
  → optional CSV export of fetched/all activities
DB: activity_log rows
```

### Test cases (how it must work)

- Users with access must see recent activity with search debounce and paging.
- Export must download a CSV when export fetch succeeds.
- Export/load failure must toast an error without crashing Settings.
- Activity tab is read-oriented (no mutate of other settings from this panel).

---

## 6. Change own password

### Flow

```
UI: password tab (emphasized for non-admin)
  → current password + new + confirm
  → changeOwnPassword({ current, new })
Backend: /users/change-password (or equivalent)
DB: user password hash updated
```

### Test cases (how it must work)

- Current password required; new password ≥ 8 characters; confirm must match.
- Success must toast and clear sensitive fields (as implemented).
- Wrong current password / API failure must show error and leave the user logged in with old password.
- Admin may change passwords via Users edit; non-admins use this tab for self-service.

---

## Cross-cutting

### Test cases (how it must work)

- Settings integrations (Web Proxy / Pixel Archive / SSO display) are distinct from `/configuration/integrations` (Launch/GTM/AEP hub).
- Role gates in the UI must align with backend authorization on user/heal/white-label APIs.
- Refreshing `/settings?tab=…` must restore the same tab for allowed roles.
