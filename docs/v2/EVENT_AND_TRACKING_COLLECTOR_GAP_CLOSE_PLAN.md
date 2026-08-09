# Event Collector & Tracking Collector — Gap Close Plan

**Date:** 2026-08-07  
**Status:** Planning only (no code changes in this doc)  
**Scope:** Close Event Collector + Tracking Collector gaps for **Adobe Launch**, **AEP Web SDK**, and **GTM/GA4**, across the full **71-interaction** catalog.  
**Related:**
- Four-collector model: DOM · Event · Tracking · Network
- File change log: `docs/v2/COLLECTOR_IMPLEMENTATION_FILE_LOG.md`
- Soak / harden: `docs/v2/COLLECTOR_MATRIX_SOAK.md`
- `docs/v2/ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md` (ACDL observe-not-listen rule)
- `docs/v1/audit-results-71-interaction-types-implementation.md`
- `docs/domain/question-and-answer/discovered-not-audited-controls-qa.md`
- `backend/core/constants/audit_interaction_registry.json` (70 active keys + dormant `cta` = 71)

---

## 1. Direct answer

| Collector | Today | After this plan |
|-----------|-------|-----------------|
| **DOM** | Present (all 3 platforms) | Unchanged |
| **Event** | Partial (probe-driven only) | **Closed** — passive DOM event timeline inside each evidence window |
| **Tracking** | Partial (DL/`_satellite` yes; alloy API no; CDP push wrap no) | **Closed** — live push/call hooks on Playwright + CDP for all platform APIs |
| **Network** | Present (all 3 platforms) | Unchanged (correlation partner) |

We do **not** rewrite probes or replace Network as the primary beacon proof.  
We **add** two shared collectors that every interaction (all 71 × 3 platforms) can attach to the same evidence window.

---

## 2. What “gap” means (precise)

### 2.1 Event Collector gap

**Today:** Audits *drive* interactions (click / hover / scroll / form / observe) and then look for tracking. There is no durable timeline of native browser events that fired during that window.

**Missing:**
- Passive capture of `click`, `change`, `input`, `submit`, `scroll`, `pointerenter`/`mouseover`, `focus`, `blur`, `keydown`, `touch*` / gesture signals
- Correlation: **DOM event → Tracking API call → Network beacon** on one timeline
- Same Event Collector on **Playwright** and **CDP/nodriver** paths

**Explicitly out of scope (keep ACDL rule):**
- Do **not** register production `adobeDataLayer.addEventListener(...)` that could alter site/Launch behavior
- Observe via **our** capture hooks + DOM listeners that only write into `__xdrAudit*` buffers

### 2.2 Tracking Collector gap

**Today:**

| Signal | Playwright | CDP slice |
|--------|------------|-----------|
| `adobeDataLayer.push` | Wrapped (`data_layer_hook.py`) | Snapshot only — **no live push wrap** |
| `dataLayer.push` | Wrapped | Snapshot only |
| `digitalData.push` | Wrapped | Snapshot only |
| `_satellite.track` | Wrapped | Missing |
| `alloy("sendEvent"\|"configure"|…)` | **Not wrapped** (network-only) | **Not wrapped** |
| `gtag` / `dataLayer` GA4 events | Via `dataLayer` wrap | Snapshot only |

**Missing:**
1. CDP parity with Playwright push wrapping  
2. **Alloy API call-site log** (AEP) — wrap `window.alloy` / `__alloyNS` instances  
3. Unified Tracking Collector drain API used by probes + CDP runner for all 71 keys

---

