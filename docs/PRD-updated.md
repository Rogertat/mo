## 1. Executive Summary

This Product Requirements Document reflects the current Accelerator XDR
platform implementation. The product enables teams to manage analytics
requirements (XDR), detect analytics implementations, validate
production behavior through crawl-based checks, and orchestrate
deployment workflows for Adobe Launch, Adobe Experience Platform (AEP),
and GTM integrations.

The platform supports the full lifecycle from **business goal -> KPI
mapping -> event specifications -> deployment readiness ->
validation/audit evidence** with real-time progress tracking and
exportable outputs.

Remote browser viewing (for example noVNC/VNC-style access to tag
validation sessions) is not part of the supported product surface.

---

## 2. Business Objective & Value Proposition

### 2.1 Objective

Provide a unified system to:

- Define and maintain structured analytics requirements per project.
- Validate observed site behavior against expected measurement
  requirements.
- Enable governed deployment execution for Adobe Launch, Adobe
  Experience Platform (AEP), and GTM configurations.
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
- Deployment configuration and execution workflows for Adobe Launch,
  Adobe Experience Platform (AEP), and GTM.
- Deploy request queue with review and controlled execution endpoints.
- Real-time progress updates via WebSocket for long-running operations.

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

- Adobe Launch and AEP-oriented flows: OAuth, property/extension
  orchestration, and implementation state tracking.
- GTM flow: OAuth start/exchange, account/container/client discovery,
  configuration persistence.
- Support for client/server GTM deployment inputs and credential
  validation.
- Implementation status polling and completion artifacts.
- Script extraction/completion status endpoints for post-deploy usage.
- Continued alignment of depth and maturity across GTM, Adobe Launch, and
  AEP paths where the product exposes those integrations.

### 5.5 Deploy Governance (Request Queue)

- Create deployment requests tied to project and configuration.
- Review/readiness and controlled deploy trigger endpoints.
- Status lifecycle for pending/approved/rejected request handling.
- Traceability of requester/reviewer metadata for governance.
- Direct configure-and-trigger deployment remains available for teams
  that operate outside a strict queue-first model.

### 5.6 Validation and Audit

- XRapper and validation endpoints for requirements-vs-observed checks.
- GTM/GA4 validation service compatibility output (pass/fail summary +
  issue logs).
- Comprehensive audit with depth controls and URL discovery.
- Engines for form tracking, CTA tracking, scroll analysis, and 404
  detection.
- Audit session logs and persisted analytics presence scenario data.
- On-demand validation and audit runs with progress and status monitoring
  as the primary experience.
- Scheduled audits (one-time or interval-based) where the product
  offers scheduling, complementing on-demand runs.

### 5.7 Realtime, Security, and Admin

- WebSocket routes for live progress/log updates.
- Authentication and session handling suitable for the environment:
  production-style deployments should enforce server-side authentication
  and role-aware access for sensitive actions; demonstration or staging
  experiences may apply lighter client-side gating for walkthroughs.
- Admin/status and health endpoints for operations diagnostics.
- Activity logging and integration settings (including web proxy
  settings for scan/audit).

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
- Peak throughput for long-running jobs may depend on whether optional
  distributed task processing is enabled in the deployment environment.

---

## 7. Workflow (Current)

1. Create project and run quick scan baseline.
2. Define and save XDR requirements for the project.
3. Configure deployment for Adobe Launch, Adobe Experience Platform
   (AEP), or GTM and validate credentials.
4. Where governance applies, raise and review a deploy request; otherwise
   proceed with direct configuration and trigger as offered in the
   product.
5. Trigger implementation and monitor status/progress.
6. Run validation or audit on demand with progress and status monitoring;
   use scheduled reruns when scheduling is available.
7. Export outputs for stakeholder review and compliance evidence.

---

## 8. In Scope / Out of Scope

### 8.1 In Scope (Current Release Baseline)

- XDR lifecycle and project governance.
- Adobe Launch, Adobe Experience Platform (AEP), and GTM deployment
  configuration and orchestration endpoints.
- Deploy request queue and readiness checks.
- Quick scan, validation, and comprehensive audit capabilities.
- Scheduled audit capability where exposed in the product, alongside
  on-demand runs.
- Real-time progress/log communication and operational health endpoints.

### 8.2 Out of Scope / Deferred

- Fully automated remediation/fix of detected tracking issues.
- End-to-end authenticated crawl for all protected user journeys
  (partial/manual only).
- Enterprise-grade alerting/notification workflows beyond current
  scheduler and logs.
- Remote desktop or noVNC/VNC-style browser viewing as a marketed
  product capability.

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
