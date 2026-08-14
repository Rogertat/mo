# Three Scan System — Comprehensive Guide

> **Audience:** Product, architecture, backend, frontend, QA  
> **Scope:** Tag Scan, Page Scan, and Deep Scan  
> **Sources:** Merged from [`TAG_SCAN_SYSTEM_ANALYSIS.md`](./TAG_SCAN_SYSTEM_ANALYSIS.md) and [`DEEP_AND_PAGE_SCAN_FLOW.md`](./DEEP_AND_PAGE_SCAN_FLOW.md); also [`cdp-scan-contract.md`](./cdp-scan-contract.md), `backend/core/audit/tag_scan/`  
> **Scheduled runs + Celery/Redis:** [`AUDIT_SCHEDULER_CELERY_REDIS.md`](./AUDIT_SCHEDULER_CELERY_REDIS.md)  
> **Status:** Design + implementation aligned (Tag Scan TS-0 → TS-7 shipped; Page/Deep share CDP page executor)

---

## 1. Executive summary

The platform offers **three scan types**. Each answers a different question about analytics health. They share contracts, result APIs, and UI patterns — but use **separate execution paths** and must never be conflated.

| Scan type | What it is | Evidence | CDP | Speed |
|-----------|------------|----------|-----|-------|
| **Tag Scan** | Configuration assessment of published tagging artifacts | Deployed public JS / container builds | Minimal discovery fallback only | Fastest |
| **Page Scan** | Runtime proof on a small, known URL set | Live page + beacons + data layer | Required per URL | Medium |
| **Deep Scan** | Site inventory (BFS) then runtime proof across declared pages | Multi-page runtime + optional journeys | Required + crawl + interactions | Slowest |

**Selection rule:** All three use explicit `scan_type` (`tag_scan` | `page_scan` | `deep_scan`). Tag Scan is **never** inferred from legacy `audit_depth`. Requests without `scan_type` keep the old path unchanged.

### What each answers / never claims

| | Tag Scan | Page Scan | Deep Scan |
|---|----------|-----------|-----------|
| **Answers** | Is the expected container present? Which rules/tags/variables are recoverable? Which XDR items map / miss / need review? Was artifact scope fully fetched? | Do selected pages fire expected tags/beacons? Do optional interactions produce expected signals? | What is the declared site inventory? Do those pages fire correctly? Was coverage of the frozen list complete? |
| **Never claims** | Tags fired on live pages; consent paths ran; journeys produced beacons | Full-site coverage; every linked page was checked | That discovery found every possible URL outside policy/limits; that config alone is correct without runtime |

---

## 2. Three-way comparison

| Dimension | Tag Scan | Page Scan | Deep Scan |
|-----------|----------|-----------|-----------|
| Product intent | Public artifact vs XDR | 1–5 URLs, CDP page executor | Site inventory via BFS + durable queue |
| Evidence | Deployed JS / config | Runtime page + beacons | Runtime multi-page + interactions |
| CDP usage | Minimal discovery fallback | Required per URL | Required + crawl + interactions |
| BFS / frontier | No | No | Yes (discovery only) |
| Beacon proof | No | Yes (scoped) | Yes (site-wide declared set) |
| URL input | Target page for artifact discovery | User selects 1–5 URLs | One entry URL (+ optional seeds) |
| Selection | Explicit `scan_type` only | Explicit (legacy depth ≈ single) | Explicit (legacy depth ≈ site) |
| Speed / cost | Fastest / cheapest | Medium | Slowest / heaviest |
| Best for | “Is the published container right?” | Spot-check home, PDP, checkout | Complete declared coverage |

**After URLs are known**, Page Scan and Deep Scan share the same engine: open page → collect → interact → coverage gate → persist.

---

## 3. System architecture (all scan types)

```text
┌──────────────────────┐   POST /api/analytics-presence-audit/run
│ Frontend scan picker │──────────────────────────────────────────┐
└──────────────────────┘                                          │
                                                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ controllers/base_controller.py                                              │
│   run_analytics_presence_audit()                                            │
│   → ScanRouter.should_route() / schedule_in_executor()                      │
└─────────────────────────────────┬───────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ core/audit/scan_router.py          ScanRouter.start_scan()                  │
│ core/audit/scan_types.py           resolve_scan_type / uses_scan_router     │
└───────────┬─────────────────────────────┬───────────────────────┬───────────┘
            │ scan_type=tag_scan          │ scan_type=page_scan   │ scan_type=deep_scan
            ▼                             ▼                       ▼
┌───────────────────────┐   ┌─────────────────────────┐   ┌─────────────────────────┐
│ tag_scan/service.py   │   │ page_scan/service.py    │   │ deep_scan/service.py    │
│   TagScanService      │   │   PageScanService       │   │   DeepScanService       │
│   run_tag_scan()      │   │   run_page_scan()       │   │   run_deep_scan()       │
└───────────┬───────────┘   └───────────┬─────────────┘   └───────────┬─────────────┘
            │                           │                             │
            │                           │                             │ ① Discovery
            │                           │                             │ deep_scan/
            │                           │                             │  inventory_reconciler.py
            │                           │                             │  inventory_cache.py
            │                           │                             │  cdp_bfs_crawler.py
            │                           │                             │    ← frontier.py
            │                           │                             │    ← link_extractor.py
            │                           │                             │    ← url_policy.py
            │                           │                             │ ② Freeze declared URLs
            │                           │                             │
            │                           └─────────────┬───────────────┘
            │                                         │ Shared page collect / finish
            │                                         ▼
            │                         ┌───────────────────────────────────────┐
            │                         │ page_scan/cdp_runner.py               │
            │                         │   collect_page_via_cdp()              │
            │                         │     → cdp_slice/runner.py             │
            │                         │       run_cdp_interaction_slice()     │
            │                         │     → browser/nodriver_pool.py        │
            │                         │                                       │
            │                         │ deep_scan/journey_executor.py         │
            │                         │   execute_journeys_for_scan() (opt)   │
            │                         │                                       │
            │                         │ coverage/runtime_session.py           │
            │                         │   RuntimeScanSession.finish()         │
            │                         │     → aggregation/runtime_finish.py   │
            │                         │       finish_runtime_verification()   │
            │                         │     → coverage/completeness_gate.py   │
            │                         └───────────────────┬───────────────────┘
            │                                             │
            │  Tag Scan own path (no page executor)       │
            ▼                                             ▼
┌───────────────────────────────────┐     evidence_summary + technical_details
│ tag_scan/container_discovery.py   │     → result APIs / WebSocket / UI
│ tag_scan/artifact_fetcher.py      │
│ tag_scan/{adobe,gtm,aep}_parser.py│
│ tag_scan/xdr_mapper.py            │
│ tag_scan/exact_validation_adapter │
│ coverage/tag_scan_ledger.py       │
│ coverage/completeness_gate.py     │
└───────────────────────────────────┘
```

