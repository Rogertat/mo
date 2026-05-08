## Technical Architecture Document (TAD) — Accelerator XDR Web Application

**Version:** v2.1.0  
**Last Updated:** 2026-05-06  
**BMAD Metadata:** { "process": "BMAD", "doc_type": "TAD", "system": "Accelerator XDR", "source_of_truth": true }  

---

## 1. Introduction

This document describes the current technical architecture of
Accelerator XDR. The application supports project-driven analytics
governance, XDR management, quick analytics scanning, validation/audit
workflows, and controlled deployment orchestration for Adobe and GTM
integrations.

The stack is a React + TypeScript web frontend (SPA) with a FastAPI
backend and a SQLModel/SQLAlchemy data layer backed primarily by MySQL.
Browser automation and validation are powered by Playwright-based
services, with real-time updates delivered over WebSocket channels.

Note on frontend build targets:
- The primary dev/build workflow is Vite + React (see `frontend/vite.config.ts` and `frontend/package.json` scripts).
- A `frontend/next.config.mjs` exists in the repository and some components use Next-specific imports; treat this as an implementation artifact/alternate build target unless the runtime is explicitly switched to Next.js.

\-\--

\## 2. High-Level Architecture

\`\`\` +\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+ \| Web Browser \| \<\--\> \|
React + TypeScript \| \<\--\> \| FastAPI Backend \| \<\--\> \|
MySQL (primary) / SQLite (optional) \| \| (User Client) \| \| (Vite SPA + React Router) \| \|
(Python + APIs) \| \| SQLModel \| +\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+ \| \| \\ \| \| \\ v v v
+\-\-\-\-\-\-\-\-\-\--+ +\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+ \| Playwright\| \|WebSocket\| \|
External APIs \| \| Scan/Audit\| \| Manager \| \| Adobe + GTM APIs \|
+\-\-\-\-\-\-\-\-\-\--+ +\-\-\-\-\-\-\-\--+
+\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\-\--+ \`\`\`

\-\--

\## 3. Core Components

\### 3.1 Backend (FastAPI)

Primary files: \`backend/main.py\`, \`backend/routers/\*\`,
\`backend/services/\*\`, \`backend/models.py\`.

\- API orchestration, routing, health/status endpoints, middleware
setup. - Integration of base routes, mapping routes, autotag routes,
websocket routes, and validation routes. - Real-time
scan/audit/implementation progress handling. - Startup scheduler loop
for scheduled audit processing. - Optional admin panel integration and
operational diagnostics.

\### 3.2 Frontend (React + TypeScript SPA)

Primary path: \`frontend/\`.

\- Vite-powered React SPA.
\- Client-side routing via \`react-router-dom\` (pages organized under \`frontend/app/\` as a convention).
\- State and server data patterns through React Query + context/hook usage.
\- UI built with Tailwind + Radix/Shadcn component patterns.
\- Modules for project creation, XDR, auto-tag, validation, audit, trends, settings, and export utilities.
\- API interaction through \`frontend/lib/api/\*\` clients and service wrappers (e.g., WebSocket client in \`frontend/services/audit-websocket.ts\`).

\### 3.3 Data Layer (SQLModel + MySQL; optional SQLite)

Primary files: \`backend/models.py\`, \`backend/database.py\`,
\`backend/migrations/\*\`.

Persistence:
\- Primary datastore: MySQL via SQLAlchemy engine (see \`backend/database.py\`).
\- Optional local mode: SQLite when \`USE_SQLITE=true\` is set.

Key persisted domains include:

\- Identity/governance: \`users\`, \`signup_requests\`,
\`activity_logs\`, \`integration_settings\`. - Project/XDR:
\`projects\`, \`project_complete_details\`, mappings for
goals/KPIs/metrics/dimensions/events. - Deployment: \`autotag\`,
\`autotag_configure\`, \`deploy_requests\`. - Audit/validation:
\`audits\`, \`audit_logs\`, \`audit_session_logs\`,
\`analytics_presence_audits\`, \`analytics_presence_scenarios\`,
\`audit_schedules\`.

JSON columns are used for flexible artifacts such as XDR payloads, data
layer structures, audit evidence, and implementation metadata.

\### 3.4 Deployment Integrations

Deployment orchestration is implemented primarily under
\`backend/routers/autotag_routes.py\` and related services.

\- \*\*Adobe path:\*\* OAuth, property/extension workflows, and
implementation tracking. - \*\*GTM path:\*\* OAuth start/exchange,
account/container/client discovery, config persistence, and deploy
trigger. - \*\*Deploy request governance:\*\* request creation,
readiness checks, review status, controlled deploy endpoints.

\### 3.5 Scan, Validation, and Audit Services

Key services include:

\- \`services/quick_analytics_scan_service.py\` for fast analytics
presence detection. - \`services/gtm_validation_service.py\` for GTM/GA4
validation output. - \`services/comprehensive_audit_service.py\` for
multi-depth audits. - \`services/form_tracking_engine.py\`,
\`services/cta_tracking_engine.py\`,
\`services/scroll_depth_analyzer.py\`,
\`services/page404_tracking_engine.py\`. - \`services/url_crawler.py\`
and realtime logging support through \`services/audit_logger.py\` and
\`services/real_time_audit_monitor.py\`.

\### 3.6 Realtime and Scheduler

\- \`backend/websocket_manager.py\` and
\`backend/routers/websocket_routes.py\` support live progress/event
streaming (with best-effort auth and an HTTP log fallback). - \`services/audit_scheduler_service.py\` runs schedule-based
audit triggering. - Main application startup/shutdown lifecycle manages
scheduler tasks.

\### 3.7 Admin, Remote Execution, and Operational Diagnostics (Implemented)

\- Optional SQLAdmin panel mounted at \`/admin\` when dependencies are available (see \`backend/admin.py\` and setup in \`backend/main.py\`).
\- Admin diagnostic endpoint(s) (e.g., \`/api/admin/status\`).
\- Optional noVNC/VNC management endpoints on non-Windows deployments (\`/api/v1/novnc/*\`) to support GUI-based browser validation/diagnostics.
\- Health endpoints for service + database + connection pool (\`/health\`, \`/health/db\`, \`/health/pool\`).

\### 3.8 Authentication Modes (Implemented)

\- Password-based login.
\- OTP-based signup verification and OTP-based login (email OTP send/verify) implemented in API routes.
\- Optional SSO discovery endpoints for the frontend login UI (providers list + token verify; may be unconfigured in some deployments).

\-\--

\## 4. Current Data and Control Flows

\### 4.1 Project + Quick Scan

1\. Frontend submits project metadata and URLs. 2. Backend persists
project and linked details. 3. Quick scan service runs Playwright-based
detection and stores/returns summary. 4. UI displays baseline tool
presence and readiness indicators.

\### 4.2 XDR Definition

1\. User maps goals -\> KPI categories -\> KPIs -\>
metrics/dimensions/events. 2. Backend stores structured mappings and
project-level XDR JSON (\`xdr_excel_json\` and related structures). 3.
Project status fields are updated for readiness flows.

\### 4.3 Deployment (Adobe / GTM)

1\. User configures deployment credentials and target settings. 2.
Backend validates credentials and environment-specific requirements. 3.
Optional deploy-request workflow is created/reviewed. 4. Implementation
trigger starts orchestration and status tracking. 5. Progress/status
APIs and WebSocket events feed UI updates.

\### 4.4 Validation and Comprehensive Audit

1\. User initiates validation or audit with depth/scope parameters. 2.
URL discovery and browser automation execute checks. 3. Results and
issue logs are written to audit tables/JSON payloads. 4. Session logs
and status events stream to UI in near real-time. 5. Summary and
detailed outputs are available for export/reporting.

\### 4.5 Scheduled Audit

1\. User creates schedule entries (one-time or interval-based). 2.
Scheduler loop picks due schedules and triggers audit execution. 3.
\`last_run_at\`, \`next_run_at\`, and run status are persisted for
operations tracking.

\-\--

\## 5. Technology Stack (Implemented)

\### 5.1 Backend

\- FastAPI, Starlette middleware, Uvicorn. - SQLModel + SQLAlchemy. -
Playwright for browser automation. - httpx/requests for external API
calls. - Optional Celery/Redis dependencies exist in requirements;
current main runtime uses direct async processing for core integrated
flows.

\### 5.2 Frontend

\- React 18 + TypeScript + Vite.
\- \`react-router-dom\` for SPA routing.
\- Tailwind CSS and Radix/Shadcn UI components.
\- React Query, React Hook Form, Zod.
\- Recharts and document/export helper libraries (\`xlsx\`, \`jspdf\`, \`docx\`).

\### 5.3 Integrations

\- Adobe IMS / Reactor API endpoints for Adobe implementation workflows.
\- Adobe AEP integration surface may be mounted under \`/adobe\` when enabled by backend configuration.
\- Google Tag Manager APIs for GTM OAuth and configuration/deployment actions.
\- WebSocket transport for realtime progress.
\- noVNC/VNC management (non-Windows) for GUI-based remote validation support.

\-\--

\## 6. Security and Reliability Considerations

\### 6.1 Security

\- Authentication/session middleware and role-aware endpoint
protection. - Credential handling via API payload controls and
server-side validation. - CORS restrictions and validation schemas for
request hygiene. - Activity and operational logs for traceability.

\### 6.2 Reliability

\- Health endpoints (\`/health\`, \`/health/db\`, \`/health/pool\`) for
operations. - Structured status/progress endpoints for long-running
implementations. - Error handling around browser automation, network,
and credential workflows. - Scheduler startup/shutdown lifecycle
control.

\### 6.3 Maintainability

\- Service-oriented backend layout with focused modules. - Strongly
typed frontend/backend contracts where feasible. - Migration-backed
schema evolution and explicit model definitions. - Dedicated tests in
\`backend/tests/\` and \`frontend/tests/\`.

\-\--

\## 7. Known Architecture Notes

\- Legacy naming (\`autotag\`, Adobe-oriented field names) remains in
parts of schema/routes for backward compatibility. - Both Adobe and GTM
flows coexist; not all paths are enforced uniformly by a single
abstraction layer yet. - Requirements include some optional/legacy
dependencies; deployment environments should validate active runtime
profile.

\-\--

\## 8. Document Control

\### Version History

\- 1.0.0: Initial architecture document. - 2.0.0: Expanded architecture
narrative. - 2.1.0: Alignment with current Vite frontend, GTM+Adobe
deploy flows, scheduler, and updated audit/validation architecture.

\*\*Review Status:\*\* Updated \*\*Next Review Date:\*\* Quarterly

---

**BMAD Footer / Signature:** XERAGO · BMAD Governed Document · TAD v2.1.0 · 2026-05-06
