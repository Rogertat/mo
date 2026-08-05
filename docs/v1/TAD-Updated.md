# Technical Architecture Document (TAD)
## Accelerator XDR Web Application

**Version:** 2.4.0  
**Date:** 2026-05-12  
**Author:** Xelera Team  
**Status:** Active  

**Next review:** Quarterly  

---

## 1. Introduction

This document describes the technical architecture of Accelerator XDR.
The application supports project-driven analytics governance, XDR
management, quick analytics scanning, validation and audit workflows,
and controlled deployment orchestration for Adobe Launch, Adobe
Experience Platform (AEP), and GTM integrations.

The stack is a **Vite-built React + TypeScript single-page application**
with **React Router** for client-side navigation, a **FastAPI** backend,
and a **SQLModel** persistence layer. Browser automation and validation
use **Playwright**; long-running work surfaces progress through
**WebSockets** and complementary HTTP status APIs.

The SPA is served from `frontend/index.html` with entry
`frontend/src/main.tsx`. Dependencies and scripts are declared in
`frontend/package.json` (`vite`, `vite build`, `@vitejs/plugin-react`,
`react-router-dom`). A `frontend/app/` tree and `next.config.mjs` may
still exist from an earlier layout; the **supported** UI path is the
Vite SPA—see §7.

Architecture diagrams in this document omit remote desktop viewing
(noVNC/VNC). That capability is not part of the supported product
surface; related code may remain only for maintenance traceability.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    U[Web Browser User Client] --> F[Vite React SPA]
    F --> B[FastAPI Backend main.py]
    B --> A[Mounted Adobe App app.py at /adobe]
    B --> D[(MySQL or SQLite via SQLModel)]
    B --> W[WebSocket Manager and Routes]
    B --> P[Playwright Audit and Validation Engines]
    B --> I[Adobe Launch and AEP APIs]
    B --> G[GTM APIs]
    B --> X[Proxy Provider via proxies.txt configuration]