### What each layer does

| Layer | File(s) | Role |
|-------|---------|------|
| API entry | `controllers/base_controller.py` | `POST …/analytics-presence-audit/run` → schedule scan |
| Scan router | `core/audit/scan_router.py`, `scan_types.py` | Route by `scan_type`; legacy path when unset |
| Tag Scan | `tag_scan/service.py` + parsers | Artifact discovery → fetch → parse → XDR map → validate → gate |
| Page Scan | `page_scan/service.py` | Accepts 1–5 URLs; no BFS |
| Deep Scan | `deep_scan/service.py` + `cdp_bfs_crawler.py` | Entry URL → BFS → freeze inventory → audit |
| CDP page collect | `page_scan/cdp_runner.py` → `cdp_slice/runner.py` | Shared nodriver page evidence (Page + durable Deep tasks) |
| Browser pool | `core/browser/nodriver_pool.py` | Chromium via DevTools Protocol |
| Journeys | `deep_scan/journey_executor.py` | Optional multi-step journeys (Page ≤1, Deep many) |
| Runtime finish | `coverage/runtime_session.py` → `aggregation/runtime_finish.py` | Ledger + ExactValidation + CompletenessGate |
| Tag ledger / gate | `coverage/tag_scan_ledger.py`, `completeness_gate.py` | Tag Scan completeness + coverage projection |

---

## 4. Page Scan

### Technical flow

```mermaid
flowchart TD
    A["base_controller.py<br/>run_analytics_presence_audit"] --> B["scan_router.py<br/>ScanRouter → page_scan"]
    B --> C["page_scan/service.py<br/>PageScanService.run_page_scan"]
    C --> D["scan_types.py<br/>resolve_page_scan_urls<br/>1–5 URLs"]
    D --> E["coverage/runtime_session.py<br/>RuntimeScanSession<br/>record_declared_urls"]
    E --> F["page_scan/cdp_runner.py<br/>collect_page_via_cdp"]
    F --> G["cdp_slice/runner.py<br/>run_cdp_interaction_slice"]
    G --> H["browser/nodriver_pool.py<br/>Chromium CDP"]
    H --> I["cdp_runner.py<br/>persist_page_result_to_db<br/>persist_page_collection_to_audit"]
    I --> J{"journeys?"}
    J -->|yes ≤1| K["deep_scan/journey_executor.py<br/>execute_journeys_for_scan"]
    J -->|no| L["runtime_session.finish"]
    K --> L
    L --> M["aggregation/runtime_finish.py<br/>finish_runtime_verification"]
    M --> N["coverage/completeness_gate.py"]
```

Paths under `backend/core/audit/` unless noted (`controllers/`, `core/browser/`).

### Step table

| Step | File / symbol | What happens |
|------|---------------|--------------|
| 1 | `base_controller.py` → `scan_router.py` | Route `scan_type=page_scan` |
| 2 | `scan_types.resolve_page_scan_urls` | Resolve 1–5 URLs |
| 3 | `coverage/runtime_session.py` | Stamp metadata; record declared URL set |
| 4 | `page_scan/cdp_runner.collect_page_via_cdp` | Open each URL via CDP (≤5 concurrent) |
| 5 | `cdp_slice/runner.run_cdp_interaction_slice` | Collect tags / beacons / data layer / interactions |
| 6 | `cdp_runner.persist_*` | Persist page rows + scenarios to DB |
| 7 | `deep_scan/journey_executor.py` (optional) | At most one journey |
| 8 | `runtime_session.finish` → `runtime_finish.py` | Aggregator + CompletenessGate + WebSocket |

### Key points

| Point | Detail |
|-------|--------|
| Input | 1–5 URLs only |
| Discovery | No crawl / no BFS |
| Purpose | Quick check of selected pages |
| Best for | Home, PDP, checkout, or any known pages |
| Durable workers | Usually sequential in-process |

---

## 5. Deep Scan

### Technical flow