## 3. Target architecture (all platforms)

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ DOM Collector (existing)                                                 │
│  discover controls → classify → interaction_filter_key (71 catalog)      │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────────┐
│ Evidence Window (per control action / multi-map fan-out)                 │
│                                                                          │
│  ┌─────────────────────┐  ┌──────────────────────┐  ┌─────────────────┐ │
│  │ Event Collector     │  │ Tracking Collector   │  │ Network         │ │
│  │ (NEW / complete)    │  │ (COMPLETE)           │  │ (existing)      │ │
│  │                     │  │                      │  │                 │ │
│  │ native DOM events   │  │ DL / satellite /     │  │ /b/ss /ee       │ │
│  │ during window       │  │ alloy / gtag pushes  │  │ /g/collect      │ │
│  └─────────┬───────────┘  └──────────┬───────────┘  └────────┬────────┘ │
│            └──────────────┬──────────┴───────────────────────┘          │
│                           ▼                                             │
│                 Correlate → PASS / FAIL / WARN + gap_code               │
└──────────────────────────────────────────────────────────────────────────┘
```

### Shared contracts (new modules — proposed names)

| Module | Responsibility |
|--------|----------------|
| `backend/core/audit/collectors/event_collector.py` | Install/drain DOM event buffer; map events → interaction families |
| `backend/core/audit/collectors/tracking_collector.py` | Unify DL + satellite + alloy + gtag drains |
| `backend/core/audit/collectors/evidence_correlate.py` | Join Event + Tracking + Network by time index |
| Init scripts | Extend `data_layer_hook.py` + CDP `install_hooks()`; add `event_hook.py` + `alloy_hook.py` |

Playwright and CDP both call the same drain/correlate helpers so verdicts stay platform-engine agnostic.

---

## 4. How we close Event Collector

### 4.1 Design

Install a **page-level capture listener** (capture phase) that records a compact event record into `window.__xdrAuditDomEvents[]` (capped, e.g. 2000 entries):

```js
{
  t: performance.now(),          // or Date.now()
  type: "click",                 // click | change | input | submit | scroll | ...
  tag: "BUTTON",
  id: "...",
  classes: "...",                // truncated
  text: "...",                   // truncated
  href: "...",
  selectorHint: "...",           // optional short path
  x: 0, y: 0,                    // for click/pointer
  scrollY: 0,                    // for scroll (throttled)
  targetAuditUid: "..."          // if DOM Collector stamped data-audit-uid
}
```

**Rules:**
- Listeners write **only** to our buffer (no site callbacks, no preventDefault)
- Throttle `scroll` / `pointermove` (e.g. 100–200 ms) to avoid noise
- Clear or mark a cursor index at evidence-window start (`startIndex`)
- Drain delta for `[startIndex, end)` after action settles
- Optional filter: keep events whose `targetAuditUid` matches the control being exercised (plus bubbled ancestors)

### 4.2 Install points

| Runtime | Install | Drain |
|---------|---------|-------|
| Playwright | `context.add_init_script(EVENT_COLLECTOR_HOOK)` + resync on navigation | After `capture_tracking_during` / probe settle |
| CDP / nodriver | `install_hooks()` alongside sendBeacon/fetch/history | After action + `AUDIT_CDP_BEACON_WAIT_SECONDS` |

### 4.3 Why this covers all 71 interactions

Every registry key is exercised by a probe/engine that already creates an evidence window. Event Collector attaches to **that same window**, so coverage is automatic for all keys — no per-key Event Collector rewrite.

What varies by category is **which event types we expect as “proof of exercise”**:

| Category | Keys (count) | Expected DOM events (proof of exercise) |
|----------|--------------|------------------------------------------|
| Page lifecycle | `page_load` (1) | `DOMContentLoaded` / `load` / visibility (optional); mostly Tracking+Network |
| Click | 8 registry + dormant `cta` (+ hero/popup in docs) | `click` (primary) |
| Hover | 5 | `pointerenter` / `mouseover` / `mouseenter` |
| Scroll | 6 | throttled `scroll` (window or container) |
| Input | 8 | `input` / `change` / `focus` / `blur` |
| Selection | 7 | `change` / `click` |
| Popup / overlay | 6 | `click` open/close; optional `keydown` (Escape) |
| Navigation | 6 | `click` (+ SPA `popstate` already hooked) |
| Gesture | 5 | `touchstart`/`touchend`/`pointerdown`/`pointerup`; Playwright gestures still drive |
| Media | 6 | `click` / media `play`/`pause` where available |
| Feedback | 6 | often **observe-only** — Event Collector may stay empty; Tracking+Network still apply |
| Authentication | 6 | `input` / `change` / `submit` / `click` |

**Gesture note:** CDP active slice still excludes `pinch_zoom`, `pull_to_refresh`, `long_press` (`ACTIVE_SLICE_EXCLUDED_KEYS`). Event Collector still installs; Playwright `gesture_probe` remains the exercise path for those three.

### 4.4 Correlation rule (Event ↔ Tracking ↔ Network)

For a discrete control interaction (click/hover/input/…):

1. **Exercise happened** if Event Collector saw the expected family event on the target (or ancestor) **or** probe reports action success (fallback when shadow/closed DOM blocks listeners)
2. **Tracking published** if Tracking Collector saw a matching push/call in the window
3. **Beacon fired** if Network Collector saw platform beacon in the window

Verdicts stay driven by existing comparator/blueprint logic; Event Collector adds:
- richer `ui_details` / miss reasons (`dom_event_missing`, `tracking_without_beacon`, …)
- debug timeline in details logs

---

## 5. How we close Tracking Collector

### 5.1 Platform API matrix (target = Present for all)

| API / signal | Launch | AEP | GTM |
|--------------|--------|-----|-----|
| `adobeDataLayer.push` | Primary | Secondary (if site uses ACDL beside alloy) | Optional |
| `dataLayer.push` | Optional | Optional | Primary |
| `digitalData.push` | Optional | Optional | Optional |
| `_satellite.track` | Primary companion | Companion (Launch host) | N/A |
| `alloy(command, options)` | N/A / rare | **Primary call-site** (NEW) | N/A |
| Network beacons | `/b/ss/` | `/ee/.../interact\|collect` | `/g/collect`, `/mp/collect` |

### 5.2 Alloy wrapper (AEP gap close)

Wrap every alloy instance name (`window.alloy` and each `__alloyNS` entry):

```js
// Conceptual — store into window.__xdrAuditAlloyCalls[]
alloy("sendEvent", { xdm, data, ... })
→ { t, command: "sendEvent", eventType, xdmSummary, dataSummary, rawTruncated }

