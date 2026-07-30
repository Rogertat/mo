# Interaction Categories 5–8 — Technical Guide (Batch 1)

**Version:** 1.0.0  
**Date:** 2026-07-01  
**Audience:** Backend, frontend, and QA engineers  
**Companion:** [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) (categories 1–4) · [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md)

**Scope of this document.** This is **Batch 1** of the technical breakdown for interaction categories **5–12** that exist in `backend/data/audit_interaction_registry.json` but are not covered in the categories 1–4 guide. This batch covers:

| # | Category | Subtype keys | Engine gate(s) |
|---|----------|--------------|----------------|
| 5 | Input Interactions | `text_input`, `search`, `form`, `checkbox_selection`, `radio_button_selection`, `date_picker`, `file_upload`, `otp_input` | `form_tracking`, `internal_search`, `planned` |
| 6 | Selection Interactions | `dropdown`, `multi_select_dropdown`, `tabs`, `filters`, `sort_selection`, `category_selection`, `location` | `dropdown_probe`, `location_probe`, `planned` |
| 7 | Popup & Overlay Interactions | `popup`, `modal_interaction`, `alert_popup`, `tooltip`, `side_drawer`, `fullscreen_overlay` | `cta_tracking` (popup), `planned` (rest) |
| 8 | Navigation Interactions | `menu_navigation`, `hamburger_menu`, `breadcrumb_navigation`, `pagination`, `sidebar_navigation`, `anchor_link_navigation` | `planned` (all) |

Batch 2 covers **Gesture (8), Media (9), Feedback (10), Authentication (11)** and is in [interaction-categories-9-to-12/](./interaction-categories-9-to-12/).

---

## 1. Purpose and scope of batch 1

This guide documents **how the system discovers, classifies, and audits** interactions in taxonomy categories 5–8 with emphasis on the **crawling logic**:

- **Category-level crawl** — the orchestration that decides whether a category runs at all for a given audit session, and how it is scheduled relative to other categories inside the per-URL diagnosis pipeline.
- **Sub-category-level crawl** — the per-subtype DOM walk, interaction simulation, and beacon capture inside each category.
- **Technical implementation** — module layout, function signatures, scope gating, and Playwright usage for the live engines.

> The same convention used in the categories 1–4 guide applies: a subtype is **Live** if its registry `engine_gate` is not `"planned"` AND a corresponding probe or engine module is wired in `audit_interaction_scope.py`. Subtypes marked **`engine_gate: "planned"`** appear in the registry, capability flags, and frontend taxonomy admin, but no probe or engine runs them today (the row emits no `scenario_results`).

---

## 2. Architecture overview (categories 5–8)

Categories 5–8 re-use the same **three-stage architecture** as categories 1–4 (URL crawl → per-URL diagnosis → prescriptive compare) and the same **five-plane model** (Configuration → Discovery → Prescription → Diagnosis → Remediation). The new element is that several subtypes run inside the **probe batch** (`interaction_probes/runner.py`) rather than as their own dedicated browser engine.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  STAGE 1: URL CRAWL → urls_to_process[]                                │
│  Stage 2: PER-URL DIAGNOSIS in Playwright                               │
│       ├─ page_load (infrastructure_audit)           ← always            │
│       ├─ interaction discovery (if discovery_mode ≠ off)               │
│       ├─ CTA engine (heavy path: button, text_link, hero, popup, …)     │
│       ├─ form_tracking engine (engine_gate: form_tracking)             │
│       ├─ scroll_depth analyzer (engine_gate: scroll_depth)             │
│       └─ interaction_probes/runner.run_interaction_probes()            │
│            ├─ hover_probe                          (engine_gate: hover)│
│            ├─ phone_whatsapp_probe                 (cta_tracking)      │
│            ├─ dropdown_probe                       (engine_gate)       │
│            ├─ location_probe                       (engine_gate)       │
│            ├─ image_click_probe                    (engine_gate)       │
│            ├─ click_to_top_probe                   (engine_gate)       │
│            └─ internal_search_probe                (engine_gate: search)│
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Where each batch-1 category runs

| Category | Path | Entry point | Profile |
|----------|------|-------------|---------|
| Input — `search` | Probe runner | `interaction_probes/internal_search_probe.py` → `run_internal_search_probe()` | `medium` |
| Input — `form` | Dedicated engine | `form_tracking_engine.py` | `medium` |
| Input — rest (`text_input`, `checkbox_selection`, `radio_button_selection`, `date_picker`, `file_upload`, `otp_input`) | Planned — no probe | n/a | `planned` |
| Selection — `dropdown` | Probe runner | `interaction_probes/dropdown_probe.py` → `run_dropdown_probe()` | `light` |
| Selection — `location` | Probe runner | `interaction_probes/location_probe.py` → `run_location_probe()` | `light` |
| Selection — rest | Planned | n/a | `planned` |
| Popup & Overlay — `popup` | CTA engine (heavy) | `cta_tracking_engine.py` → `check_popup_exists()`, popup detection inside CTA sweep | `heavy` |
| Popup & Overlay — rest | Planned | n/a | `planned` |
| Navigation — all subtypes | Planned | n/a | `planned` |

---

## 3. Category-level crawl logic (categories 5–8)

The category-level crawl answers **"does this category run for this audit session?"** It is composed of two layers:

