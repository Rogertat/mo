# Playwright Performance — Engineering Brief

| | |
|---|---|
| **Audience** | Backend / automation engineers |
| **Status** | Action required — migrate to CDP; fix architecture in parallel |
| **Version** | 1.8 |
| **Related** | Full technical assessment: *Playwright Performance & Replacement Assessment* |

---

## Summary

TrueMeasure currently uses **Playwright** as the backend browser engine to validate **live customer websites** — capturing Adobe Analytics beacons, `adobeDataLayer`, form interactions, and CTA clicks. The target state is **Chrome DevTools Protocol (CDP) via nodriver** for all browser work — URL discovery, interactions, and beacon capture — with **Playwright fully removed**.

Today, enterprise customers with **500–800 pages** cannot be audited in acceptable time. A single-page audit already takes **~61 seconds**. Processing hundreds of pages sequentially — with bad wait strategies and repeated browser launches — leads to **multi-hour runs** or **Celery job failures** (5-minute limit).

This document defines **what to fix, in what order, and why**. TrueMeasure exposes **three scan types** (Page Scan, Tag Scan, Deep Scan) for the **same core job — auditing analytics tags** — with different **scope** and **evidence method**. **Tag Scan** and **Deep Scan** both cover the **full site**; Tag Scan does it quickly via public tag-manager files, Deep Scan does it thoroughly via live browser crawl. The recommended technical approach is:

1. **Route each scan type to the right pipeline** — not every audit runs full BFS + 800 interactions
2. **CDP breadth-first crawl** for **Deep Scan** URL discovery (not httpx or sitemap)
3. **CDP-only interaction engine** for Page Scan and Deep Scan (no Playwright)
4. **Tag file parser** for Tag Scan (full-site quick audit via public Launch/GTM container files)
5. **Celery parallel workers** + browser pool for Deep Scan scale
6. **Coverage ledger + completeness gate** so each scan type proves nothing was missed (or flags gaps explicitly)

**Bottom line for leadership:** Architecture fixes (parallelism, waits, pooling) deliver **~5–20×** gain. Moving to CDP delivers lower overhead and removes Playwright dependency. Both are required.

---

## Objective of This Activity

### Primary objective

Redesign and implement the browser automation layer so that **full analytics audits complete in minutes, not hours**, while **preserving 100% of mandatory testing capabilities** (all interactions captured, all beacons validated, same reports and APIs).

### Specific goals

| # | Goal | Success looks like |
|---|---|---|
| 1 | **Speed** | Page Scan ≤ 8 min (5 URLs); Tag Scan ≤ 5 min; Deep Scan 800 pages ≤ 40 min |
| 2 | **Coverage** | Page Scan: 5/5 selected URLs; Tag Scan: full-site container rules; Deep Scan: every discovered page + interaction ledger |
| 3 | **Accuracy** | No regression in dataLayer validation, audit logics, or evidence quality |
| 4 | **Scale** | Parallel Celery workers for Deep Scan; lightweight paths for Page/Tag Scan |
| 5 | **Cost** | Lower CPU/memory via CDP browser pooling (no Playwright wrapper) |
| 6 | **Stability** | Remove flaky `networkidle` waits; reduce false timeouts and job kills |
| 7 | **Complete URL list** | Deep Scan only: CDP BFS crawl until frontier empty |

### Out of scope (for now)

- Using httpx or sitemap as the **primary** URL discovery method (incomplete for JS/SPA sites)
- Keeping Playwright for interactions (target is **CDP only**)
- Reducing interaction coverage on **Deep Scan** (all pages mandatory)
- Changing customer-facing API contracts or report schemas (add `scan_type`; deprecate `audit_depth`)
- Frontend E2E testing (Playwright is not used there today)

### What engineers should deliver

1. **Phase 0** — Baseline benchmarks per scan type  
2. **Phase 1** — CDP browser pool, scan-type routing, Page Scan + Tag Scan pipelines  
3. **Phase 2** — CDP interaction engine + Deep Scan Celery fan-out  
4. **Phase 3** — Deep Scan enterprise hardening (BFS, journeys, cache)  
5. **Phase 4** — Full Playwright removal after CDP parity sign-off  
6. **Verification layer** — `coverage_ledger.py`, `completeness_gate.py`, wire ExactValidation into all runtime modes (Phase 1–2)

---

## Scan Types — One Audit, Three Depths

TrueMeasure replaces the current `audit_depth` buckets (`single`, `0-10`, `10-50`, `50+`, `all`) with **three scan types**. All three answer the **same question**: *Are analytics tags implemented correctly against the customer spec?* Only the **scope** and **type of evidence** change — not the underlying audit goal.

### Common use case (all scan types)

| | |
|---|---|
| **What we audit** | Analytics tags — Adobe Launch, GTM, dataLayer, beacons, interactions |
| **What we compare against** | Customer XDR / tagging specification |
| **What changes between types** | URL count (5 vs full site), config files vs live browser, interactions and journeys |

### Scan type overview

| Scan type | Short description |
|---|---|
| **Page Scan** | Audit tags on up to **5 selected URLs** — runtime proof (beacons, dataLayer, interactions). |
| **Tag Scan** | **Full-site** tag audit via the site’s **public tag-manager files** — quick scan (rules, triggers, data elements, page conditions). |
| **Deep Scan** | **Full-site** tag audit via **live browser crawl** — every page, all interactions, and key user journeys. |

### Choosing the right scan type

Use these conditions to pick the audit — same product, different depth:

| Condition | Choose |
|---|---|
| **Full site** audit needed; want it **fast** — container/rules check via public Launch/GTM files | **Tag Scan** |
| **Specific pages** only; need **runtime** proof (beacons fire, dataLayer correct) | **Page Scan** |
| **Full site** audit needed; need **runtime proof** on every page, interactions, and journeys | **Deep Scan** |
| Container changed but unsure if runtime is broken | **Tag Scan** first (minutes) → **Page Scan** or **Deep Scan** if issues found |