```mermaid
flowchart TD
    A["base_controller.py<br/>run_analytics_presence_audit"] --> B["scan_router.py<br/>ScanRouter → deep_scan"]
    B --> C["deep_scan/service.py<br/>DeepScanService.run_deep_scan"]
    C --> D["scan_types.resolve_target_url<br/>+ inventory_seeds"]
    D --> E["deep_scan/inventory_reconciler.py<br/>collect_seed_inventory"]
    E --> F["deep_scan/inventory_cache.py<br/>get_inventory_cache"]
    F --> G["deep_scan/cdp_bfs_crawler.py<br/>run_cdp_bfs_discovery"]
    G --> H["inventory_reconciler.py<br/>reconcile_inventory<br/>freeze declared URLs"]
    H --> I{"durable_orchestration<br/>enabled?"}
    I -->|yes| J["core/jobs/audit_tasks.py<br/>orchestrate_deep_scan_task"]
    I -->|no| K["orchestrator.py<br/>AuditOrchestrator<br/>create_comprehensive_audit"]
    J --> L["page_scan/cdp_runner.py<br/>execute_page_collection<br/>per durable page task"]
    K --> M["In-process page audit"]
    L --> N["deep_scan/journey_executor.py<br/>execute_journeys_for_scan"]
    M --> N
    N --> O["coverage/runtime_session.py<br/>RuntimeScanSession.finish"]
    O --> P["aggregation/runtime_finish.py<br/>+ completeness_gate.py"]
```

Paths under `backend/core/audit/` unless noted (`controllers/`, `core/jobs/`).

### Step table

| Step | File / symbol | What happens |
|------|---------------|--------------|
| 1 | `base_controller.py` → `scan_router.py` | Route `scan_type=deep_scan` |
| 2 | `deep_scan/service.run_deep_scan` | Entry URL + optional `inventory_seeds` |
| 3 | `inventory_reconciler.collect_seed_inventory` | Seeds from request / sitemap / history |
| 4 | `inventory_cache.py` | Optional cache hit to enrich seeds |
| 5 | `cdp_bfs_crawler.run_cdp_bfs_discovery` | CDP-rendered BFS discovery |
| 6 | `inventory_reconciler.reconcile_inventory` | Freeze declared URL list |
| 7a | `audit_tasks.orchestrate_deep_scan_task` | Durable Celery fan-out when enabled |
| 7b | `orchestrator.AuditOrchestrator` | In-process fallback audit |
| 8 | `page_scan/cdp_runner` (durable) / orchestrator pages | Collect tags / beacons / data layer |
| 9 | `journey_executor.execute_journeys_for_scan` | Optional multi-step journeys |
| 10 | `runtime_session.finish` → `runtime_finish.py` | Coverage gate + persist + WebSocket |

### Key points

| Point | Detail |
|-------|--------|
| Input | One entry URL (+ optional seed URLs) |
| Discovery | Yes — BFS (Breadth-First Search) |
| Purpose | Full site / declared inventory audit |
| Best for | Complete coverage, not a sample |
| Durable workers | Optional Celery/Redis fan-out when enabled |

### Deep Scan discovery (BFS) — file map

```mermaid
flowchart LR
  SEED["service.py<br/>entry_url + inventory_seeds"] --> REC["inventory_reconciler.py<br/>collect_seed_inventory"]
  REC --> CACHE["inventory_cache.py"]
  CACHE --> BFS["cdp_bfs_crawler.py<br/>run_cdp_bfs_discovery"]
  BFS --> FR["frontier.py<br/>create_frontier FIFO"]
  FR --> OPEN["nodriver_pool.py<br/>open next URL"]
  OPEN --> LX["link_extractor.py<br/>extract rendered links"]
  LX --> UP["url_policy.py<br/>same-site filter"]
  UP --> FR
  FR -->|empty or max pages| FREEZE["inventory_reconciler.py<br/>reconcile_inventory"]
  FREEZE --> LEDGER["coverage/ledger_repository.py<br/>persist_discovery_inventory"]
  LEDGER --> AUDIT["Audit declared URLs"]
```

| Why BFS | Meaning |
|---------|---------|
| Wide coverage first | Nearby important pages before deep rabbit holes |
| Fair under page limits | Cap (e.g. 200) spreads across the site, not one deep path |
| SPA-aware | Real browser render finds JS links static crawl would miss |
| Inventory then audit | Discovery finishes first; audit does not sample after freeze |

### Expected runtime variance (SPA / CMS vs Tag Scan)

Page Scan and Deep Scan collect **live browser evidence**. Outcomes therefore depend on
render timing, SPA route hydration, CMP consent, bounded beacon waits, and DOM shape.
That is **by design**, not a parity bug against Tag Scan or static HTML.

| Dimension | Tag Scan (artifact) | Page / Deep (runtime CDP) |
|-----------|---------------------|---------------------------|
| Evidence | Published container / public JS | Beacons + data layer after real navigation |
| SPA routes | May miss scripts injected only after client render (unless minimal CDP discovery fallback) | Rendered BFS + page readiness wait before link extract / collect |
| Consent | Not exercised | Detect → accept → bounded dismiss → optional recollect (`AUDIT_CONSENT_RECOLLECT`) |
| Timing | N/A | Bounded waits (`AUDIT_PAGE_READINESS_MAX_S`, `AUDIT_CDP_BEACON_WAIT_SECONDS`, discovery `AUDIT_DISCOVERY_READINESS_MAX_S`) |
| Site stack | Same artifact can look “complete” on SPA or WordPress | SPA delayed tags / CMS plugins change observed beacons and `interaction_filter_key` |

**Operator note:** same audit config on an SPA fixture/canary should yield stable
`page_load` and key interactions when consent/wait knobs are set. Do not expect
numeric parity with Tag Scan results for the same URL.