1. **Capability layer** — which subtype keys the **platform** supports (`audit_diagnosis_capabilities.py`).
2. **Scope layer** — which subtype keys the user **selected** in the scope picker, mapped to engine gates (`audit_interaction_scope.py`).

Both layers consult the **same source of truth**: `audit_interaction_registry.json` loaded via `audit_interaction_filter_service.py`.

### 3.1 Category-level execution flow

```mermaid
flowchart TD
    REQ([Audit request:<br/>interaction_scope, audit_type, discovery_mode]) --> CAP{audit_diagnosis_capabilities.get_diagnosis_capabilities}
    CAP -->|supported keys| VAL{validate_interaction_scope_for_audit_type}
    VAL -->|unknown or unsupported keys| ERR([ValueError])
    VAL -->|valid| RUN{InteractionScopeRunner}
    RUN --> CAT5{taxonomy_category_key = input?}
    RUN --> CAT6{... selection?}
    RUN --> CAT7{... popup_overlay?}
    RUN --> CAT8{... navigation?}
    CAT5 -- yes --> FORM{form key in scope?}
    FORM -- yes --> FORM_ENG[form_tracking_engine.run_form_tracking]
    FORM -- no --> SEARCH{search key in scope?}
    SEARCH -- yes --> SRP[internal_search_probe.run_internal_search_probe]
    CAT6 -- yes --> DROP{dropdown key in scope?}
    DROP -- yes --> DRP[dropdown_probe.run_dropdown_probe]
    DROP -- no --> LOC{location key in scope?}
    LOC -- yes --> LP[location_probe.run_location_probe]
    CAT7 -- popup key in scope --> CTAE[cta_tracking_engine heavy sweep, popup branch]
    CAT8 -- all planned --> SKIP([No engine runs for category 8])
    FORM_ENG --> OUT([scenario_results])
    SRP --> OUT
    DRP --> OUT
    LP --> OUT
    CTAE --> OUT
```

### 3.2 Capability layer logic (category-level filter)

`audit_diagnosis_capabilities.py` loads `AuditInteractionFilterService` (from `audit_interaction_filter_service.py`), reads each subtype row in the registry, and **drops any row whose `engine_gate` is `"planned"`** for the platform-specific diagnostic capability response. Capability answers two questions:

- Which subtype keys are platform-supported? (filters out `"planned"` rows)
- Which engine gates appear for the remaining keys?

If a category has **only planned rows** (e.g., **Navigation** today), the capability response emits no gate for that category and the runner never schedules it — the entire category is skipped at the category-level crawl even when interaction_scope is empty.

Pseudocode (from `audit_diagnosis_capabilities.py`):

```python
keys = [k for k in registry.filter_keys if k.engine_gate != "planned"]
gates = {k.engine_gate for k in keys}
return {"supported_interaction_keys": [k.key for k in keys],
        "engine_gates": sorted(gates)}
```

### 3.3 Scope layer logic (category-level filter)

`InteractionScopeRunner` (`audit_interaction_scope.py`) converts the user-selected `interaction_scope: List[str]` (subtype keys) into a set of engine gates:

```python
def engine_gates_for_scope(interaction_scope, session=None):
    if interaction_scope is None:
        return None          # means "no scope restriction"
    if len(interaction_scope) == 0:
        return set()         # user asked to run no interaction engines
    key_to_gate = _filter_key_to_gate(session)   # subtype → gate lookup
    gates = set()
    for key in interaction_scope:
        gate = key_to_gate.get(key)
        if gate:
            gates.add(gate)
    return gates
```

The category-level crawl is therefore a **two-step gate**: (a) capability says "these keys are runnable at all", then (b) scope says "among runnable keys, the user selected this subset".

Each category exposes a helper (e.g. `form_tracking_enabled(runner)`, `internal_search_enabled(runner)`) that consults scope + capability and records `ran_engines` / `skipped_engines` for audit telemetry.

### 3.4 Category-level scheduling inside per-URL pipeline

`comprehensive_audit_service.py` → per-URL handler executes in the following order, gated by helpers in `audit_interaction_scope.py`:

```text
1. page_load                   (always — GATE_INFRASTRUCTURE)
2. discovery_mode inventory    (if not off)
3. cta_tracking heavy sweep    (GATE_CTA_TRACKING, full_cta_tracking_enabled)
4. form_tracking engine        (GATE_FORM_TRACKING,    form_tracking_enabled)
5. scroll_depth analyzer       (GATE_SCROLL_DEPTH,     scroll_depth_enabled)
6. interaction_probes/runner   (interaction_probes_enabled)
       - hover_probe, phone_whatsapp_probe, dropdown_probe,
         location_probe, image_click_probe, click_to_top_probe
7. internal_search_probe       (GATE_INTERNAL_SEARCH, internal_search_enabled)
       — same probe runner call path; gated separately
8. validate, score, prescriptive compare
9. emit scenario_results for this URL
```

So category-5 (`search`, `form`) and category-6 (`dropdown`, `location`) probes are **scheduled as part of the probe batch** rather than as their own top-level engine. The CTA engine (category 7 in this batch — `popup`) runs **before** the probe batch because it owns its own dedicated Playwright workers per session.

---

## 4. Sub-category-level crawl logic

Sub-category-level crawling is per-subtype. Each live subtype has a probe (or engine) that performs:

1. **DOM walk** — resolve the locator candidates for this subtype using selectors and discovery inventory.
2. **Interaction simulation** — execute the user action (`type → Enter`, `click → select option`, etc.) inside the live Playwright `page`.
3. **Beacon capture** — listen for HTTP responses during the action window (`/b/ss/`, `/g/collect`, `/interact`, `/ee`).
4. **Comparator** — in prescriptive mode, generate the expected contract from blueprint + element_metadata and compare.

The following sections explain each batch-1 category in this format.

---

## 5. Category 5 — Input Interactions

### 5.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Execution profile | Status |
|-------------|-------|-------------|--------------------|--------|
| `text_input` | Text input | `planned` | `planned` | **Planned** |
| `search` | Search input | `internal_search` | `medium` | **Live** |
| `form` | Form input | `form_tracking` | `medium` | **Live** |
| `checkbox_selection` | Checkbox selection | `planned` | `planned` | **Planned** |
| `radio_button_selection` | Radio button selection | `planned` | `planned` | **Planned** |
| `date_picker` | Date picker | `planned` | `planned` | **Planned** |
| `file_upload` | File upload | `planned` | `planned` | **Planned** |
| `otp_input` | OTP input | `planned` | `planned` | **Planned** |

### 5.2 Category-level crawl logic (input)

Live subtypes in this category rely on **two distinct execution paths**:

```text
form    ─→ form_tracking_engine (own engine, weight: medium)
search  ─→ internal_search_probe  (within probe batch)
planned ─→ no crawl; capabilities endpoint marks them as unsupported
```

Helpers in `audit_interaction_scope.py`:

- `form_tracking_enabled(runner, audit_logger, session=None)` — uses `_scope_keys_for_gate(GATE_FORM_TRACKING)`; if any of those keys appear in `interaction_scope`, the engine runs.
- `internal_search_enabled(runner, audit_logger, session=None)` — same pattern for the `internal_search` gate.

When the user picks no interaction_scope at all, both `form` and `search` run by default (capabilities + scope returning True for unscoped run).

### 5.3 Sub-category-level crawl: `search`

**File:** `backend/services/interaction_probes/internal_search_probe.py`  
**Entry:** `run_internal_search_probe(page, *, audit_logger=None, audit_type=None, ga4_hits=None, ga4_hits_before=0, prescriptive_mode=False, platform="adobe_launch", session=None, interaction_inventory=None)`

**Sub-category-level crawl flow:**

```mermaid
flowchart TD
    INV{interaction_inventory available?}
    INV -- yes --> SFILT[filter_inventory_for_search]
    INV -- no --> SLOC[Search selector sweep]
    SFILT --> RES[resolve_locator_from_discovery per item]
    SLOC --> SLOC1[input type=search]
    SLOC --> SLOC2[placeholder*='search' i]
    SLOC --> SLOC3[name*='search' i]
    SLOC --> SLOC4[id*='search' i]
    SLOC --> SLOC5[role='search' input]
    RES --> VIS[is_visible + scroll_into_view]
    SLOC1 --> VIS
    SLOC2 --> VIS
    SLOC3 --> VIS
    SLOC4 --> VIS
    SLOC5 --> VIS
    VIS --> ACT[click → fill 'test' → press Enter → wait 2s]
    ACT --> CAP{audit_type}
    CAP -- gtm --> GGA[count GA4 hits where eventName or params contain 'search']
    CAP -- aep_websdk --> AEP[count /ee or /interact payloads where xdm.eventType or siteSearch or q= in URL]
    CAP -- other --> BLT[count_tracking_during window]
    GGA --> EVID[evidence_lines]
    AEP --> EVID
    BLT --> EVID
    EVID --> PRES{prescriptive_mode?}
    PRES -- yes --> EVAL[evaluate_probe_interaction → generate_contract + comparator]
    PRES -- no --> SCN[build_probe_scenario PASS/FAIL]
```

**Key implementation details:**

- **Discovery interaction (preferred path):** When `interaction_inventory` is provided, the probe filters inventory for items whose `interaction_filter_key` is `search` or whose element has `tag=input` and `subtype=search` / selector contains "search" (`inventory_utils.filter_inventory_for_search`). For each match it calls `resolve_locator_from_discovery(page, item)` which prefers the saved `selector`, falling back to `a[href=…]`.
- **DOM fallback path:** `SEARCH_SELECTORS` list (5 selectors) iterated via `page.locator(sel).first` + `is_visible(timeout=500)`.
- **Action:** `try_internal_search_on_locator()` performs scroll → click → fill("test") → wait 300 ms → press Enter → wait 2 s. Returns bool for whether the action was attempted.
- **Beacon classification (GTM):** `ga4_hit_looks_like_search()` matches `eventName` containing "search" OR any param key matching `*search*`, `*search_term`, `*keyword` AND a value containing "search". Counted via `count_search_ga4_hits(ga4_hits, after_index=ga4_hits_before)`.
- **Beacon classification (AEP):** `aep_payload_looks_like_search()` inspects `events[].xdm.eventType` for "search", or `xdm.siteSearch`, or `xdm.web.webInteraction.name/url` containing "search" or `q=` / `query=`. The probe attaches a temporary `page.on("response", on_response)` listener that POSTs to `/ee`, `/interact`, etc.; body is JSON-decoded and reduced.
- **Beacon classification (Adobe Launch):** Generic `count_tracking_during(page, action)` over the action window.
- **Fallback evidence:** When no candidate is visible, `_has_visible_search_control()` still returns True if at least one selector exists in the DOM, so the probe emits evidence without forcing a search interaction.