### Scan type — what differs (technical)

| | **Page Scan** | **Tag Scan** | **Deep Scan** |
|---|---|---|---|
| **Site scope** | Partial (≤ 5 URLs) | **Full site** | **Full site** |
| **Evidence method** | Runtime — live browser | Config — public container files | Runtime — live browser crawl |
| **How full site is covered** | N/A | Parse Launch/GTM rules, triggers, and page conditions in container JS | CDP BFS crawl → visit every discovered page |
| **Input** | 1–5 URLs | Entry URL or domain | Entry URL + optional journeys |
| **CDP BFS crawl** | No | No | Yes — until frontier empty |
| **CDP interactions** | Yes — all on selected pages | No | Yes — every discovered page |
| **Tag file analysis** | Included in runtime check | **Primary — full container parse** | Included + compared to runtime |
| **User journeys** | Optional (1 flow) | No | Yes — configured multi-step flows |
| **Celery fan-out** | Optional (≤5 parallel) | Single worker | Required (20–50 workers) |
| **Typical duration** | ~2–8 min | ~1–5 min (full site, no page crawl) | ~20–40 min (500–800 pages) |
| **Replaces `audit_depth`** | `single` | **`10-50`, `50+`, `all`** (fast full-site path) | **`10-50`, `50+`, `all`** (runtime full-site path) |

### Scan type — pipeline routing

Same audit engine and validation — different evidence collection path per type:

```
API request (scan_type + urls / entry_url)
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
PAGE SCAN  TAG SCAN  DEEP SCAN
(≤5 URLs,  (full site, (full site,
 runtime)   quick)     runtime)
    │         │         │
    ▼         ▼         ▼
CDP         Find +      CDP BFS crawl
interaction fetch       → queue per URL
engine      public      → CDP interaction
            Launch/GTM  → journey scripts
            → parse
            full container
    │         │         │
    └─────────┴─────────┘
              ▼
    ExactValidation + audit logics
    (same spec comparison; scan-specific evidence sections)
              ▼
    Same DB / WebSocket schema
    + scan_type in evidence_summary
```

### Scan type — objective verification

| Objective | Page Scan | Tag Scan | Deep Scan |
|---|---|---|---|
| **Speed** | ≤ 8 min for 5 URLs | ≤ 5 min | ≤ 40 min for 800 pages |
| **Coverage** | 5/5 URLs in interaction ledger | Full-site rules, triggers, and page conditions from container vs XDR spec | BFS complete + 100% interaction ledger |
| **Accuracy** | Runtime beacons + dataLayer on selected URLs | Container config matches spec (not per-page runtime proof) | Full runtime + journey parity |
| **Scale** | ≤ 5 workers | 1 worker | 20–50 workers |
| **Stability** | Low page count, minimal flake | No heavy crawl | Pool + beacon waits; no Celery kill |

### Full site — two paths (Tag Scan vs Deep Scan)

Both **Tag Scan** and **Deep Scan** audit the **full site**. They differ in **how**, not **whether**:

| | **Tag Scan** (quick) | **Deep Scan** (complete) |
|---|---|---|
| **Full-site coverage via** | Public Launch/GTM container files | CDP browser crawl of every page |
| **What is audited** | All rules, tags, triggers, data elements, URL/page conditions in container | All pages + interactions + journeys at runtime |
| **Speed** | Minutes — no per-page browser work | 20–40 min for 500–800 pages |
| **Proves** | Tag manager is configured correctly for the whole site | Tags actually fire correctly on every page |

**Tag Scan** is the default **full-site quick scan** after container changes. **Deep Scan** is required when you need **runtime proof** across the entire site.

### Config vs runtime evidence

| | Tag Scan | Page Scan / Deep Scan |
|---|---|---|
| **Evidence source** | Public Launch/GTM container files (site-wide rules) | Live pages after user-like interactions |
| **Site scope** | Full site (via container) | Partial (Page Scan) or full site (Deep Scan) |
| **Does not prove alone** | That tags fire correctly on each live page | That container rules match file config (Deep Scan can compare both) |

### Suggested API shape (replaces `audit_depth`)

```json
{
  "scan_type": "page_scan | tag_scan | deep_scan",
  "urls": ["..."],
  "entry_url": "...",
  "journeys": [],
  "project_id": 1,
  "enable_proxy_rotation": true
}
```

- **page_scan** — `urls` required, max 5  
- **tag_scan** — `entry_url` required (full-site audit via container files; no URL list needed)  
- **deep_scan** — `entry_url` required; `journeys` optional  

---

## Verification & Completeness Layer

Today TrueMeasure has **validation pieces** but **no unified verification layer** that proves each scan mode is complete before results are reported. This section defines the target architecture so engineers and customers can trust that **nothing was missed** — or see explicitly what was skipped and why.

### Current state (gaps)

| Layer | Status today | Gap |
|---|---|---|
| **ExactValidationService** (runtime vs XDR spec) | ✅ Implemented — XRapper path only (`/api/validation`) | Not wired into presence audit; does not gate reports |
| **12 core audit logics** | ✅ Implemented — presence audit path | Scenario checks, not coverage proof |
| **ComprehensiveCategoryValidator** | ✅ Entry page only | Not re-run per crawled page |
| **FormValidationService** (20 scenarios) | ✅ Per current page | No ledger proving all forms attempted |
| **CTA tracking engine** | ✅ Samples ≤5 random clicks | Does not exercise all CTAs |
| **Interaction ledger** | ❌ Not implemented | No `discovered = attempted` accounting |
| **Completeness gate** | ❌ Not implemented | Reports always ship, even when crawl/validation incomplete |
| **Tag Scan verifier** | ❌ Not implemented | No container vs XDR pipeline |