**CMS / WordPress:** plugin CMP overlays and delayed tags change outcomes vs simple
static HTML. Misses surface as `consent_blocked` or `delayed_miss` evidence fields.
Raise wait knobs for CMS canaries (`AUDIT_CDP_BEACON_WAIT_SECONDS=6`,
`AUDIT_CONSENT_DISMISS_TIMEOUT_S=4`, `AUDIT_PAGE_READINESS_MAX_S=6`). Fixtures:
`page_simple_static.html` vs `page_cms_like.html`.

Cross-ref: [`AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md`](./AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md) (SPA vs WordPress Q&A); `backend/core/audit/cdp_slice/README.md`; ticket PoD [`audit-issues-tickets/T06_spa.md`](./audit-issues-tickets/T06_spa.md) (live canary audit **1015** + `aep_websdk_8e5f7da7` logs).

### Shared vs different (Page vs Deep)

| Part | Page Scan | Deep Scan |
|------|-----------|-----------|
| URL source | `scan_types.resolve_page_scan_urls` (1–5) | `cdp_bfs_crawler` + `inventory_reconciler` |
| Frontier / crawl | Not used | `frontier.py` during discovery only |
| CDP page collect | `page_scan/cdp_runner.py` → `cdp_slice/runner.py` | Durable: same `cdp_runner`; in-process: `orchestrator.py` |
| Interactions / journeys | Optional ≤1 via `journey_executor.py` | Optional many via `journey_executor.py` |
| Completeness check | `runtime_session.finish` → `runtime_finish.py` | Same finish spine (+ discovery ledger) |
| Durable workers | Usually in-process in `page_scan/service.py` | Optional `audit_tasks.orchestrate_deep_scan_task` |

**One-line summary:** Page Scan = `PageScanService` → `cdp_runner`. Deep Scan = `cdp_bfs_crawler` → freeze → audit → same finish spine.

---

## 6. Tag Scan

Tag Scan is a **configuration assessment** of deployed public tagging artifacts (Adobe Launch, GTM, AEP Web SDK). It recovers what the published container exposes and classifies it against the project XDR.

It is **not** a runtime proof system. It does not crawl the site, execute journeys, or claim that tags fired on live pages.

### 6.1 Pipeline architecture (files)

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ tag_scan/service.py — TagScanService.run_tag_scan()                          │
│                                                                              │
│  ① container_discovery.py          discover_deployments()                    │
│       │                                                                      │
│  ② artifact_fetcher.py            fetch_discovered_artifacts()              │
│       │                                                                      │
│  ③ adobe_parser.py / gtm_parser.py / aep_parser.py                           │
│       │   parse_launch_build / parse_gtm_container / parse_aep_deployment    │
│       │   (+ js_extract.py helpers for Launch)                               │
│  ④ xdr_mapper.py                  map_*_parse_to_xdr()                       │
│       │                                                                      │
│       └──────────────▶ coverage/tag_scan_ledger.py  TagScanCoverageLedger    │
│                              │                                               │
│  ⑤ exact_validation_adapter.py    resolve_tag_scan_validation()             │
│                              │                                               │
│  ⑥ coverage/completeness_gate.py  CompletenessGate.evaluate_tag_scan()      │
│                              │                                               │
│  ⑦ service._persist_result        evidence_summary + technical_details      │
│                                   (+ verification_contract.py shapes)        │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 6.2 End-to-end stage table

| # | Stage | File | What happens | Ledger write |
|---|-------|------|--------------|--------------|
| 1 | Route | `controllers/base_controller.py` → `scan_router.py` | Explicit `tag_scan` → `TagScanService` | — |
| 2 | Discover | `tag_scan/container_discovery.py` | Find Launch / GTM / Alloy URLs; optional minimal CDP fallback | `record_discovery` |
| 3 | Fetch | `tag_scan/artifact_fetcher.py` | Fetch primary + referenced public chunks; status, size, sha256 | `record_fetch` |
| 4 | Parse | `adobe_parser.py` / `gtm_parser.py` / `aep_parser.py` | Recover structure with confidence + source location | `record_parse` |
| 5 | Map | `tag_scan/xdr_mapper.py` | Classify each XDR expectation | `record_mapping` |
| 6 | Validate | `tag_scan/exact_validation_adapter.py` | If XDR exists: validate **mapped** items only; else `not_run` | — |
| 7 | Gate | `coverage/completeness_gate.py` | Derive `completeness_status` from ledger invariants | — |
| 8 | Persist | `tag_scan/service.py` (`_persist_result`) | `evidence_summary` + `technical_details.tag_scan` | — |

### 6.3 Platform parser branch

```text
                    tag_scan/service.py
                           │
                    ┌──────┴──────┐
                    │  platform?  │
                    └──────┬──────┘
           ┌───────────────┼───────────────┐
           ▼               ▼               ▼
   adobe_parser.py   gtm_parser.py   aep_parser.py
   parse_launch_     parse_gtm_      parse_aep_
   build()           container()     deployment()
   (+ js_extract.py)       │               │
           │               │               │
           └───────────────┴───────────────┘
                           ▼
                   xdr_mapper.py
                   map_launch / map_gtm / map_aep
                           ▼
              coverage/tag_scan_ledger.py
```

Recommended rollout order: **Launch → GTM → AEP**.

---

## 7. Tag Scan — three platform paths

### Adobe Launch / Adobe Tags

**Recovers:** library identity, environment hints, extensions, data elements, rules, events, conditions, actions, split-file references.

```text
target URL
  → container_discovery.py (discover_deployments)
  → artifact_fetcher.py (fetch_discovered_artifacts)
  → adobe_parser.py (parse_launch_build) + js_extract.py
  → xdr_mapper.py (map_launch_parse_to_xdr)
  → tag_scan_ledger.py → completeness_gate.py
```

