# Accelerator XDR — “TrueMeasure” Application Walkthrough

> A page-by-page, feature-by-feature tour of the running application, captured live from
> `http://localhost:3000` (frontend) talking to the FastAPI backend on `http://localhost:8000`.
> Every screenshot referenced below lives in [`./screenshots/`](./screenshots) and was taken
> against real seeded data (86 websites, real audits) using the default admin account.

---

## 1. What this product is

**TrueMeasure** (internal codename *Accelerator XDR*) is a **digital‑analytics assurance platform** by Xerago.
It helps a digital‑analytics team take any website from *“we’re not sure our tracking is correct”* to
*“tracking is implemented and verified.”* It does this in four stages:

1. **Diagnose / Audit** – crawl a site, detect its analytics stack (Adobe Analytics, Adobe Launch, AEP Web SDK, GTM/GA4, Tealium), and score how healthy the tracking is.
2. **Design** – define the Goals/KPIs/metrics the site *should* be tracking and download a spec.
3. **Deploy** – auto‑generate and push the tags/configuration into Adobe Launch / AEP / GTM / Tealium.
4. **Validate** – re‑scan the live site and confirm the tags actually fire as expected.

The Welcome modal that greets first‑time users states this flow verbatim (Design → Deploy → Validate):

![Welcome / onboarding modal](./screenshots/18-welcome-modal.png)

---

## 2. Architecture & how it runs

| Layer | Technology | Port | Notes |
|-------|-----------|------|-------|
| **Frontend** | React 18 + **Vite** + `react-router-dom` + Tailwind/shadcn‑ui | **3000** | SPA. Folders are named like Next.js (`app/**/page.tsx`) but routing is plain React Router defined in `frontend/src/App.tsx`. `next` in the root `package.json` is vestigial. |
| **Backend** | **FastAPI** (Python) + SQLModel/SQLAlchemy | **8000** | `python start_backend.py` → `uvicorn main:app`. Swagger at `/docs`. |
| **Database** | **SQLite** `backend/projects.db` (dev default) | – | `USE_SQLITE=true`. Can target MySQL in prod. (`analytics.db` is an empty leftover.) |
| **Browser automation** | Playwright (Chromium) | – | Used *by the backend* to crawl/audit target sites. |

The frontend reads the API base from `frontend/lib/api-config.ts`. On `localhost` it auto‑selects the
**`local`** environment → `http://localhost:8000/api`. The in‑app **Debug** page confirms this wiring:

![Debug & Troubleshooting page](./screenshots/16-debug.png)

> ⚠️ **Backend has no auto‑reload** on Windows (disabled for Playwright subprocess compatibility) — restart `python start_backend.py` after backend changes.

### How to run locally
```bash
# from repo root
npm run dev            # runs backend (start_backend.py) AND frontend (vite) together
# or individually:
npm run dev:backend    # cd backend && python start_backend.py   -> :8000
npm run dev:frontend   # cd frontend && npm run dev (vite)        -> :3000
```

### Authentication model
- JWT **bearer** tokens (`backend/jwt_auth.py`), HS256, 24‑hour expiry. Token + user are stored in
  `sessionStorage`/`localStorage`; `frontend/components/AuthGuard.tsx` redirects unauthenticated users to `/login`.
- A **default admin is auto‑seeded** on every login attempt (`init_admin_user` in `base_routes.py`):
  **`tkadmin@xerago.com` / `Xera@123`** (role `admin`, overridable via `DEFAULT_ADMIN_*` env vars).
  Admins see all projects; non‑admins are scoped to their own email/allowed domain.
- Login also supports **SSO (SAML/OIDC)** and **OTP login** for demo/non‑admin users (`/api/login/send-otp` → `/api/login/verify-otp`).

---

## 3. Route map (the whole app)

Defined in `frontend/src/App.tsx`. Canonical routes + the legacy redirects kept for old links.