**Two disconnected pipelines:** XRapper validation (`ExactValidationService`) and presence audit (`AdvancedAnalyticsAuditEngine`) do not share evidence or completeness checks.

### Target architecture

Every scan type follows the same verification stack. Only the **evidence collected** and **pass criteria** differ:

```
Scan-type pipeline (collect evidence)
        │
        ▼
┌─────────────────────────────────────┐
│  Coverage ledger                    │  NEW — per URL, form, CTA, journey, rule
│  discovered / attempted / skipped   │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  ExactValidationService             │  EXISTS — wire into Page Scan + Deep Scan
│  runtime evidence vs XDR spec       │  (Tag Scan uses container-vs-spec compare)
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  Audit logics (12 scenarios)        │  EXISTS — unchanged
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  Completeness gate                  │  NEW — scan-type-specific pass criteria
│  complete | partial | failed        │
└─────────────────────────────────────┘
        │
        ▼
Report → DB / WebSocket + coverage_summary in evidence_summary
```

### Coverage ledger (new)

**New service:** `backend/services/coverage_ledger.py`

Records what was found vs what was exercised. Emitted per page (runtime scans) or per container parse (Tag Scan).

| Field | Page Scan | Tag Scan | Deep Scan |
|---|---|---|---|
| URLs / pages | Input URLs: visited / failed | N/A (no page crawl) | Discovered / audited / failed |
| Forms | Discovered / attempted / skipped | N/A | Per-page totals + site rollup |
| CTAs / links | Discovered / attempted / skipped | N/A | Per-page totals + site rollup |
| Scroll events | Attempted / beacon captured | N/A | Per-page |
| Journeys | Optional: configured / completed / failed | N/A | Configured / completed / failed |
| Container rules | N/A | Parsed / mapped to XDR / unmapped | Optional runtime compare |
| BFS crawl | N/A | N/A | `frontier_empty`, orphan URL count |

**Rule:** `skipped` must always include a **reason** (e.g. `popup_blocked`, `element_not_visible`, `timeout`, `max_retries`).

### Completeness gate — pass criteria by scan type

The gate sets `completeness_status` in the report. Audits may still be saved when `partial`, but the UI must show coverage clearly — never imply 100% when ledger is incomplete.

| Scan type | `complete` requires | `partial` when | `failed` when |
|---|---|---|---|
| **Page Scan** | All input URLs visited; on each URL: `forms_attempted = forms_discovered`, `ctas_attempted = ctas_discovered`; ExactValidation run | Any URL failed after retry; any interaction skipped with reason | >50% URLs failed or validation engine error |
| **Tag Scan** | Container fully parsed; every XDR spec item mapped to a rule or flagged `missing_in_container`; no parse errors | Partial container fetch (some rulesets unreachable) | Container not found or parse failure |
| **Deep Scan** | BFS `frontier_empty = true`; `urls_audited = urls_discovered` (after retry); site-wide interaction ledger complete; all configured journeys completed or failed with reason; ExactValidation on aggregated runtime evidence | Orphan URLs reported; ≤5% page failures; some journeys skipped | BFS incomplete; >5% pages unaudited; ledger gaps without documented reasons |

### `coverage_summary` schema (in `evidence_summary`)

Add to every audit result — same DB schema, new fields inside `evidence_summary`:

```json
{
  "scan_type": "page_scan | tag_scan | deep_scan",
  "completeness_status": "complete | partial | failed",
  "coverage_summary": {
    "urls_input": 5,
    "urls_discovered": null,
    "urls_audited": 5,
    "urls_failed": 0,
    "bfs_frontier_empty": null,
    "orphan_url_count": null,
    "interactions_discovered": 142,
    "interactions_attempted": 142,
    "interactions_skipped": 0,
    "journeys_configured": 0,
    "journeys_completed": 0,
    "journeys_failed": 0,
    "container_rules_parsed": null,
    "xdr_items_mapped": null,
    "xdr_items_missing": null,
    "exact_validation_run": true,
    "exact_validation_pass": false,
    "skipped_items": [
      { "type": "cta", "url": "...", "selector": "...", "reason": "popup_blocked" }
    ]
  }
}
```

**Tag Scan** populates `container_rules_parsed`, `xdr_items_mapped`, `xdr_items_missing`; runtime fields stay `null`.  
**Deep Scan** populates BFS + interaction + journey fields.  
**Page Scan** populates URL + interaction fields for ≤5 URLs.

### Verification by scan type (detail)

#### Page Scan

| Check | Ensures |
|---|---|
| URL ledger | All 5 input URLs visited (5/5) |
| Interaction ledger | Every form + CTA on each page: `discovered = attempted` |
| ExactValidationService | Runtime dataLayer/beacons vs XDR spec |
| `no_interaction_clicks` | Untracked links/buttons flagged (port from XRapper path) |
| Completeness gate | `completeness_status = complete` only when ledger + validation pass |

#### Tag Scan

| Check | Ensures |
|---|---|
| Container fetch completeness | Launch/GTM public files retrieved; checksum logged |
| Parse inventory | All rules, tags, triggers, data elements, extensions extracted |
| XDR mapping | Every spec item → container rule ID or `missing_in_container` |
| Page-condition coverage | All URL/page conditions in container listed and compared |
| Explicit limitation | Report states: **config proof only** — not per-page runtime proof |

Tag Scan completeness = **full container parsed + full spec compared**, not “every page visited.”

#### Deep Scan

