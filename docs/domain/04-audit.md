# Screen: Audit (`/audit`)



**Page:** `frontend/app/audit/page.tsx`  

**Views:** `dashboard` → `checking` / `loading` → `results`  

**Key children:** `AuditDashboard`, `AuditDepthDialog`, `AuditLoading`, `AuditResults` (`audit-results-real.tsx`), `MultiPlatformAuditResults`  

**Realtime:** `services/audit-websocket.ts` → `WS /ws/audit/{sessionId}`  

**Role notes:** Starting audits / heal / rollback follow role rules (viewer read-oriented; editor request; admin may direct-deploy).



> This is the largest product screen. Flows below are grouped by view. Heal/rollback is documented as part of Results.



**Verification (2026-08-05):** Playwright e2e — **A–D** (`audit.spec.ts`, 29) + **D2** (`audit-heal.spec.ts`, 7) + **E** (`audit-multi-platform.spec.ts`, 4) + **F** (`audit-deeplink.spec.ts`, 6) mocked `/api`. Additional coverage from existing e2e (`smoke`, heal/approvals) and unit tests. Adobe in-flight rollback cancel (D2) remains ✗.



**Legend:** ✓ pass · ✗ fail / gap



---



## Branch tree



```

Audit `/audit`

├── A. Dashboard

│   ├── Load / filter / search / sort / paginate projects

│   ├── Start Audit → wizard (button label is **Audit**; environments page uses Re-Audit)

│   ├── View latest result

│   ├── Cancel in-progress diagnosis

│   └── Restore active session when returning to /audit

├── B. Start-scan wizard (AuditDepthDialog)

│   ├── Pick tool(s) → scan type → interactions → confirm

│   ├── Tag Scan | Page Scan | Deep Scan

│   ├── Manual URL list (Page Scan path)

│   └── Duplicate project-tool conflict

├── C. Progress (AuditLoading)

│   ├── Live progress (WebSocket + poll)

│   ├── Cancel diagnosis

│   ├── Retry failed pages (Deep Scan)

│   └── View Live Results / complete → Results

├── D. Results (single platform)

│   ├── Load audit + scenarios; live refresh

│   ├── Johari / filters / row selection

│   ├── Tag Scan: Save draft blueprint

│   ├── Deep/Page: Download partial / Retry failed

│   ├── Connect / Update platform (heal prerequisite)

│   ├── Heal Now / Request Heal (single + bulk)

│   └── Rollback / Request Rollback (single + bulk)

├── E. Multi-platform results

│   ├── Platform tabs

│   └── Cancel all platforms in group

└── F. URL / deep-link entry

    ├── auditSessionId / auditId / auditGroupId / skipLoading

    └── GTM OAuth resume → results connect

```



---



## A. Dashboard



### Flow



```

UI: AuditDashboard

  → ProjectsApi.getProjects

  → AuditApiService.getAuditDashboard (filters, pagination)

  → optional poll getAuditBySessionId for in-progress rows

DB: projects; latest analytics_presence_audit per project/tool

```



### Test cases (how it must work)



- ✓ Dashboard must list projects with latest audit status (Completed / Yet to Start / Cancelled / Action Needed / In progress). *(e2e + unit `audit-dashboard-rows`)*

- ✓ Status cards, search, platform/tool filters, sort, and pagination must narrow the list without starting an audit. *(e2e status card + search; filter/sort UI present)*

- ✓ **Audit** must open the depth wizard for that project (with prior tool/URL context when available). *(e2e; dashboard label is Audit, not Re-Audit)*

- ✓ **View latest result** must open Results for the latest session/group (or show a clear empty state if none). *(e2e completed session)*

- ✓ **Cancel** on an in-progress row must require confirm, cancel all running sessions for that diagnosis, and refresh the row to Cancelled/not-running. *(e2e)*

- ✓ Returning to bare `/audit` with an active unfinished session must restore Progress (or Results if finished), not silently drop the run. *(e2e Progress restore)*

