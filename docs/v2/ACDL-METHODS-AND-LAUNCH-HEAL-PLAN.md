# ACDL Methods & Adobe Launch Heal — Implementation Plan

Adobe-only plan comparing **current Launch Auto Heal code** with an **ACDL-first** approach, mapped to Adobe Client Data Layer (ACDL) browser APIs and existing backend modules.

Related POC: `backend/scripts/poc_xerabank_cdp_launch_heal.py`  
Example site: `https://xerabank.xerago.com/about.html`

---

## 1. Goals

| Goal | Description |
|------|-------------|
| **G1** | Document what each ACDL method does on the live site |
| **G2** | Map each method to **current** audit/heal code |
| **G3** | Define **ACDL-first** collection and heal planning |
| **G4** | Phased implementation plan (no Reactor rewrite) |

---

## 2. ACDL browser API reference

`window.adobeDataLayer` (Adobe Client Data Layer v2.x, e.g. `version = "2.0.2"`).

| Method / property | What it does on site | What it proves |
|-------------------|----------------------|----------------|
| **`push(obj)`** | Appends an event object to the array | Site publishes events (`pageView`, `clickInteraction`, …) |
| **`getState()`** | Returns merged current state (page + last events) | Snapshot of what ACDL “knows” without re-clicking |
| **`addEventListener(type, fn)`** | Callback when an event is pushed | Same as Launch listen — event-driven |
| **`removeEventListener(type, fn)`** | Unsubscribe | Cleanup only |
| **`version`** | ACDL library version string | Library present; not analytics health |

### Xerabank observed events (console)

| `event` | Payload root | Example |
|---------|--------------|---------|
| `pageLoad` | `pageInfo` | Page finished loading |
| `pageView` | `pageInfo` | Page view published |
| `formLoad` | `form` | Form appeared |
| `scrollInteraction` | `scroll` | Scroll milestones (many) |
| `clickInteraction` | `click` | `{ label, subtype, placement, regionPath }` |

**Critical shape:** clicks use root **`click`**, not `clickInteraction`:

```javascript
{
  event: "clickInteraction",
  click: {
    label: "Card click",
    subtype: "Card click",
    placement: "Leadership",
    regionPath: "/about.html"
  }
}
```

---

## 3. ACDL method → current code mapping

### 3.1 `push()` — primary signal today (partial)

| Layer | Module | How `push` is used |
|-------|--------|-------------------|
| **Audit hook (Playwright)** | `core/audit/data_layer_hook.py` | Wraps `adobeDataLayer.push` (and `dataLayer`, `digitalData`); stores `__healProofPushes` / `__healProofCaptureEntries` |
| **CDP / nodriver slice** | `core/audit/cdp_slice/runtime.py` | **Beacon-first** (`sendBeacon` / `fetch` hooks + CDP network). Does **not** yet wrap ACDL `push` in `install_hooks()` |
| **CDP runner verdict** | `core/audit/cdp_slice/runner.py` | PASS/FAIL mainly from `/b/ss/` (or AEP Edge) in bucket after action |
| **Observed → contract** | `core/contract/goal_generator_from_observed.py` | Builds Define Goals metrics from captured pushes on heal rows |
| **Trigger decision** | `core/heal/launch/core/trigger_mode.py` | `_site_push_matches_contract_event()` → **listen** if push matches `datalayer_event_name` |
| **Inject (last resort)** | `core/heal/launch/core/launch_rule_scope.py` → `build_heal_click_push_source()` | Core Click custom code calls `adobeDataLayer.push(...)` |
| **Push JS builders** | `core/contract/data_layer_globals.py` | `inject_push_js()`, `window_push_statement()` |

**Current gap:** CDP crawl can see site pushes indirectly (via contract enrichment / probes), but **CDP `install_hooks` does not hook ACDL `push` yet** — only network beacons.

---

### 3.2 `getState()` — not used today

| Today | ACDL-first plan |
|-------|-----------------|
| Not called in CDP slice or heal POC | Snapshot after load + after each interaction |
| Inventory built from push deltas only | Inventory = `getState()` + array walk + push hook |

**Proposed collector (new):**