**Prescriptive path:** `evaluate_probe_interaction(page, _search, scenario_id="internal_search_tracking", interaction_filter_key="search", control_label="Site search", …)` → contract generator (`tracking_contract_generator`) → comparator (`tracking_contract_comparator`).

**Playwright role:** Search needs a rendered DOM (autocomplete UIs and React search bars are JS-built). The probe relies on the shared audit `page` from `advanced_analytics_audit_engine`. It does **not** spawn its own browser.

### 5.4 Sub-category-level crawl: `form`

**File:** `backend/services/form_tracking_engine.py`  
**Gate:** `form_tracking` (`GATE_FORM_TRACKING` in scope)  
**Helper:** `form_tracking_enabled(runner, audit_logger, session=None)`

**Sub-category-level crawl flow:**

```mermaid
flowchart LR
    A[Run after CTA sweep] --> B[Wait for page stable + consent dismissed]
    B --> C[Identify forms via form_collector candidates]
    C --> D[For each form, identify fields by type/name/id]
    D --> E[Compute field_count + has_password + form_id]
    E --> F[Simulate form submit OR fill minimum + blur + submit]
    F --> G[Capture /b/ss/ beacons, dataLayer.push, GTM dataLayer events]
    G --> H[Compare to blueprint form_tracking_* rows]
    H --> I[Emit scenarios with interaction_filter_key = form]
```

**Implementation details (from `form_tracking_engine.py`):**

- Discovery: `interaction_discovery/collectors/form_collector.py` → enumerates visible `<form>` elements (`MAX_FORMS = 5`), evaluates each via `form.evaluate()` to extract `tag='form'`, `text=name||id`, `selector='form#id'` (or `form[name="…"]`), `form_index`, `field_count` (counts `<input>|<select>|<textarea>` inside), `action`.
- The candidate emits `interaction_kind="form"` in `element_metadata`, which the **`scenario_filter_key_prefix`** rule in the registry (line 1091–1098 of `audit_interaction_registry.json`) maps **`form_tracking_*` scenario IDs → `form` subtype key**.
- Audit execution distinguishes fields: visible / required / password / email / tel / number, sets tracking expectations per field type. Failure modes: missing field, no validation event, missing submit beacon, missing success state.
- Scenarios produced per form: `form_tracking_field_validation` and friends (the prefix is the contract template suffix).
- Forms that resolve to `login` / `signup` shapes are not double-counted as `form`; auth flows fall under category 11 when its probes ship.

> Forms that match **auth-shape** (username + password field) are currently still audited as `form` — they will be re-mapped to `authentication` category once the planned probes land.

### 5.5 Planned input subtypes

| Subtype key | Detection idea (future) | Audit idea |
|-------------|--------------------------|------------|
| `text_input` | `input[type=text]`, `textarea` not classified as `form` or `search` | Type sample chars + blur + capture change/blur events |
| `checkbox_selection` | `input[type=checkbox]`, `[role="checkbox"]` | Toggle on/off + capture event |
| `radio_button_selection` | `input[type=radio]`, `[role="radio"]` | Click alternate option + capture change |
| `date_picker` | `input[type=date]`, `.datepicker`, custom calendar | Open + select date + capture event |
| `file_upload` | `input[type=file]` | Set file (mock) + capture change |
| `otp_input` | One-time-password `<input>` patterns (6 separate fields, single masked field) | Fill sample chars + capture verification event |

Each would live in a new module under `interaction_probes/` and follow the same `evaluate_probe_interaction()` contract (see §13 of the categories 1–4 guide).

---

## 6. Category 6 — Selection Interactions

### 6.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `dropdown` | Dropdown menus | `dropdown_probe` | `light` | **Live** |
| `multi_select_dropdown` | Multi-select dropdown | `planned` | `planned` | **Planned** |
| `tabs` | Tabs | `planned` | `planned` | **Planned** |
| `filters` | Filters | `planned` | `planned` | **Planned** |
| `sort_selection` | Sort selection | `planned` | `planned` | **Planned** |
| `category_selection` | Category selection | `planned` | `planned` | **Planned** |
| `location` | Location selection | `location_probe` | `light` | **Live** |

### 6.2 Category-level crawl logic (selection)

```text
dropdown  ─→ dropdown_probe (light, opportunistic)
location  ─→ location_probe (light, project config driven)
others    ─→ planned — no category-level engine
```

The selection category is unique in that **two probes are project-config driven**: location uses `probe_config_for_project(project_config) → cfg["location_controls"]` to know which selectors to audit.

`audit_interaction_scope.py` exposes:

- `gate_enabled(runner, GATE_DROPDOWN_PROBE, audit_logger)` — used inside `runner.run_interaction_probes()`.
- `gate_enabled(runner, GATE_LOCATION_PROBE, audit_logger)` — same.

Both are `_PROBE_ENGINE_GATES` entries, so `interaction_probes_enabled()` returns True when the user picks either key in `interaction_scope`.

### 6.3 Sub-category-level crawl: `dropdown`

**File:** `backend/services/interaction_probes/dropdown_probe.py`  
**Constants:** `MAX_DROPDOWN_PROBES = 4`  
**Selector:** `[aria-expanded], [aria-haspopup='true'], [aria-haspopup='menu'], select, [role='combobox'], [role='menu'], [role='listbox']`

