# TrueMeasure — Complete Product Understanding

> **Product brand:** TrueMeasure — Analytics Tag Manager  
> **Repository path:** `e:\TrueMeasure\Acclerator-XDR-Web-App` (note: folder name misspells "Accelerator")  
> **Document purpose:** A structured, end-to-end reference for anyone — from newcomers to developers — to understand what this product is, why it exists, how it is built, how it works, and where the gaps are. **New to the product? Start at [§0 Beginner's Guide](#0-beginners-guide--what-is-this-product).**

---

## Table of Contents

0. [Beginner's Guide — What Is This Product?](#0-beginners-guide--what-is-this-product) ← **Start here if you're new**
1. [Executive Summary](#1-executive-summary)
2. [Product Intent & Business Goals](#2-product-intent--business-goals)
3. [Target Users & Problems Solved](#3-target-users--problems-solved)
4. [Technology Stack & Architecture](#4-technology-stack--architecture)
5. [Repository Structure](#5-repository-structure)
6. [Roles & Access Control (RBAC)](#6-roles--access-control-rbac)
7. [Authentication & Session Model](#7-authentication--session-model)
8. [Core Domain Concepts](#8-core-domain-concepts)
9. [Project Lifecycle & Status Model](#9-project-lifecycle--status-model)
10. [Navigation & Routing](#10-navigation--routing)
11. [End-to-End User Flows](#11-end-to-end-user-flows)
12. [Adobe Launch — Logic & Integration](#12-adobe-launch--logic--integration)
13. [AEP (Adobe Experience Platform) — Logic & Integration](#13-aep-adobe-experience-platform--logic--integration)
14. [GTM (Google Tag Manager) — Logic & Integration](#14-gtm-google-tag-manager--logic--integration)
15. [Audit Engine & Interaction Scenarios](#15-audit-engine--interaction-scenarios)
16. [Auto Heal, Deploy & Rollback](#16-auto-heal-deploy--rollback)
17. [Tracking Contracts & Define Goals (XDR)](#17-tracking-contracts--define-goals-xdr)
18. [Validation / XRapper](#18-validation--xrapper)
19. [Real-Time Communication (WebSockets)](#19-real-time-communication-websockets)
20. [Data Model (Database)](#20-data-model-database)
21. [API Surface Map](#21-api-surface-map)
22. [Frontend ↔ Backend Wiring](#22-frontend--backend-wiring)
23. [Architecture Assessment — Is It Logical?](#23-architecture-assessment--is-it-logical)
24. [Known Gaps, Broken Links & Issues](#24-known-gaps-broken-links--issues)
25. [Key File Index](#25-key-file-index)
26. [Recommended Reading Order for New Developers](#26-recommended-reading-order-for-new-developers)

---

## 0. Beginner's Guide — What Is This Product?

> **Who is this section for?** Anyone new to analytics tagging, digital measurement, or this product. Read this first, then continue to the technical sections below.

### What is TrueMeasure?

**TrueMeasure** (codebase name: **TrueMeasure**) is a web platform for **analytics tagging** — the work of measuring what people do on a website or app (clicks, form submits, page views, purchases, etc.) and sending that data to analytics tools like **Adobe Analytics**, **Adobe Experience Platform (AEP)**, or **Google Analytics via Google Tag Manager (GTM)**.

Most companies want answers like:
- How many people visited?
- Which buttons get clicked?
- Do forms get completed?
- Which campaigns drive conversions?

Those answers depend on **tags** — small pieces of code and configuration that fire events and send data to analytics platforms. Getting that right is hard, error-prone, and often scattered across spreadsheets, developers, and multiple tools.

**TrueMeasure tries to make that whole process structured, automated, and verifiable.**

---

### What does it do? (In plain terms)

Think of it as a **control center for analytics implementation** — from "what we want to measure" to "is it actually working on the live site?"

| Capability | What it means for you |
|------------|----------------------|
| **Define what to measure (XDR / Define Goals)** | Turn business goals into a clear spec: Goal → KPI → Metric → Event. Example: *"Increase sign-ups" → "Form completion rate" → `form_submit` event with form name and page URL.* |
| **Detect what's already on the site (Quick Scan)** | Enter a URL and see what's installed: Adobe Launch? AEP? GTM? GA? Start from reality, not assumptions. |
| **Audit whether tracking works (Comprehensive Audit)** | Automated browser testing visits pages and checks if events fire correctly, data layers are right, and beacons reach Adobe or GA4. You get a **health score** and a list of what's broken. |
| **Fix gaps automatically (Auto Heal)** | When audits find issues, push fixes into Adobe Launch, GTM, or AEP Web SDK — and roll back if something goes wrong. |
| **Deploy tags (Configure & Deploy)** | Connect to Adobe or Google, configure properties/containers, and run implementation workflows instead of doing everything manually in each vendor's UI. |
| **Validate against requirements (XRapper)** | Compare **what the business asked for** vs **what the site actually does** after implementation. |
| **Monitor over time** | Dashboards, audit trends, exports, and scheduling to catch regressions and share evidence with stakeholders. |

**The product's core loop in one line:**

```
Define what to measure → Detect what's on the site → Deploy tags → Audit if it works → Fix what's broken → Validate & prove it
```

---

### Why would anyone need this?

Analytics tagging usually involves many people and tools:

| Role | Typical pain |
|------|--------------|
| Marketing / Analytics lead | "We defined KPIs in a deck, but dev never implemented them correctly." |
| Tagging specialist | "I spend hours clicking through the site checking if events fire." |
| Developer | "I don't understand the analytics spec; requirements keep changing." |
| QA | "Manual testing of every event on every page doesn't scale." |
| Manager | "I have no single place to see if we're ready to go live." |

TrueMeasure exists because **defining, implementing, and proving analytics tracking** is a recurring, expensive problem — especially across **Adobe + GTM + AEP**, which all work differently.

---

### What problems does it solve?

#### Problem 1: Fragmented requirements
Analytics specs live in Word docs, spreadsheets, Jira tickets, and Slack. Everyone interprets them differently.

**How TrueMeasure helps:** One structured XDR (requirements) model per project, tied to actual events and technical fields.

#### Problem 2: "We think tracking works" (but it doesn't)
Sites often have tags installed but events are wrong, missing, or duplicated. Manual QA is slow and inconsistent.

**How TrueMeasure helps:** Automated audits crawl pages, simulate interactions, and compare observed behavior to expected contracts.

#### Problem 3: Slow, manual tag deployment
Creating Launch rules, GTM tags, or AEP Web SDK config by hand is repetitive and error-prone.

**How TrueMeasure helps:** Configure once, trigger implementation/heal workflows, and publish to the right platform.

#### Problem 4: No traceability or governance
Hard to know who deployed what, whether it was approved, or if a change broke tracking.

**How TrueMeasure helps:** Project status, audit history, heal/rollback manifests, activity logs, and deploy request queues (backend).

#### Problem 5: Multi-platform complexity
Adobe Launch, AEP Web SDK, and GTM are different systems with different data models.

**How TrueMeasure helps:** One product surface for all three, with a shared flow: **detect → define → deploy → audit → heal → validate**.

---

### How is it helpful? (Real outcomes)

| Without TrueMeasure | With TrueMeasure |
|---------------------|------------------|
| Requirements in scattered docs | Centralized, structured measurement spec |
| Manual "click and check Network tab" QA | Automated crawl + interaction testing |
| Tagging specialists manually editing Launch/GTM | Guided configure + auto-heal workflows |
| "Is it live?" is unclear | Health scores, audit results, validation reports |
| Fixing one event takes days | Targeted heal for failed scenarios |
| Hard to prove compliance/readiness | Exportable evidence for stakeholders |

**In one sentence:** TrueMeasure helps teams go from **"we want to measure X"** to **"X is implemented, verified, and maintainable"** — with less manual work and more confidence.

---

### Who is it for?

| User type | How they use it |
|-----------|----------------|
| **Analytics engineers / tagging specialists** | Configure deploy, run audits, trigger auto-heal |
| **Digital analytics / marketing ops leads** | Define goals, review audit results, track readiness |
| **Project / delivery managers** | Monitor project status, trends, and go-live readiness |
| **Reviewers / approvers** | Govern deployment releases (backend support exists; UI is partial) |

---

### Simple analogy

Imagine building a house:

| House building | TrueMeasure equivalent |
|----------------|------------------------|
| Architectural blueprint | **XDR / Define Goals** — what you want to measure |
| Inspecting what's already built | **Quick Scan** — what's already on the site |
| Construction | **Deploy / Configure** — building the tags |
| Building inspection | **Audit** — does tracking actually work? |
| Fixing failed inspection items | **Auto Heal** — automated repairs |
| Final walkthrough before handover | **Validation (XRapper)** — prove it meets requirements |

TrueMeasure is that **blueprint + inspection + repair toolkit** for website analytics — not for the website itself, but for **how you measure the website**.

---

### The mental model to remember

If you're new to this domain, keep this chain in mind:

```
Business questions  →  Technical events  →  Tag configuration  →  Live verification
     (Why?)              (What to track?)      (How to implement?)      (Does it work?)
```

TrueMeasure sits across that **entire chain**.

**Examples of business questions and what gets tracked:**

| Business question | Technical event | Platform signal |
|-------------------|-----------------|-----------------|
| "How many people view our homepage?" | `page_view` | Adobe beacon, GA4 page_view, or AEP XDM page view |
| "Do users click the Sign Up button?" | `cta_click` | dataLayer / adobeDataLayer push + corresponding beacon |
| "Are form submissions tracked?" | `form_submit` | Form start + submit events with field metadata |
| "Which campaign drove this visit?" | Campaign dimensions | UTM parameters captured in analytics variables |

---

### What it is NOT

- **Not** a general website builder or CMS
- **Not** a replacement for Adobe Analytics or GA4 reporting dashboards (it helps you *implement and verify* tracking, not analyze business data)
- **Not** fully "set and forget" — humans still approve heals, configure credentials, and interpret results
- **Not** perfect yet — some flows (e.g. full Define Goals UI, deploy approval queue) are stronger on the backend than in the current UI

---

### Where to go next in this document

| If you want to... | Read section |
|-------------------|-------------|
| Understand the product at a technical level | [§1 Executive Summary](#1-executive-summary) |
| Learn who uses it and business goals | [§2 Product Intent](#2-product-intent--business-goals), [§3 Target Users](#3-target-users--problems-solved) |
| See how it's built (React, FastAPI, etc.) | [§4 Technology Stack](#4-technology-stack--architecture) |
| Walk through user flows step by step | [§11 End-to-End User Flows](#11-end-to-end-user-flows) |
| Understand Adobe Launch, AEP, or GTM | [§12](#12-adobe-launch--logic--integration), [§13](#13-aep-adobe-experience-platform--logic--integration), [§14](#14-gtm-google-tag-manager--logic--integration) |
| Start coding on the project | [§26 Recommended Reading Order](#26-recommended-reading-order-for-new-developers) |

---

## 1. Executive Summary

**TrueMeasure** (branded **TrueMeasure**) is an enterprise analytics lifecycle platform. It bridges the gap between **business measurement requirements** (XDR — eXperience Data Requirements) and **live analytics implementations** across three major tag-management stacks:

| Platform | What it manages |
|----------|----------------|
| **Adobe Launch** (Adobe Tags / Reactor) | Classic Adobe Analytics — `_satellite`, AppMeasurement, `/b/ss/` beacons |
| **AEP Web SDK** (Alloy) | Adobe Experience Platform Edge — `window.alloy`, XDM payloads, `/ee/.../interact` |
| **GTM + GA4** | Google Tag Manager containers, `dataLayer`, GA4 `g/collect` hits |

The product's core loop:

```
Create Project → Quick Scan → Define Goals (XDR) → Configure Deploy → Run Audit
     → Auto Heal gaps → Validate (XRapper) → Export evidence / Trends
```

It uses **Playwright** for browser-based auditing, **FastAPI** for orchestration, **React/Vite** for the UI, and direct API integrations with Adobe IMS/Reactor, AEP Platform/Edge, and Google OAuth/GTM APIs.

---

## 2. Product Intent & Business Goals

### 2.1 What the product intends to do

From the PRD (`docs/PRD-updated.md`):

1. **Govern analytics requirements** — structured goals → KPIs → metrics → dimensions → events, persisted per project.
2. **Detect what is already on a site** — quick scan for Adobe, Launch, AEP Web SDK, GTM, GA, Tealium signals.
3. **Validate production behavior** — crawl-based audits comparing observed tracking against expected contracts.
4. **Deploy and fix tags** — configure credentials, trigger implementation, auto-heal audit failures, rollback changes.
5. **Provide operational visibility** — real-time progress, audit logs, health scores, trends, exports.

### 2.2 Value proposition

> *"From business goals to live tags — seamless, consistent, and developer-free analytics tagging."*

- Standardized XDR structure replaces fragmented spreadsheets.
- Automated QA reduces manual beacon/dataLayer checking.
- Governed deploy request queue (backend) improves release accountability.
- Cross-stack coverage (Adobe + AEP + GTM) in one product.

### 2.3 What is explicitly out of scope

- Fully automated remediation without human confirmation (heal requires user action).
- End-to-end authenticated crawl for all protected journeys.
- Remote desktop / noVNC browser viewing.
- Enterprise alerting beyond scheduler + logs.

---

## 3. Target Users & Problems Solved

| User | Role in product |
|------|----------------|
| Analytics Engineers / Tagging Specialists | Configure deploy, run audits, trigger heal |
| Marketing Ops / Digital Analytics Leads | Define goals, review audit results |
| Project / Delivery Managers | Monitor project status, trends, readiness |
| Review / Approval stakeholders | Deploy request queue (backend exists; UI not wired) |

**Problems solved:**
- Fragmented analytics specs across documents.
- Inconsistent KPI/event interpretation during implementation.
- Manual, non-repeatable validation of tracking quality.
- Missing traceability for deploy and audit activities.

---

## 4. Technology Stack & Architecture

### 4.1 High-level architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│  Browser (port 3000)                                                │
│  React 18 + TypeScript + Vite 6 + React Router 6                   │
│  Tailwind + shadcn/ui (Radix) + TanStack Query + React Hook Form    │
└────────────────────────────┬────────────────────────────────────────┘
                             │ REST (JWT Bearer) + WebSocket
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│  FastAPI Backend (port 8000) + Uvicorn                              │
│  SQLModel ORM │ Celery + Redis │ Playwright │ WebSocket manager     │
└──────┬──────────────┬──────────────┬──────────────┬─────────────────┘
       │              │              │              │
       ▼              ▼              ▼              ▼
   MySQL/SQLite   Redis/Celery   Playwright    External APIs
   (persistence)  (async jobs)   (audits)      Adobe IMS/Reactor
                                               AEP Platform/Edge
                                               Google OAuth/GTM
```

### 4.2 Frontend

| Layer | Technology | Notes |
|-------|-----------|-------|
| Framework | React 18 + TypeScript | Migrated from Next.js to Vite |
| Bundler | Vite 6 | Dev server on port 3000 |
| Routing | React Router DOM v6 | `frontend/src/App.tsx` |
| UI | Tailwind + shadcn/ui | Radix primitives |
| State | TanStack Query, React Context, sessionStorage/localStorage | No global Redux store |
| Forms | React Hook Form + Zod | |
| Testing | Jest + Testing Library | |
| Legacy artifacts | `next.config.mjs`, `app/layout.tsx`, `app/api/**/route.ts` | **Not used by Vite build** |

**API URL resolution** (`frontend/lib/api-config.ts`):
- `VITE_API_URL` or runtime `window.__ENV__.API_URL` → `{host}/api`
- `AUTOTAG_API_BASE` → `{host}/api/autotag` (deploy/heal)
- `PYTHON_API_URL` → Python root (validation, WebSocket)

### 4.3 Backend

| Layer | Technology | Notes |
|-------|-----------|-------|
| Framework | FastAPI (Python) | `backend/main.py` (~1,600 lines) |
| ORM | SQLModel / SQLAlchemy 2.x | |
| Database | MySQL (prod) or SQLite (dev via `USE_SQLITE`) | |
| Auth | JWT (HS256, python-jose) + bcrypt passwords | |
| Background jobs | Celery + Redis + Flower | Audits, scans |
| Browser automation | Playwright (+ Selenium, Crawl4AI) | |
| Real-time | WebSockets | Audit/deploy progress |
| Admin panel | SQLAdmin at `/admin` | Separate session auth |

**Code organization:**
- `backend/controllers/` — FastAPI route handlers (11 modules)
- `backend/core/` — Primary business logic engines (~235 files)
- `backend/services/` — Mirror/re-export of core (~233 files)
- `backend/models/` — SQLModel ORM + Pydantic schemas (30 files)
- `backend/routers/` — Additional routers (autotag, websocket)
- `backend/migrations/` — DB migration scripts (41 files)

### 4.4 External integrations

| System | Protocol | Purpose |
|--------|----------|---------|
| Adobe IMS | OAuth 2.0 | Token for Reactor + Platform APIs |
| Adobe Reactor (Launch/Tags) | REST | Properties, extensions, rules, libraries, publish |
| AEP Platform | REST | Schemas, datasets, sandboxes |
| AEP Edge | REST | Datastreams |
| Google OAuth | OAuth 2.0 | GTM API access |
| Google Tag Manager API v2 | REST | Accounts, containers, workspaces, versions |

---

## 5. Repository Structure

```
Acclerator-XDR-Web-App/
├── backend/                 # FastAPI Python API
│   ├── main.py              # Primary app entry
│   ├── controllers/         # Route controllers
│   ├── core/                # Business logic engines
│   ├── services/            # Service layer (mirrors core)
│   ├── models/              # ORM models
│   ├── routers/             # autotag_routes, websocket
│   ├── migrations/          # DB migrations
│   └── tests/               # Pytest (~251 files)
├── frontend/                # React/Vite SPA
│   ├── src/App.tsx          # Router entry
│   ├── app/                 # Page components (App Router layout preserved)
│   ├── components/          # UI components (~113 files)
│   ├── lib/                 # API clients, business logic (~73 files)
│   ├── hooks/               # React hooks
│   └── services/            # WebSocket client
├── docs/                    # Architecture, PRD, runbooks (~105 files)
├── .cursor/                 # IDE rules and audit reports
└── run-backend.bat          # Windows backend starter
```

**Documentation highlights:**
- `docs/TECHNICAL_ARCHITECTURE_DOCUMENT.md` — Primary TAD
- `docs/PRD-updated.md` — Product requirements
- `docs/Local-Startup-Runbook.md` — Local dev (backend :8000, frontend :3000)
- `docs/tracking-discovery/` — 10-part tracking discovery series
- `docs/aep_tag_system_overview.md`, `docs/GTM-Features-Overview.md`, etc.

---

## 6. Roles & Access Control (RBAC)

There is **no centralized permission matrix**. Access is enforced via a `role` string on `UserDB`, JWT auth, and scattered checks in controllers and UI components.

### 6.1 Primary application roles

| Role | UI label | Capabilities |
|------|----------|-------------|
| `admin` | Admin | See all projects; any domain; full audit depth/tools; deploy/configure; audit scheduler; user management UI; password login only |
| `editor` | Editor | Own projects only; any domain for audits; extended audit depth; **download audit reports**; OTP or password login; deploy UI locked but can submit deploy requests (backend) |
| `viewer` | Analyst (sidebar) | Own projects only; locked to `allowed_domain`; max 1 project; default audit depth 25; OTP login; demo/analyst role |

**Canonical frontend definition:** `frontend/lib/user-roles.ts`

### 6.2 Extended deploy-workflow roles (backend only)

Defined in `backend/core/deploy_request_queue.py`:

| Role set | Roles |
|----------|-------|
| `APPROVER_ROLES` | `admin`, `reviewer` |
| `SUBMITTER_ROLES` | `admin`, `reviewer`, `auditor`, `editor`, `publisher` |

These roles (`reviewer`, `auditor`, `publisher`) are **not** in the frontend `UserRole` type or settings UI.

### 6.3 Role assignment flows

| Flow | Default role | Location |
|------|-------------|----------|
| Signup (`POST /api/signup/submit`) | `viewer` + `allowed_domain` | `base_controller.py` |
| Seeded admin (`init_admin_user`) | `admin` (env: `DEFAULT_ADMIN_ROLE`) | `base_controller.py` |
| User create API (`POST /api/users`) | **forced to `admin`** (bug) | `base_controller.py` |
| User update API (`PUT /api/users/{id}`) | `admin` \| `editor` \| `viewer` | `base_controller.py` |

### 6.4 Authorization patterns (backend)

| Pattern | Rule | Helper |
|---------|------|--------|
| Project access | Admin OR project `owner` email match | `_assert_project_access()` |
| Project listing | Admin sees all; others filtered to own email | `_get_effective_owner_filter()` |
| Viewer domain lock | Must use `allowed_domain` for project URLs | `_is_domain_restricted()` |
| Viewer project limit | Max 1 active project | create project handler |
| Deploy requests | Role sets in `deploy_request_queue.py` | `can_submit_deploy`, `can_approve_deploy` |
| Activity logs | Admin sees all; others see own | `_is_admin()` check |

### 6.5 Role capability matrix

| Capability | admin | editor | viewer |
|------------|:-----:|:------:|:------:|
| See all projects | ✅ | ❌ | ❌ |
| Any domain for projects/audits | ✅ | ✅ | ❌ |
| Multiple projects | ✅ | ✅ | ❌ (1 max) |
| Audit scheduler (UI) | ✅ | 🔒 | 🔒 |
| Deploy/configure (UI) | ✅ | 🔒 | 🔒 |
| Extended audit depth (UI) | ✅ | ✅ | ❌ |
| Download audit report (UI) | ❌ | ✅ | ❌ |
| User management UI | ✅ | Hidden | Hidden |
| OTP login | ❌ | ✅ | ✅ |
| Deploy approve (backend) | ✅ | ❌ | ❌ |
| Deploy submit (backend) | ✅ | ✅ | ❌ |

### 6.6 Unused permission system

`frontend/app/actions.ts` defines `UserFeature` flags (`manage-roles`, `approve-actions`, etc.) but they are **never enforced** — only stored as empty arrays when mapping users.

---

## 7. Authentication & Session Model

### 7.1 Login methods

| Method | Endpoint | Notes |
|--------|----------|-------|
| Password login | `POST /api/login` | Returns JWT + user + `must_change_password` flag |
| OTP login | `POST /api/login/send-otp`, `POST /api/login/verify-otp` | Admins blocked (403) |
| Signup + auto-login | `POST /api/signup/send-otp`, `POST /api/signup/submit` | Creates `viewer`, returns JWT |
| SSO (stub) | `GET /api/public/sso/providers`, `POST /api/sso/verify` | Returns empty providers; verify returns 501 |

### 7.2 JWT

File: `backend/jwt_auth.py`
- Algorithm: HS256
- Secret: `JWT_SECRET` or `SECRET_KEY`
- Payload: `sub` (user id), `iat`, `exp` (default 24h)
- Dependencies: `get_current_user` (required), `get_optional_current_user` (optional)

### 7.3 Frontend session

File: `frontend/lib/auth.ts`
- Stores `authToken` + `user` JSON in `sessionStorage` (or `localStorage` with remember-me)
- Validates JWT `sub` and `exp` before use
- `ApiClient` attaches `Authorization: Bearer <token>`; 401 clears session + redirects to `/login`

### 7.4 Route guard

`frontend/components/AuthGuard.tsx`:
- Wraps all non-login/signup routes
- Checks **JWT presence only** (not role)
- Public routes: `/login`, `/signup`
- No per-route role guards (e.g., no `AdminRoute` component)

### 7.5 Separate admin panel

`backend/admin.py` — SQLAdmin with independent `ADMIN_USERNAME` / `ADMIN_PASSWORD` (set via environment; no default password). Direct DB model editing.

---

## 8. Core Domain Concepts

### 8.1 XDR (eXperience Data Requirements)

Structured analytics specification per project:
- **Goals** → **KPI Categories** → **KPIs** → **Metrics** + **Dimensions** → **Events** + **eVars**
- Technical fields: trigger type, data layer event name/path, visibility, scope, AEP XDM paths
- Persisted as JSON in `project_complete_details` and `projects.xdr_excel_json`

### 8.2 Tracking Contract

Prescriptive contract linking audit scenarios to expected tracking behavior (`frontend/lib/tracking-contract.ts`):

```typescript
TrackingContract {
  interaction_filter_key, platform, datalayer_event_name,
  expected_datalayer_push, dimension_mappings, scenario_id, ...
}
```

Platform-specific data layer roots:
- **GTM** → `dataLayer.push`
- **Adobe Launch** → `adobeDataLayer.push`
- **AEP Web SDK** → XDM via `contractPushToAepXdm()`

### 8.3 Audit types (naming split)

| Backend engine key | Frontend UI key | External system |
|-------------------|-----------------|-----------------|
| `launch` | `adobe_launch` | Adobe Launch / Analytics |
| `aep_websdk` | `aep_websdk` | AEP Web SDK (Alloy) |
| `gtm` | `gtm` | Google Tag Manager + GA4 |

Normalized at API boundaries via `backend/core/audit_diagnosis_capabilities.py` and `frontend/lib/tracking-contract.ts`.

### 8.4 Interaction categories

Audits and heal operate on interaction types:
- Page load, CTA click, form start/submit, scroll depth, hover, search, video, 404 detection
- Mapped via heal interaction config (`HealInteractionMappingDB`, settings UI)
- Scenario registry: `frontend/lib/audit-heal-scenario-registry.ts`

### 8.5 Health score

Audit results produce a health score per project/URL/platform. Heal operations can show score delta after remediation.

---

## 9. Project Lifecycle & Status Model

### 9.1 Project fields (key)

From `backend/models/project.py`:

| Field | Purpose |
|-------|---------|
| `project_name`, `project_domain_url` (prod), `project_dev_url`, `project_qa_url` | Identity and environments |
| `project_industry`, `project_industry_id`, `project_platform` | Metadata |
| `project_analytics_tool`, `project_detected_tools` | Tool selection (from quick scan) |
| `owner` | Email-based ownership for RBAC |
| `xdr_status` | Define Goals completion (0–100) |
| `tagxpert_status` | Deploy/configure completion |
| `validate_status` | XRapper validation completion |
| `xdr_excel_json`, `datalayer_json` | Structured XDR data |

### 9.2 Status progression (typical)

```
xdr_status: 0 → 40 (project created) → 100 (goals saved)
tagxpert_status: 0 → 40 → 100 (deploy complete)
validate_status: 0 → 100 (XRapper validated)
```

### 9.3 Project complete details

`ProjectCompleteDetailsDB` stores the full Define Goals payload:
- `project_data` — goals, KPI mappings, metrics, dimensions
- `project_details` — extended metadata
- Accessed via `GET/POST /api/projects/{id}/complete-details`

---

## 10. Navigation & Routing

### 10.1 Active routes (`frontend/src/App.tsx`)

| Path | Page | Purpose |
|------|------|---------|
| `/` | `app/page.tsx` | Home dashboard + Diagnose hero |
| `/login`, `/signup` | Auth pages | Public |
| `/audit` | `app/audit/page.tsx` | Audit hub (dashboard → loading → results) |
| `/audit/environments` | Environment management | Admin tooling |
| `/audit/controller` | Audit controller | Admin tooling |
| `/audit-trends`, `/audit-trends/:projectId` | Trends charts | Historical audit data |
| `/deploy/configure/:id` | Auto-tag configure | Deploy credentials + config |
| `/deploy/process/:id` | Auto-tag process | Implementation progress |
| `/deploy/gtm-oauth-callback` | GTM OAuth return | OAuth redirect handler |
| `/validate` | XRapper dashboard | Validation list |
| `/validate/process/:id` | Validation process | In-progress validation |
| `/validate/results` | Validation results | Results view |
| `/settings` | Settings | Users, integrations, heal mappings |
| `/debug` | Debug page | Health checks |

### 10.2 Legacy redirects (consolidated into Audit)

| Legacy path | Redirects to |
|-------------|-------------|
| `/define-goal`, `/xdr`, `/auto-tag` | `/audit` |
| `/define-goal/goals/:id`, `/xdr/goals/:id` | `/audit?projectId=:id` |
| `/auto-tag/configure/:id` | `/deploy/configure/:id` |
| `/xrapper` | `/validate` |

**Important:** The full Define Goals editor (`app/xdr/goals/[id]/page.tsx`, 5500+ lines) exists but is **not mounted by the router**. Blueprint data is still consumed via complete-details API and Auto Heal goal resolution.

### 10.3 Sidebar navigation

`frontend/components/app-sidebar.tsx`:
- Dashboard (`/`)
- Audit (`/audit`)
- Settings (`/settings`)

---

## 11. End-to-End User Flows

### 11.1 Flow A — Diagnose (Home page quick path)

**Entry:** `/` → URL input → **Diagnose** button

| Step | What happens | APIs |
|------|-------------|------|
| 1 | Auto-create project with suggested name + industry | `POST /projects` |
| 2 | Inline quick scan | `POST /quick-analytics-scan` → poll status → get results |
| 3 | Open `AuditDepthDialog` (tool/depth/interaction wizard) | `POST /audit/detect-launchers` |
| 4 | Confirm → run audit | `POST /analytics-presence-audit/run` |
| 5 | Navigate to `/audit?fromNewTab=true&projectId=…&auditSessionId=…` | — |

**Components:** `app/page.tsx`, `AuditDepthDialog`, `useDiagnoseProjectRollback`

**Rollback:** Orphan project deleted only on duplicate domain+tool acknowledge; closing wizard keeps project.

---

### 11.2 Flow B — Project Creation Wizard (modal)

**Entry:** Home → Create Project modal → `CreateProjectForm`

| Step | UI | Fields | On click |
|------|-----|--------|----------|
| 1 — Create | Form | `projectName`, `prodUrl`, `industry` | **Proceed** → `POST /projects` → step 2 |
| 2 — Quick Scan | `SmartScanStep` | (auto) | Poll until complete → step 3 |
| 3 — Scan Result | `ScanResultStep` | Tool radio if multiple detected | **Run full audit** → depth dialog; **Start with KPI** → `/audit?projectId=…` |

**Defaults on create:** `platform: "Web"`, `xdr_status/tagxpert_status: 40`, no analytics tool until scan.

**Non-admin:** Skips depth dialog, fixed depth `25`, type `adobe_launch`.

---

### 11.3 Flow C — Quick Scan

**Triggers:** Wizard step 2, Home diagnose, or manual

| Step | API |
|------|-----|
| Start scan | `POST /quick-analytics-scan` `{ project_id, url }` |
| Poll | `GET /quick-analytics-scan/{id}/status` (1.5s interval, 5 min max) |
| Results | `GET /quick-analytics-scan/{id}/results` |
| Persist | `PUT /projects/{id}` with `detectedTools`, `analyticsTool` |

**Detection output:** Adobe beacons, Launch, RSIDs, AEP Web SDK, GTM, GA, Tealium, `js_objects.*`, block metadata.

**Frontend mapping:** `frontend/lib/quick-scan-detected-tools.ts` → `adobe_launch`, `aep_websdk`, `gtm`

---

### 11.4 Flow D — Define Goals / Tracking Blueprint (XDR)

**Routing note:** UI at `app/xdr/goals/[id]/page.tsx` is orphaned. In practice, goals are managed via:

1. Complete-details API (`GET/POST /projects/{id}/complete-details`)
2. Auto Heal goal auto-create/save (`audit-heal-goals-resolver.ts`, `audit-auto-heal-service.ts`)
3. Industry blueprint defaults (`tracking_blueprint_defaults.py`)

**Intended wizard steps (when routed):**

| Step | Content | Actions |
|------|---------|---------|
| 1 | Select goals → KPI categories → KPIs; metric/dimension cards with datalayer paths, AEP XDM paths | **Preview** → step 2 |
| 2 — Preview | Review mapping | **Save My Goal** → `POST complete-details` + `PUT status { xdr_status: 100 }`; **Download Design** (ZIP/DOCX/XLSX) |

**KPI APIs:**
- `GET /industries/{id}/goals`
- `POST /goals/kpi-categories`, `/kpi-categories/kpis`, `/kpis/relationships`
- `GET /events`, `GET /evars`

**Heal-driven auto-select:** Query params `?autoSelect=true&auditCategories=…&healAll=true` auto-picks goals from audit categories.

---

### 11.5 Flow E — Audit (wizard, depth, multi-platform)

**Hub:** `/audit` → views: `dashboard` | `checking` | `loading` | `results`

#### Starting an audit

| Trigger | Handler |
|---------|---------|
| Audit dashboard **Run audit** | `ProjectSelectionDialog` → `AuditDepthDialog` |
| Depth dialog confirm | `doRunAudit` / `doRunUrlListAudit` |
| Home/wizard after scan | Navigate to `/audit` with session params |

#### Audit configuration wizard (`AuditDepthDialog`)

| Step | Component | Content |
|------|-----------|---------|
| 1 | `AuditWizardToolPicker` | Adobe Analytics, GTM+GA4, AEP (max 3) |
| 2 | `AuditWizardDepthPicker` | `single`, `10`, `25`, `50`, `100`, `all`, `manual_entry` |
| 3 | `AuditWizardInteractionPicker` | Interaction scope + infrastructure issues |
| 4 | Review (optional) | Summary |

On open: `POST /audit/detect-launchers` for live launcher detection.

#### Multi-platform run

`frontend/lib/audit-multi-platform.ts`:
- Single: `POST /analytics-presence-audit/run` with one `audit_type`
- Multi: same endpoint with `audit_types[]` → `audit_group_id` + per-platform slots

#### Loading & realtime

`audit-loading.tsx`:
- WebSocket `ws://…/ws/audit/{sessionId}`
- Fallback poll: `GET /analytics-presence-audit/{sessionId}/status`, `/logs`
- **Cancel** → `POST /analytics-presence-audit/{sessionId}/cancel`
- **View live results** → switch to results view

#### Audit dashboard extras

- Schedules: `POST /audit-schedules`, run-now, stop
- Export CSV/XLSX/PDF
- Trends → `/audit-trends/{projectId}`
- Dev/QA URLs via `AddDevTestUrlsDialog`

---

### 11.6 Flow F — Audit Results, Heal, Rollback

#### Results loading

| API | Purpose |
|-----|---------|
| `GET /analytics-presence-audit/{sessionId}` or `by-id/{auditId}` | Audit summary |
| `GET /analytics-presence-audit/{auditId}/scenarios` | Scenario rows |
| `GET /projects/{id}/complete-details` | Define Goals contract |
| `GET /heal/interaction-mappings` | Heal config |

**Components:** `audit-results-real.tsx` (single), `multi-platform-audit-results.tsx` (tabs)

#### Heal flow (click path)

1. User selects issue rows per URL
2. **Auto Heal** → `openHealFlow` / `validateAdobeHealPrerequisites`
3. Blockers dialog if prerequisites missing
4. Confirm dialog — may auto-create/save goals from industry/blueprint
5. **Connect deploy** if not configured → inline `AutoTagConfigureForm` dialog
6. `runAuditAutoHealDeploy()`:

| Platform | Trigger API |
|----------|-------------|
| Adobe Launch | `POST /api/autotag/adobe/trigger-implementation` |
| GTM | `POST /api/autotag/gtm/trigger-implementation` |
| AEP | `POST /api/autotag/aep/trigger-implementation` |

7. Progress dialogs + poll `getImplementationStatus`
8. Optional verify: heal-verification, heal-impact, score delta banner

#### Rollback flow

1. Select healed rows → **Roll back**
2. Platform-specific:
   - `POST /api/autotag/adobe/rollback`
   - `POST /api/autotag/gtm/rollback`
   - `POST /api/autotag/aep/rollback`
3. UI finalizes heal records, clears selections

---

### 11.7 Flow G — Deploy / Configure

**Entry points:**
- `/deploy/configure/:id` — full configure page
- Inline in audit results — `AutoTagConfigureForm` dialog
- Goals step 2 Deploy modal (orphaned page)

#### Configure wizard steps

| Step | Adobe Launch / AEP | GTM |
|------|-------------------|-----|
| 1 — Credentials | Client ID/secret, org, company → `POST /adobe/auth/token/dynamic` | OAuth → refresh token |
| 2 — Configuration | Property, report suites, extensions, data elements, rules; AEP datastream | Account/container, deploy type, tags |

**Key APIs:**
- `POST /api/autotag/configure` — save config
- `GET /api/autotag/autotag/{id}/status`
- `POST /api/autotag/trigger-implementation`
- GTM OAuth: `/deploy/gtm-oauth-callback`
- GTM disconnect: `DELETE /api/autotag/gtm/disconnect/{projectId}`

**Process page** (`/deploy/process/:id`):
- Polls implementation status
- Shows step flags: property, extensions, data elements, rules
- AEP: manual datastream IDs in sessionStorage
- On complete: embed code, update `tagxpert_status`

---

### 11.8 Flow H — Validate / XRapper

| Path | Purpose |
|------|---------|
| `/validate` | Project list (eligible: stage Validate or Complete) |
| `/validate/results` | Validation results |
| `/validate/process/:id` | In-progress validation |

**Validate button flow:**
1. `sessionStorage` stores project context
2. `beginValidateSyncRequest({ project_id, website_url, validation_type: adobe|gtm })`
3. Navigate to `/validate/results`

**Validation APIs** (Python root, not `/api` prefix on some):
- `POST /api/validation/validate-sync` (Adobe)
- `POST /api/validation/validate-gtm` (GTM)
- `GET /api/validation/results`, `/logs`, `/status`
- `POST /api/validation/abort`

---

### 11.9 Flow I — Settings

| Tab | Content | APIs |
|-----|---------|------|
| integrations (default) | SSO fields (UI only), Web Proxy, Inactive Pixel Archive | `GET/PUT /settings/integrations/*` |
| users (admin) | CRUD table, bulk delete | `GET/POST/PUT/DELETE /users/*` |
| heal_mappings (admin) | Interaction→triggers, issue types, form phases, path roots | `GET/PUT /heal/interaction-mappings` |
| activity | Activity log display | Static/log UI |
| password | Change own password | `POST /users/change-password` |

---

### 11.10 Flow J — Dashboard views

#### Home dashboard (`/`)

- **Diagnose hero** — URL input + CTA
- **YOUR WEBSITES** — `RecentProjectsSummary` (cards, view/delete, re-audit)
- Hidden Create Project modal
- AuditDepthDialog post-scan

**APIs on load:** `GET /projects`, deferred dashboard counts/stats

#### Audit dashboard (`/audit`)

- Per-project: health score, status, analytics tool(s), latest session
- Actions: view, live, cancel, schedule, export, trends, dev URLs
- Data: `GET /analytics-presence-audit/dashboard`

---

## 12. Adobe Launch — Logic & Integration

### 12.1 What it covers

Adobe Launch is the **Reactor-based tag manager** for classic **Adobe Analytics**:
- Scripts: `launch-*.min.js`, `adobedtm.com`, `satelliteLib-*`
- JS globals: `window._satellite`, `window.s`, `AppMeasurement`
- Beacons: `/b/ss/` HTTP requests
- Data layer: `adobeDataLayer.push`

### 12.2 Detection

- Quick scan: `backend/core/quick_scan/detection.py`
- Launcher detection: `backend/core/launcher_detection_service.py`
- Audit engine: `AdvancedAnalyticsAuditEngine` with `audit_type="launch"`

### 12.3 External API integration

**Router:** `backend/controllers/adobe_aep_controller.py` (`prefix="/api/adobe"`)

| Route | Purpose |
|-------|---------|
| `POST /api/adobe/auth/token/dynamic` | IMS OAuth token |
| `POST /api/adobe/reactor/companies/{id}/properties/list` | List Launch properties |
| `POST /api/adobe/reactor/properties/{id}/launch-setup-summary` | Extensions, environments, deploy catalog |
| `POST /api/adobe/properties/{id}/extensions/*` | Create Analytics, Plugins, Data Layer extensions |
| `POST /api/adobe/properties/{id}/rules` | Create rules |
| `GET/POST /api/adobe/autotag-configs` | Saved configs |

**HTTP layer:** `backend/core/adobe_reactor_http.py` (429 retry/backoff)

### 12.4 Deploy / Auto Heal architecture

Modular heal system: `backend/core/launch_auto_heal/`

```
launch_auto_heal/
├── core/          deploy_plan, gap_resolver, runtime_proof, scenario_registry
├── deploy/        rules, data_elements, library_publish, rollback, deploy_orchestrator
├── interactions/  click, form, scroll, hover, page_load, search, video profiles
└── orchestrator/  interaction_heal_orchestrator.py
```

**Heal rule pattern:** Event → Set Variables → **Send Beacon** → Clear Variables

**Heal flow:**
1. Frontend resolves Launch property from `AutotagConfigureDB` (`adobe-launch-setup.ts`)
2. Validates Define Goals metrics match heal scope (`audit-adobe-heal-validation.ts`)
3. `POST /api/autotag/adobe/trigger-implementation` with `heal_rows`, `scenario_ids`, `publish_environment`
4. Backend builds heal plan, creates rules, publishes library
5. Optional runtime proof (`/b/ss/` verification) + heal-impact score delta

**Supporting services:**
- `adobe_launch_integrity.py`, `adobe_launch_copublish_session.py`, `adobe_launch_deploy_lock.py`
- `adobe_launch_setup_summary.py`, `adobe_launch_rule_components.py`

### 12.5 Audit scenarios

Examples: `adobe_launch`, pageload, CTA, form, scroll, infrastructure issues.
Validates `adobeDataLayer.push` + `/b/ss/` beacons against tracking contracts.

### 12.6 Is the Launch logic correct?

**Architecturally sound:**
- Clear separation: detection → audit → heal → rollback
- Modular interaction profiles per interaction type
- Manifest-based rollback for auditability
- Send Beacon chain is the correct Adobe Analytics pattern

**Concerns:**
- Heal depends on Define Goals contract alignment — orphaned goals UI makes this fragile
- Report suite selection in heal vs audit can mismatch if not configured
- Co-publish session locking needed for concurrent heals (implemented but complex)

---

## 13. AEP (Adobe Experience Platform) — Logic & Integration

### 13.1 What "AEP" means here

AEP is **AEP Web SDK (Alloy)** deployed via **Adobe Tags (Reactor)** plus optional **AEP cloud resources** (schemas, datasets, datastreams). It is **not** a separate tag manager — heal/deploy still writes to Reactor rules/data elements.

### 13.2 Presence detection

Authoritative logic in `backend/core/aep_presence.py`:

```python
def aep_websdk_present(*, has_alloy, has_launch, has_interact_ee) -> bool:
    return bool(has_alloy or (has_launch and has_interact_ee))
```

- `window.alloy` or `window.__alloyNS` alone ⇒ AEP Web SDK
- Launch/`_satellite` alone is **not** AEP (often classic Analytics)
- Edge `/ee/.../interact|collect` traffic parsed in `backend/util/aep_xdm_utils.py`

### 13.3 External API integration

| Area | Route | External API |
|------|-------|--------------|
| Schema list | `POST /api/adobe/aep/schemas/list` | AEP Schema Registry |
| Datastream list | `POST /api/adobe/aep/datastreams/list` | AEP Edge Config |
| Property AEP setup | `POST /api/adobe/reactor/properties/{id}/aep-setup` | Reactor environments + alloy extension |
| AEP cloud create | `backend/core/aep_client.py` | Platform + Edge APIs |
| Web SDK Tags setup | `backend/core/websdk_tags_setup.py` | Reactor alloy ext, XDM DEs, rules |
| Preflight | `backend/core/adobe_preflight.py` | Read-only entitlement check |

### 13.4 Mock vs live AEP

- `AEP_MODE=auto` + preflight controls `MockAEPClient` vs `RealAEPClient`
- When not entitled: cloud steps (schema, dataset, datastream) are **simulated**
- Frontend shows "Mock" badge via `frontend/lib/deploy-step-view.ts` (`AEP_CLOUD_STEP_IDS`)

### 13.5 Deploy flow

**Orchestrator:** `backend/autotag_main.py` → `execute_implementation()`

**AEP cloud steps** (`aep_cloud_setup.py`): datatypes → field group → schema → dataset → datastream

**Tags sub-flow** (`websdk_tags_setup.py`): property → alloy extension → XDM data elements → Web SDK rules → library build/publish

### 13.6 Audit flow

- **Engine:** `AepWebSdkAuditEngine` (`backend/core/aep_websdk_audit_engine.py`)
- Playwright probes page, captures Edge `/interact` payloads, validates XDM against contracts
- Scenarios prefixed `aep_*` (e.g. `aep_page_view`, `aep_cta_1`, `aep_form_start_1`)

### 13.7 Auto Heal flow

| Step | API |
|------|-----|
| Trigger heal | `POST /api/autotag/aep/trigger-implementation` |
| Runtime proof | `POST /api/autotag/aep/heal-runtime-proof` |
| Rollback | `POST /api/autotag/aep/rollback` |

**Coordinator:** `backend/core/aep_heal_orchestrator.py` — deploy → runtime proof → score delta → manifest rollback.

AEP heal uses **scenario_ids / heal_rows**, not Adobe Analytics report suites (unlike Launch heal).

### 13.8 Is the AEP logic correct?

**Architecturally sound:**
- Correct distinction between Launch (Analytics) and AEP Web SDK (Alloy/Edge)
- Presence detection logic is accurate
- XDM contract conversion in frontend (`contractPushToAepXdm`) is appropriate
- Preflight + mock fallback prevents hard failures when AEP not entitled

**Concerns:**
- AEP cloud steps can silently simulate — users may think resources were created
- Schema/datastream list APIs exist but frontend wiring in configure form is partial
- AEP heal and Launch heal on same property need careful rule isolation

---

## 14. GTM (Google Tag Manager) — Logic & Integration

### 14.1 What it covers

GTM + GA4 auditing and **container-side Auto Heal** (variables, triggers, GA4 tags, version publish). Site embed (`gtm.js` snippet) is audited; heal focuses on **GTM workspace changes**.

### 14.2 Detection

- `googletagmanager.com/gtm.js`, `window.dataLayer`, `window.google_tag_manager`
- Quick scan + `launcher_detection_service.py`

### 14.3 External API integration

All under `/api/autotag/gtm/*` in `autotag_routes.py`:

| Route | Purpose |
|-------|---------|
| `POST /gtm/oauth/start` | Google OAuth consent URL |
| `POST /gtm/oauth/exchange` | Token exchange |
| `POST /gtm/list-accounts` | GTM accounts |
| `POST /gtm/list-containers` | Containers |
| `POST /gtm/list-clients` | Server-side GTM clients |
| `POST /gtm/configure` | Save project GTM config |
| `DELETE /gtm/disconnect/{project_id}` | Remove connection |
| `POST /gtm/trigger-implementation` | Deploy/heal |
| `POST /gtm/rollback` | Roll back manifest |

**OAuth callback:** `frontend/app/auto-tag/gtm-oauth-callback/page.tsx` → `/deploy/gtm-oauth-callback`

### 14.4 Data model

`GtmSchemaDetails` in `autotag_api_schemas.py`:
- `gtm_account_id`, `gtm_container_id`, `gtm_workspace_id`
- OAuth: `gtm_client_id`, `gtm_client_secret`, `gtm_refresh_token`
- `gtm_measurement_id` (GA4)
- Optional server-side: `gtm_deploy_type`, `gtm_server_tagging_url`, `gtm_web_container_public_id`

Stored in `AutotagConfigureDB.auto_tag_schema_details` (JSON).

### 14.5 Deploy flow

**Client-side (8 steps):** validate auth → verify workspace → create data layer variables → triggers → base googtag → GA4 tags → create version → publish

**Server-side (9 steps):** adds server container config, server client, built-in variables, server triggers/tags

**Supporting modules:** `gtm_workspace_utils.py`, `gtm_deploy_catalog.py`, `gtm_deploy_manifest.py`, `gtm_rollback_service.py`

### 14.6 Audit flow

- **Engine:** `AdvancedAnalyticsAuditEngine` with `audit_type="gtm"`
- Scenarios: `gtm_tag_presence`, `gtm_library_validation`, `gtm_cta_tracking`, `gtm_form_*`, `gtm_error_detection`
- Validates `dataLayer.push` + GA4 `g/collect` hits
- Playbook: `frontend/lib/gtm-audit-playbook.ts`

### 14.7 Validation (XRapper)

Separate pipeline in `validation_endpoints.py`:
- `POST /api/validation/validate-gtm` — GTM/GA4 data layer extraction + validation
- Uses `GtmDataLayerService`, `GtmValidationService`

### 14.8 Is the GTM logic correct?

**Architecturally sound:**
- OAuth flow with refresh token persistence is standard
- Client vs server-side deploy paths are well-separated
- Manifest-based rollback mirrors Launch pattern
- GA4 tag creation follows GTM API best practices

**Concerns:**
- OAuth state stored server-side with short TTL — can fail on slow OAuth
- Server-side GTM path is more complex and less tested
- GTM heal requires pre-configured container/workspace — no auto-discovery

---

## 15. Audit Engine & Interaction Scenarios

### 15.1 Audit engines

| Engine | Audit types | File |
|--------|------------|------|
| `AdvancedAnalyticsAuditEngine` | `launch`, `gtm` | `backend/services/advanced_analytics_audit_engine.py` |
| `AepWebSdkAuditEngine` | `aep_websdk` | `backend/core/aep_websdk_audit_engine.py` |

### 15.2 Audit depth options

| Depth | Behavior |
|-------|----------|
| `single` | Homepage only |
| `10`, `25`, `50`, `100` | Crawl N URLs |
| `all` | Full site crawl |
| `manual_entry` | User-provided URL list |

Extended depths (`50`, `100`, `all`, `manual_entry`) are **admin/editor only in UI**; backend accepts any depth from any authenticated user.

### 15.3 Interaction scope

Configurable per audit run:
- Page load, CTA, form, scroll, hover, search, video
- Infrastructure issues (Launch-specific)
- Filtered by `fetchDiagnosisCapabilities` per platform

### 15.4 Scenario persistence

- `AnalyticsPresenceAuditDB` — audit session metadata
- `AnalyticsPresenceScenarioDB` — per-URL, per-scenario results
- Status display: `frontend/lib/scenario-status-display.ts`

### 15.5 Audit scheduling

- `AuditScheduleDB` — one-time or interval-based
- APIs: `POST /audit-schedules`, `GET /projects/{id}/audit-schedules`, run-now, stop
- UI locked to admin role

---

## 16. Auto Heal, Deploy & Rollback

### 16.1 Unified heal entry point

`frontend/lib/audit-auto-heal-service.ts` → `runAuditAutoHealDeploy()`:

```
normalizeDeployAuditType(auditType)
  ├─ adobe_launch → POST /api/autotag/adobe/trigger-implementation
  ├─ gtm          → POST /api/autotag/gtm/trigger-implementation
  └─ aep_websdk   → POST /api/autotag/aep/trigger-implementation
```

### 16.2 Heal prerequisites

| Platform | Prerequisite check |
|----------|-------------------|
| Adobe Launch | `selectAdobeHealAutotagConfiguration()` — property, report suites |
| GTM | `selectGtmHealAutotagConfiguration()` — OAuth, container |
| AEP | AEP property setup + datastream (or mock) |

### 16.3 Heal records

- Local: `frontend/lib/audit-heal-records.ts` (localStorage)
- Backend merge from `getAutotagByProject`
- Tracks which scenarios were healed, when, and rollback state

### 16.4 Deploy request queue (backend only)

`backend/controllers/deploy_request_controller.py`:
- Create, approve, reject, bundle, recheck deploy requests
- Separation of duties: cannot review own request
- **Not wired in frontend UI**

### 16.5 Rollback

All platforms use manifest-based rollback:
- `adobe_deploy_manifest.py`, `gtm_deploy_manifest.py`, AEP heal orchestrator manifest
- Reverses created rules, data elements, tags in reverse order

---

## 17. Tracking Contracts & Define Goals (XDR)

### 17.1 Contract flow

```
Industry blueprint defaults
    → User selects goals/KPIs (Define Goals UI or Auto Heal auto-select)
        → Saved to project_complete_details
            → Audit engine compares observed vs expected
                → Heal engine creates tags/rules from contract
```

### 17.2 Contract structure

```typescript
TrackingContract {
  discovery_id, interaction_filter_key, platform,
  expected_datalayer_push, datalayer_event_name, datalayer_root,
  event_trigger_type, beacon_type, dimension_mappings,
  required_field_paths, scenario_id, issue_types
}
```

### 17.3 Platform-specific push targets

| Platform | Data layer API | Beacon |
|----------|---------------|--------|
| GTM | `dataLayer.push({ event, ... })` | GA4 `g/collect` |
| Adobe Launch | `adobeDataLayer.push({ event, ... })` | `/b/ss/` AppMeasurement |
| AEP Web SDK | `alloy('sendEvent', { xdm: {...} })` | Edge `/ee/.../interact` |

### 17.4 Heal interaction mappings

Admin-configurable in Settings → Heal Mappings:
- Interaction → trigger types
- Issue type → interaction
- Form phases, path roots
- Scenario → issue types
- Infrastructure flags

Stored in `HealInteractionMappingDB`, served via `GET/PUT /heal/interaction-mappings`.

---

## 18. Validation / XRapper

### 18.1 Purpose

Validates that live site behavior matches XDR requirements using browser automation (XRapper engine).

### 18.2 Flow

1. Select project on `/validate` dashboard
2. Choose validation type: `adobe` or `gtm`
3. `POST /api/validation/validate-sync` or `validate-gtm`
4. Poll status/logs via WebSocket or HTTP
5. View results on `/validate/results`

### 18.3 Outputs

- Pass/fail summary per requirement
- Issue logs with expected vs observed
- Downloadable reports

### 18.4 Eligibility

Projects with `validate_status` indicating Validate or Complete stage.

---

## 19. Real-Time Communication (WebSockets)

### 19.1 Audit WebSocket

- **URL:** `ws://{PYTHON_API_URL}/ws/audit/{auditSessionId}?token={jwt}`
- **Client:** `frontend/services/audit-websocket.ts`
- **Server:** `backend/controllers/websocket_controller.py`
- **Auth:** `backend/websocket_auth.py` — JWT from query param or header

### 19.2 Message types

- Progress updates (step, percentage, message)
- Log lines
- Completion/failure signals

### 19.3 Fallback

On WebSocket error or close code 1006, client enables 3s HTTP polling to `/analytics-presence-audit/{id}/status`.

### 19.4 Known WebSocket issues

- Auth failure is logged but connection **continues without auth** (security gap)
- No Vite dev proxy for WebSocket — must use absolute `PYTHON_API_URL`
- Gateways must support WebSocket upgrade on same host

---

## 20. Data Model (Database)

### 20.1 Core tables

| Table | Model | Purpose |
|-------|-------|---------|
| `projects` | `ProjectDB` | Project metadata, status fields, XDR JSON |
| `project_complete_details` | `ProjectCompleteDetailsDB` | Full Define Goals payload |
| `users` | `UserDB` | Auth, role, allowed_domain |
| `signup_requests` | `SignupRequestDB` | Pending signup approvals |

### 20.2 XDR / KPI tables

| Table | Purpose |
|-------|---------|
| `goals`, `kpi_categories`, `kpis` | Goal hierarchy |
| `metrics`, `dimensions`, `events`, `evars`, `properties` | Measurement catalog |
| `map_goal_kpi`, `map_kpi_metric`, `map_kpi_dimension`, etc. | Many-to-many mappings |
| `kpi_structured_details` | Per-project KPI structure |

### 20.3 Audit tables

| Table | Purpose |
|-------|---------|
| `analytics_presence_audits` | Audit sessions |
| `analytics_presence_scenarios` | Per-scenario results |
| `audits`, `audit_logs`, `audit_session_logs` | Legacy audit records |
| `audit_schedules` | Scheduled audit configs |
| `audit_interaction_filter_*` | Interaction filter config |

### 20.4 Deploy / autotag tables

| Table | Purpose |
|-------|---------|
| `autotag_configs` | Adobe credentials, property IDs, implementation status |
| `autotag_configure` | Per-project deploy configuration (GTM/Adobe/AEP details JSON) |
| `deploy_requests` | Deploy request queue |
| `deploy_request_rechecks` | Recheck records |

### 20.5 Config / admin tables

| Table | Purpose |
|-------|---------|
| `heal_interaction_mappings` | Heal config |
| `tracking_blueprints` | Platform blueprint templates |
| `integration_settings` | Web proxy, inactive pixel archive |
| `activity_logs` | User activity audit trail |
| `industries` | Industry definitions |

---

## 21. API Surface Map

### 21.1 Core REST (`/api`)

| Domain | Key endpoints |
|--------|--------------|
| Auth | `/login`, `/signup/*`, `/users/change-password` |
| Projects | `/projects`, `/projects/{id}`, `/projects/{id}/complete-details`, `/projects/{id}/status` |
| Users | `/users`, `/users/{id}`, `/users/{id}/status` |
| KPI/Goals | `/industries/{id}/goals`, `/goals/kpi-categories`, `/kpi-categories/kpis`, `/kpis/relationships` |
| Quick scan | `/quick-analytics-scan`, `/{id}/status`, `/{id}/results` |
| Audit | `/analytics-presence-audit/run`, `/{id}`, `/{id}/scenarios`, `/dashboard`, `/cancel` |
| Audit config | `/audit/detect-launchers`, `/audit-schedules` |
| Settings | `/settings/integrations/*`, `/heal/interaction-mappings` |
| Adobe | `/adobe/auth/token/dynamic`, `/adobe/reactor/*`, `/adobe/aep/*` |
| Deploy requests | `/deploy-requests/*` (unused by frontend) |
| Health | `/health` (root, not under `/api`) |

### 21.2 Autotag (`/api/autotag`)

| Domain | Key endpoints |
|--------|--------------|
| Configure | `/configure`, `/autotag/{id}/status` |
| Adobe heal | `/adobe/trigger-implementation`, `/adobe/rollback`, `/adobe/heal-verification` |
| GTM | `/gtm/oauth/*`, `/gtm/configure`, `/gtm/trigger-implementation`, `/gtm/rollback` |
| AEP | `/aep/trigger-implementation`, `/aep/heal-runtime-proof`, `/aep/rollback` |

### 21.3 Validation (`/api/validation`)

| Endpoint | Purpose |
|----------|---------|
| `/validate-sync` | Adobe XRapper validation |
| `/validate-gtm` | GTM validation |
| `/results`, `/logs`, `/status` | Poll results |
| `/abort` | Cancel validation |

### 21.4 WebSocket

| Path | Purpose |
|------|---------|
| `/ws/audit/{auditSessionId}` | Audit progress |

---

## 22. Frontend ↔ Backend Wiring

### 22.1 How API calls are made

| Client | Base URL | Used for |
|--------|----------|----------|
| `ApiClient` | `{host}/api` | Most REST calls |
| Direct `fetch` to `AUTOTAG_API_BASE` | `{host}/api/autotag` | Deploy/heal/rollback |
| Direct `fetch` to `PYTHON_API_URL` | `{host}` | Validation, some Adobe calls |
| WebSocket | `ws://{host}/ws/audit/{id}` | Audit progress |

### 22.2 Auth header injection

`getAuthRequestHeaders()` in `api-config.ts` attaches `Authorization: Bearer {token}` to `ApiClient` requests. Some `autotag-api.ts` fetches **omit auth headers**.

### 22.3 State continuity

No global flow store. Session continuity via:
- `sessionStorage`: audit session, validation project, autotag credentials, GTM tokens
- `localStorage`: heal records, audit type by session ID, remember-me auth

### 22.4 Product consolidation wiring

The product consolidated Design/Deploy/Define Goals into Audit hub, but:
- Define Goals page code exists but is **not routed**
- Deploy dashboard page exists but redirects to Audit
- Legacy route aliases preserved for bookmarks

---

## 23. Architecture Assessment — Is It Logical?

### 23.1 What is well-designed

| Area | Assessment |
|------|-----------|
| **Three-platform parallel architecture** | Clean separation of Launch, AEP, GTM with shared audit/heal patterns and platform-specific orchestrators |
| **Tracking contract layer** | Single contract model bridges Define Goals → Audit → Heal across platforms |
| **Modular Launch auto-heal** | Interaction profiles, deploy plan, manifest rollback — enterprise-grade pattern |
| **Quick scan → audit → heal pipeline** | Logical progression from detection to remediation |
| **Playwright-based auditing** | Appropriate for observability of dataLayer/beacons/XDM |
| **Backend core/services mirror** | Allows testing and gradual migration |
| **Multi-platform audit grouping** | `audit_group_id` ties parallel runs — good UX foundation |
| **Manifest-based rollback** | Auditability and safety for auto-heal |

### 23.2 Architectural concerns

| Area | Concern |
|------|---------|
| **Next.js → Vite migration incomplete** | Orphan `app/api/**` proxies, `next.config.mjs`, double `/api` URL bugs |
| **RBAC is UI-first** | Critical backend endpoints lack admin guards |
| **Define Goals UI orphaned** | 5500-line page not routed; heal relies on API/blueprint auto-create |
| **Deploy request queue unused** | Full backend governance flow with no frontend |
| **Role vocabulary mismatch** | Frontend: 3 roles; backend deploy: 6 roles |
| **Autotag routes largely unauthenticated** | Security risk for tag deployment APIs |
| **WebSocket soft-fail on auth** | Connections proceed without authentication |
| **Mock AEP can mislead** | Simulated cloud steps without clear user acknowledgment |
| **No Vite dev proxy** | Requires absolute API URLs; breaks relative fetches |

### 23.3 Overall verdict

The **domain architecture is logical and largely correct** for an analytics tag lifecycle platform. The three-platform design, tracking contract model, and heal/rollback patterns reflect real-world Adobe/GTM implementation practices.

The **implementation has significant integration and security gaps** from the incomplete frontend migration, inconsistent RBAC enforcement, and orphaned UI flows. The product works for demo/happy-path scenarios but needs hardening for production governance.

---

## 24. Known Gaps, Broken Links & Issues

### 24.1 Critical

| # | Issue | Impact |
|---|-------|--------|
| 1 | **Double `/api` URL prefixes** in `analytics-api.ts`, `adobe-auth-api.ts`, `adobe-extension-api.ts`, `projects-api.saveToConfigFile` | 404 errors on those calls |
| 2 | **Relative `/api/autotag/...` fetch** in Vite (no Next proxy) | Extension creation fails |
| 3 | **User management endpoints lack admin guard** | Any authenticated user can CRUD users |
| 4 | **Viewer domain restriction bypassable** via audit API | Viewers can audit any URL |
| 5 | **Heal interaction mappings + audit filter writes unauthenticated** | Config tampering |

### 24.2 High

| # | Issue | Impact |
|---|-------|--------|
| 6 | **Autotag routes largely unauthenticated** | Unauthorized tag deployment |
| 7 | **WebSocket continues after auth failure** | Unauthenticated progress access |
| 8 | **User create always forces `admin` role** (UI + API mismatch) | Wrong roles assigned |
| 9 | **Audit depth restrictions UI-only** | Viewers can request full crawl via API |
| 10 | **Define Goals page not routed** | Users cannot access full XDR editor |
| 11 | **Deploy request queue backend unused** | Governance feature dead |
| 12 | **Debug `/health` uses wrong path** (`/api/health` vs `/health`) | Health check fails |

### 24.3 Medium

| # | Issue | Impact |
|---|-------|--------|
| 13 | **`updateProjectTagConfig` stub** — never calls API | Tag config updates silently fail |
| 14 | **Legacy audit API methods** — no backend routes | Dead code |
| 15 | **`changeOwnPassword` doesn't verify current password** on backend | Security gap |
| 16 | **`UserFeature` permissions unused** | Misleading type system |
| 17 | **Editor-only download rule** not enforced on backend | Admins can download via API |
| 18 | **Signup request approval queue unused** | Admin cannot review signups in UI |
| 19 | **AEP schema/datastream UI partially wired** | Incomplete AEP configure flow |

### 24.4 Low

| # | Issue | Impact |
|---|-------|--------|
| 20 | **Static audit log placeholders** during loading | Cosmetic UX |
| 21 | **Backend duplicate `/api/api/v1/analytics` routes** | Confusion |
| 22 | **Unused `adobe-api.ts`, `adobe-auth-api.ts`** | Dead code |
| 23 | **`addUserWithNumericId` mock function** | Dead code |

### 24.5 Frontend field → backend behavior map (key forms)

| Form / Field | Frontend location | Backend endpoint | Works? |
|-------------|-------------------|-----------------|--------|
| Project name, prod URL, industry | `create-project-form.tsx` | `POST /projects` | ✅ |
| Audit depth, tools, interaction scope | `audit-depth-dialog.tsx` | `POST /analytics-presence-audit/run` | ✅ (depth not role-checked) |
| Adobe credentials (client ID, secret, org) | `auto-tag-configure-form.tsx` | `POST /adobe/auth/token/dynamic` | ⚠️ double `/api` in some paths |
| GTM OAuth | configure form → callback page | `/gtm/oauth/*` | ✅ |
| User role on create | `settings/page.tsx` | `POST /users` | ❌ always creates admin |
| User role on edit | settings edit modal | `PUT /users/{id}` | ✅ |
| Heal mappings | `heal-interaction-mappings-settings.tsx` | `PUT /heal/interaction-mappings` | ✅ (no auth) |
| Web proxy settings | settings integrations tab | `PUT /settings/integrations/web-proxy` | ✅ (no admin check) |
| Change password | settings password tab | `POST /users/change-password` | ⚠️ no current-password verify |
| Define Goals save | orphaned `xdr/goals/[id]/page.tsx` | `POST /projects/{id}/complete-details` | ⚠️ UI not routed; API works via heal |

---

## 25. Key File Index

### 25.1 Frontend — entry & routing

| File | Purpose |
|------|---------|
| `frontend/src/main.tsx` | React mount |
| `frontend/src/App.tsx` | Router definition |
| `frontend/lib/api-config.ts` | API URL resolution, ApiClient |
| `frontend/lib/auth.ts` | Session management |
| `frontend/components/AuthGuard.tsx` | Route protection |
| `frontend/components/conditional-layout.tsx` | Provider stack |

### 25.2 Frontend — core flows

| File | Purpose |
|------|---------|
| `frontend/app/page.tsx` | Home dashboard + diagnose |
| `frontend/app/audit/page.tsx` | Audit hub |
| `frontend/components/audit-dashboard.tsx` | Audit project table |
| `frontend/components/audit-depth-dialog.tsx` | Audit wizard |
| `frontend/components/audit-results-real.tsx` | Results + heal UI |
| `frontend/components/audit-loading.tsx` | Progress + WebSocket |
| `frontend/components/create-project-form.tsx` | Project wizard |
| `frontend/components/auto-tag-configure-form.tsx` | Deploy configure |
| `frontend/app/settings/page.tsx` | Settings |

### 25.3 Frontend — platform logic

| File | Purpose |
|------|---------|
| `frontend/lib/tracking-contract.ts` | Contract model + platform resolution |
| `frontend/lib/audit-auto-heal-service.ts` | Heal trigger for all platforms |
| `frontend/lib/adobe-launch-setup.ts` | Launch property resolution |
| `frontend/lib/audit-gtm-connection.ts` | GTM heal config gate |
| `frontend/lib/aep-connect-options.ts` | AEP schema/datastream parsers |
| `frontend/lib/audit-multi-platform.ts` | Multi-platform audit runs |
| `frontend/lib/user-roles.ts` | RBAC helpers |
| `frontend/services/audit-websocket.ts` | WebSocket client |

### 25.4 Backend — entry & controllers

| File | Purpose |
|------|---------|
| `backend/main.py` | FastAPI app, middleware, router registration |
| `backend/controllers/base_controller.py` | Projects, users, auth, audit run |
| `backend/controllers/adobe_aep_controller.py` | Adobe + AEP APIs |
| `backend/controllers/deploy_request_controller.py` | Deploy queue |
| `backend/routers/autotag_routes.py` | Autotag/heal/rollback routes |
| `backend/controllers/websocket_controller.py` | WebSocket handlers |
| `backend/jwt_auth.py` | JWT dependencies |

### 25.5 Backend — engines

| File | Purpose |
|------|---------|
| `backend/core/launch_auto_heal/` | Launch heal modular system |
| `backend/core/aep_heal_orchestrator.py` | AEP heal coordinator |
| `backend/core/aep_websdk_audit_engine.py` | AEP audit engine |
| `backend/core/websdk_tags_setup.py` | AEP Web SDK deploy |
| `backend/core/aep_client.py` | AEP cloud client (mock/real) |
| `backend/services/advanced_analytics_audit_engine.py` | Launch + GTM audit |
| `backend/autotag_main.py` | Deploy orchestrator |
| `backend/core/audit_diagnosis_capabilities.py` | Platform ID normalization |
| `backend/core/tracking_blueprint_defaults.py` | Platform blueprints |

### 25.6 Documentation

| File | Purpose |
|------|---------|
| `docs/PRD-updated.md` | Product requirements |
| `docs/TECHNICAL_ARCHITECTURE_DOCUMENT.md` | Architecture |
| `docs/Local-Startup-Runbook.md` | Local dev setup |
| `docs/aep_tag_system_overview.md` | AEP system overview |
| `docs/GTM-Features-Overview.md` | GTM features |
| `docs/Adobe-Auto-Heal.md` | Launch auto-heal |

---

## 26. Recommended Reading Order for New Developers

1. **§0 Beginner's Guide** (this document) — plain-language product overview
2. **§1–3** of this document — executive summary, intent, users
3. `docs/PRD-updated.md` — business requirements
4. `docs/Local-Startup-Runbook.md` — get it running locally
5. `frontend/src/App.tsx` — understand routing
6. `frontend/lib/api-config.ts` — understand API wiring
7. `frontend/lib/user-roles.ts` + `backend/jwt_auth.py` — auth model
8. `frontend/app/page.tsx` → `audit/page.tsx` — main user journeys
9. `frontend/lib/tracking-contract.ts` — contract model
10. `backend/core/audit_diagnosis_capabilities.py` — platform normalization
11. `backend/core/launch_auto_heal/README.md` — Launch heal deep dive
12. `docs/aep_tag_system_overview.md` — AEP architecture
13. `docs/GTM-Features-Overview.md` — GTM architecture

---

## Appendix A — Local Development Quick Start

```bash
# Backend (port 8000)
cd backend
python main.py

# Frontend (port 3000)
cd frontend
npm run dev

# Set in frontend/.env
VITE_API_URL=http://localhost:8000/api
```

API docs: `http://localhost:8000/docs`  
SQLAdmin: `http://localhost:8000/admin`

---

## Appendix B — Platform ID Quick Reference

| Context | Adobe Launch | AEP Web SDK | GTM |
|---------|-------------|-------------|-----|
| Backend audit engine | `launch` | `aep_websdk` | `gtm` |
| Frontend UI / audit wizard | `adobe_launch` | `aep_websdk` | `gtm` |
| Tracking contract platform | `adobe_launch` | `aep_websdk` | `gtm` |
| Data layer root | `adobeDataLayer` | XDM via `alloy` | `dataLayer` |
| Beacon / network signal | `/b/ss/` | `/ee/.../interact` | `g/collect` |
| Deploy target API | Adobe Reactor | Reactor + AEP Platform | GTM API v2 |
| Heal endpoint prefix | `/api/autotag/adobe/` | `/api/autotag/aep/` | `/api/autotag/gtm/` |

---

*Document generated from comprehensive codebase analysis of `Acclerator-XDR-Web-App` on the develop branch. Last updated: July 10, 2026.*