| Path | Screenshot | Page / Feature |
|------|-----------|----------------|
| `/login` | `01-login` | Login (password / SSO / OTP) |
| `/signup` | `02-signup` | Self‑signup with email OTP |
| `/` | `03-dashboard` | **Home / Project dashboard** + Smart‑Scan onboarding |
| `/audit` | `04-audit-base` | **Audit Dashboard** (list of all website audits) |
| `/audit` *(live run)* | `05-audit-results-populated` | Live “Diagnosis in Progress” view |
| `/audit` *(completed)* | `05b-audit-results-completed` | **Diagnostic results** (score + issue list) |
| `/audit/environments` | `06-audit-environments` | Environment Audit Details (Prod/Dev/QA) |
| `/audit/controller` | `07-audit-controller` | Audit Scheduler (one‑time / recurring) |
| `/audit-trends` | `08-audit-trends` | Periodic Analysis (no project selected) |
| `/audit-trends/:projectId` | `09-audit-trends-project` | Periodic Analysis (trend charts) |
| `/validate` | `10-validate` | **Validate Dashboard** |
| `/validate/results` | `11-validate-results` | Validate Process (live log + report) |
| `/validate/process/:id` | `12-validate-process-id` | Legacy “Analytics Test” view |
| `/deploy/configure/:id` | `13-deploy-configure-id` | **Deploy** integration wizard (GTM/Adobe/AEP/Tealium) |
| `/deploy/process/:id` | `14-deploy-process-id` | Deploy Process (live deployment monitor) |
| `/deploy/gtm-oauth-callback` | – | Google OAuth landing page (no UI) |
| `/settings` | `15-settings` | Settings (users, integrations, filters, heal mappings, activity) |
| `/debug` | `16-debug` | Debug & Troubleshooting |
| `*` | `17-not-found` | 404 |

**Legacy redirects:** `/xdr` & `/define-goal` → `/audit`; `/auto-tag/*` → `/deploy/*`; `/xrapper/*` → `/validate/*`.
Internally the codebase still uses the old names: **`xrapper` = Validate**, **`auto-tag` = Deploy**.

---

## 4. The end‑to‑end flow

```
                 ┌─────────────────────────────────────────────────────────────┐
                 │                         /  (Dashboard)                       │
                 │   Enter URL → "Diagnose" → Smart Scan detects analytics stack│
                 └───────────────┬─────────────────────────────────────────────┘
                                 │ creates a Project, runs a quick scan
                                 ▼
   ┌──────────────┐   run audit   ┌───────────────────────────┐   view    ┌──────────────────────────┐
   │ /audit       │ ────────────▶ │ /audit (live: in progress)│ ────────▶ │ /audit (results: score + │
   │ (dashboard)  │               │  websocket + polling      │           │ issue taxonomy)          │
   └──────────────┘               └───────────────────────────┘           └─────────┬────────────────┘
                                                                                     │ trends over time
                                                                                     ▼
                                                                         /audit-trends/:projectId
   DESIGN ──────────────▶ DEPLOY ─────────────────────▶ VALIDATE
   (Goals/KPIs spec)      /deploy/configure/:id          /validate → /validate/results
                          → /deploy/process/:id          (re-scan, confirm tags fire)
                          sets tagxpert_status=100        sets validate_status=100
```

Stages are tracked on each project via status flags (`xdrStatus`, `tagxpertStatus`, `validateStatus`) and
a project **stage** (`Design → Deploy → Validate → Complete`). A `BroadcastChannel('project-updates')`
keeps the dashboards’ counters and badges in sync live.

---

## 5. Public pages

### 5.1 Login — `01-login`
![Login](./screenshots/01-login.png)

`frontend/components/new-login.tsx`. Branded split layout. Three ways in:
- **Password** → `POST /api/login` (`{email, password}`) → stores JWT, redirects to `/`.
- **SSO** → fetches providers from `GET /api/public/sso/providers`; SAML/OIDC redirect (returns empty by default in local).
- **Demo User Login OTP** → `POST /api/login/send-otp` → `POST /api/login/verify-otp` (non‑admin only; admins must use password).
- “Remember me” additionally persists the token to `localStorage`. A Privacy‑Policy acknowledgement checkbox gates submit.

### 5.2 Signup — `02-signup`
![Signup](./screenshots/02-signup.png)

Self‑service registration: **Name**, **Domain**, **Email + “Generate OTP”**, **Enter OTP**, **Submit**.
Backed by `POST /api/signup/send-otp` → `POST /api/signup/submit` (organisation‑email enforced; auto‑logs‑in on success).
The **Domain** captured here becomes the user’s `allowed_domain` (used to scope what a non‑admin viewer can audit).

---

## 6. Home / Dashboard — `03-dashboard`
![Dashboard](./screenshots/03-dashboard.png)