**Sub-category-level crawl flow:**

```mermaid
flowchart LR
    A[Locator over DROPDOWN_SELECTOR] --> B{Count visible}
    B --> C[For index 0..total-1, take locator.nth index]
    C --> D{is_visible?}
    D -- no --> skip
    D -- yes --> E[Read tag, inner_text, aria-label, aria-expanded]
    E --> F[Build _interact closure]
    F --> G{tag == 'select'?}
    G -- yes --> H[select_option with second option's value, fallback click]
    G -- no --> I[click timeout=3000]
    H --> J[evaluate_probe_interaction scenario_id='dropdown_menu_tracking']
    I --> J
    J --> K[tested++; stop when tested == MAX]
    K --> L([emit dropdown_menu_tracking scenarios])
```

**Key implementation details:**

- `locator = page.locator(DROPDOWN_SELECTOR)` — single locator group; no discovery inventory gating (selection probes are direct DOM walks on the live page).
- `evaluate(... )` is used to read `tagName`, `inner_text`, `aria-label`.
- `_interact` is a closure capturing `target` and `target_tag` so the comparator sees the exact element used.
- For native `<select>`, the probe selects option #1 (`options.nth(1)`); for custom widgets (`role='combobox'`, `aria-haspopup`) a click triggers the menu — beacon detection picks up either event style.
- Discovery note: a future enhancement is to reuse discovery inventory (`interaction_kind=dropdown` candidates) to avoid the broad selector sweep, but selection probes are designed as **opportunistic DOM sweeps** so they work even when discovery is off.
- The dispatch is in `interaction_probes/runner.py` → `_dropdown_task()`; it runs in parallel with `_phone_whatsapp_task()` via `asyncio.gather(...)` because both are read/query paths against the same DOM.

### 6.4 Sub-category-level crawl: `location`

**File:** `backend/services/interaction_probes/location_probe.py`  
**Constants:** `MAX_LOCATION_PROBES = 3`  
**Config:** `probe_config_for_project(project_config)["location_controls"]` — a list of `{selector, label}` entries.

**Sub-category-level crawl flow:**

```mermaid
flowchart LR
    A[probe_config_for_project] --> B[location_controls: List of selector+label pairs]
    B --> C[For each control entry]
    C --> D[locator = page.locator selector]
    D --> E{Count visible items}
    E --> F[For each item, click]
    F --> G[evaluate_probe_interaction scenario_id='location_interaction_tracking']
    G --> H[tested++; stop when tested == MAX_LOCATION_PROBES]
    H --> I([location scenarios])
```

**Implementation details:**

- Unlike dropdown, location is **configuration-driven**: the project defines which selectors are "location pickers" (ZIP code input, store locator autocomplete, "find nearest" button). This avoids clicking country/language selectors that look the same.
- Each config entry produces up to `MAX_LOCATION_PROBES` scenarios (one per visible match). Labels come from config so evidence strings are stable.
- The probe is **light** (`execution_profile: light`) and runs after the parallel probe group completes, gated by `GATE_LOCATION_PROBE`.

### 6.5 Planned selection subtypes

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `multi_select_dropdown` | `aria-multiselectable=true`, multi-select libraries (e.g., react-select with checkmarks) | Select 2 items + capture event |
| `tabs` | `[role=tab]`, `.tab`, `[aria-selected]` | Click tab + capture event + verify panel content |
| `filters` | Filter facets, `aria-pressed`, price range sliders | Apply filter + capture event |
| `sort_selection` | `select[aria-label*='sort' i]`, sort links | Change sort + capture event |
| `category_selection` | Category pills, breadcrumb-like nav | Click category + capture event |

All planned subtypes would share the **`interaction_probes.evaluate_probe_interaction()` contract** and be scheduled by `interaction_probes/runner.py`.

---

## 7. Category 7 — Popup & Overlay Interactions

### 7.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `popup` | Pop up interaction | `cta_tracking` | `heavy` | **Live** |
| `modal_interaction` | Modal interaction | `planned` | `planned` | **Planned** |
| `alert_popup` | Alert popup | `planned` | `planned` | **Planned** |
| `tooltip` | Tooltip | `planned` | `planned` | **Planned** |
| `side_drawer` | Side drawer | `planned` | `planned` | **Planned** |
| `fullscreen_overlay` | Full-screen overlay | `planned` | `planned` | **Planned** |

### 7.2 Category-level crawl logic (popup & overlay)

**Only `popup` is wired to an engine today** — the heavy CTA sweep inside `cta_tracking_engine.py`. The category-level crawl for `popup` is therefore the **same** as the click category's CTA sweep (see §6 of the categories 1–4 guide). `engine_gate = cta_tracking` means `full_cta_tracking_enabled(runner)` is the gate.

The `interaction_kind_filter_key` mapping (registry lines 1235–1241) routes the resolved filter key `popup` to scenario IDs that include `*_popup_tracking` patterns (already present in the form-tracking list of mapping patterns).

When the user scopes to `popup`, the CTA engine's heavy sweep is required — there is no separate lightweight probe for popups today.

### 7.3 Sub-category-level crawl: `popup` (heavy CTA path)

**File:** `backend/services/cta_tracking_engine.py`  
**Internal helper:** `check_popup_exists(page)` at line 336, `escape_popup(page)` at line 458, `handle_cookie_popup(...)` around line 238.