| Check | Ensures |
|---|---|
| BFS frontier empty | Crawl queue reached zero |
| Page ledger | `urls_discovered = urls_audited` (retry once; orphan report) |
| Interaction ledger | Per page: all forms/CTAs attempted |
| Journey ledger | Each configured journey completed or failed with reason |
| ExactValidationService | Runtime vs XDR on aggregated evidence |
| Config vs runtime compare | Optional: Tag Scan container rules cross-checked against runtime beacons |
| Completeness gate | Report shows coverage %; `partial` if any mandatory gap |

### Wiring existing validation into all runtime modes

| Service | Today | Target |
|---|---|---|
| `ExactValidationService` | XRapper path only | **Page Scan + Deep Scan** aggregator calls it before report |
| `no_interaction_clicks` | XRapper / data_layer path | **CDP interaction engine** records on all runtime scans |
| `ComprehensiveCategoryValidator` | Entry page only | Re-run **per page** on Deep Scan; all pages on Page Scan |
| `FormValidationService` | Current page | Feed results into **coverage ledger** |
| `cta_tracking_engine` | 5 random clicks | Replace with **exhaustive CTA pass** + ledger (CDP interaction engine) |

### New / updated files

| File | Role |
|---|---|
| **New** `backend/services/coverage_ledger.py` | Track discovered vs attempted; emit `coverage_summary` |
| **New** `backend/services/completeness_gate.py` | Scan-type pass criteria; set `completeness_status` |
| `backend/services/audit_aggregator.py` | Merge per-page ledgers; call ExactValidation + gate |
| `backend/services/tag_scan_service.py` | Container parse + XDR mapping for Tag Scan |
| `backend/core_services.py` | Expose ExactValidationService to all runtime scan paths |
| `frontend/components/audit-results*.tsx` | Display `coverage_summary` and `completeness_status` |

### Sign-off checklist (per scan type)

| Scan type | Sign-off proof |
|---|---|
| **Page Scan** | Golden set: 5 URLs, ledger 100%, ExactValidation matches baseline |
| **Tag Scan** | Golden container: all XDR items mapped; missing items correctly flagged |
| **Deep Scan** | 50 + 800 page runs: BFS empty, ledger complete, no silent skips |

---

## 1. Problem Statement

Playwright is being **retired**. The product is slow because of **how** browser automation is implemented today:

- URL discovery only reads links on the **entry page** — misses 500–800 page sites (Deep Scan gap).
- **httpx and sitemap are not acceptable** as primary discovery — they miss JS-rendered links, SPA routes, lazy-loaded navigation, and pages absent from sitemap.
- Pages are processed **one at a time** (should be parallel via Celery for Deep Scan).
- Waits use **`networkidle` and fixed sleeps** on analytics-heavy sites (should be beacon-driven).
- Path 2/3 launch a **new browser for every URL** (should use a CDP browser pool).
- Parallel page processing is **designed but not implemented** (`run_page_analysis` is a stub).
- UI uses confusing **`audit_depth` page buckets** (`0-10`, `10-50`, etc.) — replace with **Page / Tag / Deep Scan**.
- Celery **kills jobs at 5 minutes** — large Deep Scans cannot complete.
- **Same heavy pipeline** runs for every audit — no lightweight path when only tag config changed (Tag Scan) or a few pages need runtime proof (Page Scan).
- **No verification layer** — `ExactValidationService` runs on XRapper path only; presence audit reports even when pages, forms, or CTAs are missed; CTA engine samples ≤5 random clicks.

**Measured baseline:** One single-page audit took **~61 seconds** (`logs/audit_test_button_session.log`, 2025-10-15). At that rate, 200 sequential pages ≈ **3.4 hours**, and Celery will terminate the job at 300s.

---

## 2. Where Time Actually Goes

### Bottleneck breakdown (estimate — validate in Phase 0 benchmarks)

| Bottleneck | ~% of slowness | Fixed by swapping Playwright → CDP? | What actually fixes it |
|---|---:|---|---|
| `networkidle` + fixed sleeps | **40–50%** | ❌ No | Replace with `domcontentloaded` + `wait_for_response` on beacon URLs (`/b/ss/`, `g/collect`). Remove all `wait_for_timeout(3000/5000/10000)`. |
| Sequential multi-page / multi-URL processing | **~30%** | ❌ No | Celery fan-out: 1 task per page, 20–50 workers, aggregator task. Implement `run_page_analysis`. |
| New browser launch per URL (Path 2 & 3) | **~15%** | ❌ No | Browser pool: one long-lived Chromium, new context/tab per page. |
| Browser used for shallow entry-page crawl only | **~5%** | ✅ Yes (CDP BFS) | Replace with **CDP breadth-first crawl** until frontier empty — not httpx/sitemap |
| Playwright wrapper overhead | **~5–10%** | ✅ Yes | Migrate interactions + crawl to **CDP (nodriver)** — remove Playwright |
| Proxy preflight / retry heuristics | **~3–5%** | ❌ No | Cache proxy health; avoid full page reload on page-height heuristic. |

### Critical insight

| Change | Expected gain |
|---|---|
| **Architecture fixes** (waits, pool, Celery fan-out) | **~5–20× overall** (estimate — benchmark required) |
| **Playwright → CDP** (interactions + crawl) | **~15–25% per page** + removes Playwright dependency |
| **CDP BFS crawl** (replaces entry-page + httpx/sitemap) | **100% URL coverage** on JS/SPA sites (estimate — validate per customer) |
| **All combined** | Target outcome |

> **Target stack:** CDP (nodriver) for discovery and interactions. **No Playwright in production paths.**

---

## 3. Where Playwright Is Used Today (Production)