- ✓ Viewer role must not be able to start/cancel mutating audit actions if product rules mark them read-only. *(e2e — Actions show —; View still available)*



---



## B. Start-scan wizard (`AuditDepthDialog`)



### Flow



```

UI: Tools → Scan type (Tag | Page | Deep) → Interactions (if required) → Review/Confirm

  → persist selected analytics tool on project (ProjectsApi.updateProject)

  → startAnalyticsPresenceAudit / AuditApiService.runAnalyticsPresenceAudit

       POST /analytics-presence-audit/run

       (audit_type | audit_types, depth, urls, discoveryMode, interactionScope, …)

Backend: create audit session(s); optional audit_group for multi-tool

  → enqueue CDP / classic workers as configured

DB: analytics_presence_audit (+ group); project.analytics_tool; later scenarios/pages

UI: save active session → navigate loading URL → Progress view

```



### Test cases (how it must work)



- ✓ Wizard must require a project context (or Project Selection first) before confirm. *(e2e — orphan dashboard row → Select Project; Confirm disabled until pick)*

- ✓ User must pick at least one analytics tool and a scan type before start. *(e2e — Continue disabled with zero tools; Tag Scan start requires scan pick)*

- ✓ **Tag Scan** must start a tag-level audit (no full site crawl expectation). *(e2e start → Progress; unit wizard tools)*

- ✓ **Page Scan** must audit the selected URL set / single URL / manual list only. *(e2e current-page + manual list; `scan_type=page_scan`)*

- ✓ **Deep Scan** must start site discovery/crawl within configured depth/policy. *(e2e — `scan_type=deep_scan`, `audit_depth=all`)*

- ✓ Manual URL list / Page path must send only those URLs; empty list must not start. *(e2e — empty Continue disabled; filled list posts `urls`)*

- ✓ Multi-tool confirm must create a group run and open multi-platform progress/results context. *(e2e — `audit_types` + `auditGroupId` in Progress URL)*

- ✓ Confirm must persist the chosen tool on the project before/at start. *(e2e — PUT project before/at run)*

- ✓ Duplicate tool-on-another-project conflict must show a dialog and must not silently overwrite. *(e2e — 409 → Project already exists; `runCalls=0`)*

- ✓ On successful start, UI must enter Progress with a durable session id in the URL/state. *(e2e)*

- ✓ Failed start must leave the user able to retry and must not show a fake in-progress audit. *(e2e — alert + row stays Yet to start + re-open wizard)*



---



## C. Progress (`AuditLoading`)



### Flow



```

UI: progress + logs

  → GET .../{sessionId}/status + /logs (poll)

  → WS /ws/audit/{sessionId} (preferred); poll fallback on WS failure

Cancel:

  → POST .../{sessionId}/cancel → back to Dashboard

Retry failed pages (Deep):

  → POST .../{sessionId}/retry-failed-pages

View Live Results:

  → Results view with isLive=true (audit still running)

Complete:

  → navigate Results (completion sound optional); persist final audit id

DB: audit session status/progress; page ledger for deep failures

```



### Test cases (how it must work)



- ✓ Progress must show live status/notes while the session is running. *(e2e Progress chrome + status/logs mocks)*

- ✓ If WebSocket drops, polling must still advance progress and eventually complete/fail closed. *(unit `audit-websocket` polling fallback; e2e completion via status poll)*

- ✓ **Cancel** must require confirm, stop the run, and return to Dashboard without leaving a stuck “running” row. *(e2e Progress Stop Audit → Cancelled row)*

- ✓ **Retry failed pages** (Deep Scan) must only appear when failures exist and must re-queue failed pages without wiping successful ones. *(e2e — button when `pages_needing_retry>0`; requeue clears button)*

- ✓ **View Live Results** must open Results while the run continues; Back to Progress must return to the loading view. *(e2e Live Result ↔ Back to Progress)*