```

---

## 3. Core Components

### 3.1 Backend (FastAPI)

Primary files: `backend/main.py`, `backend/routers/*`,
`backend/services/*`, `backend/models.py`.

- API orchestration, routing, health and status endpoints, middleware.
- Base routes, mapping routes, autotag routes, WebSocket routes, and
  validation routes.
- Real-time scan, audit, and implementation progress handling.
- **Dual runtime:** `backend/main.py` is the primary API surface; an
  Adobe-focused application from `backend/app.py` is mounted under
  `/adobe`.
- Optional Celery-based analytics routing when
  `QUANTIX_ENABLE_CELERY` is enabled.

A standalone `audit_scheduler_service.py` loop is not documented here
as a required core component; scheduled audit behavior may be partial
depending on deployment and routes—see §3.6 and §4.5.

### 3.2 Frontend (Vite + React + TypeScript)

Primary path: `frontend/`.

- **Build and dev:** Vite (`vite`, `vite build`, `vite.config.ts`).
- **Entry:** `index.html` loads `src/main.tsx`.
- **Routing:** `react-router-dom`, route tree in `frontend/src/App.tsx`
  (with layout and legacy redirects as implemented).
- **State and data:** TanStack React Query, React context, and hooks.
- **UI:** Tailwind CSS, Radix primitives, and Shadcn-style components
  under `frontend/components/` and related `frontend/src/` modules.
- **Backend calls:** `frontend/lib/api/*` clients target the FastAPI
  API (origin or base URL from environment configuration).

### 3.3 Data Layer (SQLModel + MySQL/SQLite)

Primary files: `backend/models.py`, `backend/database.py`,
`backend/migrations/*`.

Key persisted domains include:

- Identity and governance: `users`, `signup_requests`, `activity_logs`,
  `integration_settings`.
- Project and XDR: `projects`, `project_complete_details`, mappings for
  goals, KPIs, metrics, dimensions, and events.
- Deployment: `autotag`, `autotag_configure`, `deploy_requests`.
- Audit and validation: `audits`, `audit_logs`, `audit_session_logs`,
  `analytics_presence_audits`, `analytics_presence_scenarios`,
  `audit_schedules`.

JSON columns hold flexible payloads (XDR exports, data layer shapes,
audit evidence, implementation metadata). The repository centers on
**MySQL** in typical deployments with **SQLite** as a supported option
(for example when `USE_SQLITE` is set); PostgreSQL is not the primary
documented path in this codebase.

### 3.4 Deployment Integrations

Deployment orchestration lives primarily under
`backend/routers/autotag_routes.py` and related services.

- **Adobe Launch / AEP:** OAuth, property and extension workflows,
  implementation state tracking.
- **GTM:** OAuth start and exchange, account and container discovery,
  configuration persistence, deploy triggers.
- **Governance:** Deploy requests, readiness checks, review status, and
  controlled deploy endpoints remain part of the intended model; many
  live flows also support **direct** configure-and-trigger execution
  where the product exposes it.

**Detailed GTM feature documentation:** See [GTM-Features-Overview.md](./GTM-Features-Overview.md)
and module docs [GTM-Analytics-Audit.md](./GTM-Analytics-Audit.md),
[Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md),
[Auto-Heal.md](./Auto-Heal.md).

**Detailed Adobe feature documentation:** See [Adobe-Features-Overview.md](./Adobe-Features-Overview.md),
[Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) (Launch-first roadmap),
[Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md),
[Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md).

### 3.5 Scan, Validation, and Audit Services

Key modules include:

- `services/quick_analytics_scan_service.py` — quick analytics presence.
- `services/gtm_validation_service.py` — GTM/GA4-oriented validation.
- `services/comprehensive_audit_service.py` — multi-depth audits.
- `services/form_tracking_engine.py`, `services/cta_tracking_engine.py`,
  `services/scroll_depth_analyzer.py`,
  `services/page404_tracking_engine.py`.
- `services/url_crawler.py` with `services/audit_logger.py` and
  `services/real_time_audit_monitor.py` for live logging.
- `services/advanced_analytics_audit_engine.py` — optional proxy routing
  and `enable_proxy_rotation`.

GTM audit mode (`audit_type: "gtm"`) is documented in
[GTM-Analytics-Audit.md](./GTM-Analytics-Audit.md). Auto-Heal remediation
from audit results is documented in [Auto-Heal.md](./Auto-Heal.md).

Adobe Launch and AEP Web SDK diagnostics (`audit_type: "launch"` /
`aep_websdk`) are documented in
[Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md).
**Adobe Launch is prioritized first** for Auto-Heal (see
[Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md)).
Adobe Auto-Heal (partial + target design) is in
[Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md).

### 3.6 Realtime and Scheduler

- `backend/websocket_manager.py` and
  `backend/routers/websocket_routes.py` stream progress and events.
- Helper endpoints support connection status and broadcast patterns.
- Primary audit and validation UX is **run-now** with **polling** and
  WebSocket updates.
- **Scheduled audits** (one-time or interval) exist in the data model
  and routes where enabled; maturity of scheduler UX and automation may
  vary by build and configuration.

---

## 4. Current Data and Control Flows

### 4.0 Diagrams

```mermaid
sequenceDiagram
    participant UI as Vite React SPA
    participant API as FastAPI Backend
    participant WS as WebSocket Manager
    participant AUD as Audit Services
    participant PX as Proxy Route (external provider context; WEBSHARE-supported)
    participant SITE as Target Website
    participant DB as MySQL/SQLite

    UI->>API: Start audit request (enable_proxy_rotation optional)
    API->>AUD: Run comprehensive audit
    AUD->>WS: Emit realtime status/log updates
    WS-->>UI: Stream progress events
    AUD->>PX: Optional proxy preflight and route setup
    AUD->>SITE: Crawl and validate target pages
    AUD->>DB: Persist audit results and logs
    API-->>UI: Return status/result handles
    UI->>API: Poll status/result endpoints (active UX path)
```

```mermaid
flowchart TD
    RQ[Audit Run Request] --> CFG{enable_proxy_rotation}
    CFG -- Yes --> PF[Proxy Preflight and Connectivity Check]
    PF --> PR[Run via Proxy Route]
    PR --> ROT{Proxy Failure}
    ROT -- Yes --> SW[Rotate Proxy and Retry]
    SW --> PR
    ROT -- No --> RUN[Continue Audit Execution]
    CFG -- No --> DIRECT[Run Without Proxy]
    DIRECT --> RUN
    SW --> FB[Fallback to No-Proxy if Needed]
    FB --> RUN
    RUN --> WS2[Realtime WebSocket Updates]
    RUN --> POLL[Status/Polling Endpoints]
    RUN --> SAVE[Persist Results]
```

```mermaid
flowchart LR
    FE[Vite React SPA] --> BE[FastAPI main.py Runtime]
    BE --> AD[Mounted Adobe Runtime /adobe]
    BE --> CEL{QUANTIX_ENABLE_CELERY}
    CEL -- true --> C1[Celery Analytics Routes and Workers]
    CEL -- false --> C2[In-Process Async Run-Now Path]
    BE --> DB2[(USE_SQLITE true: SQLite)]
    BE --> DB3[(USE_SQLITE false: MySQL)]
    BE --> ENV[ENVIRONMENT-based startup behavior]
```

### 4.1 Project + Quick Scan

1. Frontend submits project metadata and URLs.
2. Backend persists the project and linked details.
3. Quick scan runs Playwright-based detection and returns or stores a
   summary.
4. UI shows baseline tool presence and readiness.

### 4.2 XDR Definition

1. User maps goals to KPI categories, KPIs, metrics, dimensions, and
   events.
2. Backend stores structured mappings and project-level XDR JSON
   (`xdr_excel_json` and related fields).
3. Project status fields advance readiness workflows.

### 4.3 Deployment (Adobe Launch / AEP / GTM)

1. User configures deployment credentials and targets.
2. Backend validates credentials and environment rules.
3. Many paths proceed to direct configure-and-trigger execution.
4. Queue-and-review governance remains available where wired in the
   product.
5. Progress and status use HTTP APIs and WebSocket events.

### 4.4 Validation and Comprehensive Audit

1. User starts validation or audit with depth and scope parameters.
2. URL discovery and browser automation run checks.
3. Results and issues persist to audit tables and JSON payloads.
4. Session logs and status events stream over WebSocket; polling
   endpoints remain part of the active UX path.
5. Summary and detail views support export and reporting.

### 4.5 Scheduled Audit

1. User or operator defines schedule entries (one-time or interval).
2. Due schedules trigger audit execution when scheduler integration is
   active (`backend/core/audit/scheduler.py` polls `AuditScheduleDB`
   every 30s in the API process).
3. `last_run_at`, `next_run_at`, and run status persist for operations.
4. Durable Deep/Page work (when `AUDIT_DEEP_DURABLE_ORCHESTRATION` is on)
   is executed by Celery workers via Redis after `ScanRouter` admission —
   not by Celery Beat. See
   [AUDIT_SCHEDULER_CELERY_REDIS.md](../v2/AUDIT_SCHEDULER_CELERY_REDIS.md).

---

## 5. Technology Stack (Implemented)

### 5.1 Backend

- FastAPI, Starlette middleware, Uvicorn.
- SQLModel and SQLAlchemy.
- Playwright for browser automation.
- `httpx` and `requests` for outbound HTTP.
- Celery and Redis appear in requirements; use is **environment-gated**.
  In-process async execution is the default; Celery task routing applies
  when `QUANTIX_ENABLE_CELERY` is true.
- Other important flags include `ENVIRONMENT` and `USE_SQLITE`.

**Operational caveat:** more than one startup style exists (`main.py`
versus `app.py` entrypoints in scripts). Operators should follow the
runbook for their environment rather than assuming a single launcher.

### 5.2 Frontend

- Vite (see `frontend/package.json` for `vite` and
  `@vitejs/plugin-react` versions).
- React 18 and TypeScript.
- React Router for navigation.
- Tailwind CSS, Radix, and Shadcn-style components.
- React Query, React Hook Form, and Zod.
- Document and export helpers (`xlsx`, `jspdf`, `docx`, and related
  packages as listed in `frontend/package.json`).

### 5.3 Integrations

- Adobe IMS and Reactor APIs for Launch and AEP-oriented workflows.
- Google Tag Manager APIs for OAuth and configuration or deployment.
- WebSockets for realtime progress.
- File-backed proxy lists (`phase3/proxies.txt` or `proxies.txt`) with
  rotation, preflight checks, retries, and no-proxy fallback in the
  advanced audit engine.

**Proxy providers:** vendor names such as WEBSHARE refer to **external**
configuration and credential files. Application code stays
provider-agnostic.

---

## 6. Security and Reliability Considerations

### 6.1 Security

- Backend registration, login, and password hashing.
- WebSocket API key checks on relevant routes.
- Server-side validation and payload controls on sensitive flows.
- Activity and operational logs for traceability.

**Limits today:** demo and staging UIs may rely on **client-side**
session gating. Role-aware protection is not uniform across every HTTP
surface.

**Direction:** production deployments should move toward
server-enforced sessions and consistent RBAC on protected route groups.

### 6.2 Reliability

- Health endpoints: `/health`, `/health/db`, `/health/pool`.
- Status and progress endpoints for long-running jobs.
- Defensive handling around browser automation, network faults, and
  credential failures.
- Audit proxy path: rotate, retry, then continue without proxy when
  needed.

**Limits:** reliability shifts with Celery versus in-process mode.
External sites, DNS, and proxies change crawl depth and timing.

### 6.3 Maintainability

- Service-oriented backend modules.
- Typed contracts where practical between UI and API.
- Alembic-style migrations under `backend/migrations/` with explicit
  models.
- Automated tests under `backend/tests/` and `frontend/tests/`.

**Observability:** `websocket_manager` and `audit_logger` propagate live
audit state; response and system logging add deploy and audit traces,
including proxy mode transitions when enabled.

---

## 7. Known Architecture Notes

- Legacy names (`autotag`, Adobe-specific columns) remain for backward
  compatibility.
- Adobe Launch/AEP and GTM paths do not all have identical maturity.
- Proxy vendor identity is configuration-driven, not hardcoded.
- noVNC/VNC code may still exist for historical reasons; it is **not**
  part of the supported architecture.
- Optional dependencies in `requirements.txt` mean environments must
  pin what they actually run.
- Demo login paths are not a substitute for production authentication
  expectations.
- **Frontend residue:** `frontend/app/` and `next.config.mjs` may be
  leftovers from an older Next.js-oriented tree. The **authoritative**
  delivery path is the Vite SPA (`index.html` → `src/main.tsx`).
  Removing unused files is a hygiene task, not a runtime requirement.

---

## 8. Document Control

### Version History

- 1.0.0 — Initial architecture document.
- 2.0.0 — Expanded narrative.
- 2.1.0 — Vite-oriented frontend with Adobe and GTM framing.
- 2.2.0 — Dual-backend clarity, proxy audit routing, noVNC scope
  clarification, auth and reliability notes; intermediate frontend
  narrative briefly referenced Next.js App Router.
- 2.3.0 — Frontend corrected to **Vite + React Router** with repository
  alignment; diagrams and stack sections updated; residue called out in
  §7.
- **2.4.0** — Editorial pass: production **Active** status, removal of
  inline update callouts, tightened prose, version history wording
  without internal audit-process references.