alloy("configure", { ... })
→ { t, command: "configure", datastreamId / edgeConfigId }
```

**Rules:**
- Preserve original return values / Promises
- Cap buffer size
- Do **not** invent events; only record calls the site/Launch already make
- Network Collector remains authoritative for “beacon reached Edge”; alloy wrap proves **call site** even when body recovery is hard

### 5.3 CDP push-wrap parity (Launch + GTM + AEP ACDL)

Port the essential behavior of `AUDIT_DATA_LAYER_HOOK_SCRIPT` into CDP `install_hooks()`:
- wrap `.push` on known globals
- wrap `_satellite.track`
- keep existing sendBeacon/fetch hooks
- drain into the same Tracking Collector shape as Playwright

Aligns with `docs/v2/ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md` Phase 1 (`ACDL_PUSH_HOOK`).

### 5.4 Unified drain shape

```text
TrackingCapture = {
  pushes: [ { t, namespace, event, payloadSummary, source } ],  // adobeDataLayer | dataLayer | ...
  satelliteTracks: [ { t, name, dataSummary } ],
  alloyCalls: [ { t, command, eventType, xdmSummary } ],
  startIndex / started_at_ms
}
```

Engines (`launch` / `aep` / `gtm`) and CDP runner all consume this struct.

### 5.5 Per-platform “primary tracking proof” for interactions

| Platform | Primary Tracking Collector proof | Fallback |
|----------|----------------------------------|----------|
| **Launch** | `adobeDataLayer` event matching blueprint **or** `_satellite.track` | Network `/b/ss/` alone (today’s behavior) |
| **AEP** | `alloy("sendEvent")` with expected `xdm.eventType` / web.webinteraction | Network `/ee` XDM (today’s primary) |
| **GTM** | `dataLayer` event matching blueprint / GA4 event name | Network `/g/collect` |

Closing the gap means **both** call-site and network are available for scoring — not replacing network.

---

## 6. All 71 interactions × 3 platforms (how coverage works)

### 6.1 Catalog counts

| Source | Count | Notes |
|--------|-------|-------|
| Registry `filter_keys` | **70** | `audit_interaction_registry.json` |
| + dormant blueprint `cta` | **71** | Launch blueprints / docs “71 types” |
| GTM blueprints | 68 | typically omit `cta`, `hero_banner`, `popup` (verify at implement time) |
| AEP blueprints | ~67 | feedback gaps historically |
| CDP active slice | 67 | excludes 3 gestures |

**Coverage strategy:** collectors are **catalog-agnostic**. Any key that creates an evidence window gets Event + Tracking drains automatically. Blueprint/comparator still decide PASS/FAIL per platform.

### 6.2 Full key list (70 registry + `cta`)

**Click:** `button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `click_to_top`, `card_click`, `image_click`, (`cta` dormant), plus docs placements `hero_banner` / `popup` when present in blueprints  