`frontend/app/page.tsx`. The control center and the **onboarding entry point**.

- **“Welcome to … Enter URL → Diagnose”** — the smart‑scan wizard. Typing a domain and clicking **Diagnose**:
  1. Auto‑creates a Project (suggests a name + guesses the industry from domain keywords).
  2. Starts a **Quick Analytics Scan** (`POST /api/quick-analytics-scan`) and polls `…/{id}/status` every 500 ms with a circular progress indicator.
  3. On completion shows a **Diagnostic Report** step (`scanResults`) detecting Adobe beacons / Launch container / AEP Web SDK / GTM / GA / Tealium, and persists the detected tool(s) to the project. If multiple stacks are found the user picks one.
  4. From there the user can **Run audit** (opens the *Audit Depth* dialog: single / 10 / 25 / 50 / 100 / all pages — admins get the larger depths) or **Run a URL‑list audit**, then is redirected to `/audit?...`.
- **Overview** stat cards: **Active Websites** (86), **Goals Tracked** (5), **Deploys Initiated**, **Validates Performed** — fed by `GET /api/dashboard-counts`, `…/deploy-status/configurations`, `…/xrapper/validated-projects`, `…/autotag-stats`.
- **Your Website List** — paginated table of all projects (Name, Industry, Platform, Detected Tools, Selected Tool, Status, Stage, Actions) with search + Industry/Stage/Status filters. The eye action opens a **project details** modal; projects can be deleted here.
- A **Welcome modal** (`18-welcome-modal`) auto‑opens once for new users describing the 3‑step flow.

---

## 7. Audit (Diagnose) feature

This is the analytical heart of the product. One React page (`frontend/app/audit/page.tsx`) is a small
state machine with four views: **`dashboard → checking → loading → results`**.

### 7.1 Audit Dashboard — `04-audit-base`
![Audit Dashboard](./screenshots/04-audit-base.png)

- Four KPI cards: **Audit Completed (116), Audit Yet to Start (18), Audit Cancelled (60), Audit Action Needed (103)**.
- **Website Audit Results** table: Website Name, Detected Tools, Selected Tool, Platform, Audited On,
  Overall Score (e.g. *Moderate 73%*), Audit Status (Completed / Yet to start / Cancelled), Result (eye),
  and per‑row **Audit / Re‑Audit** + **Scheduler** buttons.
- Loaded from `GET /api/analytics-presence-audit/dashboard?per_project_limit=30`. Rows that are *In Progress*
  are background‑polled every 5 s and refreshed automatically.

### 7.2 Live audit — “Diagnosis in Progress” — `05-audit-results-populated`
![Audit in progress](./screenshots/05-audit-results-populated.png)

Reached when an audit is launched (or when the page is opened with `fromNewTab=true&auditSessionId=…`).
Shows **Pages Crawled / In Progress / Completed** counters, a live **progress bar**, **Stop Audit** + **Live Result**
buttons, and a streaming **Audit Log**. Completion is detected via a **WebSocket** (`wss://…/ws/audit/{sessionId}`)
*and* an HTTP polling fallback (`GET /api/analytics-presence-audit/{sessionId}/status`, exponential backoff).

### 7.3 Diagnostic results — `05b-audit-results-completed`
![Audit results](./screenshots/05b-audit-results-completed.png)

The completed report (`components/audit-results-real`). For this real audit:
- **Diagnostic Score 73/100** (gauge), **Total Pages Scanned 1**, **Total Issues Found 1**, **Diagnosis On** date.
- **Issue List** organised by a fixed **taxonomy** of tabs, each with a count:
  - **Overview** (all), **Accurate** (tagged correctly & in analytics), **Mistracked** (tagged but wrong),
    **Dark Data** (not tagged, not in analytics), **Unutilized** (tagged but unused).
- **“Connect with GTM / Adobe Launch to enable Auto Heal”** — links the diagnosis to the Deploy/Heal path.
- **Diagnosis scope** chip (e.g. `page_load`), plus **Filter results** by *Heal status / Healed‑or‑rolled‑back‑by / Issue type / Date range*, and **Active heal / Rolled back / Ever healed** counters.
- Reports can be exported as **CSV / Excel / PDF** (role‑gated).