- ✓ On completion, user must land on Results for the finished audit (single or group). *(e2e single completion; multi-platform group completion)*

- ✓ Multi-platform progress must track each platform session; group is complete only when all member sessions finish (or are cancelled). *(e2e — Results tabs only after all sessions PASS)*



---



## D. Results (single platform)



### Flow



```

UI: AuditResults

  → GET audit by id/session + GET scenarios

  → live: WS + poll refresh while running/partial

Filters:

  → Johari cards + filter panel (heal status, user, issue type, channel, dates, …)

  → client-side filter/select of scenario rows

Tag Scan:

  → Save draft blueprint → ProjectsApi.saveTagScanDraftBlueprint

Deep/Page:

  → Download partial CSV from loaded data

  → Retry failed pages (same API as Progress)

Connect platform (admin):

  → open configure/connect dialog / GTM OAuth resume

  → configuration / autotag credentials

DB: audit + scenarios; project complete-details; integration connections

```



### Test cases (how it must work)



- ✓ Results must load the audit header/summary and per-URL / per-interaction scenarios. *(e2e smoke + tag/page-scan-results + D suite)*

- ✓ While live/partial, UI must refresh new scenarios without requiring a full page reload. *(e2e Live Result — Dark Data/Mistracked appear via poll)*

- ✓ Johari buckets (Overview / Accurate / Mistracked / Dark Data / Unutilized) must filter the visible issue set correctly. *(unit `audit-results-filters-johari` + e2e Issue type filter)*

- ✓ Filter panel controls must combine (AND-style as implemented) and Clear must reset them. *(e2e Issue type → Clear filters)*

- ✓ Expand/collapse and select-all / select-healed must only affect the filtered visible set as designed. *(e2e Select All after Dark Data filter → Deselect All + Heal Now enabled)*

- ✓ **Save draft blueprint** (Tag Scan) must persist draft goals/complete-details for the project and confirm success/failure to the user. *(e2e POST from-tag-scan-draft + success copy)*

- ✓ Partial download must export currently loaded results only (not invent missing pages). *(e2e Download partial results → `*-partial.csv`)*

- ✓ If heal requires platform credentials, Connect/Update must be offered before Heal proceeds. *(e2e Connect banner + Select All connect title)*

- ✓ Back to Dashboard must clear live-result mode and show the refreshed dashboard. *(e2e → Audit Dashboard heading)*



---



## D2. Heal / Rollback (from Results)



### Flow



```

UI: select rows → Heal Now | Request Heal  (or row action)

  → optional Adobe blockers dialog

  → confirm dialog (env / technical fix / goals as required)

Editor:

  → POST /deploy-requests (action: heal) → appears on Approvals

Admin direct:

  → trigger-implementation (Adobe | GTM | AEP) via autotag/heal services

  → optional preview (AEP), then deploy + post-heal verify / score impact

Rollback:

  → Request → deploy-requests (action: rollback)

  → or admin direct rollback APIs + progress dialogs

  → Adobe rollback may be cancellable mid-flight

DB: deploy_request; implementation/heal records; audit/scenario heal status; score deltas

```



### Test cases (how it must work)



- ✓ Heal with no selection must not submit an empty heal request. *(e2e `audit-heal` — Heal Now disabled + title)*

- ✓ **Request Heal** (editor) must create an approval request and must not change production tags until approved. *(e2e `audit-heal` + `approvals-flow`)*

- ✓ **Heal Now** (admin/direct path) must run deploy only when credentials and blockers allow; otherwise show blockers/connect first. *(e2e `audit-heal` confirm→trigger; connect covered in D; heal-status / gtm-heal / aep-heal verified paths)*

- ✓ Adobe heal blockers must be visible and blockable; Proceed must only continue when user explicitly confirms. *(e2e `audit-heal` — prerequisites dialog, Proceed disabled without goals; unit adobe-heal-validation)*