**Hover:** `hover`, `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom`  

**Scroll:** `scroll`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll`  

**Input:** `text_input`, `search`, `form`, `checkbox_selection`, `radio_button_selection`, `date_picker`, `file_upload`, `otp_input`  

**Selection:** `dropdown`, `multi_select_dropdown`, `tabs`, `filters`, `sort_selection`, `category_selection`, `location`  

**Popup/overlay:** `popup`, `modal_interaction`, `alert_popup`, `tooltip`, `side_drawer`, `fullscreen_overlay`  

**Navigation:** `menu_navigation`, `hamburger_menu`, `breadcrumb_navigation`, `pagination`, `sidebar_navigation`, `anchor_link_navigation`  

**Gesture:** `swipe`, `drag_and_drop`, `pinch_zoom`, `pull_to_refresh`, `long_press`  

**Media:** `hero_banner`, `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction`  

**Feedback:** `loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs`  

**Auth:** `login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login`  

**Lifecycle:** `page_load`

*(Exact membership of `hero_banner`/`popup` vs click vs media follows registry taxonomy; collectors do not care.)*

### 6.3 Per-category expected signal matrix

Legend: **E** = Event Collector · **T** = Tracking Collector · **N** = Network Collector  
`●` expected primary · `○` optional / secondary · `–` usually N/A

| Category | E (DOM) | T Launch | T AEP | T GTM | N Launch | N AEP | N GTM |
|----------|---------|----------|-------|-------|----------|-------|-------|
| Page load | ○ | ● ACDL/`_satellite` | ● alloy sendEvent | ● dataLayer | ● `/b/ss/` | ● `/ee` | ● collect |
| Click | ● click | ● | ● alloy | ● | ● | ● | ● |
| Hover | ● pointer/mouse | ● | ● | ● | ● | ● | ● |
| Scroll | ● scroll | ● | ● | ● | ● | ● | ● |
| Input | ● input/change | ● | ● | ● | ● | ● | ● |
| Selection | ● change/click | ● | ● | ● | ● | ● | ● |
| Popup | ● click | ● | ● | ● | ● | ● | ● |
| Navigation | ● click | ● | ● | ● | ● | ● | ● |
| Gesture | ● touch/pointer | ● | ● | ● | ● | ● | ● |
| Media | ● click/media | ● | ● | ● | ● | ● | ● |
| Feedback | ○ observe | ○ | ○ | ○ | ○ | ○ | ○ |
| Auth | ● input/submit/click | ● | ● | ● | ● | ● | ● |

No per-key collector forks: category mapping lives in one table in `event_collector.py` (`EXPECTED_DOM_EVENTS_BY_CATEGORY`).

### 6.4 Multi-map controls

CDP multi-map (discover-all / execute-once) already fans out one evidence window to many `interaction_filter_key`s. Event + Tracking drains attach **once** to that window and fan out with the same beacons — same model as `discovered-not-audited-controls-qa.md`.

---

## 7. Implementation phases

### Phase 0 — Spec freeze (docs only) ✅ this document

- Agree observe-not-listen ACDL rule
- Agree alloy wrap is additive to network proof
- Agree catalog-agnostic collectors (71 automatic)

### Phase 1 — Tracking Collector completeness ✅ implemented 2026-08-07

1. **Alloy hook** (`alloy_hook.py`) + install in AEP Playwright path and CDP `install_hooks`
2. **CDP ACDL / dataLayer / `_satellite` push wrap** (parity with `data_layer_hook.py`)
3. Unified `TrackingCollector.drain(since=...)` used by `beacon_capture.py` and CDP runner
4. Tests: alloy sendEvent recorded; CDP push recorded; no double-count vs network

**Exit criteria:** AEP shows alloy call-site evidence in details logs; Launch/GTM CDP shows live pushes (not snapshot-only).

**Shipped:**
- `backend/core/audit/alloy_hook.py`
- `backend/core/audit/collectors/tracking_collector.py`
- Playwright install: `audit_browser.py` (`AUDIT_ALLOY_HOOK`, default ON)
- CDP install: `cdp_slice/runtime.install_hooks` + `drain_tracking_capture`
- Multi-map evidence: `runner._exercise_mapped_control_once` → `evidence_window.tracking`
- `CaptureResult.alloy_calls` / `tracking_capture` via `capture_tracking_during`
- Tests: `test_alloy_hook.py`, `test_tracking_collector.py`, `test_cdp_tracking_push_hook.py`

### Phase 2 — Event Collector ✅ implemented 2026-08-07

1. `event_hook.py` init script + CDP install
2. Wire into Playwright `capture_tracking_during` and CDP evidence window
3. Category → expected event map for all taxonomy categories
4. Miss reasons / details logging (`dom_event_missing`, `dom_event_unobservable`, mismatch)
5. Tests: click match; scroll category; feedback observe-only; CDP hook gate

**Exit criteria:** Every exercised interaction (non-feedback) can show a DOM event timeline entry or an explicit `dom_event_unobservable` limitation flag.

**Shipped:**
- `backend/core/audit/event_hook.py` → `__xdrAuditDomEvents`
- `backend/core/audit/collectors/event_collector.py` (`EXPECTED_DOM_EVENTS_BY_CATEGORY`)
- Playwright: `audit_browser.py` (`AUDIT_EVENT_COLLECTOR`, default ON)
- CDP: `runtime.install_hooks` + `drain_event_capture`; multi-map → `evidence_window.events`
- `CaptureResult.dom_events` / `event_capture`
- Tests: `test_event_collector.py`

### Phase 3 — Correlate + productize ✅ implemented 2026-08-07

1. `evidence_correlate.py` joins E+T+N
2. Enrich `ui_details` / soft `collector_gap_hints` without breaking existing PASS/FAIL
3. Details log sections: `EVENT_TIMELINE`, `TRACKING_CALLS`, `NETWORK_BEACONS`
4. Env flags already shipped: `AUDIT_EVENT_COLLECTOR`, `AUDIT_ALLOY_HOOK` (default ON)

**Shipped:**
- `backend/core/audit/collectors/evidence_correlate.py`
- `build_evidence_window` → `correlation`
- CDP `_build_scenario` → `collector_correlation` + ui_details suffix `collectors: E=… T=… N=…`
- `detection_logger` rollup emits E/T/N sections per interaction
- `CaptureResult.correlation` on Playwright capture windows
- Tests: `test_evidence_correlate.py`

### Phase 4 — Hardening across 71 × 3 ✅ implemented 2026-08-07

1. Matrix soak: offline **71 × 3** gate + live operator checklist
2. Confirm gesture exclusions still documented for CDP
3. Feedback keys: document observe-only Event behavior
4. Update Q&A + ACDL plan cross-links

**Shipped:**
- Offline soak: `backend/tests/test_collector_matrix_soak.py`
- Hardening doc: `docs/v2/COLLECTOR_MATRIX_SOAK.md`
- Gesture exclusions confirmed (`ACTIVE_SLICE_EXCLUDED_KEYS` → 67 CDP keys)
- Feedback observe-only documented + asserted
- Cross-links: Q&A, ACDL §3.3, CDP README

**Live soak:** operator checklist in `COLLECTOR_MATRIX_SOAK.md` §5 (one URL per platform; not required for CI).

---

## 8. File map (proposed)

| File | Action |
|------|--------|
| `backend/core/audit/collectors/__init__.py` | New package |
| `backend/core/audit/collectors/event_collector.py` | New |
| `backend/core/audit/collectors/tracking_collector.py` | New |
| `backend/core/audit/collectors/evidence_correlate.py` | New |
| `backend/core/audit/event_hook.py` | New init script |
| `backend/core/audit/alloy_hook.py` | New init script |
| `backend/core/audit/data_layer_hook.py` | Keep; optionally call shared builders |
| `backend/core/audit/cdp_slice/runtime.py` | Add Event + Tracking push/alloy hooks |
| `backend/core/interaction/probes/beacon_capture.py` | Drain Event + Tracking into CaptureResult |
| `backend/core/interaction/cdp/evidence_window.py` | Attach timelines |
| `backend/core/audit/engines/{launch,aep,gtm}.py` | Install hooks (GTM inherits Launch) |
| `backend/tests/test_event_collector_*.py` | New |
| `backend/tests/test_alloy_hook_*.py` | New |
| `backend/tests/test_cdp_tracking_push_hook.py` | New |

---

## 9. Acceptance criteria

| # | Criterion |
|---|-----------|
| A1 | Event Collector installed on Playwright and CDP for Launch, AEP, GTM |
| A2 | Tracking Collector records DL pushes on Playwright **and** CDP |
| A3 | Tracking Collector records `alloy(...)` calls on AEP (Playwright + CDP) |
| A4 | `_satellite.track` still captured on Launch (Playwright + CDP) |
| A5 | All 70 registry keys (+ `cta` if exercised) inherit collectors via evidence windows — no per-key collector code |
| A6 | Network collector behavior unchanged as beacon source of truth |
| A7 | No production ACDL `addEventListener` registered by audit |
| A8 | Details logs can show Event + Tracking + Network for a sample click on each platform |
| A9 | Existing interaction PASS/FAIL tests remain green; new unit tests cover hooks |

---

## 10. Non-goals

- Replacing Network Collector with Tracking-only verdicts
- Building a full HAR / DevTools performance timeline
- Per-site custom event schemas inside the Event Collector
- Forcing Event proof on observe-only feedback keys
- Implementing CDP exercise for `pinch_zoom` / `pull_to_refresh` / `long_press` in this plan

---

## 11. Decision summary (for approval)

| Decision | Choice |
|----------|--------|
| Event Collector style | Passive DOM capture buffer inside evidence windows |
| ACDL listeners | Observe pushes only — do not use site `addEventListener` |
| AEP primary call-site | Wrap `alloy` / `__alloyNS` |
| CDP Tracking | Push-wrap parity with Playwright |
| 71 interactions | Catalog-agnostic; category expected-event map only |
| Platforms | Same collectors; platform-specific primary T/N signals |
| Rollout | Phase 1 Tracking → Phase 2 Event → Phase 3 Correlate → Phase 4 Soak |

---

## 12. Status

Phases **0–4 complete** (2026-08-07).

| Phase | Status |
|-------|--------|
| 0 Spec | Done |
| 1 Tracking Collector | Done |
| 2 Event Collector | Done |
| 3 Correlate E+T+N | Done |
| 4 Soak / harden 71×3 | Done (offline CI + live checklist) |

Soak doc: [`COLLECTOR_MATRIX_SOAK.md`](./COLLECTOR_MATRIX_SOAK.md).  
Q&A: [`../domain/question-and-answer/event-tracking-collector-gaps-qa.md`](../domain/question-and-answer/event-tracking-collector-gaps-qa.md).  
ACDL observe rule: [`ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md`](./ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md) §3.3.
