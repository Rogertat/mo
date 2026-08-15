# Screen: Deploy Configure (`/deploy/configure/:id`)

**Page:** `frontend/app/auto-tag/configure/[id]/page.tsx`  
**Form:** `frontend/components/auto-tag-configure-form.tsx`  
**Platform wizards:** `LaunchConfigureWizard`, `GtmConfigureWizard`, `AepConfigureWizard` (+ Tealium / legacy sections in the form)  
**APIs:** `autotag-api` (`/configure`, `/gtm/configure`, OAuth, list accounts/containers), `adobe-auth-api`, `configuration-api` (platform status)  
**Also used as:** Audit “Connect / Update” dialog with `connectOnly` (save credentials only; hide Implement Deploy)

> Standalone route configures tag-manager credentials for a project, then optionally starts implementation. `/deploy` itself redirects to `/audit`; Back still links to `/deploy`.

---

## Branch tree

```
Deploy Configure `/deploy/configure/:projectId`
├── 0. Load project header
├── 1. Back navigation
├── 2. Choose deploy platform (Adobe Launch / AEP Web SDK / Tealium / GTM)
├── 3. Platform-specific connect wizard
│   ├── 3a. Adobe Launch (IMS / property / report suites → Save)
│   ├── 3b. AEP Web SDK (sandbox / schema / datastream → Save)
│   ├── 3c. GTM (OAuth → accounts/containers/workspaces → Save)
│   └── 3d. Tealium (credentials → Save)
├── 4. Save Configuration (persist autotag config)
├── 5. Implement Deploy (full mode only) → process page
├── 6. Load / resume existing configuration
└── 7. connectOnly mode (Audit heal gate)
```

---

## 0. Load project header

### Flow

```
UI: /deploy/configure/:id
  → getProjectById(projectId)
  → show project name + AutoTagConfigureForm
DB: project (read)
```

### Test cases (how it must work)

- Valid project id must show the configure wizard for that project.
- Missing/invalid project must show an error and a path back — not a blank form that can save against the wrong id.
- Loading state must appear until project details resolve.

---

## 1. Back navigation

### Flow

```
UI: Back to Deploy Dashboard → `/deploy` (redirects to `/audit`)
Form onClose may also navigate `/deploy`
```

### Test cases (how it must work)

- Back must leave configure without starting an implementation.
- Unsaved wizard fields must not be written unless the user already clicked Save.

---

## 2. Choose deploy platform

### Flow

```
UI: deploy option radios / defaults from project analytics tool or defaultDeployOption
  → adobe | websdk (AEP) | tealium | gtm
  → optional GTM client vs server side
  → platform integration status gate (connected in Configuration hub)
```

### Test cases (how it must work)

- User must be able to select the platform that matches the project’s analytics stack.
- When opened from Audit heal with a forced platform, that platform must be pre-selected.
- If the org-level integration is not connected, UI must indicate the platform gate / require hub connect before a successful project bind (as implemented).
- Switching platform must not silently overwrite another platform’s saved config without an explicit Save for the new option.

---

## 3a. Adobe Launch wizard

### Flow

```
UI: LaunchConfigureWizard steps
  → Adobe IMS / Reactor auth (adobe-auth-api)
  → select company/property (or create naming convention)
  → report suites / environments as required
  → Save → POST autotag `/configure` (or integration connect handler)
Backend: validate Reactor access; store Launch credentials/property binding
DB: autotag / project config for Adobe Launch
```

### Test cases (how it must work)

- Save must validate Launch access before marking configuration saved.
- Invalid IMS/credentials must fail Save with a clear error; `configSaved` must stay false.
- Successful Save must mark configuration saved and keep values reloadable later.
- In connectOnly mode, label/flow is Connect & Save — no Implement Deploy.

---

## 3b. AEP Web SDK wizard

### Flow

```
UI: AepConfigureWizard
  → sandbox, schema/dataset provisioning options
  → list/select datastream (+ publish environment)
  → Save binds Event Dataset / datastream and verifies as designed
Backend: AEP provisioning + autotag configure
DB: autotag AEP fields (sandbox, datastream_id, dataset, …)
```