### Google Tag Manager

**Recovers:** container ID, version hints, macros/variables, tags, predicates/triggers, trigger→tag relationships.

```text
target URL
  → container_discovery.py
  → artifact_fetcher.py
  → gtm_parser.py (parse_gtm_container)
  → xdr_mapper.py (map_gtm_parse_to_xdr)
  → tag_scan_ledger.py → completeness_gate.py
```

### AEP Web SDK

**Recovers:** Alloy presence/version, datastream ID, org ID, edge domain, Launch-hosted extension config, recoverable `sendEvent` / consent / identity markers, XDM / event-type literals.

| Deployment shape | Where config lives | Parser strategy |
|------------------|--------------------|-----------------|
| Launch-hosted | Launch library + Web SDK extension | Reuse `adobe_parser`; enrich via `aep_parser` |
| Standalone Alloy | Direct `alloy.js` (+ page config) | `aep_parser.parse_aep_deployment` |
| Hybrid | Signals split across artifacts | Fetch multiple publics; merge in `xdr_mapper` / service |

```text
target URL
  → container_discovery.py
  → artifact_fetcher.py
  → aep_parser.py (and/or adobe_parser.py for Launch-hosted)
  → xdr_mapper.py (map_aep_parse_to_xdr)
  → tag_scan_ledger.py → completeness_gate.py
```

AEP is **not** shaped like a single GTM container — it is a deployment-artifact assessment with higher shape variance.

---

## 8. How Adobe Launch data is parsed

> **Code:** `backend/core/audit/tag_scan/adobe_parser.py` (`parse_launch_build`)  
> **Helpers:** `js_extract.py` (balanced `{…}` / `[…]` extraction)  
> **Output model:** `LaunchParseResult` in `schemas.py`  
> **Parser version:** `launch-1.0`

### 8.1 What “Launch tags” means here

In Adobe Launch / Adobe Tags, what practitioners call “tags” are usually **rules** made of:

| Part | Role in the published build |
|------|-----------------------------|
| **Event** | When the rule fires (click, page top, custom event, …) |
| **Condition** | Whether the rule should continue |
| **Action** | What runs (set variables, send beacon, Alloy `sendEvent`, custom code, …) |
| **Data element** | Named value source (`%Page URL%`, DOM path, JS object, …) |
| **Extension** | Vendor module pack (`adobe-analytics`, `core`, `adobe-alloy`, …) |

Tag Scan does **not** call the private Reactor API. It parses the **public Turbine library** served on the page (typically `launch-*.min.js` from `assets.adobedtm.com`).

### 8.2 Input to the parser

```text
1. Discovery finds the Launch script URL on the page
2. Artifact fetcher downloads the JS body (and referenced chunks when present)
3. TagScanService calls parse_launch_build(body, artifact_url=…)
```

The parser receives a **minified JS string**. It is a **heuristic / literal extract**, not a full JavaScript AST or a Reactor property export.

### 8.3 Parse pipeline

```text
parse_launch_build(body)
  │
  ├─ build_metadata          ← buildInfo { buildDate, turbineVersion, … }
  ├─ extensions              ← extensions:{…} block + known package markers
  ├─ rule_details            ← rules:[ { id, name, events, conditions, actions } ]
  ├─ data_element_details    ← dataElements:{ name: { modulePath, settings } }
  │     │
  │     └─ if structured blocks missing → named-resource heuristic fallback
  │
  ├─ delegates               ← classic `ext::events::click` + modern modulePath
  ├─ org_ids                 ← `…@AdobeOrg`
  ├─ environment mentions    ← development / staging / production string literals
  ├─ event_types             ← eventType / XDM web.* literals + rule eventKey
  ├─ report_suite_candidates ← reportSuiteId(s) near Analytics markers
  ├─ custom_code_indicators  ← custom-code modules / opaque function settings
  └─ property_metadata       ← property:{ name, id, domains } + company.orgId
```

### 8.4 How structured objects are cut out of minified JS

Launch builds embed Turbine config as large object/array literals. Helpers in `js_extract.py`:

| Helper | Job |
|--------|-----|
| `find_assignment_start(text, key)` | Find `rules:` / `dataElements:` / `extensions:` / `settings:` opener |
| `extract_balanced(text, start)` | Walk braces/brackets with string awareness → full `{…}` or `[…]` |
| `split_top_level_objects(array)` | Split `[{…},{…}]` into rule/component objects |
| `split_top_level_object_entries(obj)` | Split `{ name: {…}, … }` for data elements / extensions |

### 8.5 Rules — the main “tag” recovery path

Primary path: find the Turbine `rules` array, then for each rule object:

1. Read top-level string fields: `id`, `name`
2. Parse nested arrays: `events`, `conditions`, `actions`
3. For each component, read `modulePath` and `settings`
4. Normalize `modulePath` into a delegate id

**Modern Turbine modulePath form**

```text
adobe-analytics/src/lib/actions/setVariables.js
        │              │         │
   extension      component   leaf (action name)
```

Normalized to: `adobe-analytics::actions::setVariables`

**Classic delegate form** (also scanned globally): `core::events::click`, `adobe-analytics::actions::send-beacon`

| Component field | Meaning |
|-----------------|---------|
| `module_path` | Raw path from the build |
| `extension` / `leaf` / `delegate_id` | Normalized identity |
| `settings_summary` | Safe string fields from `settings` (eventKey, path, type, …) |
| `data_element_refs` | `%Data Element Name%` references found in settings |
| `is_custom_code` | Custom-code module or opaque `function(` settings |
| `is_send_beacon` | Analytics send-beacon style action |
| `disposition` | `discovered` or `unsupported` (custom code) |
| `confidence` | `high` / `medium` |