| Path | Trigger | Main file(s) | Browser pattern | Purpose |
|---|---|---|---|---|
| **Path 1 — Presence Audit** | `POST /api/analytics-presence-audit/run` | `advanced_analytics_audit_engine.py`, `celery_tasks.py` | **1 browser**, sequential multi-page | 16 audit logics, forms, CTAs, scroll, beacons |
| **Path 2 — XRapper Validation** | `POST /api/validation/validate-sync` | `core_services.py`, `validation_endpoints.py` | **New browser per URL** | dataLayer + beacon collection vs XDR spec |
| **Path 3 — Analytics Jobs** | `POST /api/v1/analytics/test` | `analytics_service.py` | **New browser per URL** | Same as Path 2 + screenshots |

### Helper modules (share browser session — do not launch their own)

| File | Role |
|---|---|
| `form_validation_service.py` | Form interaction + 20-point validation |
| `cta_tracking_engine.py` | Button/CTA clicks, popups, scroll |
| `comprehensive_category_validator.py` | DOM + network category checks |

### Not production Playwright

- `xrapper_module.py`, `data_layer.py` — legacy scripts  
- `mapping_routes.py` analytics stubs — mock data, no browser  
- `celery_tasks.run_page_analysis` — **stub** (`time.sleep(2)`)

---

## 4. Architecture Issues & Gaps (Fix List)

### P0 — Must fix

| # | Issue | Location | Action |
|---|---|---|---|
| 1 | `networkidle` on analytics sites | `advanced_analytics_audit_engine.py` (~11 uses), `cta_tracking_engine.py`, `real_audit_engine.py` | Remove. Use beacon-specific `wait_for_response`. |
| 2 | Fixed sleeps (`wait_for_timeout`, `asyncio.sleep(3–10)`) | Audit engine, CTA engine, `core_services.py`, `analytics_service.py` | Remove. Event-driven waits only. |
| 3 | Sequential page loop | `advanced_analytics_audit_engine.py` ~755–809 | Fan out to Celery per page. |
| 4 | New browser per URL | `core_services.py` `_process_single_url`, `analytics_service.py` `process_single_page` | Browser pool + reuse. |
| 5 | Celery 300s task limit | `celery_config.py` `task_time_limit=300` | Raise for orchestrator + page tasks (e.g. 3600s orchestrator, 120s per page). |
| 6 | `run_page_analysis` not implemented | `celery_tasks.py` ~341 | Implement real per-page worker. |
| 7 | No scan type routing | All paths use same pipeline | Add `scan_type`: `page_scan`, `tag_scan`, `deep_scan`; route to correct pipeline |
| 8 | `audit_depth` page buckets in UI | `audit-depth-dialog.tsx`, `schemas.py` | Replace with Page / Tag / Deep Scan selector |
| 9 | No completeness gate | Reports always ship | Add `coverage_ledger.py` + `completeness_gate.py`; `coverage_summary` in `evidence_summary` |
| 10 | ExactValidation disconnected | XRapper path only | Wire into Page Scan + Deep Scan aggregator |

### P1 — Should fix

| # | Issue | Location | Action |
|---|---|---|---|
| 11 | Shallow entry-page crawl | `AsyncXrapper.extract_links` | **CDP BFS crawl** — Deep Scan only; follow links until queue empty |
| 12 | httpx/sitemap as discovery | N/A (reject) | Do not use — misses JS-rendered URLs. Sitemap may seed BFS only, not replace it |
| 13 | No Tag Scan pipeline | N/A | New `tag_scan_service.py` — find container, fetch & parse full Launch/GTM files; full-site config audit |
| 14 | CTA sampling (≤5 random) | `cta_tracking_engine.py` | Exhaustive CTA pass + coverage ledger |
| 15 | Screenshots always taken | `analytics_service.py` `process_single_page` | Respect `enable_screenshots`; failure-only default; CDP screenshot |
| 16 | `worker_concurrency=4` | `celery_config.py` | Scale workers for Deep Scan page queue (20–50) |
| 17 | Playwright dependency | All production paths | Migrate to **CDP (nodriver)** — remove Playwright from requirements |

### P2 — Later

| # | Issue | Action |
|---|---|---|
| 18 | Customer CMS URL export | Optional BFS seed for Deep Scan |
| 19 | Source-code route analysis | Optional cross-check when customer repo linked |
| 20 | Incremental URL cache | Re-audit only changed pages (Deep Scan) |
| 21 | User journey library | Reusable journey templates per industry |
| 22 | Config vs runtime cross-check | Deep Scan: compare Tag Scan container rules to live beacons |

---

## 5. Recommended Architecture

```
User request (scan_type: page_scan | tag_scan | deep_scan)
    │
    ▼
Orchestrator task (Celery) — routes by scan_type
    │
    ├── PAGE SCAN (≤5 urls) ──► CDP interaction engine only (no BFS)
    │
    ├── TAG SCAN ──► Find container URL (minimal CDP/HTTP)
    │                      → fetch public Launch/GTM files
    │                      → parse full container (rules, triggers, page conditions)
    │                      → full-site config audit vs XDR spec (minutes, no page crawl)
    │
    └── DEEP SCAN ──► CDP BFS Crawl (nodriver) — until frontier empty
                           → Queue: 1 Celery task per discovered URL
                           → CDP interaction + journey scripts per page
    │
    ▼
Aggregator → ExactValidationService + audit logics
    → coverage_ledger + completeness_gate
    (scan-specific report sections + coverage_summary)
    │
    ▼
Same DB / JSON / WebSocket reports + scan_type in evidence_summary
```

### Deep Scan pipeline (detail)

```
CDP BFS Crawl
  • Start: entry URL (+ optional customer URL list as seed)
  • Load page → domcontentloaded (no networkidle)
  • Light scroll → extract ALL links after JS render
  • Enqueue same-domain URLs not yet visited
  • Repeat until queue empty
  • Parallel crawl workers share frontier (Redis)
        ↓
Per-page CDP workers (pool):
  • ALL interactions (forms, CTAs, scroll)
  • Runtime.evaluate → adobeDataLayer
  • Network.enable → capture beacons
        ↓
Key user journeys (configured multi-step flows, Deep Scan only)
```