**Backend:** `POST /api/analytics-presence-audit/run` launches Playwright (Chromium), navigates the page(s),
captures network beacons + console, runs interaction probes (clicks/scroll/search) via the
`AdvancedAnalyticsAuditEngine` + `cta_tracking_engine`, and scores each scenario `PASS/WARN/INFO/FAIL`.
The **health score** is a weighted average across categories — *Tag Presence (×1.5), Library Validation (×1.4),
Error Detection (×1.3), Tag Firing Behavior (×1.3), Interaction Tracking (×1.2), Form & Engagement (×1.2),
Tracking Stability (×1.1)* — bands: ≥90 Excellent, ≥75 Good, ≥60 Fair, ≥40 Poor, <40 Critical.

### 7.4 Environment Audit Details — `06-audit-environments`
![Environment audit](./screenshots/06-audit-environments.png)

`/audit/environments?projectId=…`. Manages one project across **Production / Development / QA** URLs.
Table of URL / Environment / Analytics Tool / Platform / Audit Date / **Tag Health** (sortable) / Status / Actions.
Per row you can **Audit / Re‑Audit** and **Download** the latest report (CSV/Excel/PDF). “Edit URLs” sets the
prod/dev/qa URLs. Empty state shown here = *“No environments configured.”* In‑progress rows poll every 5 s.

### 7.5 Audit Scheduler — `07-audit-controller`
![Audit scheduler](./screenshots/07-audit-controller.png)

`/audit/controller`. Create **one‑time** or **recurring (every N days)** audits.
Stat cards (Total / Upcoming / Cancelled / Completed Schedules) + a **Create Schedule** form
(Target URL, Schedule Type, Date & Time, Interval days, Audit Type, **URL Audit List (max 25)** auto‑filled from
prior audits) + an existing‑schedules table with **Run now / Stop**.
**Backend:** `GET/POST /api/audit-schedules`, `PUT /api/audit-schedules/{id}` (stop), `POST /api/audit-schedules/{id}/run-now`.
A backend scheduler loop (started on FastAPI startup) fires due schedules.

### 7.6 Periodic Analysis (trends) — `08-audit-trends`, `09-audit-trends-project`
| No project selected | Populated (per project) |
|---|---|
| ![Trends empty](./screenshots/08-audit-trends.png) | ![Trends populated](./screenshots/09-audit-trends-project.png) |

`/audit-trends/:projectId`. A per‑project **time‑series** of audit health.
Date‑range toggle (**7 days / 3 months / 6 months / Custom**), metric cards (**Latest health score**, **Accurate**,
**Mistracked**, **Dark Data** — each showing the first→last change in range), and two Recharts line charts
(**Health score trend** and **Trend (counts)**). Pure client‑side aggregation over
`GET /api/projects/{id}/analytics-presence-audits`. Variance needs ≥2 audits in range (else “Need 2+ audits”).

---

## 8. Deploy feature (codename *auto‑tag*)

### 8.1 Deploy Configure wizard — `13-deploy-configure-id`
![Deploy configure](./screenshots/13-deploy-configure-id.png)

`/deploy/configure/:id` (`components/auto-tag-configure-form.tsx`). A 2‑step **Credentials → Configuration**
wizard that connects a project to one of four platforms:

- **Adobe Analytics (Launch)** / **AEP (Web SDK)** — Step 1: Client ID/Secret/Scope → exchanged for an Adobe IMS token (`POST /api/adobe/auth/token/dynamic`). Step 2: Org ID, Company ID, existing‑vs‑new property, report suites (Dev/Staging/Prod for Launch) or AEP Sandbox name.
- **Google Tag Manager (GTM)** — shown in the screenshot. **Client‑side ⇄ Server‑side** toggle, **Client ID / Client Secret**, and **“Authenticate with Google”** (full‑page OAuth → `/deploy/gtm-oauth-callback` → `POST /api/autotag/gtm/oauth/exchange` returns a refresh token). Step 2: GTM account/container, workspace, **Measurement ID** (`G‑XXXX`), and for server‑side the web container + tagging‑server URL.
- **Tealium iQ** — single step (Username + Key), then Save → Implement.

**Save** → `POST /api/autotag/configure` (or `/api/autotag/gtm/configure`). **Implement Deploy** →
`POST /api/autotag/dynamic-implementations` (or `/api/autotag/gtm/trigger-implementation`) and navigates to the process page.
Deploy is **product‑gated**: non‑admins get a *“Payment Required / available only for product pack Conqure”* banner.