If any component is custom code, the **rule disposition** becomes `ambiguous` — evidence exists, but the action payload is not fully understandable from the public build.

### 8.6 Data elements, extensions, and secondary signals

Primary path for DEs: Turbine `dataElements:{ Name: { modulePath, settings }, … }` — custom-code DEs → `disposition=unsupported`.

| Recovered signal | How it is found |
|------------------|-----------------|
| Extensions | `extensions:{…}` block; else known package strings |
| Build metadata | `buildInfo` object |
| Property | `property:{ name, id, settings.domains }` |
| Company org | `company:{ orgId }` and/or `@AdobeOrg` literals |
| Event types | `eventType` / `web.webinteraction.*` literals; plus rule `eventKey` |
| Report suites | `reportSuiteId(s)` near Analytics markers |
| Env mentions | String literals like `production` — **mention only**, not proof of that archive |

### 8.7 Fallback when structured Turbine blocks are missing

If `rules` / `dataElements` structured recovery fails, `_classify_named_resources` scans `name:"…"` literals (capped ≈80 names). `parse_status` becomes **`partial`** when no structured rules were recovered.

### 8.8 Output (`LaunchParseResult`) and XDR mapping

| Field | Content |
|-------|---------|
| `rule_details` | Full rules with events / conditions / actions |
| `data_element_details` | Named DEs with module + settings summary |
| `rules` / `data_elements` | Flat finding lists |
| `extensions` / `delegates` | Extension and module identities |
| `event_types` / `report_suite_candidates` / `org_ids` | Analytics / XDM signals |
| `custom_code_indicators` | Opaque constructs that must not be over-claimed |
| `property_metadata` | Property name, domains, org |
| `parse_status` | `complete` \| `partial` \| `failed` |
| `limitations` | Human-readable disclaimer list |
| `counts` | Totals for coverage summary |

```text
LaunchParseResult
      │
      ▼
map_launch_parse_to_xdr(parse, expectations)
      │
      ├─ no XDR → inventory-only / observed rows (+ optional draft blueprint)
      └─ with XDR → each expectation classified:
            mapped | missing | ambiguous | unsupported | not_applicable
      │
      ▼
ExactValidation (mapped items only) → CompletenessGate → UI labels
```

### 8.9 Explicit limitations

| Limitation | Consequence |
|------------|-------------|
| Public builds are minified | Display names may be incomplete |
| Heuristic extract, not full AST | Some constructs recovered only partially |
| Custom-code modules are opaque | Must not treat as fully understood config |
| Reactor API exports out of scope | No private property JSON |
| Config assessment only | Does **not** prove the tag fired on a live page |
| Rule events/actions ≠ live CTA clicks | UI “interactions” are configured rule components |

### 8.10 Example (conceptual)

Given a Turbine fragment conceptually like:

```js
rules:[{
  id:"RL123",
  name:"Page Load - AA",
  events:[{ modulePath:"core/src/lib/events/library-loaded.js", settings:{} }],
  conditions:[],
  actions:[{
    modulePath:"adobe-analytics/src/lib/actions/setVariables.js",
    settings:{ /* eVars, props, %Page Name% refs */ }
  },{
    modulePath:"adobe-analytics/src/lib/actions/send-beacon.js",
    settings:{}
  }]
}]
```

| Output | Value |
|--------|-------|
| Rule | `Page Load - AA` (`RL123`) |
| Event | `core::events::library-loaded` |
| Actions | `adobe-analytics::actions::setVariables`, `…::send-beacon` |
| Disposition | `discovered` (no custom code) |
| Confidence | `high` when name + events present |

---

## 9. Tag Scan — XDR classification & statuses

### Classification model

Backend states are precise. The UI reuses existing Johari-style issue labels.

| Backend classification | Meaning | UI issue label | Example |
|------------------------|---------|----------------|---------|
| `mapped` | Enough recoverable evidence to match XDR with confidence | Accurate | Launch rule + action chain matches `page_view_event` |
| `missing` | Expected XDR item not found in deployed config | Dark Data | Form submit absent from published build |
| `ambiguous` | Some evidence, not strong enough for confident match | Mistracked | Minified custom code with weak literals |
| `unsupported` | Relevant but parser cannot safely interpret | Mistracked | Opaque / encoded vendor construct |
| `not_applicable` | Out of platform or scan scope | Not Present | GTM-only expectation on Launch-only scan |

**Principles:** Never invent certainty from minified/opaque constructs; keep parser output separate from XDR policy; record source location and confidence; `Unutilized` is a product conclusion, not a parser default.

### Three independent statuses (never conflate)

| Field | Question | Owner | Key rule |
|-------|----------|-------|----------|
| `completeness_status` | Was declared artifact scope fully accounted for? | Ledger + CompletenessGate | Missing XDR items ≠ incomplete collection |
| `validation_status` | Did recoverable evidence conform to XDR? | ExactValidation adapter | Issues found does not make collection incomplete |
| `overall_status` | PASS / WARN / FAIL from health score | Existing scoring | Unchanged product semantics |

**Completeness values:** `complete` · `partial` · `failed` · `awaiting_blueprint` · `pending` (in-flight only)

**Validation values:** `no_issues` · `issues_found` · `not_run` · `failed` · `pending`

**Validation scope (v1):** run only when XDR expectations exist; validate **mapped** items only; do not re-judge `missing` / `ambiguous` / `unsupported`.

---

## 10. Coverage ledger (Tag Scan)

`coverage_summary` is a **derived** projection. The ledger is the source of truth at `technical_details.tag_scan.ledger`.