```javascript
(() => {
  const adl = window.adobeDataLayer;
  if (!adl || typeof adl.getState !== "function") return null;
  return {
    version: adl.version,
    state: adl.getState(),
    arrayLength: Array.isArray(adl) ? adl.length : 0,
    events: Array.isArray(adl)
      ? adl.filter(e => e && e.event).map(e => e.event)
      : []
  };
})()
```

---

### 3.3 `addEventListener()` — Launch uses; audit does not

| Who | Usage |
|-----|--------|
| **Adobe Launch** | Data Layer extension listens to ACDL events → rules fire |
| **Your audit** | Does not register site listeners (avoids side effects) |
| **ACDL-first heal** | **Mirror** Launch: plan rules on same `eventKey` + optional subtype condition |

Audit should **observe** pushes (hook / array), not add production listeners.

**Related (four-collector audit):** Event Collector uses passive DOM listeners only; Tracking Collector wraps `adobeDataLayer.push` / `_satellite.track` / `alloy(...)` — it still does **not** call `adobeDataLayer.addEventListener`. See [`EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md`](./EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md) and [`COLLECTOR_MATRIX_SOAK.md`](./COLLECTOR_MATRIX_SOAK.md).

---

### 3.4 `version` — diagnostic only

| Module | Usage |
|--------|--------|
| Manual / console | Confirms ACDL v2.x |
| **Planned** | Store on crawl row: `acdl_version: "2.0.2"` |

---

## 4. Current Launch heal flow (code)

```text
Audit / CDP row (FAIL/WARN)
  → heal_row: gap_code + expected_contract + element_metadata
  → Define Goals match + provenance_validation
  → duplicate_risk_preflight
  → decide_trigger_mode:
        listen  if site push matches contract event
        inject  if missing_tracking + approvals + safe selector
        blocked otherwise
  → build_adobe_deploy_plan
  → rule_components (Data Layer Push OR Core Click + push)
  → Set Variables → Send Beacon → Clear Variables
  → publish library
  → runtime proof (/b/ss/ + DL + correlation)
```

### Key modules

| Step | File |
|------|------|
| Trigger mode | `core/heal/launch/core/trigger_mode.py` |
| Selector / inject push | `core/heal/launch/core/launch_rule_scope.py` |
| Contract → goals | `core/heal/launch/core/contract_bridge.py` |
| Deploy plan | `core/heal/launch/core/deploy_plan.py` |
| Launch components | `core/platform/launch/rule_components.py` |
| CDP input | `core/audit/cdp_slice/runner.py` |
| Proof | `core/heal/launch/core/runtime_proof.py` |

### What current code optimizes for

- **Per-row gap** (`missing_tracking`, `missing_datalayer`, `exit_link`)
- **Per-element selector** for inject
- **Listen as side effect** when that row already captured a matching push

---

## 5. ACDL-first flow (target)

```text
Page load
  → hook adobeDataLayer.push + snapshot getState() + walk array
  → build ACDL catalog:
        events: pageView, clickInteraction, scrollInteraction, …
        subtypes: Card click, Button click, …
        paths: click.label, click.subtype, pageInfo, scroll, …
  → interact (click / scroll / form)
  → capture new pushes (delta)
  → for each catalog entry + Define Goals:
        if event observed → LISTEN rule (never inject duplicate push)
        if event missing after interaction → INJECT (if selector safe)
  → publish + proof (/b/ss/)
```

### What ACDL-first optimizes for

- **Site-published event catalog** as source of truth
- **Listen by default** for every observed `event` + subtype
- **Inject only** when ACDL never receives the expected event after a real interaction
- **Separate health:** DL healthy ≠ Analytics healthy

---

## 6. Method-by-method comparison

| ACDL API | Current heal code | ACDL-first plan |
|----------|-------------------|-----------------|
| **`push()`** | Hooked in Playwright audit; inject generates push; listen reacts if row saw push | **Always hook in CDP**; build catalog from all pushes; primary input for listen rules |
| **`getState()`** | Not used | Snapshot at load + post-interaction; seed catalog without clicking everything |
| **`addEventListener()`** | Not used in audit | Not used in audit; **heal plans same event keys** Launch would listen to |
| **`removeEventListener()`** | N/A | N/A |
| **`version`** | Not stored | Store on crawl metadata |
| **Array walk** | Manual console only | Automated: enumerate `adobeDataLayer[i].event` + payload roots |
| **`/b/ss/`** | Primary CDP PASS/FAIL | Still required for **healed**; ACDL alone is insufficient |