### 8.2 Deploy Process — `14-deploy-process-id`
![Deploy process](./screenshots/14-deploy-process-id.png)

`/deploy/process/:id?implementationId=…`. Monitors the running deployment, polling
`GET /api/autotag/implementation-status/{id}` every 3 s. Shows a colour‑coded **Deploy Log** and a **step checklist**
(e.g. for GTM: Authentication Validated → Workspace Verified → Data‑Layer Variables → Triggers → Base Google Tag →
GA4 Event Tags → Version Created → Published). On success it renders platform‑specific install artifacts:
- **Adobe Launch**: a copyable `<script async>` embed tag + links to the Adobe Experience Cloud Debugger.
- **GTM**: a deployment summary (events covered, GA4 tags, triggers, variables created).
- **AEP Web SDK**: a datastream‑configuration follow‑up form (Dev/Staging/Prod datastream suites).

Completion sets `tagxpert_status = 100` and a **“Manual Step Required”** modal sends the user on to **Validate**.

---

## 9. Validate feature (codename *xrapper*)

### 9.1 Validate Dashboard — `10-validate`
![Validate dashboard](./screenshots/10-validate.png)

`/validate`. Lists projects **eligible for validation** (stage `Validate` or `Complete`) — which is why it shows
*“No projects found”* on this dataset (the seeded projects are still in the `Design` stage). Two stat cards
(**Validation Initiated**, **Projects Validated**) and a table (Project Name, Analytics Tool, Platform, Industry,
Status, Created Date, **View**, **Validate**). Clicking **Validate** kicks off a **synchronous** run
(`POST /api/validation/validate-sync`, or `/api/validation/validate-gtm` for GTM) and routes to the results page.
A health banner warns if the Python validation service is unreachable (`GET /api/validation/health`).

### 9.2 Validate Process (live) — `11-validate-results`
![Validate process](./screenshots/11-validate-results.png)

`/validate/results`. The real live‑run screen: a left **“validate Log Data”** feed (polls `GET /api/validation/logs`
every 2 s) and a right **Validation Results** panel with **Rerun** / **Abort**. On completion it fetches
`GET /api/validation/results`, renders an overall **Validated / Issues Found** badge, four counters
(Total / Scanned / Failed / Passed pages), and a per‑URL **Detailed Validation Issues** accordion, then sets
`validate_status = 100`.

### 9.3 Validate Process (legacy) — `12-validate-process-id`
![Validate legacy](./screenshots/12-validate-process-id.png)

`/validate/process/:id`. An older two‑pane “Analytics Test” view (logs + an embedded live website preview iframe).
Largely a demo/placeholder today — the live experience is `/validate/results` (9.2). Kept for backward links.

---

## 10. Settings — `15-settings`
![Settings](./screenshots/15-settings.png)

`/settings`. Tabbed admin hub:
- **User Management** (admin) — full user CRUD, roles (Admin/Editor/Viewer), activate/deactivate, bulk delete (your own account is protected). `GET/POST/PUT /api/users`, `PATCH /api/users/{id}/status`, `DELETE /api/users/{id}`.
- **Integrations** (shown) — cards for **SSO** (SAML/OIDC config), **Web Proxy** (proxy list `host:port:user:pass` used for scanning/CTA analysis + an *Inactive Pixel Archive* auto‑archive option), and **Heal Mappings**. `GET/PUT /api/settings/integrations/web-proxy`, `…/inactive-pixel-archive`.
- **Interaction Filters** (admin) — tune how audit scenarios map into the taxonomy categories (`/api/audit/interaction-filters`).
- **Heal Mappings** (admin) — configure **Auto‑Heal** interaction triggers, scenario→interaction mappings, and path roots (`/api/heal/interaction-mappings`).
- **Activity** — audit/activity log (`GET /api/activity`).
- **Password Change** — for non‑admins (`POST /api/users/change-password`).

---

## 11. Utility pages
- **Debug — `16-debug`** — environment/API diagnostics, a backend health test (`GET /api/health`), and a session/local‑storage inspector. Handy for confirming the frontend is pointed at `http://localhost:8000/api`.
- **404 — `17-not-found`** — friendly not‑found with **Back to Dashboard** / **Go to Audit**.

---

## 12. Backend reference (FastAPI, `:8000`)