### Why CDP BFS crawl — not httpx or sitemap

| Method | Misses these URLs | Acceptable? |
|---|---|---|
| **httpx / static HTML** | JS-rendered links, SPA routes, lazy nav, accordion menus | ❌ No |
| **sitemap.xml only** | Pages not listed, stale entries, no new pages until sitemap updated | ❌ No |
| **Entry-page Playwright crawl (today)** | All pages beyond first page depth | ❌ No |
| **CDP BFS crawl** | Only pages with zero inbound link on site (true orphans) | ✅ Yes — best runtime option |

**Orphan pages:** Optionally merge customer-provided CMS export or analytics page report as **seed URLs** into the BFS queue — not as the sole source.

### CDP handles browser work by scan type

| Activity | Page Scan | Tag Scan | Deep Scan |
|---|---|---|---|
| URL discovery | User-selected URLs only | Not needed — full site via container rules | CDP BFS crawl |
| Form / CTA / scroll interactions | ✅ All on selected pages | — | ✅ Every page |
| Tag file fetch & parse | — | ✅ Primary — full container, full site | Optional compare |
| User journeys | Optional | — | ✅ Configured flows |
| Beacon + dataLayer capture | ✅ | — | ✅ |
| Validation vs XDR spec | Python — **no browser** | Python — **no browser** | Python — **no browser** |

### What is removed

- Playwright (all production paths)
- httpx / sitemap as primary URL discovery
- `networkidle` and fixed sleeps
- New browser launch per URL

---

## 6. Old vs Recommended Architecture

| Section | Current | Recommended | Why change | **Objective impact & verification** |
|---|---|---|---|---|
| **URL discovery** | Playwright — entry page links only | **CDP breadth-first crawl** until queue empty | 100% same-domain URLs after JS render; httpx/sitemap miss SPA and deep pages | **Coverage** · **Accuracy** — Verify: discovered URL count ≥ customer-known page total; orphan report for pages with no inbound links; BFS queue reaches zero (frontier empty) |
| **Job model** | One sequential job | Orchestrator + per-page Celery tasks | Parallelism for 800 pages | **Speed** · **Scale** — Verify: 800-page job completes ≤ 40 min with 40 workers; progress API shows concurrent page processing (`page 312/800`) |
| **Browser engine** | Playwright | **CDP only (nodriver)** | Remove Playwright; lower overhead; single stack | **Speed** · **Scale** — Verify: per-page time ≤ Playwright baseline on same 10 URLs; CPU/RAM per worker lower or equal at same concurrency |
| **Browser lifecycle** | Launch per URL or per audit | Pooled Chromium via CDP | Removes 3–8s × N launches | **Speed** · **Stability** — Verify: browser launch count ≤ worker count (not page count); no launch storm in logs for 800 URLs |
| **Page load wait** | `networkidle` + 3–10s sleep | `domcontentloaded` + beacon `Network` events | Analytics sites never idle | **Speed** · **Stability** — Verify: zero `networkidle` timeouts in logs; single-page audit ≤ 35s (Phase 1); flake/retry rate drops vs baseline |
| **Interactions** | Playwright click/evaluate | **CDP only** — click, scroll, form fill, tab handling | Mandatory runtime proof; no Playwright | **Coverage** · **Accuracy** — Verify: interaction ledger shows `attempted = discovered` on every page; CDP vs Playwright parity test on 20 URLs (same dataLayer + beacons) |
| **Network capture** | Playwright `page.on("request")` | CDP `Network.enable` + requestWillBeSent | Same capability, no Playwright | **Accuracy** — Verify: Adobe `/b/ss/` and GA collect events captured on same URLs as Playwright baseline; no missing beacon regressions in audit results |
| **Validation** | `ExactValidationService` | **Unchanged** (Python / JSON compare) | Already non-browser | **Accuracy** — Verify: `ExactValidationService` output schema unchanged; pass/fail counts match Playwright baseline ± agreed tolerance on golden test set |
| **Celery limits** | 300s / 4 workers | 3600s / 20–50 workers | Enterprise completion | **Scale** · **Stability** — Verify: 800-page orchestrator job not killed mid-run; worker pool sustains target concurrency without OOM |
| **Reporting** | DB + WebSocket | **Same schema** + `scan_type` | No customer-facing break | **Accuracy** · **Stability** — Verify: existing API contracts pass integration tests; WebSocket progress events unchanged; DB audit session schema compatible |

### Architecture components by scan type

| Section | Page Scan | Tag Scan | Deep Scan |
|---|---|---|---|
| CDP BFS crawl | — | — | ✅ Required |
| CDP interaction engine | ✅ Required | — | ✅ Required |
| Tag file parser (new) | — | ✅ Required | Optional |
| Celery fan-out | Optional (≤5) | — | ✅ Required |
| Interaction ledger | ✅ (5 pages max) | — | ✅ (all pages) |
| Coverage ledger + completeness gate | ✅ Required | ✅ Required | ✅ Required |
| User journey runner | Optional | — | ✅ Required |

### Objective verification matrix (summary)

Use this to sign off the new architecture against TrueMeasure goals:

| Objective | What to measure | Pass criteria | Applies to |
|---|---|---|---|
| **Speed** | Total job duration | Page Scan ≤ 8 min; Tag Scan ≤ 5 min; Deep Scan 800 pages ≤ 40 min | All scan types |
| **Coverage** | URLs + interactions | Tag Scan: full-site container rules vs XDR; Deep Scan: BFS empty + 100% ledger | Tag + Deep Scan |
| **Accuracy** | Beacon + dataLayer + validation | CDP parity vs Playwright baseline; Tag Scan rules vs XDR spec | All scan types |
| **Scale** | Workers, job completion | Deep Scan: 20–50 workers, no Celery kill | Deep Scan |
| **Stability** | Timeouts, retries, success rate | No `networkidle` failures; job success ≥ baseline | All scan types |