---

## 7. Xerabank example (both models)

### Observed

- ACDL: `pageView`, `clickInteraction`, `scrollInteraction`, …
- Click: `{ event: "clickInteraction", click: { label, subtype, placement } }`
- With rules disabled: **DL yes**, **`/b/ss/` no**

### Current code behavior

| Row | Decision | Why |
|-----|----------|-----|
| `page_load` | Often blocked / FAIL | Beacon FAIL; CDP skips Technical Fix contract for page_load |
| `button_click` | **listen** | Row saw `clickInteraction` push → `site_observed_push` |

### ACDL-first behavior

| Catalog entry | Decision | Launch rule |
|---------------|----------|-------------|
| `pageView` | listen | Data Layer `pageView` → page Send Beacon |
| `clickInteraction` + subtype `Card click` | listen | DL event + condition on `click.subtype` → `lnk_o` |
| `clickInteraction` + subtype `Button click` | listen | Separate scoped rule or shared rule + condition |
| `scrollInteraction` | listen | DL scroll → `pe=o` |
| Missing event after click | inject | Only if no push in catalog after interaction |

---

## 8. Implementation phases

### Phase 0 — Document & POC (done)

- [x] Xerabank CDP → heal POC CLI
- [x] Explained JSON reports under `backend/scripts/output/`
- [x] Comparison docs

### Phase 1 — ACDL collection in CDP slice

**Goal:** CDP crawl captures ACDL as reliably as beacons.

| Task | Module | Detail |
|------|--------|--------|
| 1.1 | `cdp_slice/runtime.py` | Add `ACDL_PUSH_HOOK` (reuse pattern from `data_layer_hook.py`) to `install_hooks()` |
| 1.2 | `cdp_slice/runtime.py` | Add `snapshot_acdl_inventory(tab)` using `getState()` + array walk |
| 1.3 | `cdp_slice/runner.py` | Attach `observed_contract.datalayer_pushes` from hook on every scenario |
| 1.4 | `cdp_slice/runner.py` | Split verdict: `dl_status` vs `beacon_status` (FAIL DL / FAIL AA / both) |
| 1.5 | Tests | Xerabank fixture: `clickInteraction` in pushes, zero `/b/ss/` when rules off |

**Acceptance:** CDP row for button shows `datalayer_events: ["clickInteraction"]` without relying on Playwright-only hook.

---

### Phase 2 — ACDL catalog builder

**Goal:** Normalize site events before heal planning.

| Task | Module | Detail |
|------|--------|--------|
| 2.1 | **New** `core/audit/acdl/catalog.py` | `build_acdl_catalog(pushes, state)` → `{ events, subtypes, paths, samples }` |
| 2.2 | `goal_generator_from_observed.py` | Prefer catalog paths (`click.label`) over blueprint-only roots |
| 2.3 | `contract_bridge.py` | Stamp `expected_contract` from catalog + observed push |
| 2.4 | Heal row | Add `acdl_catalog` summary on `heal_context` |

**Acceptance:** Catalog lists `clickInteraction` with subtypes `Card click`, `Button click` from Xerabank crawl.

---

### Phase 3 — Listen-first heal planner

**Goal:** Plan listen rules from catalog before considering inject.

| Task | Module | Detail |
|------|--------|--------|
| 3.1 | `trigger_mode.py` | If event in catalog → listen (even if row gap is `missing_tracking`) |
| 3.2 | `launch_rule_scope.py` | Conditions on `click.subtype` / `click.placement` from catalog |
| 3.3 | `deploy_plan.py` | One listen metric per catalog entry (scoped by subtype) |
| 3.4 | `duplicate_preflight.py` | Skip inject preflight when catalog proves site push |
| 3.5 | Inject fallback | Only when catalog + interaction probe show **no** matching push |