| `item_type` | Description | Example |
|-------------|-------------|---------|
| `container_artifact` | Primary deployment file on the page | `launch-*.min.js` |
| `referenced_chunk` | Secondary file needed to interpret container | Split rule module / GTM chunk |
| `parse_item` | Recoverable entity from a parser | Launch rule, GTM tag, AEP signal |
| `xdr_expectation` | One XDR blueprint row vs container evidence | Page Load + eVar mapping |

**Terminal dispositions:** `observed` · `mapped` · `missing` · `ambiguous` · `unsupported` · `not_applicable` · `failed` · `skipped`

Every `failed` or `skipped` row must include a `reason_code`.

### Invariants (before gate)

```text
artifacts_discovered = fetched + failed + skipped

xdr_items_total = mapped + missing + ambiguous + unsupported
                + not_applicable + observed

xdr_items_total = count(ledger rows where item_type = xdr_expectation)
```

Unclassified XDR rows block `completeness_status: complete`.

Page Scan and Deep Scan also use coverage / completeness concepts against their **declared URL set** (user-supplied or BFS-frozen), with the shared CDP finish path.

---

## 11. Module map

| File / area | Responsibility |
|-------------|----------------|
| `scan_router.py` | Resolve `scan_type`; route Tag / Page / Deep; keep legacy path intact |
| `tag_scan/service.py` | Orchestrate discovery → fetch → parse → map → validate → gate → persist |
| `container_discovery.py` | Detect platform artifacts; optional CDP fallback |
| `artifact_fetcher.py` | Fetch publics under limits; status, size, sha256 |
| `adobe_parser.py` | Launch / Tags structural recovery |
| `gtm_parser.py` | GTM tags / triggers / variables |
| `aep_parser.py` | Alloy / Launch-hosted / hybrid AEP signals |
| `xdr_mapper.py` | Common classification + draft blueprint when no XDR |
| `exact_validation_adapter.py` | Container-side ExactValidation for mapped rows |
| `coverage/tag_scan_ledger.py` | Ledger writes + `coverage_summary` projection |
| `verification_contract.py` | Frozen gate / validation result shapes |
| CDP page executor / Deep Scan frontier | Shared runtime path for Page + Deep |
| `frontend/components/tag-scan-summary.tsx` | Tag Scan summary badges, disclaimer, coverage |

---

## 12. Frontend experience contract

### Tag Scan progress stages

1. Preparing scan  
2. Locating deployed artifacts  
3. Fetching configuration files  
4. Interpreting tagging configuration  
5. Comparing with XDR  
6. Preparing report  

### Tag Scan must show

- Platform(s) detected and files checked  
- Rules / tags / AEP signals found  
- XDR mapped / missing / needs review  
- Completeness + validation badges  
- Required disclaimer: **does not prove tags fired on every live page**

### Page / Deep Scan progress (conceptual)

Page: preparing → opening URLs → collecting evidence → interactions (if any) → report.  
Deep: preparing → discovering (BFS) → freezing inventory → auditing pages → interactions → coverage check → report.

### Results table

Reuses the existing audit results table.

| Column behaviour (v1) | Rule |
|-----------------------|------|
| Issue Type | Accurate / Mistracked / Dark Data / Unutilized / Not Present |
| Detail | Prefer `Current:` / `Expected:` wording |
| Technical Fix | Actionable for non-Accurate rows; `—` for Accurate / Not Present |
| Select / Auto Heal / Heal Status | Compatibility only — not active remediation |

For Tag Scan, rows are **configuration interaction results**, not browser-executed interactions.

---

## 13. Why GTM Tag Scan fails (reason reference)

> **Code:** `gtm_parser.py`, `completeness_gate._evaluate_gtm`, `container_discovery._discover_gtm_artifacts`

### Gate-level reasons

| Gate `reason_code` | Meaning | Typical root cause |
|--------------------|---------|-------------------|
| `container_not_found` | No GTM artifact on the page | No `GTM-XXXX` / `gtm.js`; wrong URL; SPA injects after static HTML |
| `primary_fetch_failed` | GTM URL discovered but body not fetched | CDN blocked, network error, auth wall, empty response, size/limit skip |
| `parse_failed` | Container fetched but parser could not recover usable structure | **Most common live failure** — see parser warnings |

Partial (not failed) uses codes like `parse_partial`, `parse_warnings`, `missing_referenced_chunk`, `unresolved_mapping`.

### Parser-level reasons

GTM Tag Scan does **not** call the GTM API. It downloads the **public** `gtm.js?id=GTM-…` runtime and heuristically extracts a JSON-ish `resource` / `data` / `__resource` object.

| Warning / condition | Why it fails |
|---------------------|--------------|
| `empty_gtm_container_body` | Fetched body is empty |
| `gtm_resource_object_not_recovered` | No balanced resource object cut out and JSON-decoded |
| `gtm_container_format_drift_or_unsupported_encoding` | Encoding/minify shape drifted beyond the heuristic extractor |
| `gtm_*_json_decode_failed` | Object literal found but not convertible to JSON |
| `gtm_embedded_fields_without_resource_wrapper` | Markers exist without a recoverable wrapper |
| `no_recoverable_gtm_tags_or_triggers` | Resource recovered but tag/trigger arrays empty |
| `gtm_opaque_tag_function:*` | Custom HTML tags → **ambiguous**, not usually a hard fail alone |

### Primary reason GTM fails in practice