### URL discovery detail — why not httpx or sitemap

```
CURRENT (misses pages):
  entry URL → read <a> tags on ONE page → ~20 URLs

RECOMMENDED (complete):
  entry URL → CDP load → extract links → enqueue new URLs
       ↓
  next URL → CDP load → extract links → enqueue ...
       ↓
  repeat until no new URLs → full site map (500–800 pages)

  Optional seeds (merge into queue, not replace BFS):
  • Customer CMS URL export
  • Analytics page report (previously seen URLs)
  • sitemap.xml URLs (as seeds only)
```

---

## 7. Implementation Phases (Engineering Tasks)

### Phase 0 — Benchmark (before coding)

- [ ] Log timings for each scan type: Page Scan (5 URLs), Tag Scan, Deep Scan (10 + 50 pages)
- [ ] Record CPU/RAM per Celery worker during Deep Scan
- [ ] Store baseline in `docs/benchmarks/playwright-baseline.json`

### Phase 1 — Scan types + CDP foundation (1–2 weeks)

**Target: `scan_type` API routing; Page Scan + Tag Scan live; ~2–3× faster targeted audits**

- [ ] Add `scan_type` to API schema (`page_scan`, `tag_scan`, `deep_scan`); deprecate `audit_depth`
- [ ] Update frontend `audit-depth-dialog.tsx` → scan type selector (Page / Tag / Deep)
- [ ] Introduce `CdpBrowserPool` in `backend/services/cdp_browser_pool.py` (nodriver)
- [ ] **Page Scan pipeline:** CDP interaction engine on up to 5 URLs (no BFS)
- [ ] **Tag Scan pipeline:** new `backend/services/tag_scan_service.py` — find container, fetch & parse full Launch/GTM public files; full-site config audit vs XDR
- [ ] **Coverage ledger:** new `backend/services/coverage_ledger.py` — discovered vs attempted tracking
- [ ] **Completeness gate:** new `backend/services/completeness_gate.py` — scan-type pass criteria
- [ ] Wire `ExactValidationService` into Page Scan aggregator (not XRapper-only)
- [ ] Remove all `networkidle` in `advanced_analytics_audit_engine.py` (interim)
- [ ] Add beacon-driven wait helpers (CDP `Network` events)
- [ ] Remove fixed sleeps in production paths

### Phase 2 — Deep Scan + CDP interaction engine (2–3 weeks)

**Target: Playwright removed from Path 2/3; Deep Scan fan-out in minutes**

- [ ] Create `backend/services/cdp_bfs_crawl_service.py` — BFS until frontier empty (**Deep Scan only**)
- [ ] Build `backend/services/cdp_interaction_engine.py` — forms, CTAs, scroll, popups, new tabs
- [ ] Build `backend/services/journey_runner.py` — key user journeys (**Deep Scan only**)
- [ ] Port CTA/form logic to CDP APIs; remove Playwright from `core_services.py`, `analytics_service.py`
- [ ] Implement `run_page_analysis` in `celery_tasks.py` (CDP worker, not stub)
- [ ] Deep Scan orchestrator: BFS crawl → enqueue N page tasks → aggregate
- [ ] Update `celery_config.py`: time limits, queues, concurrency
- [ ] Interaction ledger per page; progress API: `page 312/800 complete`
- [ ] Deep Scan aggregator: merge ledgers → ExactValidation → completeness gate
- [ ] Frontend: display `coverage_summary` and `completeness_status` in audit results

### Phase 3 — Deep Scan enterprise hardening (2–3 weeks)

- [ ] Parallel CDP crawl workers (shared Redis frontier) for large sites
- [ ] Optional customer URL list / CMS export as BFS seeds
- [ ] Per-domain rate limiting (max concurrent requests to customer site)
- [ ] Retry failed pages once; orphan URL report
- [ ] Optional URL cache for re-audits
- [ ] Remove Playwright from `requirements.txt` and all production imports

### Phase 4 — Path 1 full migration (1–2 weeks)

- [ ] Migrate `advanced_analytics_audit_engine.py` from Playwright to CDP interaction engine
- [ ] End-to-end parity test: same URLs, compare beacon + dataLayer + audit results vs Playwright baseline
- [ ] Delete Playwright code paths after parity sign-off

---

## 8. Key Files to Touch

| File | Changes |
|---|---|
| `backend/services/advanced_analytics_audit_engine.py` | Phase 4: migrate to CDP; interim: fix waits |
| `backend/core_services.py` | Replace Playwright with CDP pool + interaction engine |
| `backend/analytics_service.py` | Replace Playwright with CDP pool + interaction engine |
| `backend/services/celery_tasks.py` | CDP `run_page_analysis`; orchestrator task |
| `backend/celery_config.py` | Time limits, concurrency, new queues |
| `backend/services/cta_tracking_engine.py` | Port to CDP (remove Playwright `Page` import) |
| `backend/services/form_validation_service.py` | Port to CDP (remove Playwright `Page` import) |
| `backend/validation_endpoints.py` | Point to CDP crawl + interaction services |
| `backend/schemas.py` | Add `scan_type`; deprecate `audit_depth` |
| `frontend/components/audit-depth-dialog.tsx` | Replace with Page / Tag / Deep Scan selector |
| **New** `backend/services/tag_scan_service.py` | Tag Scan — full-site audit via Launch/GTM public file fetch & parse |
| **New** `backend/services/journey_runner.py` | Deep Scan — key user journey scripts |
| **New** `backend/services/cdp_bfs_crawl_service.py` | Deep Scan — URL discovery via BFS |
| **New** `backend/services/cdp_browser_pool.py` | Shared Chromium via nodriver |
| **New** `backend/services/cdp_interaction_engine.py` | Forms, CTAs, scroll, beacons |
| **New** `backend/services/audit_aggregator.py` | Merge per-page results; call ExactValidation + completeness gate |
| **New** `backend/services/coverage_ledger.py` | Discovered vs attempted tracking; emit `coverage_summary` |
| **New** `backend/services/completeness_gate.py` | Scan-type pass criteria; set `completeness_status` |
| **Remove** | `playwright` from `requirements.txt` after Phase 4 sign-off |