**Acceptance:** Xerabank button heal plans **listen** on `clickInteraction` without requiring inject selector.

---

### Phase 4 — Page load & goals

| Task | Detail |
|------|--------|
| 4.1 | Page View Define Goals from catalog `pageView` / `pageLoad` |
| 4.2 | Attach expected_contract for `page_load` CDP rows (today skipped) |
| 4.3 | Listen pageload rule when ACDL has `pageView` but no `/b/ss/` |

**Acceptance:** `page_load` FAIL (no beacon) → healable listen rule when `pageView` in catalog.

---

### Phase 5 — Proof & product UI

| Task | Detail |
|------|--------|
| 5.1 | Proof: PASS only when `/b/ss/` fires after listen deploy |
| 5.2 | UI: show **DL healthy / AA missing** vs **both missing** |
| 5.3 | Defer proof until library published (existing deferred proof) |

---

## 9. Decision matrix (after Phase 3)

| ACDL catalog | `/b/ss/` after action | Heal mode | Launch action |
|--------------|----------------------|-----------|---------------|
| Event present | No | **listen** | DL rule → Set Variables → Send Beacon |
| Event present | Yes | none / tune | Optional duplicate preflight |
| Event absent | No | **inject** (if selector OK) | Core Click → push → beacon |
| Event absent | Yes | investigate | Wrong event name or wrong platform |
| Catalog empty | No | blocked | No ACDL on site |

---

## 10. What stays the same

Both current and ACDL-first heal use the same **Adobe Launch delivery chain**:

```text
Data Layer event
  → Launch rule (listen or inject)
  → Set Variables
  → Send Beacon
  → /b/ss/
```

Unchanged modules:

- `rule_components.py` — component payloads
- `runtime_proof.py` — proof logic
- Reactor publish / manifest / rollback
- Define Goals still required for event names and eVar/prop mappings

---

## 11. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Duplicate pushes if inject + listen | Catalog forces listen when event exists; inject blocked (`site_observed_injection_conflict`) |
| Wrong payload root (`click` vs `clickInteraction`) | Catalog stores actual paths; goals from observed |
| CDP stamp selectors | Listen path avoids Core Click; inject still blocked for `data-cdp-audit-btn` |
| DL PASS treated as healed | Proof remains `/b/ss/`-based only |
| Too many scroll events | Subtype / milestone conditions on listen rules |

---

## 12. Success criteria

| # | Criterion |
|---|-----------|
| 1 | CDP crawl captures full ACDL event list without manual console |
| 2 | Heal plans listen rules for observed `clickInteraction` / `pageView` when beacons absent |
| 3 | Inject rate drops vs current (only true ACDL gaps) |
| 4 | Xerabank: button listen rule → published → `/b/ss/` proof PASS |
| 5 | Page load healable when `pageView` in catalog + Page View goal defined |

---

## 13. Quick reference — files to touch

| Phase | Files |
|-------|-------|
| 1 | `core/audit/cdp_slice/runtime.py`, `runner.py` |
| 2 | `core/audit/acdl/catalog.py` (new), `goal_generator_from_observed.py` |
| 3 | `trigger_mode.py`, `launch_rule_scope.py`, `deploy_plan.py` |
| 4 | `cdp_slice/runner.py` (`_NO_TECHNICAL_FIX_KEYS`), Define Goals UI |
| 5 | `runtime_proof.py`, frontend heal status |

---

## 14. Summary

| | **Current Launch heal** | **ACDL-first plan** |
|--|-------------------------|---------------------|
| **Driver** | Audit gap + selector + contract | ACDL catalog (`push` + `getState`) |
| **`push()`** | Partial (Playwright hook; CDP beacon-only) | First-class in CDP |
| **`getState()`** | Unused | Inventory snapshots |
| **Default mode** | Inject when missing tracking | Listen when event in catalog |
| **Success** | `/b/ss/` proof | Same |

ACDL methods tell you **what the site publishes**. Launch heal closes the gap to **what Analytics receives**. This plan makes collection and planning ACDL-first while keeping the existing Launch deploy and proof stack.