### Test cases (how it must work)

- Datastream list must load for the selected sandbox/property context; load failure must show an error.
- Save without required datastream/environment must be blocked.
- Successful Save must persist datastream/dataset binding and set configuration saved.
- Failed provisioning/bind must not leave the UI stuck showing “Saved” when backend rejected.

---

## 3c. GTM wizard (+ OAuth)

### Flow

```
UI: GtmConfigureWizard / form OAuth path
  → POST /gtm/oauth/start → Google consent redirect
  → callback `/deploy/gtm-oauth-callback` exchanges code
  → resume step 2 with refresh token (session + draft creds)
  → list accounts → containers → workspaces
  → Save → POST /gtm/configure
DB: GTM refresh token + account/container/workspace binding on autotag
```

### Test cases (how it must work)

- OAuth start must redirect to Google and survive return to the same project configure step.
- After OAuth, account/container lists must load with the new token; 404/misconfigured API must show an actionable error.
- Save without completed OAuth / required container selection must be blocked.
- Successful Save must persist GTM config and mark saved.
- OAuth cancel/failure must not mark GTM as configured.
- When opened from Audit with return URL, successful connect must be able to resume back to that audit context.

---

## 3d. Tealium

### Flow

```
UI: Tealium credential fields when deployOption === tealium
  → Save via autotag configure path
DB: Tealium autotag config for project
```

### Test cases (how it must work)

- Required Tealium fields must be validated before Save.
- Successful Save must persist and reload; failure must show an error without fake success.

---

## 4. Save Configuration

### Flow

```
UI: Save Configuration / Connect & Save
  → platform-specific configure endpoint
  → optional onConfigurationSaved callback
  → setConfigSaved(true)
Backend: upsert autotag configuration for project_id + platform
DB: autotag config row(s); may update project status toward configured
```

### Test cases (how it must work)

- Save must be idempotent enough to update an existing config without creating a corrupt duplicate binding.
- After Save, reopening configure for the same project must hydrate saved values (`getAutotagByProject`).
- Save success toast/state must only appear after a successful API response.
- Network/API errors must keep the form editable for retry.

---

## 5. Implement Deploy (full mode only)

### Flow

```
UI: Implement Deploy (hidden when connectOnly)
  → requires configuration saved / readiness checks
  → trigger implementation (autotag trigger-implementation / start process)
  → navigate to `/deploy/process/:id` (implementation progress)
Backend: create implementation job; deploy rules/tags to Launch/GTM/AEP
DB: implementation run + steps; autotag process status
```

### Test cases (how it must work)

- Implement must not run until configuration is saved and readiness rules pass.
- Successful trigger must take the user to the process/progress screen for that project.
- Failed trigger must keep the user on configure with an error (no fake “deploying” process).
- connectOnly mode must never show/run Implement Deploy (heal only needs credentials saved).

---

## 6. Load / resume existing configuration

### Flow

```
UI: on mount
  → getAutotagByProject(projectId)
  → if deploy config already saved for selected platform → configSaved=true, hydrate fields
  → GTM: restore OAuth resume / pending result from session after redirect
```

### Test cases (how it must work)

- Existing saved config must pre-fill the wizard so users can update rather than start blank.
- 404 “no config yet” must be treated as normal empty state, not a hard error banner.
- GTM OAuth return must not be wiped by a concurrent config hydrate race (resume applied after load).

---

## 7. `connectOnly` mode (from Audit)

### Flow

```
Audit Results → Connect/Update Launch|GTM|AEP
  → AutoTagConfigureForm connectOnly + defaultDeployOption
  → Save only → onConfigurationSaved → close / resume heal
```

### Test cases (how it must work)

- connectOnly must hide Implement Deploy.
- Successful Save must unblock subsequent Heal Now / Request Heal that depended on missing credentials.
- Closing without Save must leave heal still blocked if credentials were required.
- Platform must stay locked to the audit’s tool when `defaultDeployOption` is provided.
