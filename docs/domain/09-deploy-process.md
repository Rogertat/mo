# Screen: Deploy Process (`/deploy/process/:id`)

**Page:** `frontend/app/auto-tag/process/[id]/page.tsx`  
**Route params:** `:id` = projectId; query `?implementationId=` required for live monitoring  
**APIs:** `getImplementationStatus`, `pollImplementationStatus`, `fetchActiveImplementations` (`autotag-api`); `updateProjectStatus` on success  
**Entry:** after **Implement Deploy** from Configure, or deep-link with an active `implementationId`

> Watches a running tag implementation (Launch / GTM / AEP), shows steps/logs/progress, then success UI (embed code, AEP datastream guidance, GTM counts) and optional handoff to Validate.

---

## Branch tree

```
Deploy Process `/deploy/process/:projectId?implementationId=`
├── 0. Resolve implementation id (query or active list)
├── 1. Poll implementation status / logs / steps
├── 2. In-progress UI (progress bar + step checklist + logs)
├── 3. Error state
├── 4. Success — Adobe Launch (embed code + copy)
├── 5. Success — GTM (created/updated counts)
├── 6. Success — AEP (preflight banner + datastream entry)
├── 7. Proceed to Validate / Back to Deploy
└── 8. Update project TagXpert status on completion
```

---

## 0. Resolve implementation id

### Flow

```
UI: read implementationId from query
  → if missing + projectId known:
       fetchActiveImplementations()
       → find active run for project
       → navigate to same page with ?implementationId=…
  → if still missing → cannot monitor (empty/error / back)
DB: active implementation jobs for project
```

### Test cases (how it must work)

- Opening with a valid `implementationId` must begin monitoring that job.
- Opening with only `projectId` must attach to the project’s active implementation when one exists.
- No active implementation and no query id must not spin forever; user gets a clear empty/error and a way back.
- Invalid project id must fail gracefully.

---

## 1. Poll implementation status

### Flow

```
UI: monitor loop (~ every 3s while not completed/error)
  → getImplementationStatus(implementationId)
  → map response → progress %, step flags, logs, overall status
  → on completed → handleCompletion (poll scripts / counts)
  → on error → extract error from ERROR logs or response.error
Backend: implementation worker advances property/extension/data elements/rules (platform-specific)
DB: implementation run + step rows + log lines
```

### Test cases (how it must work)

- While status is pending/running/building/validating, UI must keep polling and updating progress.
- Polling must stop once completed or terminal error is reached (no endless interval after done).
- Transient monitor API failures must surface a monitor error rather than silently freezing on stale “0%” forever without feedback.
- Step checklist must reflect backend step completion (property / extension / data element / rules — or platform equivalents).
- Logs must appear in order with levels; ERROR logs must be usable for the error summary.

---

## 2. In-progress UI

### Flow

```
UI: progress bar, current/total steps, checklist icons, scrolling logs
  → optional mocked-step badges (deploy-step-view) for display-only steps
```

### Test cases (how it must work)

- Progress percent must track backend progress (0–100), not jump to 100 until completed.
- User must see which high-level steps are done vs pending.
- Refreshing the page with the same `implementationId` must resume monitoring mid-run.

---

## 3. Error state

### Flow

```
UI: status === error (or monitor failure)
  → show error message (last ERROR log preferred)
  → Back / return to Deploy controls
DB: implementation marked error; no false project “completed” status
```

### Test cases (how it must work)

- Failed implementation must show a readable error and must not present the success/embed screen.
- Project TagXpert completion status must not be set to 100 on error.
- User must be able to leave and retry configure/implement later.

---

## 4. Success — Adobe Launch (embed)

### Flow

```
UI: on completed (non-GTM / non-AEP-special path as applicable)
  → pollImplementationStatus → head_tag_scripts / script sources
  → show embed snippet
  → Copy → clipboard + optional manual-step modal
  → guidance to paste in <head>
DB/API: implementation results + script URLs
```

### Test cases (how it must work)

- On Launch success, user must see embed/script output when the backend provides it.
- Copy must put the snippet on the clipboard and confirm with a toast.
- Missing script payload must not crash; show success with a clear “script not yet available” style outcome if poll lacks head tags.
- Manual next-step modal (if shown) must explain install/deploy before Validate.

---

## 5. Success — GTM

### Flow

```
UI: detect gtm_impl_* implementationId
  → show client vs server deploy label
  → tags/triggers/variables created & updated counts, events covered
  → Back to Deploy
```

### Test cases (how it must work)

- GTM success screen must show the correct client/server deploy type from results.
- Counts must match implementation results (created/updated), not Launch embed UI.
- User must still be able to return to Deploy / continue the product path.

---

## 6. Success — AEP (datastream guidance)

### Flow

```
UI: detect AEP Web SDK implementation (tenant/datastream-related steps)
  → optional AEP preflight banner state
  → guidance to create/verify datastreams in AEP UI
  → form: Dev / Staging / Prod datastream values
  → Continue saves values to sessionStorage (aep_datastream_*)
  → proceed to next confirmation / Launch-related follow-on as UI defines
```

### Test cases (how it must work)

- AEP success path must prompt for Dev, Staging, and Prod datastreams before continuing when that gate is shown.
- Continue must be disabled until all three datastream fields are non-empty.
- Saving datastreams must persist them for later steps in the same browser session.
- Guidance must not claim datastreams were auto-created if the UI is asking the user to enter them manually.

---

## 7. Proceed to Validate / Back

### Flow

```
UI: Proceed to Xrapper/Validate → `/validate`
UI: Back / Refresh controls → `/deploy` (→ redirects to `/audit`)
```

### Test cases (how it must work)

- Proceed must send the user to Validate only after they acknowledge the manual embed/next-step path when that modal is used.
- Back must not cancel an already-completed implementation; it only leaves the page.
- Leaving mid-run does not necessarily cancel the backend job (unless a cancel API is explicitly invoked — this page primarily monitors).

---

## 8. Update project status on completion

### Flow

```
UI handleCompletion:
  → pollImplementationStatus for scripts/counts
  → updateProjectStatus(projectId, { tagxpert_status: 100 })
DB: project.tagxpert_status (or equivalent) marked complete
```

### Test cases (how it must work)

- Successful completion must attempt to mark the project’s TagXpert/deploy status complete.
- Failure to update project status must not wipe the implementation success UI; log/warn is acceptable but user still sees completed deploy.
- Status update must not run on error implementations.

---

## Cross-cutting

### Test cases (how it must work)

- `implementationId` must remain in the URL so refresh resumes the same job.
- Platform-specific success UIs (Launch embed vs GTM counts vs AEP datastreams) must not be mixed for the wrong implementation type.
- Progress context (if used globally) must stay consistent with the monitored job’s percent/state.