- ✓ Successful heal must update heal status on affected scenarios and surface verify/proof outcome (verified / unverified / proof failed / inconclusive as product defines). *(e2e heal-status-* specs)*

- ✓ Failed heal/deploy must keep prior state recoverable and show a failure message (no silent “healed” badge). *(e2e `audit-heal` — trigger 500 → error, no Verified)*

- ✓ Bulk heal/rollback must apply only to selected eligible rows. *(e2e `audit-heal` — filtered Dark Data only in `row_keys`)*

- ✓ **Request Rollback** must go through approvals when role requires it; admin direct rollback must show progress and final status. *(e2e `audit-heal` editor Request Rollback → deploy-requests; admin progress via existing heal/rollback dialogs)*

- ✗ User must be able to cancel an in-flight Adobe rollback when the cancel control is shown, leaving a consistent non-halfway UI state. *(gap — Cancel Rollback exists in confirm footer but Adobe path closes confirm before cancel is usable)*

- ✓ Approvals notice/link must appear when pending heal/rollback requests exist for the project. *(e2e `audit-heal` — My Requests banner + Requested row chip after editor files)*



---



## E. Multi-platform results



### Flow



```

UI: MultiPlatformAuditResults

  → GET audits by auditGroupId

  → tabs per platform (Launch / AEP / GTM, …)

  → embed AuditResults per active session

Cancel all:

  → cancelAudit each running session in group → Dashboard

DB: audit_group + per-platform analytics_presence_audit rows

```



### Test cases (how it must work)



- ✓ Opening a group URL must show one tab per platform session in the group. *(e2e `audit-multi-platform` — Adobe Launch + GTM tabs)*

- ✓ Switching tabs must show that platform’s scenarios/status without losing the group context. *(e2e — Launch vs GTM scenario titles; `auditGroupId` retained)*

- ✓ Cancel all must stop every still-running platform in the group and return to Dashboard. *(e2e — cancel both sessions → Audit Dashboard)*

- ✓ Heal/rollback on one platform tab must not silently mutate another platform’s session data. *(e2e — GTM heal; Launch tab still shows Launch-only scenarios)*



---



## F. Deep-link / resume entry



### Flow



```

URL params:

  auditSessionId / auditId / auditGroupId / projectId / auditDepth

  skipLoading=true → jump to Results

  fromNewTab=true → checking/loading bootstrap

  GTM connect resume param → Results with connect resume

UI: hydrate session(s) via getAuditBySessionId / getAuditsByGroup / status check

```



### Test cases (how it must work)



- ✓ Valid `auditSessionId` must open Progress or Results based on run state and `skipLoading`. *(e2e `audit-deeplink` skipLoading Results; restore Progress in `audit.spec`; smoke/tag/page)*

- ✓ Valid `auditGroupId` must open multi-platform Results/Progress for that group. *(e2e `audit-multi-platform` Results; Progress group completion in `audit.spec` C)*

- ✓ Invalid/missing session must fail gracefully back to Dashboard with an error/empty state (no blank hang). *(e2e `audit-deeplink` — missing → Dashboard; invalid id/session → Error Loading Results + Back)*

- ✓ GTM OAuth resume must return the user to the same audit results context and reopen connect if requested. *(e2e `audit-deeplink` — `openGtmConnect=1` opens Connect GTM dialog; param stripped; audit context kept)*

- ✓ Refreshing the Progress/Results URL must restore the same audit context from params/active-session storage. *(e2e `audit-deeplink` refresh; active-session restore in `audit.spec`)*



---



## Notes (out of scope for this screen’s primary UI)



- Schedule CRUD lives on `/schedule` (APIs exist on `AuditApiService` but are not the main `/audit` UX).

- Trends live on `/audit-trends`.

- Some dashboard helpers (CSV/XLSX/PDF download, Dev/Test URL expand, Trends open) may exist in code but are not fully wired in the current Actions column — document actual UI availability when testing.