**Sub-category-level crawl flow inside the heavy sweep:**

```mermaid
flowchart TD
    A[Worker iterates CTA candidates] --> B[Pre-click: check_popup_exists]
    B -- yes --> C{Dismiss cookie banner via selectors}
    C --> D[Click CTA]
    D --> E{Wait for beacon or new page}
    E -- popup detected during click --> F[popup_selectors list]
    F --> G[For each selector, try popup_button.click]
    G --> H[escape_popup fallback]
    H --> I[Wait for networkidle]
    E -- no popup --> J[Resolve filter_key]
    J --> K{Mapping kind}
    K -- interaction_kind popup --> POP[interaction_filter_key = popup]
    K -- default --> BTN[button_click / cta]
    POP --> L[Build WorkerResult(popup_detected=True/False)]
    BTN --> L
    L --> M([Emit WorkerResult.popup_events aggregated later])
```

**Detection logic (`check_popup_exists` and popup selectors):**

- Selector list inside the engine: `.popup:not([style*="display: none"])`, `.modal:not([style*="display: none"])`, `[role="dialog"]`, `[aria-modal="true"]`, common class names like `popup`, `modal`, `dialog`.
- `popup_selectors` (line 904) for buttons to click after a popup is detected: `.popup-cta, .modal-cta, [class*=popup] button, [class*=modal] button`.
- `escape_popup()` (line 458) tries **non-destructive** dismissal (Esc key, `aria-label="Close"`, close buttons) before falling back to JS removal at line 435.

**Why `popup` lives in CTA engine rather than a probe:**

- A popup CTA often opens a **new tab** (worker closes it via `_close_popup_tabs` at line 1198) or **new page** (popup context).
- The CTA engine already loads a separate worker per session with up to 2 workers × 4 iterations, handling the heavy traffic of clicking many CTAs.
- The `popup_events` counter is aggregated across all worker results at line 1121.

### 7.4 Planned popup & overlay subtypes

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `modal_interaction` | `[role=dialog]`, `.modal-open body`, `aria-modal=true` not triggered by CTA | Detect on its own; click inside + verify focus trap + close + beacon |
| `alert_popup` | Native `window.alert/confirm/prompt` overridden; `role=alertdialog` | Detect + click confirm/cancel + beacon |
| `tooltip` | `[role=tooltip]`, `[data-tooltip]`, `.tooltip` (non-hover) | Show via JS event dispatch + capture show/hide |
| `side_drawer` | Drawer slide patterns, `[aria-expanded=true]` on menu icon | Open/close + capture event |
| `fullscreen_overlay` | 100vh/vw overlay, `.overlay`, modal with `position:fixed; inset:0` | Dismiss + capture event |

These all share a planned gate (`engine_gate: planned`) and **no engine runs** until probes ship. Capability endpoints mark them unsupported today.

---

## 8. Category 8 — Navigation Interactions

### 8.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `menu_navigation` | Menu navigation | `planned` | `planned` | **Planned** |
| `hamburger_menu` | Hamburger menu | `planned` | `planned` | **Planned** |
| `breadcrumb_navigation` | Breadcrumb navigation | `planned` | `planned` | **Planned** |
| `pagination` | Pagination | `planned` | `planned` | **Planned** |
| `sidebar_navigation` | Sidebar navigation | `planned` | `planned` | **Planned** |
| `anchor_link_navigation` | Anchor link navigation | `planned` | `planned` | **Planned** |

### 8.2 Category-level crawl logic (navigation)

**All subtypes in this category are planned.** The category-level crawl returns immediately:

```text
User picks any "navigation_*" key in scope
  → interaction_scope contains keys like "menu_navigation", "hamburger_menu", …
  → InteractionScopeRunner.engine_gates_for_scope()
       → key_to_gate.get("hamburger_menu") = "planned" → not added (falsy gate)
       → engine_gates_for_scope returns set() or omits "planned"
  → capability layer's get_diagnosis_capabilities drops all "planned" rows
  → No engine runs
```

So at the **category level**, Navigation is a **no-op today** — selecting any navigation subtype in the scope picker produces no scenarios, no engine logs, and no heal issues. Frontend users see the keys in the taxonomy admin (`audit-interaction-filters-settings.tsx`, `add-interaction-filter-dialog.tsx`) but a `interaction_filter_key=hamburger_menu` row will never appear in `scenario_results` until a probe is shipped.

### 8.3 Recommended future sub-category-level crawl patterns

Although no probe runs today, the planned design pattern is consistent with light probes (`dropdown_probe`, `location_probe`):

```mermaid
flowchart LR
    A[Find selector pattern] --> B[Click or scroll into view]
    B --> C[Verify resulting URL or DOM transition]
    C --> D[Capture beacons during transition]
    D --> E[evaluate_probe_interaction → contract compare]
```

Pattern per subtype:

| Subtype | Selector hint | Action |
|---------|---------------|--------|
| `menu_navigation` | `nav`, `[role=navigation]`, top-level menu list | Click top-level link, verify URL change + beacon |
| `hamburger_menu` | `[aria-label*='menu' i]`, `.hamburger`, `button[aria-expanded]` mobile pattern | Click, verify menu expands, click menu item, verify URL change |
| `breadcrumb_navigation` | `[aria-label='breadcrumb']`, `.breadcrumb`, `ol.breadcrumb` | Click ancestor segment + verify URL |
| `pagination` | `a[aria-label*='next']`, `[role='navigation'][aria-label*='pagin']`, `.page-link`, `button[aria-label='Next']` | Click next/prev + verify URL change + beacon |
| `sidebar_navigation` | `aside a`, `[role=complementary] a`, `.sidebar-nav` | Click sidebar link + verify URL change |
| `anchor_link_navigation` | `a[href^='#']` (excluding `#!`, `#/`) not yet classified as `click_to_top` | Click anchor + verify scroll position + beacon |

