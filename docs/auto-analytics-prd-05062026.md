## Product Requirements Document (PRD) — Accelerator XDR

**Version:** v1.0  
**Last Updated:** 2026-05-06  
**BMAD Metadata:** { "process": "BMAD", "doc_type": "PRD", "system": "Accelerator XDR", "source_of_truth": true }  

---

## 1. Executive Summary

This Product Requirements Document reflects the current Accelerator XDR
platform implementation. The product enables teams to manage analytics
requirements (XDR), detect analytics implementations, validate
production behavior through crawl-based checks, and orchestrate
deployment workflows for Adobe and GTM tag management.

The platform supports the full lifecycle from **business goal -> KPI
mapping -> event specifications -> deployment readiness ->
validation/audit evidence** with real-time progress tracking and
exportable outputs.

---

## 2. Business Objective & Value Proposition

### 2.1 Objective

Provide a unified system to:

- Define and maintain structured analytics requirements per project.
- Validate observed site behavior against expected measurement
  requirements.
- Enable governed deployment execution for Adobe and GTM
  configurations.
- Track implementation and audit readiness using project-level status
  and logs.

### 2.2 Business Value

- **Requirements Governance:** Standardized XDR structure for goals,
  KPIs, metrics, dimensions, and events.
- **Faster QA Cycles:** Automated quick scan + validation + audit reduce
  manual checking effort.
- **Deployment Confidence:** Request/review/deploy flow improves release
  governance and accountability.
- **Operational Visibility:** Real-time status updates, historical logs,
  and persisted run artifacts.
- **Cross-Stack Coverage:** Supports Adobe-focused and
  GTM/GA4-oriented implementation patterns.

---

## 3. Current State and Users

### 3.1 Current Problems Solved

- Fragmented analytics specification across disconnected documents.
- Inconsistent interpretation of KPIs/events during implementation.
- Manual and non-repeatable validation of tracking quality.
- Missing operational traceability for deployment and audit activities.

### 3.2 Target Users

- Analytics Engineers / Tagging Specialists.
- Marketing Operations and Digital Analytics Leads.
- Project/Delivery Managers monitoring implementation readiness.
- Review/Approval stakeholders involved in deployment governance.

---

## 4. Product Scope (Current Version)

### 4.1 Core Platform Capabilities

- Project management with environment URLs and metadata.
- XDR definition and persistence (including technical event specification
  fields).
- Quick analytics presence scan (Adobe, AEP Web SDK signals, GTM/GA,
  Tealium detection indicators).
- Validation pipelines including GTM/GA4 validation and XRapper
  validation endpoints.
- Comprehensive multi-depth audit (presence, form/CTA/scroll, 404
  checks, and session logs).
- Deployment configuration and execution workflows (Adobe + GTM).
- Deploy request queue with review and controlled execution endpoints.
- Real-time progress updates via WebSocket for long-running operations.
- Optional admin interface for operations and data inspection.
- Optional remote browser execution support for GUI-based validation via a web-accessible VNC/noVNC surface (non-Windows deployments).

---

## 5. Functional Requirements

### 5.1 Project and Lifecycle Management

- Multi-step project setup with domain URLs (prod/dev/qa), platform,
  industry, tool metadata.
- Project status fields for XDR, tagging/deploy, and validation
  readiness.
- Project-level details page aggregating XDR, scan, audit, validation,
  and implementation outputs.

### 5.2 XDR Management

- Goal, KPI category, KPI, metric, and dimension mapping flows.
- Event definition with technical fields (trigger, data layer event
  name/path, visibility, scope).
- Support for optional AEP XDM event path field.
- Save/retrieve structured XDR JSON at project level.
- XDR export support for downstream sharing/review.

### 5.3 Quick Scan

- Auto/manual scan trigger support.
- Detection of Adobe beacon/signature signals, Launch/DTM markers, AEP
  Web SDK patterns.
- Detection indicators for GTM/GA and Tealium presence.
- Progress tracking and persisted scan metadata.

### 5.4 Deployment and Auto-Tag

- Adobe flow: OAuth, property/extension orchestration, implementation
  state tracking.
- Adobe Experience Platform (AEP) integration surface for AEP-related connectivity and health (where enabled).
- GTM flow: OAuth start/exchange, account/container/client discovery,
  configuration persistence.
- Support for client/server GTM deployment inputs and credential
  validation.