---

## 9. Acceptance Criteria

### Performance (benchmark after each phase)

| Scan type | Current baseline | Phase 1 target | Phase 2 target |
|---|---|---|---|
| **Page Scan** (5 URLs) | ~5×61s ≈ 5+ min (est.) | ≤ 8 min | ≤ 5 min |
| **Tag Scan** | N/A (new) | ≤ 5 min | ≤ 3 min |
| **Deep Scan** (800 pages) | Hours / fails at 300s | N/A | ≤ 40 min |

### Functional (must not regress)

- [ ] **Page Scan:** all interactions on up to 5 selected URLs (100% ledger); `completeness_status = complete` only when ledger passes
- [ ] **Tag Scan:** full-site container rules, triggers, and page conditions parsed and compared to XDR spec; all spec items mapped or flagged missing
- [ ] **Deep Scan:** all discovered pages audited; all interactions + journeys captured; BFS frontier empty; ledger complete
- [ ] **`coverage_summary`** present in `evidence_summary` for all scan types
- [ ] **`completeness_status`** never `complete` when interactions or pages were skipped without reason
- [ ] Adobe beacons and dataLayer captured after interactions
- [ ] `ExactValidationService` results unchanged in format; wired into Page Scan + Deep Scan
- [ ] Presence audit scenario results compatible with existing DB schema
- [ ] WebSocket progress updates still work
- [ ] Same API endpoints — no breaking changes (additive fields only)

---

## 10. What NOT To Do

| Do not | Reason |
|---|---|
| Use httpx or sitemap as primary URL discovery | Misses JS-rendered, SPA, and deep-linked pages — incomplete for 500–800 page sites |
| Keep Playwright for interactions | Target is **CDP only** — single browser stack |
| Use entry-page-only link extraction | Misses entire site beyond first page (current `AsyncXrapper` bug) |
| Remove browser from form/CTA/beacon validation | Product mandate — runtime proof required via CDP |
| Sample pages on Deep Scan | All pages mandatory on Deep Scan — use **Page Scan** for targeted checks |
| Mark audit `complete` without ledger check | Hides missed pages/interactions — always run completeness gate |
| Ship ExactValidation on XRapper path only | Page Scan and Deep Scan need same XDR accuracy layer |
| Increase timeouts to “fix” slowness | Hides problems; increases cost |
| Skip Celery fan-out | Sequential 800 pages will never meet SLA |

---

## 11. Expected Results After Full Implementation

| Metric | Before | After (estimate) |
|---|---|---|
| **Page Scan** (5 URLs) | ~5+ min sequential | **≤ 5–8 min** |
| **Tag Scan** | Not available | **≤ 3–5 min** |
| **Deep Scan** (800 pages) | 4–8+ hours or Celery kill | **20–40 min** |
| Browser launches per 800 URLs | Up to 800 | ~40 (worker pool) |
| Scan type in UI/API | `audit_depth` buckets | **Page / Tag / Deep Scan** |
| Interaction coverage (Deep Scan) | Implicit | **800/800 pages, ledger per page, completeness_status** |
| Verification layer | Disconnected (XRapper vs presence audit) | **Unified ledger + gate per scan type** |
| Re-audit after tagging change | Full Deep Scan every time | **Tag Scan** for quick full-site config check; **Deep Scan** when runtime proof needed |
| Browser stack | Playwright + Chromium | **CDP (nodriver) + Chromium only** |

---

## 12. Questions / Escalation

- **How do we ensure nothing was missed?** **Coverage ledger** tracks discovered vs attempted (URLs, forms, CTAs, journeys). **Completeness gate** sets `completeness_status` before report. **ExactValidationService** compares runtime evidence vs XDR spec on Page Scan and Deep Scan. Tag Scan maps every XDR item to container rules or flags missing.  
- **When to use each scan type?** Same audit goal (validate tags vs spec). **Tag Scan** for a **quick full-site** check via public container files; **Page Scan** for runtime proof on specific pages; **Deep Scan** for **full-site runtime** proof with browser crawl.  
- **Why not httpx or sitemap for Deep Scan discovery?** Static HTTP misses JS-rendered links. CDP BFS crawl loads each page, extracts links after JS runs, follows until frontier empty.  
- **Tag Scan vs Deep Scan — both full site?** Yes. **Tag Scan** covers the full site by parsing the tag-manager container (minutes). **Deep Scan** covers the full site by crawling and testing every page in a browser (20–40 min).  
- **Does Tag Scan replace Deep Scan?** No — Tag Scan proves **configuration** for the whole site; Deep Scan proves **runtime behaviour** on every page.  
- **Can we drop Playwright entirely?** Yes — target state is CDP only. Phase 2 removes Playwright from Path 2/3; Phase 4 migrates Path 1.  
- **What replaces `audit_depth`?** `scan_type`: `page_scan`, `tag_scan`, `deep_scan`.  
- **Who owns benchmarks?** Phase 0 before merge; validate per scan type.

---

*Document version: 1.8 — Verification & completeness layer added (coverage ledger, completeness gate, coverage_summary schema).*