Each would be a new module under `interaction_probes/` registered into `interaction_probes/runner.py` and gated by a new `GATE_*` constant in `audit_interaction_scope.py`.

---

## 9. Scope gating summary (batch 1)

| Engine gate | Subtype keys | Live helper in `audit_interaction_scope.py` |
|-------------|--------------|---------------------------------------------|
| `infrastructure_audit` | `page_load` | `infrastructure_enabled` |
| `cta_tracking` (light) | `click_phone`, `click_whatsapp`, `popup` (light/dismiss) | direct `gate_enabled(GATE_CTA_TRACKING)` |
| `cta_tracking` (heavy) | `button_click`, `text_link`, `logo_home`, `cta`, `card_click`, `popup`, `hero_banner` | `full_cta_tracking_enabled` |
| `form_tracking` | `form` | `form_tracking_enabled` |
| `internal_search` | `search` | `internal_search_enabled` |
| `dropdown_probe` | `dropdown` | `gate_enabled(GATE_DROPDOWN_PROBE)` |
| `location_probe` | `location` | `gate_enabled(GATE_LOCATION_PROBE)` |
| `image_click_probe` | `image_click` | `gate_enabled(GATE_IMAGE_CLICK_PROBE)` |
| `click_to_top_probe` | `click_to_top` | `gate_enabled(GATE_CLICK_TO_TOP_PROBE)` |
| `hover_probe` | `hover`, `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom` | `hover_probe_enabled`, `scoped_hover_subtype_keys` |

When a scope list contains a planned key (e.g. `hamburger_menu`), the gate lookup returns falsy (`"planned"` is filtered out by `_filter_key_to_gate` because it skips rows with empty/falsy `engine_gate`). The runner therefore executes the same number of stages as without the planned key.

---

## 10. Technical implementation details (batch 1)

### 10.1 Module layout

```text
backend/services/
├── audit_interaction_registry.json     # source of truth for batch-1 rows
├── audit_interaction_filter_service.py # loads registry rows; resolve_filter_key
├── audit_interaction_filter_mappings.py# priority-ordered mapping kinds
├── audit_interaction_scope.py          # gate constants + scope helpers (batch 1 & 2)
├── audit_diagnosis_capabilities.py     # filters out planned rows for the platform
├── interaction_discovery/
│   ├── collectors/
│   │   ├── form_collector.py           # form candidates (input)
│   │   └── search_collector.py         # search candidates (input)
│   └── … (also hover_subtype, etc.)
├── interaction_probes/
│   ├── internal_search_probe.py        # input — search
│   ├── dropdown_probe.py               # selection — dropdown
│   ├── location_probe.py               # selection — location
│   ├── runner.py                       # orchestrates probe batch
│   └── inventory_utils.py              # shared inventory filter helpers
├── form_tracking_engine.py             # input — form
└── cta_tracking_engine.py              # click/CTA + popup (heavy)
```

### 10.2 Capability → scope → engine wiring

```python
# comprehensive_audit_service.py (pseudocode)
runner = InteractionScopeRunner(interaction_scope=request.interaction_scope, session=db)
caps = get_diagnosis_capabilities(request.audit_type, session=db)
# caps.supported_interaction_keys filters out engine_gate="planned"

validate_interaction_scope_for_audit_type(runner.interaction_scope, request.audit_type, session=db)

await advanced_analytics_audit_engine.run_per_url(
    page,
    scope_runner=runner,
    discovery_mode=request.discovery_mode,
    interaction_inventory=discovered_interactions,
    audit_type=request.audit_type,
)
```

```python
# advanced_analytics_audit_engine.py (key gates)
if form_tracking_enabled(runner, audit_logger, db):
    await run_form_tracking(page, …)

if scroll_depth_enabled(runner, audit_logger, db):
    await run_scroll_depth_analysis(url, …)   # dedicated browser

scenarios = await run_interaction_probes(
    page,
    scope_runner=runner,
    interaction_inventory=discovered_interactions,
    discovery_mode=discovery_mode,
    audit_type=audit_type,
    include_hover=should_run_generic_hover(runner),
    project_config=project_config,
    session=db,
)
# internal_search_probe is invoked inside run_interaction_probes() in addition to
# the dedicated internal_search_enabled() check before the call.
```

```python
# interaction_probes/runner.py (batch-1 highlights)
run_dropdown  = gate_enabled(scope_runner, GATE_DROPDOWN_PROBE, audit_logger)
run_location  = gate_enabled(scope_runner, GATE_LOCATION_PROBE, audit_logger)
# dropdown runs concurrently with phone_whatsapp_task via asyncio.gather
# location runs after the parallel batch
```

### 10.3 How sub-category crawls interact with discovery inventory

The probe batch consumes `interaction_inventory: Optional[List[DiscoveredInteraction]]`:

