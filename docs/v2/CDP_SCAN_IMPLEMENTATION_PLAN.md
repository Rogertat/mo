# TrueMeasure CDP Scan Architecture — Phase-wise Implementation Plan

> **Audience:** Backend, frontend, automation, QA, and junior developers implementing the work with Cursor  
> **Product:** `Acclerator-XDR-Web-App`  
> **Repository root:** `e:\TrueMeasure\Acclerator-XDR-Web-App`  
> **Source brief:** `e:\TrueMeasure\PLAYWRIGHT_PERFORMANCE_ENGINEERING_BRIEF.md` v1.8  
> **Status:** Implementation grounding document — execute one phase at a time  
> **As-built truth (code-verified):** [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
> **Gap register & step-by-step order:** [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md)  
> **Pending backlog:** [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md)  
> **Delivery order:** Deep Scan first, then Page Scan, then Tag Scan *(Tag Scan shipped early in code)*  
> **Production browser target:** CDP through `nodriver`; no Playwright in backend production paths after final sign-off  
> **Testing:** Backend pytest; frontend Jest; frontend E2E Playwright remains a test runner only  

---

## 0. Authority, Alignment, and Approved Adaptations

This plan is the executable source of truth for the current repository. The engineering brief remains the product/architecture requirement source. Where the brief describes obsolete `backend/services/*` files, removed audit Celery tasks, or the earlier Page/Tag-first sequence, this plan supersedes those implementation details.

Approved adaptations:

- **Deep Scan is delivered first**, as explicitly requested for this implementation. This differs from the brief’s Page/Tag-first phase order, but retains the same three pipelines, CDP-only production target, verification layer, and acceptance outcomes.
- New backend modules are placed under the current `backend/core/*` architecture.
- Existing `url` remains the canonical request field. Optional `entry_url` may be accepted as an alias for brief compatibility, but both must resolve to the same value.
- Existing requests without `scan_type` retain legacy behaviour until deprecation; they are not silently forced into the new five-URL Page Scan contract.
- Frontend Playwright remains only as the UI E2E test runner. The “no Playwright” target applies to backend production browser automation.
- Public Tag Scan is a deployed-container artifact assessment. It reports recoverable, missing, ambiguous, and unsupported items and never claims per-page runtime proof.
- The brief’s performance numbers are target gates that must be proven on an agreed workload; they are not architectural guarantees.

Deep-first is higher risk than a Page-first vertical slice. To keep it practical, “Deep first” does not mean starting with 800 pages: Phase 2 proves one-page CDP collection and parity, Phase 3 proves discovery on a deterministic small site, and Phases 4–7 ramp 50 → 200 → 800 pages. Page Scan then packages the already proven page executor without creating a second engine.

### Brief-to-plan phase map

| Engineering brief | This plan |
|---|---|
| Brief Phase 0 — benchmark | Plan Phase 0 |
| Brief Phase 1 — scan types, CDP base, Page/Tag, ledger/gate | Plan Phases 1–2 for shared foundations; Page/Tag intentionally deferred to Phases 8–9 |
| Brief Phase 2 — Deep Scan, interactions, Celery fan-out | Plan Phases 3–6 |
| Brief Phase 3 — enterprise hardening | Plan Phase 7 |
| Brief Phase 4 — final presence-engine migration/removal | Plan Phase 10 |

### Non-negotiable implementation guardrails

- Do not use HTTP, sitemap, or entry-page extraction as the sole Deep Scan discovery method.
- Do not add new production Playwright code.
- Do not inflate timeouts to hide slow or unreliable waits.
- Do not skip durable fan-out for enterprise Deep Scan.
- Do not mark a scan complete without ledger and gate evaluation.
- Do not leave ExactValidation isolated to the XRapper path.
- Do not sample pages in Deep Scan after the declared inventory is frozen.
- Do not claim that frontier exhaustion proves that no unknown URL exists.
- Do not execute destructive customer actions without explicit authorization and test identities.

---

## 1. How to Use This Document

1. Complete only one phase at a time.
2. Within a phase, complete stories in the listed order.
3. Write or update tests before production logic where practical.
4. Run the phase-specific tests and regression gate before proceeding.
5. Do not remove the old audit path until the replacement passes its exit gate.
6. Keep every request/response change additive during migration.
7. Update the progress tracker below after each completed story.
8. Start each new Cursor session by providing:
   - This document.
   - The source brief.
   - The phase and story ID being implemented.
   - The listed impacted files.
   - The instruction not to work beyond that story.

### Progress tracker

> **Last synced with codebase:** 2026-07-30 (full code audit vs this plan). Completeness % = story-weighted estimate of plan intent implemented and wired (not exit-gate sign-off). Phase 10 excluded from program % below.

**Methodology:** Done = 100 · Partial ≈ remaining work vs story tasks · Missing/Not started = 0. Overall Phases 0–9 ≈ **77%**.

| Phase | Status | Completeness | Exit gate | Code reality (summary) |
|---|---|---|---|---|
| Phase 0 — Baseline and contracts | **PARTIAL** | **55%** | Baselines and contracts approved | Contract + safety docs + GO ADR exist; measured baseline runs empty; spikes mostly PENDING |
| Phase 1 — Shared scan and verification foundation | **DONE (code)** | **93%** | Additive contracts and ledgers tested | `scan_types`, `CDP_SCAN_TYPES_ENABLED`, router, ledger, Deep/Page/Tag gates, EV isolation wired; attempt/retention gaps remain |
| Phase 2 — CDP runtime foundation | **PARTIAL** | **67%** | CDP collector passes shadow tests | Collectors/supervisor/`cdp_slice` exist; Playwright still default; shadow suite & startup validate incomplete |
| Phase 3 — Deep Scan discovery | **PARTIAL** | **65%** | Rendered BFS and inventory reconciliation tested | `cdp_bfs_crawler` default ON (needs nodriver); Redis frontier only with durable; locale/depth policy gaps |
| Phase 4 — Durable Deep Scan orchestration | **PARTIAL** | **52%** | Restart-safe page processing tested | Celery app/queues/tasks exist; `AUDIT_DEEP_DURABLE_ORCHESTRATION` default OFF; `scan_page_task` real when nodriver; weak discovery resume |
| Phase 5 — Deep Scan interaction and journey execution | **PARTIAL** | **78%** | CDP interaction parity tested | `cdp_slice` + safety + evidence + journeys wired; not full Playwright discovery port; target/frame managers mostly tests-only |
| Phase 6 — Deep Scan aggregation and verification | **PARTIAL** | **74%** | Completeness and validation gates tested | `runtime_finish` wires aggregator + EV + gates; classic engines bypassed by `cdp_slice` (not fed CDP evidence) |
| Phase 7 — Deep Scan UI and enterprise hardening | **PARTIAL** | **78%** | Synthetic 50/200/800 + UI; measured SLA | UI/progress/coverage/exports/cache done; measured 50/200/800 SLA still open |
| Phase 8 — Page Scan | **DONE (code)** | **95%** | Five-URL CDP path without BFS; UI + E2E | `PageScanService` CDP-direct + gate/EV + `page-scan-summary`; sequential (not Celery fan-out) |
| Phase 9 — Tag Scan | **DONE** | **98%** | Public-container assessment accepted | Full pipeline + TS-0→TS-7; Tag Playwright E2E optional gap |
| Phase 10 — Full migration and retirement | **NOT STARTED** | **0%** | Backend Playwright removed after sign-off | Playwright remains default (`AUDIT_BROWSER_ENGINE=playwright`) |
| **Phases 0–9 overall** | — | **~77%** | — | Tag + Page strongest; Deep durable cutover + measured baselines weakest |

### Story status (synced 2026-07-30)

| Story | Status | Completeness | Evidence |
|---|---|---|---|
| E0-S1 | **PARTIAL** | 40% | Schema/scripts exist; `playwright-baseline.json` `pending_capture`, `runs=[]` |
| E0-S2 | **DONE** | 100% | `docs/v2/cdp-scan-contract.md` |
| E0-S3 | **PARTIAL** | 50% | GO ADR exists; capacity/spikes unproven |
| E1-S1 | **DONE** | 100% | `scan_types.py`, `CDP_SCAN_TYPES_ENABLED`, 422 validation |
| E1-S2 | **PARTIAL** | 70% | Models/migration + page/interaction writes; attempt helpers/retention incomplete |
| E1-S3 | **DONE** | 100% | Deep/Page `CoverageLedger`; Tag specialized ledger |
| E1-S4 | **DONE** | 100% | Deep/Page/Tag gates on finish path (`runtime_finish`) |
| E1-S5 | **DONE** | 90% | `ScanRouter` + controller/scheduler; still in-process threads by default |
| E1-S6 | **DONE** | 100% | In-memory EV; concurrency tests |
| E2-S1 | **PARTIAL** | 70% | nodriver + `cdp_config`/`cdp_client`; no startup validate/log |
| E2-S2 | **PARTIAL** | 65% | Supervisor wired to slice/crawler/journeys; no proxy/locale pools |
| E2-S3 | **DONE** | 95% | Network + data-layer collectors via `cdp_collector` |
| E2-S4 | **PARTIAL** | 60% | `cdp_waits.py` tested; prod uses `cdp_slice.runtime` waits |
| E2-S5 | **PARTIAL** | 55% | Opt-in shadow harness; ≥20 URL suite missing |
| E2-S6 | **PARTIAL** | 60% | Screenshot module + field; request plumbing incomplete |
| E3-S1 | **PARTIAL** | 70% | `url_policy.py`; locale/pagination/depth gaps |
| E3-S2 | **PARTIAL** | 55% | `frontier.py`; Redis when durable; no fencing tokens |
| E3-S3 | **PARTIAL** | 70% | CDP BFS default ON + needs nodriver engine |
| E3-S4 | **PARTIAL** | 65% | Reconciler + in-memory inventory cache |
| E4-S1 | **PARTIAL** | 60% | Celery app/queues/limits; durable default OFF |
| E4-S2 | **PARTIAL** | 55% | State machine on durable path |
| E4-S2A | **PARTIAL** | 30% | Discovery task exists; no mid-crawl resume/pipelining |
| E4-S3 | **PARTIAL** | 70% | `scan_page_task` real when nodriver; else stub |
| E4-S4 | **PARTIAL** | 40% | Per-domain concurrency; missing per-customer/backpressure |
| E4-S5 | **PARTIAL** | 55% | Progress bridge when durable ON; cancel tests thin |
| E5-S1 | **PARTIAL** | 55% | CDP inventory via slice; not full probe port |
| E5-S2 | **DONE** | 95% | `safety_policy.py` wired |
| E5-S3 | **PARTIAL** | 60% | `action_engine` wired; target/frame managers mostly unused |
| E5-S4 | **DONE** | 90% | `evidence_window.py` in slice |
| E5-S5 | **DONE** | 90% | Journey runner/schemas/executor wired Deep/Page |
| E6-S1 | **DONE** | 80% | Aggregator via `runtime_finish` |
| E6-S2 | **DONE** | 90% | EV adapter on production finish path |
| E6-S3 | **PARTIAL** | 35% | `cdp_slice` replaces Launch/GTM/AEP engines (not feed-through) |
| E6-S4 | **DONE** | 90% | `coverage_summary` / `completeness_status` / `validation_status` stamped |
| E7-S1 | **DONE** | 100% | Scan-type picker enables Deep/Page/Tag |
| E7-S2 | **DONE** | 100% | Progress stages + ledger counts |
| E7-S3 | **DONE** | 85% | Deep/Page summaries + exports; generic summary thinner |
| E7-S4 | **PARTIAL** | 25% | Synthetic 50/200/800 templates only |
| E7-S5 | **DONE** | 80% | Inventory cache seed-not-replace (memory) |
| E8-S1 → E8-S4 | **DONE** | 95% | CDP-direct Page Scan + UI/tests |
| E9-S1 → E9-S6 | **DONE** | 98% | Tag Scan product + TS-0→TS-7 |

**Next priority:** Capture measured Phase 0 baselines (E0-S1) and/or enable/prove durable Deep Scan cutover (`AUDIT_DEEP_DURABLE_ORCHESTRATION`) — see [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md).

---

## 2. Problem Statement

TrueMeasure audits live customer websites to determine whether Adobe Launch, Adobe Analytics, AEP Web SDK, GTM, GA4, data-layer values, forms, CTAs, scrolling, and other tracked interactions conform to the customer XDR/tagging specification.

The current implementation cannot reliably satisfy enterprise-scale audits:

- Browser waits include `networkidle` and fixed sleeps.
- Some paths create a browser for each URL.
- The presence audit uses an existing Playwright pool and asyncio batches, but the job remains in the API process and is not durable.
- The current presence crawler uses sitemap seeds and HTTP BFS; it does not render JavaScript routes.
- Validation and presence-audit pipelines are disconnected.
- Results do not prove that all declared pages and eligible interactions received a final disposition.
- The UI uses page-count-oriented `audit_depth` choices rather than outcome-oriented scan types.
- There is no Tag Scan pipeline for quickly comparing deployed container configuration with XDR.
- A server restart can lose in-process audit work.

### What this implementation solves

- Introduces **Deep Scan**, **Page Scan**, and **Tag Scan**.
- Uses CDP/nodriver for production browser discovery and runtime evidence.
- Makes Deep Scan durable and horizontally scalable.
- Adds a coverage ledger and completeness gate.
- Connects `ExactValidationService` to runtime scans.
- Preserves existing audit logics, DB records, routes, and WebSocket compatibility.
- Gives users a plain-language summary of what was found, checked, skipped, and found to have issues.
- Removes backend Playwright only after CDP parity and rollout sign-off.

### Why this solution

- Deep Scan requires rendered discovery for JavaScript and SPA websites.
- Page Scan should avoid expensive full-site crawling.
- Tag Scan should avoid page-by-page execution when configuration evidence is sufficient.
- CDP provides Chromium network, runtime, target, DOM, screenshot, and input primitives without a Playwright production dependency.
- Durable orchestration prevents long audits from being tied to one API process.
- A ledger and gate prevent incomplete work from being presented as complete.

### Current-codebase facts that supersede stale brief details

- There is no current `backend/services/` package; production code is under `backend/core/`.
- Presence audits already use `backend/core/browser/pool.py` and asyncio URL batches. The migration replaces that Playwright pool; it does not assume pooling and parallelism are absent.
- Current presence discovery is in `backend/core/audit/crawler.py` and uses sitemap seeds plus HTTP/static-HTML BFS, with optional `crawl4ai` code. Deep Scan replaces the primary discovery execution with CDP-rendered BFS.
- Audit Celery was removed from `backend/main.py`. There is no current audit `run_page_analysis` task or audit `celery_config.py`; Phase 4 creates new audit-specific infrastructure.
- `backend/core/deploy/recheck_tasks.py` has a separate optional Celery app for deploy rechecks and must not be treated as the audit task app.
- Current audit execution starts from `backend/controllers/base_controller.py` using `run_in_executor` and `_run_audit_in_thread`.
- Current WebSocket connections live in the API process through `backend/core/realtime/websocket_manager.py`; durable workers therefore require the Redis progress bridge in Phase 4.
- Current validation entry is `backend/controllers/validation_controller.py` plus `backend/core/validate/sync_run.py`, with `ExactValidationService` exposed through current validate modules.
- Main audit engines are `backend/core/audit/engines/launch.py`, `gtm.py`, and `aep.py`.
- Current explicit manual URL flow can exceed five URLs while still submitting `audit_depth: "single"`; the compatibility rules in Section 8 prevent an accidental breaking change.

---

## 3. Objectives and Success Criteria

### Product objectives

- Deep Scan: audit the complete declared URL inventory with rendered discovery and runtime evidence.
- Page Scan: audit one to five selected URLs with runtime evidence.
- Tag Scan: assess the deployed public tag-container configuration without crawling every page.
- Use the same validation and issue model across all scan types.
- Explain coverage in user-friendly language.

### Performance targets from the brief

| Scan | Target |
|---|---|
| Page Scan | No more than 8 minutes for five URLs; target no more than 5 minutes after tuning |
| Tag Scan | No more than 5 minutes; target no more than 3 minutes after tuning |
| Deep Scan | No more than 40 minutes for the agreed 800-page benchmark |

These are acceptance targets, not assumed facts. Phase 0 must establish workload profiles and baselines. Deep Scan may not be committed to a 40-minute SLA until the representative 800-page fixture passes.

Required capacity equation:

```text
required_active_page_slots =
    ceil((page_count × measured_p95_page_seconds × retry_factor) / available_scan_seconds)
```

The calculation must also include discovery, queueing, aggregation, journey, and validation time. With 800 pages and a 40-minute target, four domain-concurrent pages permit only about 12 seconds of average page service time; this is incompatible with the current ~61-second reference for interaction-heavy pages. Phase 0 must therefore define workload classes and either prove the target, obtain a higher customer-approved domain concurrency, pipeline discovery with execution, or publish a revised SLA.

### Mandatory compatibility

- Keep `POST /api/analytics-presence-audit/run`.
- Keep current single- and multi-platform audit responses.
- Preserve `audit_group_id`.
- Preserve current WebSocket message types and existing progress keys.
- Preserve current scenario schema and health-score calculations.
- Add new fields rather than removing old fields during migration.
- Keep `audit_depth` accepted until Phase 10.

---

## 4. Scope

### In scope

- Backend production browser automation for presence audit, validation, analytics jobs, and related scan collection paths.
- Three scan-type pipelines.
- CDP browser lifecycle, network collection, rendered discovery, interactions, screenshots, frames, tabs, and journeys.
- Redis/Celery-backed Deep Scan orchestration.
- URL, interaction, journey, container, and validation ledgers.
- ExactValidation and existing audit-logic integration.
- DB persistence, WebSocket progress, API schemas, exports, and UI.
- Feature flags, rollout, rollback, telemetry, and tests.

### Out of scope

- Rewriting XDR authoring.
- Changing existing heal business rules.
- Using static HTTP or sitemap as the sole Deep Scan discovery method.
- Treating public tag files as runtime proof that tags fired on every page.
- Executing destructive customer actions without explicit journey authorization.
- Replacing frontend Playwright E2E tests.
- Removing backend Playwright before CDP parity is accepted.

---

## 5. Important Terminology

| Term | Meaning |
|---|---|
| Declared inventory | Union of rendered discovery and approved seeds such as sitemap, customer URL list, CMS export, and historical URLs |
| Discovered | Found by one or more configured discovery sources |
| Eligible | Allowed to be exercised under scope and safety policy |
| Attempted | Automation tried to execute the item |
| Executed | The browser action completed |
| Observed | Expected browser state or analytics evidence was captured |
| Skipped | Not attempted; must include a reason |
| Failed | Attempted but did not complete or produce required evidence |
| Complete | Every mandatory item in the declared scope has a valid final disposition and scan-specific gate passes |
| Partial | Results are usable but one or more mandatory items were skipped, failed, or inaccessible within allowed thresholds |
| Scan failed | The scan cannot provide a trustworthy result |

“Complete” does not mean that an unknown URL cannot exist. It means the declared inventory and configured policy were fully accounted for.

---

## 6. Current Architecture

```text
Vite/React frontend
    |
    | POST /api/analytics-presence-audit/run
    v
FastAPI base_controller.py
    |
    | background thread / run_in_executor
    v
core/audit/orchestrator.py
    |
    +--> core/audit/crawler.py
    |      sitemap seeds + aiohttp/static-HTML BFS
    |
    +--> asyncio URL batches
    |      current batch concurrency
    |
    +--> core/browser/pool.py
    |      Playwright Chromium pool
    |
    +--> core/audit/engines/{launch,gtm,aep}.py
           Launch / GTM / AEP Web SDK audit engines
           |
           +--> core/interaction/cta_engine.py
           +--> core/interaction/form_engine.py
           +--> core/interaction/discovery/*
           +--> core/interaction/probes/*
           +--> beacon/data-layer collection
    |
    +--> SQLModel audit/scenario records
    +--> in-process WebSocket manager

Separate path:
/api/validation/validate-sync
    -> core/validate/*
    -> ExactValidationService
    -> Playwright browser per URL in parts of the path

Current gaps:
- API-process job ownership
- no scan_type router
- no rendered full-depth crawl
- no durable per-page queue
- no unified coverage ledger/gate
- ExactValidation disconnected from presence audit
```

---

## 7. Target Architecture

```text
Vite/React frontend
    |
    | existing endpoint + additive scan_type
    v
FastAPI scan controller
    |
    v
Scan Router
    |
    +----------------------+----------------------+----------------------+
    |                      |                      |
    v                      v                      v
DEEP SCAN              PAGE SCAN              TAG SCAN
    |                      |                      |
    | CDP rendered BFS     | 1-5 supplied URLs    | locate public container
    | + approved seeds     | no BFS               | fetch Launch/GTM files
    v                      v                      v
Durable orchestrator   CDP page tasks         container parser
Redis/Celery               |                      |
    |                      |                      |
    | page work queue      |                      |
    v                      v                      v
Host-local CDP browser supervisor (nodriver)   XDR config mapper
    |
    +--> isolated browser context/tab per page
    +--> CDP Network events and beacon hooks
    +--> Runtime.evaluate for data layers
    +--> forms, CTAs, scroll, frames, popups, tabs
    +--> authorized journeys
    |
    v
Audit Aggregator
    |
    +--> Coverage Ledger
    +--> ExactValidationService
    +--> Existing audit logics
    +--> Completeness Gate
    |
    v
Existing audit/scenario DB records
+ additive execution/ledger tables
+ evidence_summary.scan_type
+ coverage_summary
+ completeness_status
+ validation_status
    |
    +--> existing WebSocket types + additive progress fields
    +--> user-friendly coverage UI
    +--> existing exports + coverage section
```

### Browser ownership rule

Celery workers must not share Python browser objects. The initial supported topology is:

```text
API process
    -> audit Celery queues in Redis
    -> N audit-page worker processes/containers
         -> one long-lived asyncio loop per worker process
         -> one CDP browser supervisor per worker process
         -> one reusable Chromium process per worker process
         -> one active Celery page task per worker process
         -> isolated context/tab created and closed for each page
```

Use Celery `prefork` with one child per worker container or `solo` for the dedicated page-worker process; do not use gevent/eventlet for nodriver. Scale by adding measured page-worker processes/containers. Browser launch count must remain no greater than active page-worker processes, not page count.

Before implementation, Phase 2 must prove the exact supported Windows development and Linux production topology. A future host-wide browser daemon would require an explicit RPC protocol and is not part of the initial implementation.

---

## 8. Scan Contracts

### Additive request shape

```json
{
  "project_id": 1,
  "url": "https://example.com",
  "entry_url": "https://example.com",
  "urls": [],
  "scan_type": "deep_scan",
  "audit_depth": "all",
  "audit_types": ["launch", "gtm", "aep_websdk"],
  "interaction_scope": [],
  "show_infrastructure_issues": false,
  "discovery_mode": "prescriptive",
  "enable_proxy_rotation": true,
  "journeys": [],
  "inventory_seeds": []
}
```

### Compatibility mapping

When `scan_type` is absent:

| Existing request | Temporary mapping |
|---|---|
| Any legacy request while compatibility flag is enabled | Execute the existing legacy path unchanged |
| `single` with one URL after compatibility cutover | `page_scan` |
| `10`, `25`, `50`, `100`, or `all` after compatibility cutover | `deep_scan` |
| Legacy `single` with more than five explicit URLs | Continue legacy path or return a migration message; never truncate silently |
| UI-only `manual_entry` | Frontend currently submits `single` plus `urls`; apply the previous row |

Do not automatically map any existing depth to Tag Scan. Tag Scan must be selected explicitly because it provides configuration evidence, not per-page runtime evidence.

For explicit new requests:

- `page_scan` requires 1–5 URLs.
- `deep_scan` requires `url` or `entry_url`.
- `tag_scan` requires `url` or `entry_url`.
- If both `url` and `entry_url` are supplied and differ after normalization, return 422.

### Response additions

Add inside `evidence_summary`:

```json
{
  "scan_type": "deep_scan",
  "completeness_status": "partial",
  "validation_status": "issues_found",
  "coverage_summary": {
    "urls_input": 1,
    "urls_discovered": 800,
    "urls_audited": 796,
    "urls_failed": 4,
    "bfs_frontier_empty": true,
    "orphan_url_count": 2,
    "interactions_discovered": 1420,
    "interactions_eligible": 1392,
    "interactions_attempted": 1392,
    "interactions_observed": 1376,
    "interactions_skipped": 28,
    "journeys_configured": 3,
    "journeys_completed": 3,
    "journeys_failed": 0,
    "container_rules_parsed": null,
    "xdr_items_mapped": null,
    "xdr_items_missing": null,
    "exact_validation_run": true,
    "exact_validation_pass": false,
    "skipped_items": [
      {
        "type": "cta",
        "url": "https://example.com/account",
        "reason": "production_safety_policy"
      }
    ]
  }
}
```

Keep existing summary keys such as `total_pages_scanned`, `category_scores`, `completed_urls`, `total_urls`, and `live_partial`.

---

## 9. Verification Architecture

### Verification flow

```text
Evidence collection
    |
    v
Coverage ledger
    | records discovered / eligible / attempted / executed /
    | observed / skipped / failed
    v
ExactValidationService
    | runtime evidence vs XDR
    | Tag Scan uses container evidence vs XDR
    v
Existing audit logics
    | platform and scenario checks
    v
Completeness gate
    | complete / partial / failed
    v
Persist and publish
    | DB + WebSocket + UI + export
```

### Separate statuses

- `completeness_status`: Was the declared scope accounted for?
- `validation_status`: Did the implementation conform to XDR?
- `overall_status`: Existing product-level status derived without breaking current consumers.

A scan can be complete and still have validation issues. That means TrueMeasure checked the complete declared scope and found problems.

### Formal ledger invariants

The gate must evaluate these invariants before any percentage threshold:

```text
declared_urls =
    eligible_urls + policy_excluded_urls + inaccessible_urls + canonical_duplicates

eligible_urls =
    observed_urls + terminal_failed_urls

discovered_interactions =
    eligible_interactions + policy_excluded_interactions + unsupported_interactions

eligible_interactions =
    observed_interactions + terminal_failed_interactions
```

Additional rules:

- `attempted` is not equivalent to `executed` or `observed`.
- Safety exclusions are policy-excluded, not silently skipped.
- Every terminal exclusion/failure requires a reason.
- Any unresolved lease, missing reason, reached cap, unfinished frontier item, or missing ledger row prevents `complete`.
- A journey that failed with a reason is accounted for but not completed.
- Validation failure affects `validation_status`; it does not make evidence collection incomplete.
- Complete collection does not imply correct analytics implementation.

### Gate rules

#### Deep Scan

- Complete:
  - Frontier is empty.
  - Every declared URL has a final disposition.
  - `urls_audited = eligible_urls`; policy exclusions and inaccessible URLs are separately reported.
  - Every successfully loaded page ran required validators.
  - Every discovered form and CTA is classified; every eligible form/CTA is attempted and reaches observed or terminal-failed state.
  - Every journey reaches a terminal result; failed journeys prevent a fully successful journey result.
  - ExactValidation ran.
- Partial:
  - At least one but no more than 5% of eligible pages failed after retry.
  - Orphan/inaccessible URLs are reported.
  - All failures and exclusions have reasons.
- Failed:
  - Discovery did not terminate cleanly.
  - More than 5% of mandatory pages are unaudited.
  - Ledger records are missing.
  - Validation engine failed globally.

#### Page Scan

- Complete:
  - All one to five input URLs reached a final disposition.
  - Required interaction and validation checks ran on successful pages.
  - `forms_attempted = forms_eligible` and `ctas_attempted = ctas_eligible`.
  - ExactValidation ran.
- Partial:
  - At least one URL or eligible interaction failed after retry.
- Failed:
  - More than half the URLs failed or validation failed globally.

#### Tag Scan

- Complete:
  - Container files and referenced chunks were fetched.
  - Parse completed without fatal errors.
  - Every XDR item is mapped, missing, unsupported, or ambiguous.
  - URL/page conditions recoverable from the public artifact are inventoried and compared.
- Partial:
  - Some referenced resources could not be fetched or interpreted.
- Failed:
  - Container was not found or primary parsing failed.

---

# 10. Phase-wise Implementation

## Phase 0 — Baseline, Safety, and Contract Freeze

### Epic E0 — Establish measurable current behaviour

#### Story E0-S1

**As an engineering team, I want reproducible baseline measurements so that CDP improvements are compared with evidence rather than estimates.**

Acceptance criteria:

- Benchmark Page-like runs on 1 and 5 URLs.
- Benchmark existing presence audits on 10 and 50 pages.
- Record a Tag Scan fixture-size and parser-throughput target even though no current Tag Scan baseline exists.
- Record stage timing, CPU, memory, browser launches, retries, failures, and beacon counts.
- Store results in `docs/benchmarks/playwright-baseline.json`.
- Record the exact test sites and environment without storing secrets.

Tasks:

1. Add a benchmark schema with run ID, commit, environment, scan shape, URL count, duration, p50/p95 page time, CPU, peak RSS, and failures.
2. Instrument existing stages without changing behaviour.
3. Capture at least three runs per workload.
4. Document limitations of the 800-page target until a representative site is available.

Files:

- New `docs/benchmarks/playwright-baseline.json`
- New `docs/benchmarks/README.md`
- Reuse existing `backend/core/audit/workflow_timing.py`, `stage_timing.py`, and orchestrator timing hooks; do not duplicate them.

Tests:

- Unit-test benchmark serialization.
- Verify timing instrumentation does not alter API responses.

#### Story E0-S2

**As a product owner, I want scan and completeness terms frozen so that backend, frontend, and reports use the same meaning.**

Tasks:

1. Approve `page_scan`, `tag_scan`, and `deep_scan`.
2. Approve compatibility mapping from `audit_depth`.
3. Define URL normalization.
4. Define allowed and blocked production interactions.
5. Define the benchmark workload.
6. Define user-facing labels:
   - “Scan complete”
   - “Scan completed with gaps”
   - “Scan could not be completed”
   - “Issues found”
   - “No issues found in checked scope”

Deliverable:

- New `docs/cdp-scan-contract.md`.

#### Story E0-S3 — Architecture feasibility checkpoint

**As an architecture owner, I want the high-risk assumptions proven before feature development so that junior developers do not build on an invalid runtime model.**

Required spikes and decisions:

1. Nodriver licensing approval and approved distribution model.
2. Pin a nodriver, Chrome, and CDP protocol compatibility matrix.
3. Prove on Windows development and Linux production-like environments:
   - browser startup/shutdown
   - isolated contexts
   - OOPIF/cross-origin frame attachment
   - popup/new-tab auto-attach
   - redirects and POST-body capture
   - `sendBeacon` and fetch-keepalive capture
   - authenticated proxy flow
   - browser crash recovery
4. Approve the one-browser-per-page-worker-process topology.
5. Define Redis persistence, visibility timeout, and outage expectations.
6. Produce a throughput/capacity worksheet for 50, 200, and 800 pages.
7. Define numeric acceptance thresholds used by later parity gates.

Required numeric defaults to approve or replace:

- Beacon recall against baseline: at least 99.5%; no missing mandatory beacon class.
- Data-layer required-field parity: 100% on golden fixtures.
- Duplicate final writes: zero.
- Browser crash rate: below 0.5% of page attempts in soak.
- Unbounded RSS growth: none; define an allowed MB increase over 500 contexts.
- Stale lease recovery: within configured visibility timeout plus 30 seconds.
- Customer-domain concurrency: approved per workload, starting at 2–4.

Deliverable:

- New `docs/cdp-architecture-decision-record.md`.
- A clear GO/NO-GO decision. Phase 1 must not start on NO-GO.

### Phase 0 test gate

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\backend
pytest tests/test_audit_workflow_timing.py tests/test_audit_stage_timing.py tests/test_audit_timing_phase6_validation.py -q --tb=short
python -c "from main import app"
```

### Phase 0 exit gate

- Baseline reviewed.
- Safety policy reviewed.
- API compatibility and terminology approved.
- Architecture decision record is GO.
- Capacity worksheet states whether the brief’s 800-page/40-minute target is currently feasible.
- No production behaviour changed.

### Cursor handoff prompt

```text
Implement only Phase 0 Story <ID> from e:\TrueMeasure\CDP_SCAN_IMPLEMENTATION_PLAN.md.
Use e:\TrueMeasure\PLAYWRIGHT_PERFORMANCE_ENGINEERING_BRIEF.md as the requirement source.
Do not change browser behaviour or API contracts. Add tests and stop after the story test gate.
```

---

## Phase 1 — Shared Scan and Verification Foundation

**Depends on:** Phase 0  
**Production impact:** Additive contracts behind feature flags; old execution remains default.

### Epic E1 — Add shared scan contracts and ledgers

#### Story E1-S1 — Scan-type request contract

**As an API consumer, I want to select a scan type so that TrueMeasure runs the correct evidence pipeline.**

Tasks:

1. Add a string-literal scan type model; do not use a Python enum if existing conventions prefer validated literals.
2. Add optional `scan_type`, `entry_url`, `journeys`, and `inventory_seeds` to `AnalyticsPresenceAuditRequest`.
3. Validate:
   - Page Scan requires 1–5 URLs.
   - Deep Scan requires `url`.
   - Tag Scan requires `url`.
4. Preserve `audit_depth`.
5. Add `resolve_scan_type(request)` compatibility helper.
6. Add feature flag `CDP_SCAN_TYPES_ENABLED`.
7. Return a clear 422 response for invalid combinations.

Files:

- Update `backend/models/analytics_presence_schemas.py`
- Update `backend/env_defaults.py`
- New `backend/core/audit/scan_types.py`
- Tests `backend/tests/test_scan_types.py`

#### Story E1-S2 — Persistent execution ledger

**As an auditor, I want every discovered item to have a final disposition so that reports cannot silently omit work.**

New SQLModel tables:

- `AuditScanPageDB`
- `AuditScanInteractionDB`
- `AuditScanJourneyDB`
- `AuditScanAttemptDB`

Minimum page fields:

- `audit_id`, `audit_session_id`
- normalized URL and URL hash
- discovery sources
- state
- attempt count
- worker lease/heartbeat timestamps
- error code/message
- started/completed timestamps

Minimum interaction fields:

- page ID
- interaction type/subtype
- stable locator fingerprint
- safety classification
- eligible, attempted, executed, observed
- skip/failure reason
- correlated beacon IDs

Tasks:

1. Add models without changing existing audit/scenario tables.
2. Add indexed uniqueness constraints for idempotency.
3. Add a migration script following the repository’s manual migration convention.
4. Make the migration idempotent for MySQL and SQLite and test index-width/foreign-key behaviour.
5. Add repository/query functions.
6. Add cleanup and retention rules.
7. Document expand/contract rollout: deploy schema first, then compatible code; never drop tables during this program.
8. Rehearse the migration against a production-like backup before Phase 4.

Files:

- New `backend/models/scan_execution.py`
- Update `backend/models/__init__.py`
- New `backend/db/query/scan_execution_queries.py`
- New `backend/db/migration/add_scan_execution_tables.py`
- Tests `backend/tests/test_scan_execution_models.py`
- Tests `backend/tests/test_scan_execution_queries.py`

#### Story E1-S3 — Coverage ledger service

**As a user, I want TrueMeasure to explain what it found and checked so that I can trust the result.**

Tasks:

1. Implement ledger operations:
   - record URL discovered
   - record page attempt/result
   - record interaction discovered/result
   - record journey result
   - record container item
2. Require a reason for skipped/failed terminal states.
3. Make writes idempotent.
4. Produce `coverage_summary`.
5. Keep scan-type-specific fields `null` when not applicable.

Files:

- New `backend/core/audit/coverage/__init__.py`
- New `backend/core/audit/coverage/ledger.py`
- New `backend/core/audit/coverage/schemas.py`
- Tests `backend/tests/test_coverage_ledger.py`

#### Story E1-S4 — Completeness gate

**As a report consumer, I want incomplete scans clearly marked so that partial evidence is never presented as complete.**

Tasks:

1. Implement pure scan-specific gate functions.
2. Return status, reason codes, user message, and technical details.
3. Keep completeness separate from validation.
4. Unit-test every boundary, including the Deep Scan 5% threshold.

Files:

- New `backend/core/audit/coverage/completeness_gate.py`
- Tests `backend/tests/test_completeness_gate.py`

#### Story E1-S5 — Scan router and controller compatibility

**As an API consumer, I want the existing audit endpoint to route new scans without breaking legacy or multi-platform requests.**

Tasks:

1. Create `backend/core/audit/scan_router.py`.
2. Keep authentication, project authorization, audit-group creation, and response DTO construction in their current controller boundaries.
3. In `backend/controllers/base_controller.py`, route only explicit feature-flagged `scan_type` requests through `ScanRouter.start_scan`.
4. Leave legacy requests on `_run_audit_in_thread` until cutover.
5. Preserve one audit session per platform and `/api/analytics-presence-audit/by-group/{id}`.
6. Add a route for scheduled audits through the same router; update `backend/core/audit/scheduler.py` before enabling the flag.
7. Preserve existing `task_id` response field. For durable scans it may contain the orchestrator task ID; legacy scans continue returning the current value.
8. Add OpenAPI and response snapshot tests.

Files:

- New `backend/core/audit/scan_router.py`
- Update `backend/controllers/base_controller.py`
- Update `backend/core/audit/scheduler.py`
- Update `backend/models/analytics_presence_schemas.py`
- Tests `backend/tests/test_scan_router.py`
- Tests `backend/tests/test_scan_router_routes.py`

#### Story E1-S6 — ExactValidation concurrency safety

**As a scan worker, I want validation isolated by audit so that simultaneous scans cannot overwrite each other’s output.**

Current risk:

- `backend/core/validate/contract_checker.py` writes shared files such as `output/final_Error_log1.json` and `output/summary_report.json`.

Tasks:

1. Make validation return in-memory result objects.
2. Remove shared global output filenames from runtime behaviour or make debug artifacts audit-scoped and optional.
3. Keep the existing public response schema.
4. Define DB/session ownership for concurrent validation.
5. Import the public validation surface through `backend/core/validate/orchestrator.py` where practical.
6. Add two-simultaneous-audit isolation tests.

Files:

- Update `backend/core/validate/contract_checker.py`
- Update `backend/core/validate/orchestrator.py`
- Tests `backend/tests/test_exact_validation_concurrency.py`

### Phase 1 test gate

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\backend
pytest tests/test_scan_types.py tests/test_scan_execution_models.py tests/test_scan_execution_queries.py tests/test_coverage_ledger.py tests/test_completeness_gate.py tests/test_scan_router.py tests/test_scan_router_routes.py tests/test_exact_validation_concurrency.py -q --tb=short
pytest tests/test_routers_comprehensive.py tests/test_main.py -q --tb=short
python -c "from main import app"
```

### Phase 1 exit gate

- Old requests still work.
- New contracts are feature-flagged.
- Ledger and gate pass unit/integration tests.
- No CDP production traffic yet.

---

## Phase 2 — CDP Runtime Foundation

**Depends on:** Phase 1  
**Goal:** Build reusable CDP infrastructure before Deep Scan logic.

The brief’s instruction to remove `networkidle` and fixed sleeps is implemented in the new CDP waits and migrated engines. Because the approved target forbids Playwright, this plan does not invest in a second interim rewrite of the retiring Playwright path unless production support requires an isolated hotfix. No new CDP path may call `networkidle` or use an unbounded/fixed sleep as readiness proof.

### Epic E2 — Provide a reliable CDP browser runtime

#### Story E2-S1 — Dependency and configuration

**As a backend engineer, I want a controlled nodriver dependency and CDP configuration so that runtime behaviour is reproducible.**

Tasks:

1. Add nodriver using the project’s Python dependency process.
2. Add environment settings:
   - `CDP_ENABLED`
   - `CDP_SHADOW_MODE`
   - `CDP_BROWSER_SLOTS`
   - `CDP_BROWSER_MAX_PAGES`
   - `CDP_BROWSER_MAX_RSS_MB`
   - `CDP_PAGE_TIMEOUT_SECONDS`
3. Validate values at startup.
4. Log Chrome and protocol versions.
5. Confirm nodriver licensing with the organization before production distribution.
6. Hide nodriver behind internal interfaces so another CDP client can replace it without changing scan logic.

Files:

- Update `backend/requirements.txt`
- Update `backend/env_defaults.py`
- New `backend/core/browser/cdp_config.py`
- New `backend/core/browser/cdp_client.py`
- Tests `backend/tests/test_cdp_config.py`

#### Story E2-S2 — Host-local CDP browser supervisor

**As a scan worker, I want bounded reusable Chromium capacity so that scans avoid launch storms and memory exhaustion.**

Responsibilities:

- Start and health-check Chromium.
- Create isolated contexts/tabs.
- Enforce a semaphore.
- Partition pools by proxy/locale policy.
- Close contexts after each page.
- Recycle browsers after crash, page count, or memory threshold.
- Expose launch/context metrics.

Files:

- New `backend/core/browser/cdp_browser_supervisor.py`
- New `backend/core/browser/cdp_session.py`
- New `backend/core/browser/cdp_health.py`
- Tests `backend/tests/test_cdp_browser_supervisor.py`

Do not modify `core/browser/pool.py` yet. It remains the fallback during migration.

#### Story E2-S3 — Network and data-layer collector

**As an audit engine, I want complete analytics evidence from CDP so that validation receives equivalent beacon and data-layer data.**

Tasks:

1. Enable CDP Network before navigation.
2. Capture request URL, method, headers, post data, initiator, frame, redirect, and timing.
3. Inject pre-navigation hooks for `navigator.sendBeacon` and fetch keepalive.
4. Capture:
   - Adobe `/b/ss/`
   - GA/GA4 collect endpoints
   - AEP Edge requests
5. Read configured data layers through `Runtime.evaluate`.
6. Correlate evidence with page and interaction IDs.
7. Redact configured sensitive values.

Files:

- New `backend/core/browser/cdp_network_collector.py`
- New `backend/core/browser/cdp_data_layer_collector.py`
- Port behaviour from `backend/core/audit/sendbeacon_hook.py`
- Port equivalent behaviour from `backend/core/audit/data_layer_hook.py`
- Inspect `backend/core/browser/audit_browser.py`, `backend/core/audit/beacon_store.py`, and `backend/core/audit/data_layer_logging.py`
- Tests `backend/tests/test_cdp_network_collector.py`
- Integration `backend/tests/test_cdp_collector_integration.py`

#### Story E2-S4 — CDP wait utilities

**As an audit engine, I want signal-driven waits so that analytics-heavy sites do not stall on network idle.**

Implement bounded waits for:

- DOM ready.
- Selector/state.
- route change.
- qualifying beacon.
- data-layer predicate.
- network quiet window after qualifying evidence.

Files:

- New `backend/core/browser/cdp_waits.py`
- Reuse semantics from `backend/core/interaction/probes/tracking_wait.py`
- Tests `backend/tests/test_cdp_waits.py`

#### Story E2-S5 — Shadow comparison harness

**As a migration owner, I want CDP collection compared with current Playwright evidence so that missing beacons are found before cutover.**

Tasks:

1. Run CDP collector without affecting persisted results.
2. Compare request counts, request bodies, data-layer values, frames, screenshots, errors, and elapsed time.
3. Store only summary differences in logs/test artifacts.
4. Test at least 20 representative URLs across Launch, GTM, and AEP.

Files:

- New `backend/core/browser/cdp_shadow_compare.py`
- Tests `backend/tests/test_cdp_shadow_compare.py`

#### Story E2-S6 — Screenshot policy

**As an operator, I want screenshots captured only when configured so that scans do not waste time and memory.**

Tasks:

1. Add `enable_screenshots` to the additive request contract.
2. Default to failure-only screenshots for Deep Scan.
3. Use CDP `Page.captureScreenshot`.
4. Set maximum dimensions/bytes and avoid unbounded full-page stitching.
5. Store screenshot metadata in evidence; keep binary retention configurable.
6. Unit-test disabled, failure-only, and always modes.

Files:

- Update `backend/models/analytics_presence_schemas.py`
- New `backend/core/browser/cdp_screenshot.py`
- Tests `backend/tests/test_cdp_screenshot.py`

### Phase 2 exit gate

- No browser leaks in a 500-page context lifecycle soak.
- Required beacon bodies match the golden baseline.
- Browser crash recovery tested.
- Windows and production-like Linux runtime tests pass.
- OOPIF, popup, proxy-authentication, and sendBeacon capability spikes pass.
- CDP remains behind a flag.

---

## Phase 3 — Deep Scan Discovery

**Depends on:** Phases 1–2  
**Goal:** Create the declared Deep Scan URL inventory before page interactions.

### Epic E3 — Rendered breadth-first discovery

#### Story E3-S1 — URL normalization and policy

**As a crawler, I want deterministic URL identity so that the same page is not audited repeatedly.**

Implement:

- Same-domain policy.
- Scheme/host normalization.
- Fragment removal.
- Tracking-parameter removal.
- Configurable query allowlist.
- Trailing-slash policy.
- Canonical hints without blindly replacing requested URLs.
- Locale and pagination policy.
- Maximum URL and depth safety limits.

Files:

- New `backend/core/audit/deep_scan/url_policy.py`
- Tests `backend/tests/test_deep_scan_url_policy.py`

#### Story E3-S2 — Redis frontier

**As a Deep Scan orchestrator, I want a persisted deduplicated frontier so that Phase 4 can resume discovery after restart.**

Tasks:

1. Define frontier keys per audit session.
2. Use atomic seen/enqueue operations.
3. Track queued, leased, visited, failed, and excluded URLs.
4. Persist discovered URLs to the page ledger.
5. Add cancellation and expiry.

Files:

- New `backend/core/audit/deep_scan/frontier.py`
- Tests `backend/tests/test_deep_scan_frontier.py`

#### Story E3-S3 — CDP BFS crawler

**As a Deep Scan user, I want rendered links followed until the frontier is empty so that JavaScript-generated site structure is included.**

Per page:

1. Acquire CDP slot.
2. Navigate to `domcontentloaded`.
3. Apply approved consent policy.
4. Perform bounded light scrolling.
5. Extract rendered links, canonical links, alternates, and safe route observations.
6. Observe SPA history changes.
7. Normalize and enqueue eligible links.
8. Record failures/exclusions.
9. Release context.

Files:

- New `backend/core/audit/deep_scan/cdp_bfs_crawler.py`
- New `backend/core/audit/deep_scan/link_extractor.py`
- Tests `backend/tests/test_cdp_bfs_crawler.py`
- Fixtures under `backend/tests/fixtures/deep_scan/`

#### Story E3-S4 — Seed reconciliation

**As an enterprise user, I want sitemap and customer URLs merged with rendered discovery so that orphans are accounted for.**

Sources:

- Entry URL.
- `robots.txt` sitemap declarations.
- Sitemap indexes and child sitemaps.
- Request `inventory_seeds`.
- Optional CMS/customer import.
- Historical audit URLs.

Rule: these seed the CDP frontier; they do not replace rendered discovery.

Output:

- Per-source URL counts.
- Orphan candidates.
- Conflicts and exclusions.
- `bfs_frontier_empty`.

Files:

- New `backend/core/audit/deep_scan/inventory_reconciler.py`
- Adapt reusable logic from `backend/core/audit/crawler.py`
- Tests `backend/tests/test_inventory_reconciler.py`

### Phase 3 integration test

Create a deterministic local fixture site containing:

- Multi-level links.
- JavaScript-created links.
- SPA route.
- sitemap-only URL.
- redirect.
- duplicate query URL.
- unreachable URL.

Verify the expected declared inventory and every disposition.

### Phase 3 exit gate

- Frontier state survives process restart and can be resumed by an explicit test harness; automatic task recovery is a Phase 4 gate.
- Rendered links are found.
- Seed-only orphans are represented.
- Frontier-empty does not bypass unresolved ledger records.

---

## Phase 4 — Durable Deep Scan Orchestration

**Depends on:** Phase 3

### Epic E4 — Make Deep Scan restart-safe and scalable

#### Story E4-S1 — Celery/Redis infrastructure

**As an operator, I want durable audit tasks so that long scans survive API restarts.**

Tasks:

1. Add a dedicated Celery app named `audit_celery_app`; do not reuse or collide with `core/deploy/recheck_tasks.py` and its deploy-recheck `celery_app`.
2. Add queues:
   - `audit-orchestrator`
   - `audit-discovery`
   - `audit-page`
   - `audit-aggregate`
3. Configure acknowledgement after completion, visibility timeout, prefetch of one, retry policy, and dead-letter handling.
4. Do not reuse optional deploy-recheck Celery configuration implicitly.
5. Document worker startup and health checks.
6. Configure time limits as environment-driven starting values:
   - orchestrator soft/hard: 3300/3600 seconds
   - discovery task soft/hard: benchmark-driven, below orchestrator hard limit
   - page task soft/hard: 105/120 seconds initially, changed only from measured Phase 0/7 data
   - aggregator soft/hard: 300/360 seconds
7. Configure Redis persistence/HA expectations, key expiry, eviction policy, and visibility timeout.

Files:

- New `backend/core/jobs/audit_celery_app.py`
- New `backend/core/jobs/audit_tasks.py`
- New `backend/core/jobs/audit_task_config.py`
- Update `backend/requirements.txt` only where missing
- Update `backend/env_defaults.py`
- Tests `backend/tests/test_audit_task_config.py`

#### Story E4-S2 — Deep Scan orchestrator state machine

States:

```text
CREATED
-> DISCOVERING
-> QUEUING_PAGES
-> SCANNING_PAGES
-> AGGREGATING
-> VERIFYING
-> COMPLETED | PARTIAL | FAILED | CANCELLED
```

Tasks:

1. Persist transitions.
2. Make transitions idempotent.
3. Reconcile stale leases.
4. Prevent duplicate aggregation.
5. Support cancellation.
6. Publish progress events to Redis; do not call the API process’s in-memory WebSocket manager directly.
7. Use fencing tokens so a stale/redelivered worker cannot commit after its lease is superseded.

Files:

- New `backend/core/audit/deep_scan/orchestrator.py`
- New `backend/core/audit/deep_scan/state_machine.py`
- Tests `backend/tests/test_deep_scan_state_machine.py`

#### Story E4-S2A — Durable discovery task

**As an orchestrator, I want the Phase 3 crawler executed as a durable task so that discovery resumes automatically after process failure.**

Tasks:

1. Run discovery through `audit-discovery`.
2. Lease frontier entries with fencing tokens.
3. Allow bounded parallel crawl workers only after per-domain limits are enforced.
4. Pipeline page-task enqueueing as URLs become stable instead of always waiting for the entire crawl, while preventing duplicate work.
5. Reconcile stale discovery leases after restart.
6. Mark `frontier_empty` only after queued and leased counts are both zero.

Tests:

- Kill a discovery worker and verify automatic resume.
- Redeliver a discovery item and verify one URL ledger row.
- Verify page execution may overlap discovery without completing aggregation early.

#### Story E4-S3 — Per-page task

**As an orchestrator, I want one idempotent task per page so that work can be parallelized and retried safely.**

Task input must contain IDs, not browser objects:

- audit ID/session ID
- page ledger ID
- platform(s)
- scope
- safety policy version
- attempt number

Tasks:

1. Atomically lease a page.
2. Acquire host-local CDP slot.
3. Run page collection.
4. Persist result and release lease.
5. Retry once for retryable failures.
6. Mark terminal failure with reason.

#### Story E4-S4 — Capacity controls

Implement:

- Global worker concurrency.
- Per-customer concurrency.
- Per-domain concurrency, initially 2–4.
- Browser-slot limit.
- Backpressure when browser or DB is unhealthy.
- Metrics for queue delay, active slots, page duration, retry and crash rate.

Do not hardcode 20–50 browser tabs. Increase capacity based on Phase 7 measurements.

#### Story E4-S5 — Cross-process progress and cancellation bridge

**As a frontend user, I want live progress and reliable cancellation even though scan workers run outside the API process.**

Design:

```text
Celery worker
    -> Redis progress stream/channel
    -> API subscriber task
    -> existing in-memory AuditWebSocketManager
    -> connected frontend

DB execution state
    -> existing HTTP polling fallback
```

Tasks:

1. Add an API-process Redis subscriber started/stopped from `backend/main.py`.
2. Translate durable progress events into existing WebSocket message types.
3. Persist coarse progress before publish so reconnect/polling works.
4. Store cancellation in DB and Redis.
5. Require discovery/page/journey workers to check cancellation before navigation, before interactions, and before commit.
6. Do not rely on Celery revoke as the correctness mechanism.
7. Update `backend/core/audit/scheduler.py` to dispatch through the scan router.

Files:

- New `backend/core/realtime/audit_progress_bridge.py`
- Update `backend/core/realtime/websocket_manager.py`
- Update `backend/main.py`
- Update `backend/core/audit/scheduler.py`
- Tests `backend/tests/test_audit_progress_bridge.py`
- Tests `backend/tests/test_cross_process_cancellation.py`

### Phase 4 tests

- Unit state transitions.
- Fast unit coverage with Celery eager mode.
- Required integration suite with real Redis and separate Celery worker processes.
- Kill worker during page execution; verify retry.
- Kill worker with `SIGKILL`; verify visibility-timeout redelivery and stale-worker fencing.
- Simulate Redis outage and DB outage during completion.
- Restart API during scan; verify audit continues.
- Deliver duplicate task; verify one final result.
- Cancel scan; verify no new leases.

### Phase 4 exit gate

- No stuck `RUNNING` scan after forced restart.
- No duplicate page execution from task redelivery.
- Existing API can retrieve progress.
- WebSocket progress is delivered through the Redis bridge and polling remains functional.

---

## Phase 5 — Deep Scan CDP Interaction and Journey Execution

**Depends on:** Phases 2 and 4

### Epic E5 — Replace Playwright interaction evidence with CDP

#### Story E5-S1 — Interaction inventory

**As an audit engine, I want forms, CTAs, links, and scroll targets inventoried consistently so that the ledger has a stable denominator.**

Tasks:

1. Port discovery semantics from:
   - `backend/core/interaction/cta_engine.py`
   - `backend/core/interaction/form_engine.py`
   - `backend/core/interaction/scroll_engine.py`
   - `backend/core/interaction/page404_engine.py`
   - `backend/core/interaction/discovery/*`
   - `backend/core/interaction/probes/*`
2. Generate stable fingerprints from semantic attributes and DOM path.
3. Traverse accessible frames and open Shadow DOM.
4. Record closed/inaccessible roots as limitations.
5. Persist every discovered interaction before execution.
6. Remove legacy random-sampling semantics for the declared Deep Scan scope. Any operational cap reached must force `partial`, not silently reduce coverage.

Files:

- New `backend/core/interaction/cdp/inventory.py`
- New `backend/core/interaction/cdp/locators.py`
- Tests `backend/tests/test_cdp_interaction_inventory.py`

#### Story E5-S2 — Safety classifier

**As a customer, I want destructive actions blocked so that an analytics audit cannot create real business transactions.**

Default-deny:

- purchase/payment
- delete
- logout
- subscribe
- upload
- account changes
- external navigation
- `mailto:` and `tel:`
- unknown submit/confirmation actions

Tasks:

1. Classify interactions before execution.
2. Store policy version and reason.
3. Allow explicit customer journey overrides only for approved test contexts.
4. Count safety exclusions clearly in coverage.

Files:

- New `backend/core/interaction/cdp/safety_policy.py`
- Tests `backend/tests/test_cdp_safety_policy.py`

#### Story E5-S3 — CDP action engine

Implement:

- Visibility and enabled checks.
- Stable bounding-box checks.
- Overlay/hit-target checks.
- Mouse/keyboard dispatch.
- Scroll into view.
- Form field filling using synthetic test data.
- Popup and new-tab attachment before action.
- Navigation detection.
- Context restoration.
- Per-action timeout and reason codes.

Files:

- New `backend/core/interaction/cdp/action_engine.py`
- New `backend/core/interaction/cdp/target_manager.py`
- New `backend/core/interaction/cdp/frame_manager.py`
- Tests `backend/tests/test_cdp_action_engine.py`

#### Story E5-S4 — Evidence correlation

**As a validator, I want beacons attributed to the action that triggered them so that pass/fail results are trustworthy.**

Tasks:

1. Start an evidence window before action.
2. Snapshot existing requests.
3. Execute action.
4. Wait for qualifying platform evidence.
5. Correlate by timestamp, frame, initiator, payload, and action ID.
6. Store observed/not-observed reason.
7. Restore page state.

Files:

- New `backend/core/interaction/cdp/evidence_window.py`
- Tests `backend/tests/test_cdp_evidence_window.py`

#### Story E5-S5 — Journey runner

**As an enterprise user, I want approved multi-step journeys validated so that analytics is checked across important flows.**

Journey schema:

- name/version
- allowed domains
- prerequisites
- ordered actions
- expected page state
- expected analytics evidence
- test identity reference, never raw credentials
- cleanup

Files:

- New `backend/core/audit/deep_scan/journey_runner.py`
- New `backend/models/journey_schemas.py`
- Tests `backend/tests/test_journey_runner.py`

### Phase 5 parity tests

For golden sites, compare CDP with the Phase 0 baseline:

- discovered interactions
- action outcomes
- Adobe/GTM/AEP request counts and payloads
- data-layer values
- scenario outcomes

Do not require byte-identical screenshots or timing. Apply the numeric thresholds approved in Phase 0. At minimum, mandatory beacon-class recall and required data-layer fields must meet the Phase 0 gate; any scenario-result difference must be listed and approved rather than hidden by an aggregate tolerance.

### Phase 5 exit gate

- No destructive default actions.
- No silent interaction omissions.
- Required evidence parity accepted.
- Every skip/failure has a reason.

---

## Phase 6 — Deep Scan Aggregation and Verification

**Depends on:** Phases 1, 4, and 5

### Epic E6 — Produce one trustworthy Deep Scan result

#### Story E6-S1 — Audit aggregator

**As a report consumer, I want per-page results merged deterministically so that retries and worker order do not change the report.**

Tasks:

1. Load terminal page/interaction/journey records.
2. Reject aggregation while mandatory work is non-terminal.
3. Deduplicate evidence.
4. Merge platform results.
5. Preserve existing scenario generation and health scoring.
6. Build `coverage_summary`.

Files:

- New `backend/core/audit/aggregation/audit_aggregator.py`
- Tests `backend/tests/test_audit_aggregator.py`

#### Story E6-S2 — ExactValidation wiring

**As a tagging specialist, I want Deep Scan runtime evidence compared with XDR so that coverage and correctness are both verified.**

Tasks:

1. Adapt aggregated CDP evidence into the input expected by `ExactValidationService`.
2. Use the public validation surface from `backend/core/validate/orchestrator.py` and reuse `ValidateOrchestrator` semantics from `backend/core/validate/sync_run.py` without invoking its Playwright collectors.
3. Keep output schema compatible.
4. Record validation status independently from completeness.
5. Port `no_interaction_clicks` semantics where applicable.
6. Confirm concurrent scans never write shared global output files.

Files:

- Update `backend/core/validate/contract_checker.py` only if an adapter boundary is required.
- Inspect/update `backend/core/validate/orchestrator.py` and `backend/core/validate/sync_run.py`.
- New `backend/core/audit/aggregation/exact_validation_adapter.py`
- Tests `backend/tests/test_exact_validation_adapter.py`

#### Story E6-S3 — Existing audit logics

**As an existing customer, I want current audit scenarios preserved so that CDP migration does not change product meaning.**

Tasks:

1. Inventory current scenario/logics by platform.
2. Feed CDP evidence through the existing logic layer.
3. Preserve scenario IDs, statuses, titles, and health-score behaviour.
4. Record intentionally changed results in a reviewed parity fixture.
5. Re-run current category/page checks for every Deep Scan page. The brief’s `ComprehensiveCategoryValidator` name is stale; map the requirement to the current audit pipeline/category/scoring implementations rather than creating a duplicate class.

Primary files to inspect:

- `backend/core/audit/engines/launch.py`
- `backend/core/audit/engines/gtm.py`
- `backend/core/audit/engines/aep.py`
- `backend/core/platform/gtm/audit_adapter.py`
- `backend/core/audit/pipeline/*`
- `backend/core/audit/scoring.py`
- `backend/core/audit/stage_timing.py`
- `backend/core/audit/workflow_timing.py`
- `backend/core/audit/orchestrator.py`

#### Story E6-S4 — Gate and persistence

Tasks:

1. Apply Deep Scan completeness rules.
2. Store new fields in existing JSON `evidence_summary`.
3. Persist scenarios using existing tables.
4. Emit completion event only after gate finishes.
5. Keep partial results downloadable with a visible warning.

### Phase 6 tests

- ExactValidation contract snapshots.
- Scenario parity fixtures for Launch, GTM, and AEP.
- Gate boundary tests.
- Aggregation idempotency.
- API integration from run to completed result.
- WebSocket completion emitted once.

### Phase 6 exit gate

- Complete scans include coverage and validation statuses.
- Partial scans cannot appear as fully covered.
- Existing consumers continue to parse results.

---

## Phase 7 — Deep Scan UI and Enterprise Hardening

**Depends on:** Phase 6

### Epic E7 — Make Deep Scan understandable and production-ready

#### Story E7-S1 — Scan-type selector

**As a user, I want to choose the audit that matches my need so that I understand speed and evidence depth before starting.**

UI choices:

- Deep Scan — “Checks the declared site inventory in a browser, including eligible interactions and journeys.”
- Page Scan — initially disabled with “Coming after Deep Scan validation.”
- Tag Scan — initially disabled with “Coming after Deep Scan validation.”

During migration, preserve legacy depth behaviour behind a feature flag.

Files:

- Update `frontend/components/audit-depth-dialog.tsx`
- Replace/adapt `frontend/components/ui/audit-wizard-depth-picker.tsx`
- New `frontend/components/ui/scan-type-picker.tsx`
- Update `frontend/lib/audit-api.ts`
- Update `frontend/app/audit/page.tsx`

#### Story E7-S2 — Progress UX

Show plain-language stages:

- Preparing scan
- Discovering pages
- Checking pages
- Checking important journeys
- Verifying results
- Preparing report

Show:

- pages found
- pages checked
- pages needing retry
- current stage
- elapsed time

Do not expose Celery terminology.

Files:

- Update `frontend/components/audit-loading.tsx`
- Update `frontend/services/audit-websocket.ts`

#### Story E7-S3 — Coverage summary

**As a user, I want a concise scan summary so that I know what was and was not checked.**

Primary UI:

- Overall scan coverage
- Pages found / checked / not checked
- Interactions found / checked / excluded
- Journeys checked
- Checks passed / issues / warnings
- “Why some items were not checked” expandable section

Recommended labels:

- “Checked”
- “Issue found”
- “Could not check”
- “Not checked for safety”
- “Not applicable”

Technical reason codes belong in an expandable details section.

Files:

- New `frontend/components/audit-coverage-summary.tsx`
- New `frontend/lib/audit-coverage.ts`
- Update `frontend/components/audit-results-real.tsx`
- Update `frontend/lib/audit-export-utils.ts`

#### Story E7-S4 — Deep Scan performance and resilience

Test profiles:

1. 50 pages.
2. 200 pages.
3. 800 canonical pages.

Measure:

- discovery and total duration
- p50/p95/p99 page duration
- CPU and peak RSS per host
- browser crashes
- retries
- page failure rate
- target-domain request rate
- queue delay

Ramp browser slots gradually. Do not increase concurrency if the target domain or worker becomes unstable.

Acceptance must use numeric Phase 0 thresholds for:

- beacon recall/precision by platform
- required data-layer field parity
- scenario-result differences
- browser RSS growth over 500 contexts
- crash and retry rates
- queue delay and stale-lease recovery
- duplicate executions/final writes
- customer request rate
- canary rollback thresholds

#### Story E7-S5 — Incremental URL cache

**As a repeat user, I want unchanged URL inventory reused safely so that re-audits avoid unnecessary discovery work without hiding new pages.**

Tasks:

1. Store inventory version, source checksums, crawl timestamp, and normalization-policy version.
2. Allow cached URLs to seed—not replace—the rendered BFS.
3. Invalidate on entry-domain, policy, sitemap checksum, or customer inventory changes.
4. Report cache use in technical details.
5. Verify newly rendered links are still discovered.

Files:

- New `backend/core/audit/deep_scan/inventory_cache.py`
- Tests `backend/tests/test_deep_scan_inventory_cache.py`

### Frontend tests

- Jest: selector request mapping.
- Jest: coverage-summary status and labels.
- Jest: skipped-reason grouping.
- Jest: backward-compatible evidence parsing.
- Playwright E2E: start Deep Scan, observe progress, render complete result.
- Playwright E2E: render partial result without claiming full coverage.

### Phase 7 exit gate

- Deep Scan accepted on golden sites.
- Restart/cancel/retry tests pass.
- 800-page target measured and documented.
- UI passes usability review.
- Deep Scan may be enabled for a controlled canary.

---

## Phase 8 — Page Scan

**Depends on:** Deep Scan Phases 2, 5, 6, and 7  
**Strategy:** Reuse validated CDP page execution; do not fork a second interaction engine.

### Epic E8 — Deliver targeted runtime verification

#### Story E8-S1 — Page Scan routing

**As a user, I want to scan up to five selected pages so that I can obtain runtime proof without crawling the site.**

Tasks:

1. Enable `page_scan` in the scan router.
2. Require 1–5 unique URLs.
3. Skip BFS and Redis frontier.
4. Queue page work directly with no more than five concurrent page tasks and the same per-domain limits.
5. Reuse CDP interaction, evidence, aggregation, and verification services.

#### Story E8-S2 — Optional journey

- Allow at most one bounded journey initially.
- Validate allowed domains.
- Require test context for state-changing actions.
- Present journey result separately.

#### Story E8-S3 — Page Scan completeness

- All input URLs must receive a final disposition.
- Successful pages must run required validators.
- Eligible interactions must receive terminal results.
- ExactValidation must run.

#### Story E8-S4 — Page Scan UI

- Enable Page Scan choice.
- URL editor with five-URL maximum.
- Explain “Selected pages only.”
- Show per-page coverage.

Files:

- Update scan router/controller.
- Reuse `backend/core/audit/aggregation/*`.
- Update frontend selector and URL dialog.
- Update `frontend/lib/audit-api.ts`.

Tests:

- 0 and 6 URLs rejected.
- Five URLs execute without BFS.
- Duplicate URLs normalized.
- One failed URL produces partial status.
- Existing manual-entry workflow maps safely.
- Frontend Jest and Playwright E2E.

### Phase 8 exit gate

- Five-URL target met.
- No Deep Scan regression.
- UI clearly states partial-site scope.

---

## Phase 9 — Tag Scan (Deployed Container Artifact Assessment)

**Depends on:** Phase 1 verification foundation and scan router  
**Strategy:** Public-container assessment, no page-by-page crawl.

### Epic E9 — Deliver fast deployed-container assessment

The product label remains **Tag Scan**. Internally and in explanatory UI, define it as a deployed-container artifact assessment. Public Adobe Launch, GTM, and recoverable AEP Web SDK deployment artifacts are sufficient for the approved initial scope, provided ambiguous and unsupported constructs are visible and never silently treated as matching configuration.

### Tag Scan explanation

Tag Scan is the fastest of the three scan types because it does not try to browse the whole site and prove runtime behaviour page by page. Instead, it inspects the public tag-container artifacts that a live site exposes, such as Adobe Launch libraries, GTM container files, or recoverable AEP Web SDK deployment artifacts, and compares the recoverable configuration against the customer XDR.

This scan is designed for questions like: "Is the expected container deployed?", "Which rules, tags, variables, and data elements are present?", and "Which XDR items appear to be mapped, missing, ambiguous, or unsupported in the deployed configuration?" It is a configuration assessment, not a runtime proof engine.

That distinction matters. Tag Scan can confirm that a rule or tag appears in the deployed container, but it cannot guarantee that the rule actually fired on every live page, under every consent state, route, interaction, or journey. Runtime proof remains the responsibility of Deep Scan and Page Scan, which execute browser interactions and validate observed evidence.

For the initial implementation, Tag Scan should favor speed, transparency, and explicit limitations. It should fetch the primary public container or recoverable deployment artifact, follow only the referenced files needed to interpret it, parse what is recoverable with confidence metadata, and clearly surface anything missing, unreadable, unsupported, or ambiguous. The result should help users quickly understand deployed tagging configuration without overstating certainty.

#### Story E9-S1 — Container discovery

**As a user, I want TrueMeasure to locate the deployed Adobe/GTM container or AEP Web SDK deployment signals so that it can assess configuration quickly.**

Tasks:

1. Perform minimal CDP page load where static HTML is insufficient.
2. Detect Adobe Launch, GTM, standalone Alloy, and related deployment URLs/IDs.
3. Record source page, environment hints, URL, fetch time, and checksum.
4. Follow referenced public chunks within strict limits.

Files:

- New `backend/core/audit/tag_scan/container_discovery.py`
- Tests `backend/tests/test_tag_container_discovery.py`

#### Story E9-S2 — Adobe Launch public-build parser

Extract where recoverable:

- build/environment identity
- extensions
- data elements
- rules
- events
- conditions
- actions
- custom-code indicators
- split-file references

Every parsed item must include confidence and source location.

Files:

- New `backend/core/audit/tag_scan/adobe_parser.py`
- Fixtures with representative minified and split builds
- Tests `backend/tests/test_adobe_tag_parser.py`

#### Story E9-S3 — GTM public runtime parser

Extract where recoverable:

- container/version identity
- macros/variables
- tags
- predicates
- rules/trigger relationships
- runtime references

Rules:

- Do not invent human-readable names.
- Mark encoded or unsupported semantics as ambiguous.
- Version the parser.
- Treat format changes as partial, not success.

Files:

- New `backend/core/audit/tag_scan/gtm_parser.py`
- Tests `backend/tests/test_gtm_tag_parser.py`

#### Story E9-S4 — AEP Web SDK deployment parser

**As a tagging specialist, I want recoverable AEP Web SDK configuration assessed from deployed artifacts so that Web SDK mappings can be checked without claiming runtime proof.**

Supported deployment patterns:

- AEP Web SDK delivered through Adobe Launch / Tags
- standalone Alloy script deployments
- hybrid deployments where recoverable configuration is split across public artifacts

Extract where recoverable:

- Alloy presence and version hints
- datastream ID
- org ID
- edge domain / configuration hints
- Launch-hosted Web SDK extension configuration
- recoverable `sendEvent`, consent, and identity-related configuration markers
- recoverable XDM/event-type literals
- referenced chunks or module relationships needed to explain confidence

Rules:

- Do not claim that a recoverable artifact proves an Edge request fired on a live page.
- Treat runtime-only configuration, custom code, and opaque minified constructs as ambiguous or unsupported.
- Reuse Adobe Launch parser output when Web SDK is delivered through Launch rather than duplicating parsing responsibility.
- Version the parser and record confidence and source location for every mapped item.

Files:

- New `backend/core/audit/tag_scan/aep_parser.py`
- Update `backend/core/audit/tag_scan/service.py`
- Tests `backend/tests/test_aep_tag_parser.py`

#### Story E9-S5 — Container-to-XDR mapper

**As a tagging specialist, I want every XDR item classified against the deployed container so that missing configuration is obvious.**

Classification:

- mapped
- missing in container
- ambiguous
- unsupported
- not applicable

Files:

- New `backend/core/audit/tag_scan/xdr_mapper.py`
- New `backend/core/audit/tag_scan/service.py`
- Tests `backend/tests/test_tag_scan_xdr_mapper.py`

#### Story E9-S6 — Tag Scan verification and UI

Completeness requires:

- Primary container fetched.
- Required referenced files resolved or reported.
- Parse terminated without fatal error.
- Every XDR item classified.

UI must say:

- “Configuration assessment”
- “This scan checks the deployed container files. It does not prove tags fired on every live page.”

Show:

- container files checked
- rules/tags found
- AEP Web SDK configuration signals found
- XDR items matched
- missing items
- items needing manual review
- parser confidence/limitations in expandable details

Files:

- New `frontend/components/tag-scan-summary.tsx`
- Update selector, results, and exports

Tests:

- Golden Adobe, GTM, and AEP Web SDK fixtures.
- Corrupt/changed format.
- Missing referenced chunk.
- XDR mapped/missing/ambiguous.
- Jest summary tests.
- E2E mocked Tag Scan flow.

### Optional later extension

Authenticated Adobe Reactor and GTM API/export adapters may provide more authoritative structured configuration. They are not required for the initial public-file mode but should use the same mapper and coverage schema.

Optional brief-aligned Deep Scan enhancement:

- Feed Tag Scan artifact mappings into Deep Scan aggregation.
- Compare configured rules/triggers with observed runtime beacons.
- Report “configured but not observed,” “observed without recovered configuration,” and “matched config/runtime.”
- Keep this comparison separate from Tag Scan completeness because public artifact ambiguity must not fail runtime collection.

### Phase 9 exit gate

- Tag Scan target measured.
- Public-file limitations are visible.
- No runtime-proof claim is made.
- Deep/Page Scan results remain unchanged.

---

## Phase 10 — Full Migration, Cleanup, and Sign-off

**Depends on:** Successful Deep, Page, and Tag Scan rollout

### Epic E10 — Remove backend Playwright safely

#### Story E10-S1 — Migrate remaining production browser paths

Inventory and migrate:

- `backend/core/audit/orchestrator.py`
- `backend/core/audit/engines/launch.py`
- `backend/core/audit/engines/gtm.py`
- `backend/core/audit/engines/aep.py`
- `backend/core/audit/analytics_service.py`
- `backend/core/validate/datalayer_checker.py`
- `backend/core/validate/common.py`
- `backend/core/validate/xrapper.py`
- `backend/core/quick_scan/browser_pool.py` and related quick-scan browser paths
- `backend/core/interaction/cta_engine.py`
- `backend/core/interaction/form_engine.py`
- `backend/core/interaction/discovery/*`
- `backend/core/interaction/probes/*`
- `backend/core/heal/launch/core/runtime_proof.py`
- relevant platform proof drivers that instantiate/inject browser automation

Use repository search to find all production imports. Exclude tests and archived/manual scripts from the first pass, but document them.

#### Story E10-S2 — Feature-flag cutover

Rollout:

1. Internal environments.
2. Selected projects.
3. 10% production.
4. 50% production.
5. 100% production.

Monitor:

- scan success
- completeness
- evidence parity
- page duration
- worker/browser crashes
- customer-site load
- support incidents

#### Story E10-S3 — Remove legacy production code

Only after the agreed soak period:

1. Remove Playwright backend imports.
2. Remove Playwright from backend requirements.
3. Remove obsolete Playwright pool.
4. Retire `audit_depth` UI, but keep API compatibility for a documented deprecation window if required.
5. Remove fallback flags after rollback window.
6. Update runbooks and architecture docs.

Do not remove frontend `@playwright/test`.

### Final test suite

Backend:

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\backend
pytest tests/ -q --tb=short
python -c "from main import app"
```

Frontend:

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\frontend
npm test -- --runInBand
npm run build
npm run test:e2e
```

Additional gates:

- OpenAPI compatibility snapshot.
- DB migration test from a production-like backup.
- Redis/Celery restart test.
- Browser-supervisor soak.
- 800-page Deep Scan.
- Five-URL Page Scan.
- Adobe and GTM Tag Scan fixtures.
- Security review of URL handling, proxy credentials, and captured evidence.

### Final acceptance

- No backend production Playwright import remains.
- All three scan types meet agreed functional gates.
- ExactValidation runs for Page and Deep Scan.
- Every scan returns coverage and completeness information.
- Existing scenario and report consumers remain compatible.
- Rollback procedure has been exercised.

---

## 11. Scan Router and Wiring

Recommended new entry:

`backend/core/audit/scan_router.py`

Responsibilities:

- Resolve scan type.
- Validate scan-specific inputs.
- Start the correct orchestrator/service.
- Return the existing response shape.
- Never contain platform/browser implementation logic.

Controller wiring:

1. `base_controller.py` validates auth/project access as today.
2. Controller calls `ScanRouter.start_scan`.
3. Router creates existing audit records and execution records.
4. Router dispatches durable work or Tag Scan service.
5. Existing status/scenario/result endpoints continue reading existing audit tables plus additive summary fields.

The implementation story for this wiring is Phase 1 Story E1-S5. This section defines the target responsibility boundary and must not be implemented as a separate untracked change.

---

## 12. WebSocket Contract

Keep existing message types:

- `audit_status_update`
- `scenario_update`
- `audit_completed`

Add fields without removing existing fields:

```json
{
  "scan_type": "deep_scan",
  "stage": "scanning_pages",
  "stage_label": "Checking pages",
  "urls_discovered": 800,
  "urls_completed": 312,
  "urls_failed": 2,
  "interactions_discovered": 450,
  "interactions_attempted": 390,
  "progress_percentage": 41.2
}
```

Frontend must tolerate missing new fields for old audits.

Celery workers publish progress to Redis. Only the API-process bridge calls the in-memory WebSocket manager. HTTP polling from persisted state remains the correctness fallback.

---

## 13. Error and Reason Taxonomy

Minimum machine-readable reasons:

- `navigation_timeout`
- `dns_failure`
- `tls_failure`
- `blocked_by_robots`
- `blocked_by_authentication`
- `blocked_by_consent`
- `production_safety_policy`
- `element_not_visible`
- `element_detached`
- `overlay_blocked`
- `popup_blocked`
- `action_timeout`
- `browser_crash`
- `worker_lost`
- `beacon_not_observed`
- `data_layer_not_observed`
- `unsupported_shadow_root`
- `unsupported_container_construct`
- `container_fetch_failed`
- `container_parse_failed`
- `max_retries`
- `cancelled`

Every reason requires:

- technical message for logs
- user-friendly message for UI
- retryable boolean
- severity

---

## 14. Security and Operational Requirements

- Validate URLs and block local/private network access unless explicitly allowed.
- Prevent SSRF through redirects, sitemaps, container chunks, and journey URLs.
- Respect customer-approved domain boundaries.
- Redact tokens, cookies, form values, and sensitive beacon fields.
- Store credential references, not raw credentials, in journey payloads.
- Encrypt sensitive persisted configuration.
- Limit evidence retention.
- Apply Content Security Policy to frontend additions.
- Log actor, project, scan type, and cancellation.
- Rate-limit scan creation and per-domain browser work.
- Never use proxy rotation to bypass customer authorization controls.

### Migration and rollback procedure

Database and queue changes require an expand/contract rollout:

1. Back up and rehearse the forward migration on production-like MySQL and SQLite.
2. Deploy additive tables/indexes first.
3. Deploy code that can operate with feature flags off.
4. Enable writes for internal scans while legacy reads remain valid.
5. Enable durable task admission gradually.
6. Before rollback, stop new durable scan admission.
7. Drain or cancel queues using persisted cancellation flags.
8. Reconcile in-flight leases and terminalize affected scans.
9. Roll application code back while leaving additive tables intact.
10. Never drop execution tables or fields during the rollback window.

Feature flags alone are not a rollback plan for durable jobs.

### Required operational artifacts before canary

- Worker start/stop commands and supported pool type.
- Chrome/nodriver installation and upgrade runbook.
- Redis persistence, HA, backup, and eviction policy.
- Queue-depth, stale-lease, browser RSS, crash, retry, and scan-duration dashboards.
- Alert thresholds and on-call ownership.
- Dead-letter inspection/replay procedure.
- Stuck-scan reconciliation command.
- Evidence retention/deletion job.
- Capacity and cost worksheet per 50/200/800-page profile.
- Canary rollback criteria and decision owner.

### Delivery feasibility and staffing

This is a platform migration, not a small feature. Planning range before production soak:

- 30–50 engineer-weeks.
- Approximately 14–22 calendar weeks with two experienced backend/automation engineers, one frontend engineer, and shared QA/DevOps.
- Longer if public GTM format variance requires extensive parser maintenance.

Junior developers can execute bounded stories using this document, but Phase 0 architecture decisions, CDP adapter design, Celery topology, DB migrations, completeness semantics, and final cutover require senior review.

---

## 15. File Impact Map

### Existing backend files expected to change

- `backend/main.py`
- `backend/env_defaults.py`
- `backend/requirements.txt`
- `backend/controllers/base_controller.py`
- `backend/models/analytics_presence.py`
- `backend/models/analytics_presence_schemas.py`
- `backend/models/__init__.py`
- `backend/core/audit/orchestrator.py`
- `backend/core/audit/crawler.py`
- `backend/core/audit/analytics_service.py`
- `backend/core/audit/scheduler.py`
- `backend/core/audit/pipeline/*`
- `backend/core/audit/scoring.py`
- `backend/core/audit/stage_timing.py`
- `backend/core/audit/workflow_timing.py`
- `backend/core/audit/interaction_scope.py`
- `backend/core/audit/diagnosis_capabilities.py`
- `backend/core/audit/engines/launch.py`
- `backend/core/audit/engines/gtm.py`
- `backend/core/audit/engines/aep.py`
- `backend/core/browser/pool.py` during final retirement
- `backend/core/browser/audit_browser.py`
- `backend/core/interaction/cta_engine.py`
- `backend/core/interaction/form_engine.py`
- `backend/core/interaction/scroll_engine.py`
- `backend/core/interaction/discovery/*`
- `backend/core/interaction/probes/*`
- `backend/core/validate/contract_checker.py`
- `backend/core/validate/orchestrator.py`
- `backend/core/validate/sync_run.py`
- `backend/core/validate/datalayer_checker.py`
- `backend/core/validate/common.py`
- `backend/core/validate/xrapper.py`
- `backend/core/realtime/websocket_manager.py`
- `backend/core/jobs/queue.py`, `worker.py`, and `types.py` for coexistence/documentation
- `backend/controllers/quick_scan_controller.py`
- `backend/core/quick_scan/browser_pool.py`
- `backend/core/heal/launch/core/runtime_proof.py`

### New backend areas

- `backend/core/audit/scan_router.py`
- `backend/core/audit/scan_types.py`
- `backend/core/audit/coverage/`
- `backend/core/audit/aggregation/`
- `backend/core/audit/deep_scan/`
- `backend/core/audit/tag_scan/`
- `backend/core/browser/cdp_*.py`
- `backend/core/interaction/cdp/`
- `backend/core/jobs/audit_celery_app.py`
- `backend/core/jobs/audit_tasks.py`
- `backend/models/scan_execution.py`
- `backend/models/journey_schemas.py`
- `backend/db/query/scan_execution_queries.py`

### Existing frontend files expected to change

- `frontend/lib/audit-api.ts`
- `frontend/lib/audit-multi-platform.ts`
- `frontend/app/audit/page.tsx`
- `frontend/app/page.tsx`
- `frontend/app/audit/environments/page.tsx`
- `frontend/components/audit-depth-dialog.tsx`
- `frontend/components/audit-depth-step.tsx`
- `frontend/components/url-list-audit-dialog.tsx`
- `frontend/components/ui/audit-wizard-depth-picker.tsx`
- `frontend/components/audit-loading.tsx`
- `frontend/components/audit-results-real.tsx`
- `frontend/services/audit-websocket.ts`
- `frontend/lib/audit-export-utils.ts`

### New frontend files

- `frontend/components/ui/scan-type-picker.tsx`
- `frontend/components/audit-coverage-summary.tsx`
- `frontend/components/tag-scan-summary.tsx`
- `frontend/lib/audit-coverage.ts`

Actual implementation must search callers before editing. This list is a starting map, not permission to modify all files in one story.

---

## 16. Testing Strategy

### Unit tests

- URL normalization and policy.
- Frontier atomicity.
- Scan routing.
- CDP event parsing.
- Beacon classification.
- Interaction safety.
- Ledger transitions.
- Completeness thresholds.
- XDR mapping.
- Public-container parsers.
- Frontend summary calculations and labels.

### Integration tests

- FastAPI request to completed audit.
- Celery/Redis task lifecycle in eager mode for fast feedback.
- Required separate-process Celery/Redis tests for late acknowledgement, visibility timeout, redelivery, and fencing.
- Worker `SIGKILL`, Redis outage, DB outage, and API restart.
- Chrome process crash and orphan cleanup.
- Concurrent ExactValidation isolation.
- CDP against deterministic local fixture sites.
- DB migration and idempotent writes.
- ExactValidation adapter.
- WebSocket progress compatibility.
- SSRF protection through redirect, DNS rebinding, sitemap, container chunk, and journey URL.
- Parser fuzz/property tests, decompression limits, and oversized artifact rejection.

### E2E tests

- Deep Scan successful flow.
- Deep Scan partial flow.
- Restart/retry flow.
- Page Scan five-URL flow.
- Tag Scan result flow.
- Legacy audit request compatibility.

### Performance tests

- Per-stage timing.
- Worker CPU and RSS.
- Browser context lifecycle.
- 50/200/800-page runs.
- Target-domain rate.
- Queue saturation and recovery.
- Chrome/nodriver version compatibility matrix.
- Deterministic generated 800-page fixture with documented interaction distribution.

### Regression gate for every phase

- Targeted tests for changed modules.
- `python -c "from main import app"`.
- Existing audit router tests.
- Existing scenario/score tests for impacted platforms.
- Frontend typecheck/build after frontend changes.
- No newly introduced lint errors.

---

## 17. Dependency Graph

```text
Phase 0 baseline/contracts
    |
    v
Phase 1 scan contracts + ledger + gate
    |
    +--------------------+
    |                    |
    v                    v
Phase 2 CDP runtime   verification foundation
    |
    v
Phase 3 Deep discovery library + persisted frontier
    |
    v
Phase 4 durable discovery/page orchestration + progress bridge
    |
    v
Phase 5 interactions/journeys
    |
    v
Phase 6 aggregation/verification
    |
    v
Phase 7 Deep UI/hardening
    |
    +--------------------+
    |                    |
    v                    v
Phase 8 Page Scan    Phase 9 Tag Scan
    |                    |
    +----------+---------+
               |
               v
Phase 10 migration/removal/sign-off
```

Phase 3 proves discovery and persists frontier state; Phase 4 adds automatic restart recovery and distributed ownership. Page Scan waits for Deep Scan because it reuses the proven CDP page executor and verification pipeline. Tag Scan can technically begin earlier, but this plan deliberately starts it after Deep Scan acceptance as requested.

---

## 18. Standard Cursor Story Prompt

```text
Repository: e:\TrueMeasure\Acclerator-XDR-Web-App

Implement only <PHASE AND STORY ID> from:
e:\TrueMeasure\CDP_SCAN_IMPLEMENTATION_PLAN.md

Requirement source:
e:\TrueMeasure\PLAYWRIGHT_PERFORMANCE_ENGINEERING_BRIEF.md

Before editing:
1. Read the story, dependencies, impacted files, and exit gate.
2. Inspect current implementations and all callers.
3. State the exact files you propose to change.
4. Do not modify unrelated files.

Implementation rules:
- Use the existing backend core architecture, not stale backend/services paths.
- No backend Playwright in new production code.
- Preserve existing API, DB, and WebSocket fields.
- New fields must be additive.
- Use explicit Python and TypeScript return types.
- Write unit tests first where practical.
- Add integration tests required by the story.
- Run only the story test gate and relevant regressions.
- Stop after the story and report changed files, tests, and remaining work.
```

---

## 19. Definition of Done for Every Story

- Acceptance criteria implemented.
- Unit tests added and passing.
- Required integration tests passing.
- No existing relevant test regression.
- API/DB/WebSocket compatibility preserved.
- Failure paths and reason codes covered.
- Documentation updated where behaviour changed.
- Feature flag or rollback exists for production behaviour changes.
- Progress tracker updated.
- Developer stops before starting the next story.

---

## 20. Final Product Experience

### Deep Scan

The user sees:

- “We found 800 pages.”
- “796 pages were checked.”
- “4 pages could not be checked after retry.”
- “1,420 interactions were found.”
- “1,392 were eligible and checked.”
- “28 were not checked for safety or access reasons.”
- “The scan covered the declared inventory with minor gaps.”
- “47 implementation issues were found.”

### Page Scan

The user sees:

- “5 selected pages were checked.”
- Per-page checks and issues.
- A clear statement that the rest of the site was not included.

### Tag Scan

The user sees:

- Container files and identifiers checked.
- Rules/tags and XDR mappings found.
- Missing and ambiguous configuration.
- A clear statement that configuration evidence does not prove runtime firing on every page.

### Verification summary

The final summary answers four questions:

1. What did TrueMeasure find?
2. What did TrueMeasure successfully check?
3. What could not be checked, and why?
4. What implementation issues were found?

This is the user-facing outcome of the coverage ledger, ExactValidation, existing audit logics, and completeness gate.

