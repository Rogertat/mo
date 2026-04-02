# Tealium & AEP Audit Checklist — Implementation Coverage

This document maps the Acclerator-XDR-Web-App codebase against the Tealium iQ, AEP Web SDK (Alloy), Edge Network, XDM, `utag_data`, and consent checklist items.  
**Legend:** **Yes** = explicitly implemented | **Partial** = related signal only | **No** = not found

Primary code references: `backend/services/quick_analytics_scan_service.py`, `backend/services/aep_websdk_audit_engine.py`, `backend/services/advanced_analytics_audit_engine.py`.

---

## Domain 1 — Tealium iQ Presence & Health

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | `utag.js` loads on every page | Partial | Audits run per URL or crawl scope; no dedicated “Tealium on all site pages” matrix. Tealium detected per session via `tealium_requests` / `hasUtag`. |
| 2 | `utag.js` in `<body>` (not footer) | No | No DOM/script placement analysis for load order vs `<head>`/footer. |
| 3 | Correct environment (prod vs dev/qa) | No | No Tealium account/env discriminator as a PASS/FAIL rule. |
| 4 | Account/profile extracted | Partial | Tealium URLs collected; no separate parsed account/profile fingerprint in API results. |
| 5 | `window.utag` exists after page load | Yes | `hasUtag: typeof window.utag !== 'undefined'` in quick analytics scan. |
| 6 | `utag_data` present before `utag.js` loads | No | No ordering check between `utag_data` and script init. |
| 7 | `utag.sync.js` present | Partial | Network regex matches `utag.sync.js`; no dedicated Target/flicker scenario. |
| 8 | Tag bundling vs individual `utag.N.js` | No | No bundling vs per-tag loader detection. |

---

## Domain 2 — AEP Web SDK (Alloy) Presence & Configuration

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | `alloy.js` loads on the page | Partial | Inferred via `window.alloy`, Launch, and `/interact` or `/ee`; not a dedicated script-URL audit. |
| 2 | `window.alloy` function exists | Yes | Evaluated in AEP Web SDK audit engine and quick scan. |
| 3 | `configure` called before `sendEvent` | No | No Alloy call-order instrumentation. |
| 4 | Datastream ID present and consistent | Partial | IDs extracted from URL/body; multiple datastreams → WARN. Cross-page consistency requires comparing multiple runs. |
| 5 | Org ID consistent | No | Org ID used in autotag/auth flows, not Web SDK payload drift checks. |
| 6 | Legacy library conflicts (AppMeasurement / VisitorAPI + Alloy) | No | Both stacks can be detected; no “dual library / migration gap” scenario. |
| 7 | SDK version in use | Partial | Quick scan exposes `sVersion` and Launch `buildInfo`; Alloy package version not surfaced the same way. |

---

## Domain 3 — Edge Network Call Structure & Cadence

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | At least one interact/collect on page load | Yes | `/interact` and `/ee` detection and scenarios (`has_interact_ee`, `aep_interact_ee`). |
| 2 | HTTP 200 response from Edge | Partial | Status ≥ 400 recorded in `failed_requests`; feeds tracking stability; not a standalone “must be 200” scenario. |
| 3 | No duplicate `sendEvent` on page load | Partial | Duplicate detection: same path + config + `eventType` within ~1 second. |
| 4 | `type` / `eventType` in payload | Partial | Used for page view and duplicate logic; not a universal “every event has eventType” gate. |
| 5 | Payload size approaching 64KB | No | No POST body size limit check. |
| 6 | CNAME vs direct `adobedc.net` | No | No first-party Edge host classification. |
| 7 | `kndctr` cookies set after first call | No | No cookie jar inspection for Edge identity cookies. |

---

## Domain 4 — XDM Payload Quality

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | `xdm.web.webPageDetails.name` populated | Partial | Advanced audit extracts `webPageDetails.name` for pagename evidence; scenario is generic PageName detection, not XDM-only AA mapping. |
| 2 | `xdm.web.webPageDetails.URL` matches actual URL | No | |
| 3 | `xdm.web.webReferrer.URL` present | No | |
| 4 | `eventType` set correctly | Partial | Page view checks `eventType` / pageViews; no broad miscategorization classifier. |
| 5 | `identityMap` on authenticated pages | No | |
| 6 | `_experience.analytics` vs `data.__adobe.analytics` consistency | No | |
| 7 | Null/undefined critical fields | No | |
| 8 | Consistent field naming | No | |
| 9 | PII in XDM fields | No | |

---

## Domain 5 — Tealium Data Layer (`utag_data`) Quality

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | `utag_data` exists and is non-empty | No | Only `window.utag` checked. |
| 2 | `page_type` present | No | |
| 3 | `tealium_event` on non-pageview calls | No | |
| 4 | `page_name` matches XDM `webPageDetails.name` | No | |
| 5 | Product variables on product/cart pages | No | |
| 6 | `utag_data` defined before `utag.js` | No | Same gap as Domain 1 #6. |

---

## Domain 6 — Consent & Privacy Signal Propagation

| # | Check | Status | Notes |
|---|--------|--------|--------|
| 1 | Consent API before or alongside first `sendEvent` | No | Automation may accept cookies to let tags fire; no timeline vs Alloy consent. |
| 2 | CMP loads before `utag.js` | No | |
| 3 | `kndctr` cookies not set before consent | No | |
| 4 | Legacy AMCV/demdex alongside `kndctr` cookies | No | |

---

## Key Implementation Locations

| Area | File |
|------|------|
| Tealium network + `window.utag` | `backend/services/quick_analytics_scan_service.py` |
| AEP: alloy, `/interact`/`/ee`, datastream ID, 4xx, duplicates, page view XDM | `backend/services/aep_websdk_audit_engine.py` |
| Web SDK pagename extraction + classic AA beacons | `backend/services/advanced_analytics_audit_engine.py` |

---

## Summary

The codebase implements a strong **AEP Web SDK + Edge presence** layer (Alloy, interact/ee, config ID, page-view-shaped XDM, duplicate sends, failed HTTP signals). It **partially** covers **Tealium** (network requests, `window.utag`, sync URL pattern). It does **not** implement most **deep hygiene** items: Tealium DOM/env/data-layer rules, **configure/sendEvent order**, **org ID / CNAME / payload size / kndctr / identityMap / referrer / PII**, **explicit dual-library warnings**, or **consent ordering vs tags/ECID**.

*Generated from repository review; update this file when new audit scenarios are added.*