- `search` probe prefers inventory-first via `filter_inventory_for_search` + `resolve_locator_from_discovery`, then falls back to the broad `SEARCH_SELECTORS` sweep.
- `dropdown` and `location` probes are **opportunistic** — they currently do not consume inventory; they walk the live DOM using stable selectors because selection widgets vary widely across vendors.
- Form audit consumes form candidates indirectly via the `interaction_discovery/collectors/form_collector.py` form candidates during the discovery stage, then `form_tracking_engine` enumerates forms again at audit time.

### 10.4 Failure modes and observability

Each probe logs via `audit_logger`:

- `log_probe_crawl(...)` (`interaction_crawl_logging.py`) emits a `probe_batch_plan` event with inventory count, dropdown/location/click-to-top/image-click enabled flags — useful for diagnosing why a probe category produced zero scenarios.
- Probe exceptions convert into a `build_probe_failure_scenario(...)` row so the audit **never silently fails** at this layer — operators see a scenario with `status=FAIL` and reason set.

### 10.5 Prescriptive mode integration (batch 1)

All live probes in batch 1 follow the same prescriptive contract path:

```text
collect evidence → evaluate_probe_interaction(
    page,
    action,
    scenario_id, scenario_title, interaction_filter_key,
    element, control_label,
    prescriptive_mode=True, platform, session
)
  → tracking_contract_generator.generate_contract(...)
  → tracking_contract_comparator.compare(expected, observed)
  → emit scenario with gap_code (missing_tracking, wrong_event, etc.)
```

`evaluate_probe_interaction()` lives in `backend/services/interaction_probes/prescriptive_probe.py`.

---

## 11. API surface for batch-1 categories

| Endpoint | Purpose | Effect for batch 1 |
|----------|---------|--------------------|
| `GET /api/audit/interaction-filters` | Returns taxonomy groups + filter keys + mappings | Includes categories 5–8 with planned rows present but flagged |
| `GET /api/audit/diagnosis-capabilities` | Per-platform supported subtypes | Drops batch-1 planned rows from supported list |
| `POST /api/audit/...` | Start audit with `interaction_scope`, `discovery_mode`, `audit_depth` | Gates batch-1 engines per scope |
| `GET /api/audit/{session}/discovered-interactions` | DOM inventory | Includes form and search candidates; dropdown/location discovery is opportunistic (probe-time only) |
| `POST /api/tracking/contracts/preview` | Preview contract for an element + subtype | Generates contracts for any live batch-1 subtype; planned subtypes return `no_blueprint` |

---

## 12. Implementation status (batch 1)

### Category 5 — Input

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `text_input` | Planned | Planned | Planned |
| `search` | Live (`search_collector.py`) | Live (`internal_search_probe.py`) | Live |
| `form` | Live (`form_collector.py`) | Live (`form_tracking_engine.py`) | Live |
| `checkbox_selection` | Planned | Planned | Planned |
| `radio_button_selection` | Planned | Planned | Planned |
| `date_picker` | Planned | Planned | Planned |
| `file_upload` | Planned | Planned | Planned |
| `otp_input` | Planned | Planned | Planned |

### Category 6 — Selection

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `dropdown` | Probe-time | Live (`dropdown_probe.py`) | Live |
| `multi_select_dropdown` | Planned | Planned | Planned |
| `tabs` | Planned | Planned | Planned |
| `filters` | Planned | Planned | Planned |
| `sort_selection` | Planned | Planned | Planned |
| `category_selection` | Planned | Planned | Planned |
| `location` | Probe-time (config) | Live (`location_probe.py`) | Live |

### Category 7 — Popup & Overlay

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `popup` | Live (CTA engine placement-aware) | Live (within CTA heavy sweep) | Live |
| `modal_interaction` | Planned | Planned | Planned |
| `alert_popup` | Planned | Planned | Planned |
| `tooltip` | Planned | Planned | Planned |
| `side_drawer` | Planned | Planned | Planned |
| `fullscreen_overlay` | Planned | Planned | Planned |

### Category 8 — Navigation

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `menu_navigation` | Planned | Planned | Planned |
| `hamburger_menu` | Planned | Planned | Planned |
| `breadcrumb_navigation` | Planned | Planned | Planned |
| `pagination` | Planned | Planned | Planned |
| `sidebar_navigation` | Planned | Planned | Planned |
| `anchor_link_navigation` | Planned | Planned | Planned |

> **Implementation guide for planned rows:** [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md).

---

## 13. Performance & scalability notes (batch 1)

| Concern today | Target |
|---------------|--------|
| `search_probe` re-runs `resolve_locator_from_discovery` for each inventory item | Cache resolved locators per page |
| `form_tracking_engine` re-evaluates forms on every URL | Pre-warm via discovery cache |
| `dropdown_probe` broad selector sweep | Use discovery inventory when available |
| `popup` resolution lives inside the heavy CTA worker, slowing CTA sweep | Dedicated popup probe that consumes inventory |
| `location_probe` enumerates project_config selectors sequentially | Add parallel branch in `_dropdown_task` pattern |

See top-5 priorities in [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md).

---

## 14. Related documentation

| Document | Content |
|----------|---------|
| [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) | Categories 1–4 (companion to this document) |
| [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) | Backend program logic |
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy, engine gates, scaling |
| [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md) | Wave plan for planned subtypes (incl. batch 1) |
| [interaction-categories-9-to-12/](./interaction-categories-9-to-12/) | **Batch 2** — Gesture / Media / Feedback / Authentication |