`backend/main.py` builds the app (`title="Project Management API with Adobe AEP Integration + … XRapper Analytics", v1.4.0`) and includes routers:

| Router (prefix) | Responsibility | Representative endpoints |
|---|---|---|
| `base_routes` (`/api`) | Auth, users, projects, dashboard counts, reference data, **analytics‑presence audit**, schedules | `/login`, `/projects`, `/dashboard-counts`, `/analytics-presence-audit/run`, `/audit-schedules` |
| `quick_scan_routes` (`/api`) | Dashboard **Smart Scan** (stack detection) | `/quick-analytics-scan`, `…/{id}/status`, `…/{id}/results` |
| `diagnosis_routes` (`/api/diagnosis`) | Per‑platform diagnosis capabilities | `/capabilities?audit_type=launch\|gtm\|aep_websdk` |
| `autotag_routes` (`/api/autotag`) | **Deploy**: Adobe Launch/Reactor + GTM tag generation, Auto‑Heal | `/configure`, `/gtm/oauth/*`, `/gtm/configure`, `/trigger-implementation`, `/implementation-status/{id}`, `/adobe/heal-*` |
| `adobe_aep_routes` (`/api/adobe`) | Adobe IMS auth + Reactor properties/extensions/rules | `/auth/token/dynamic`, `/reactor/companies/{id}/properties/list`, `/properties` |
| `heal_interaction_routes` (`/api/heal`) | Auto‑Heal mapping config | `/interaction-mappings` |
| `audit_interaction_filter_routes` (`/api/audit`) | Audit taxonomy/filter config | `/interaction-filters`, `…/keys`, `…/mappings` |
| `mapping_routes` (`/api`) | Goal↔KPI↔metric taxonomy graph, project “complete details” | `/map-goal-kpi-category`, `/projects/{id}/complete-details` |
| `websocket_routes` (`/ws`) | Real‑time audit progress | `WS /ws/audit/{sessionId}`, `GET /ws/audit/{id}/logs` |
| Validation service (`/api/validation`) | **Validate** (XRapper) | `/validate-sync`, `/validate-gtm`, `/logs`, `/results`, `/health`, `/abort` |

**Real‑time channel:** during an audit the backend broadcasts `audit_status_update`, `scenario_update`, and
`audit_completed` messages over `WS /ws/audit/{sessionId}`; the frontend also has an HTTP polling fallback.

---

## 13. Screenshot index

| # | File | Page |
|---|------|------|
| 01 | `01-login.png` | Login |
| 02 | `02-signup.png` | Signup |
| 03 | `03-dashboard.png` | Dashboard / Home |
| 04 | `04-audit-base.png` | Audit Dashboard |
| 05 | `05-audit-results-populated.png` | Audit — live “Diagnosis in Progress” |
| 05b | `05b-audit-results-completed.png` | Audit — completed diagnostic results |
| 06 | `06-audit-environments.png` | Environment Audit Details |
| 07 | `07-audit-controller.png` | Audit Scheduler |
| 08 | `08-audit-trends.png` | Periodic Analysis (no project) |
| 09 | `09-audit-trends-project.png` | Periodic Analysis (charts) |
| 10 | `10-validate.png` | Validate Dashboard |
| 11 | `11-validate-results.png` | Validate Process (live) |
| 12 | `12-validate-process-id.png` | Validate Process (legacy) |
| 13 | `13-deploy-configure-id.png` | Deploy Configure wizard |
| 14 | `14-deploy-process-id.png` | Deploy Process |
| 15 | `15-settings.png` | Settings |
| 16 | `16-debug.png` | Debug & Troubleshooting |
| 17 | `17-not-found.png` | 404 |
| 18 | `18-welcome-modal.png` | Welcome / onboarding modal |

---

## 14. Notes & caveats observed during capture
- The app uses **React 18 StrictMode** in dev, which double‑mounts components — data‑heavy pages (dashboard/audit/validate) briefly flash a loading state on mount before settling.
- **Validate** shows *“No projects found”* with the current seed data because no project has reached the `Validate`/`Complete` stage yet — it is a genuine filtered‑empty state, not an error.
- `/deploy/configure/:id` and the deploy process pages render real wizards even with empty `autotag` tables, because they’re configuration UIs (data is created as you go).
- Screenshots were taken at 1440×900, full‑page, as the seeded admin `tkadmin@xerago.com`.