- Implementation status polling and completion artifacts.
- Script extraction/completion status endpoints for post-deploy usage.

### 5.5 Deploy Governance (Request Queue)

- Create deployment requests tied to project and configuration.
- Review/readiness and controlled deploy trigger endpoints.
- Status lifecycle for pending/approved/rejected request handling.
- Traceability of requester/reviewer metadata for governance.

### 5.6 Validation and Audit

- XRapper and validation endpoints for requirements-vs-observed checks.
- GTM/GA4 validation service compatibility output (pass/fail summary +
  issue logs).
- Validation operational endpoints to retrieve run logs, results artifacts, and status.
- Comprehensive audit with depth controls and URL discovery.
- Engines for form tracking, CTA tracking, scroll analysis, and 404
  detection.
- Audit session logs and persisted analytics presence scenario data.
- Support for scheduled audits (one-time / interval-based scheduling).

### 5.7 Realtime, Security, and Admin

- WebSocket routes for live progress/log updates.
- Authentication/session-based access with role-aware endpoints.
- Admin/status and health endpoints for operations diagnostics.
- Optional SQLAdmin-based `/admin` panel (environment-dependent).
- Activity logging and integration settings (including web proxy
  settings for scan/audit).

### 5.8 Authentication Options (Current Implementation)

- Password-based login for users.
- OTP-based signup verification (email OTP send + OTP verify).
- OTP-based login (email OTP send + OTP verify) for environments that require step-up authentication.
- Optional SSO UI discovery endpoints:
  - Public provider listing for the login UI to decide whether to show SSO.
  - Token verification endpoint (may be unconfigured in some deployments).

### 5.9 Remote Execution & Diagnostics (Current Implementation)

- noVNC/VNC management endpoints for server-side GUI execution (non-Windows only):
  - Start/stop/restart/status/info/connect for the remote desktop surface.
- Analytics testing endpoints that can run in GUI mode (where supported) and expose job status, results, downloads, and logs/streaming for long-running runs.

---

## 6. Non-Functional Requirements

### 6.1 Security and Compliance

- Credential-safe handling for Adobe/GTM secrets and tokens.
- Role-based access constraints for deployment and review actions.
- Auditable logs without exposing sensitive data.

### 6.2 Reliability

- Long-running operations execute with progress tracking and recoverable
  status checks.
- Health endpoints for app/database/pool diagnostics.
- Error handling for network, DNS, crawl, and credential validation
  failures.

### 6.3 Performance and Scalability

- Async backend processing for scan/audit/validation flows.
- Database indexing and JSON fields for large audit payloads.
- Configurable crawl depth and scope controls.

---

## 7. Workflow (Current)

1. Create project and run quick scan baseline.
2. Define and save XDR requirements for the project.
3. Configure deployment path (Adobe or GTM) and validate credentials.
4. Raise and review deploy request (when governance flow applies).
5. Trigger implementation and monitor status/progress.
6. Run validation/audit (manual or scheduled) and review findings.
7. Export outputs for stakeholder review and compliance evidence.

---

## 8. In Scope / Out of Scope

### 8.1 In Scope (Current Release Baseline)

- XDR lifecycle and project governance.
- Adobe and GTM deployment configuration + orchestration endpoints.
- Deploy request queue and readiness checks.
- Quick scan, validation, comprehensive audit, and scheduled audit
  capabilities.
- Real-time progress/log communication and operational health endpoints.

### 8.2 Out of Scope / Deferred

- Fully automated remediation/fix of detected tracking issues.
- End-to-end authenticated crawl for all protected user journeys
  (partial/manual only).
- Enterprise-grade alerting/notification workflows beyond current
  scheduler and logs.

---

## 9. Assumptions and Constraints

- Target domains are reachable from the execution environment.
- Bot protection/CSP/auth walls can reduce crawl and event observability.
- Output quality depends on browser automation visibility and observed
  network/data layer signals.
- Some legacy Adobe naming in APIs/models remains for backward
  compatibility.

---

## 10. Success Metrics

- Reduced time from project onboarding to validated tracking baseline.
- Increased coverage of validated URLs and interaction scenarios per
  project.
- Reduced deployment errors through request/review governance.
- Faster detection of tracking regressions across repeated
  validations/audits.
- Improved stakeholder confidence through persistent evidence and status
  traceability.

---

**BMAD Footer / Signature:** XERAGO · BMAD Governed Document · PRD v1.0 · 2026-05-06