```text
Public GTM containers are heavily minified / obfuscated.
gtm_parser is a heuristic literal extract — not a full GTM compiler
and not the GTM Admin API.

If published gtm.js no longer embeds a recoverable resource object
→ parse_status = failed → CompletenessGate reason_code = parse_failed
→ completeness_status = failed → UI: “Scan could not be completed”
```

Discovery and fetch can succeed while parse still fails. That is **not** “GTM is missing on the site.”

### Debug checklist

1. `technical_details.tag_scan.discovery` — was `gtm` detected?  
2. `technical_details.tag_scan.fetch` — primary artifact `status: fetched` with non-empty body?  
3. `technical_details.tag_scan.parse.gtm.parse_status` + `warnings`  
4. `completeness_gate.reason_codes`  
5. Confirm the scanned page actually loads that container  

### What GTM failure does *not* mean

| Misread | Reality |
|---------|---------|
| “Tags never fire on the site” | Tag Scan never proves runtime fire — use Page/Deep Scan |
| “XDR mapping failed” | Mapping only runs after a usable parse |
| “Ambiguous custom HTML = failed” | Opaque tags are `ambiguous` / partial |

Live Google-published containers that have drifted encoding → **expected `parse_failed` until the parser is updated**, not a silent false success.

---

## 14. Deep analysis — strengths, risks, locked decisions

### Architectural strengths

| Strength | Why it matters |
|----------|----------------|
| Separate Tag Scan service path | Avoids Deep Scan frontier/queue coupling; keeps Tag Scan simple and fast |
| Explicit `scan_type` | Prevents silent misrouting from `audit_depth`; preserves legacy behaviour |
| Shared CDP executor for Page + Deep | One evidence engine; only URL selection differs |
| Parser ≠ mapper (Tag Scan) | Honest uncertainty; parsers stay deterministic; policy lives in mapper |
| Ledger + dual statuses | Separates “we checked fully” from “implementation has issues” |
| Additive persistence | Reuses audit APIs, WebSocket, exports without a parallel report system |
| Incremental Tag Scan rollout | Launch → GTM → AEP reduces risk where AEP shapes vary most |

### Risk register

| Risk | Impact | Mitigation |
|------|--------|------------|
| False certainty from public JS | Users treat config match as runtime proof | Confidence metadata; `ambiguous`/`unsupported`; mandatory disclaimer |
| AEP shape variance | Missed or wrong config recovery | Three shapes; conservative mapping; reuse Launch when hosted |
| Vendor minify / format drift | Parser brittleness → false partial/fail | Golden fixtures; treat drift as partial, not success |
| Auth-walled CDN chunks | Incomplete parse of split builds | Terminal dispositions + `skipped_items`; partial not silent drop |
| Over-coupling Tag ↔ Deep | Operational complexity / false claims | Share contracts only; separate execution path |
| No XDR blueprint | Inventory without mapped/missing story | `awaiting_blueprint` + `draft_blueprint` from parse |
| Deep Scan page-limit bias | Incomplete site story under caps | BFS for fair breadth; freeze + completeness honesty |

### Locked product decisions

| Decision | Rationale |
|----------|-----------|
| Tag Scan = configuration assessment, not runtime proof | Fast scan type with clear SLA and lower CDP cost |
| Minimal CDP only for Tag Scan discovery | Handles SPA-injected scripts without becoming a crawler |
| Validate mapped items only (Tag Scan) | Avoid double-judging missing / ambiguous / unsupported |
| Ambiguity ≠ failure | Useful partial reports beat empty fails when constructs are opaque |
| Page/Deep share executor after URLs known | One runtime evidence path; selection strategy is the only fork |
| Deep Scan freezes inventory before audit | No sampling after discovery; completeness is well-defined |
| UI vocabulary translation | Keeps results screen consistent while backend stays precise |
| No Auto Heal in Tag Scan v1 | Avoid promising remediation without platform workflows |

---

## 15. Mental model

| Scan | Think of it as… |
|------|------------------|
| **Tag Scan** | Static analysis of the published tag-manager build |
| **Page Scan** | Browser test suite on a short URL checklist |
| **Deep Scan** | Site map first, then the same browser test suite on every declared page |

**Tag Scan pipeline:** Discovery → Fetch → Parsers → Mapper → Gate (“did we finish?”) → Validation (“among mapped items, does the contract hold?”).

**When to use which**

- Need published container vs XDR → **Tag Scan**  
- Need runtime beacon proof on known pages → **Page Scan**  
- Need multi-page / journey / site-wide declared coverage → **Deep Scan**

---

## 16. Related documents

| Document | Role |
|----------|------|
| [`TAG_SCAN_SYSTEM_ANALYSIS.md`](./TAG_SCAN_SYSTEM_ANALYSIS.md) | Original Tag Scan–only analysis (superseded in scope by this merge) |
| [`DEEP_AND_PAGE_SCAN_FLOW.md`](./DEEP_AND_PAGE_SCAN_FLOW.md) | Original Page/Deep simple flows (superseded in scope by this merge) |
| [`TAG_SCAN_THREE_PLATFORM_DESIGN.md`](../v1/docs/TAG_SCAN_THREE_PLATFORM_DESIGN.md) | Original three-platform Tag Scan design |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Frozen JSON shapes, ledger, completeness / validation |
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Implementation status (Tag Scan TS-0→TS-7 marked DONE) |
| [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) | Broader CDP architecture context |
| [`CDP_BEFORE_VS_IMPLEMENTED_ARCHITECTURE.md`](./CDP_BEFORE_VS_IMPLEMENTED_ARCHITECTURE.md) | Before vs implemented architecture |
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full CDP scan implementation plan |
| [`AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md`](./AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md) | Operator Q&A incl. SPA vs WordPress runtime variance |
