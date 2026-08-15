# Adobe Launch — Element Capture & Heal Addressing Implementation

**Version:** 1.0.0  
**Date:** 2026-07-15  
**Audience:** Backend engineers (primary), QA, product  
**Platform:** `adobe_launch` only (GTM/AEP referenced only where behavior already differs)  
**Related:**  
[Interaction-Auto-Heal-Dynamic-Fix-Guide.md](./Interaction-Auto-Heal-Dynamic-Fix-Guide.md) ·  
[Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) ·  
[Unclassified-And-Click-Key-Fix-Guide.md](./Unclassified-And-Click-Key-Fix-Guide.md) ·  
`backend/core/interaction/element_selector.py` ·  
`backend/core/heal/launch/core/launch_rule_scope.py` ·  
`backend/core/heal/launch/core/contract_bridge.py`

---

## 1. Purpose

This document defines **what DOM/page/property facts Adobe Launch audit must collect**, **why each fact exists**, and **how to implement capture end-to-end** so Auto-Heal can:

1. Classify the interaction (`interaction_filter_key`).
2. Decide beacon / trigger intent (`element_context` → Send Beacon link type).
3. Scope a Launch Core Click (or family) rule to the correct DOM address (`elementSelector`).
4. Avoid duplicate rules / missing extensions at deploy time (property inventory).
5. Prove the fix against the same element (runtime proof).

It is **not** a redesign of discovery classification or Define Goals contracts. It is the **addressing and evidence layer** those systems consume.

---

## 2. Problem statement (why this exists)

Adobe Launch Auto-Heal deploys Reactor rules that fire on browser events. For click-like heals, the Core Click event can take an **`elementSelector`**. Without a durable selector captured from the **same live element the audit clicked**, heal either:

- deploys a **global** click rule (too broad — fires on every matching click), or  
- cannot re-find the control during runtime proof (false FAIL after deploy).

Today the product already has:

| Asset | Status |
|-------|--------|
| Discovery snapshots (`tag`, `text`, crude `selector`, `class`, `href`, …) | Production — collector-dependent, often non-unique |
| `build_element_selector()` uniqueness ladder | Production — **wired on AEP CTA path only** |
| Heal consumer `resolve_element_selector_for_heal()` | Production — reads `element.selector` or family patterns |
| Reactor property APIs (rules, DEs, extensions) | Production — configure / heal deploy, **not** audit element rows |

**Gap:** Launch CTA (and form / search / dropdown / hover) do **not** consistently persist the live unique selector + supporting element fields that heal and proof need.

---

## 3. Requirements catalog

Two collection planes must stay separated.

### 3.1 Plane A — Per-interaction DOM capture (audit-time)

Captured on the Playwright page while discovering / probing. Stored on inventory + scenario as `element` / `element_metadata` / `element_context`.

| Group | Field | Required? | Why Launch needs it |
|-------|--------|-----------|---------------------|
| **Page** | `page_url` / `source_url` | **Yes** | Proof session URL; row identity |
| | `page_path` | Recommended | Path conditions; reporting |
| | `page_title` | Recommended | Human evidence; optional page-load conditions |
| **Element** | `tag` / `tag_name` | **Yes** (DOM-scoped) | Beacon type: `<a href>` → link vs button/`o` |
| | `id` | Recommended | Prefer `#id` selectors; debug |
| | `class` | Recommended | Classification + class-based fallback selectors |
| | `data_attrs` (map of `data-*`) | Recommended | Prefer `data-adobe-id` / `data-analytics-id` / `data-track` / `data-tracking` (then `data-testid`) |
| | `text` / `control_label` | **Yes** | Link name, UI label, proof match |
| | `href` | **Yes** when `<a>` | Family heal (`tel:`, WhatsApp); beacon link URL |
| | `aria_label` | Optional | Selector ladder + accessibility labels |
| | `placement_id` | Recommended | Subtype routing (hero/header/footer/card) |
| | `section_heading` | Recommended | UI evidence; disambiguation |
| **Selector** | `selector` | **Yes** (DOM-scoped) | Launch `elementSelector` |
| | `selector_source` | **Yes** when selector set | `id\|data\|href\|aria\|class\|position` — stability signal |
| | `selector_unique` | **Yes** when selector set | Audit-time uniqueness proof |
| **Interaction** | `interaction_filter_key` | **Yes** | Heal bucket + blueprint + family selector overrides |
| | `interaction_kind` / `link_kind` | Recommended | Classification signals |
| | `discovery_id` | Recommended | Tie audit row ↔ inventory |
| **Validation** | element visible / probed | **Yes** | FAIL means “exists but untracked”, not “missing control” |
| | selector uniqueness | **Yes** for scoped heals | Do not ship multi-match selectors as “specific” |
| | selector stability class | Derived | `id`/`data`/`href` strong; `position` weak |

### 3.2 Plane B — Adobe property inventory (property-time)

**Not** stored per DOM element. Fetched when the user configures Launch or runs heal/deploy against a property.

| Field | When | Why |
|-------|------|-----|
| Installed extensions | Configure / preflight | Analytics + Core required for Send Beacon / click |
| Existing rules (by name) | Heal deploy | Update-in-place vs create; “rule already exists” |
| Existing data elements | Heal deploy | Upsert DEs for contract paths |
| Libraries / environments | Publish step | Staging/dev/prod embed |
| RSID / Analytics settings | Integrity checks | Beacon destination |

**Do not** re-fetch the whole property per CTA click during audit. Audit must stay browser-bound; property inventory is Reactor API–bound.

---

## 4. What “good” looks like for Launch heal

### 4.1 Minimum contract for a healable **click** row

```json
{
  "scenario_id": "cta_interaction_1",
  "interaction_filter_key": "text_link",
  "source_url": "https://example.com/contact",
  "gap_code": "missing_tracking",
  "element_metadata": {
    "tag": "a",
    "href": "https://example.com/contact#form",
    "text": "Contact Us",
    "control_label": "Contact Us",
    "id": "nav-contact",
    "class": "nav-link primary",
    "data_attrs": { "data-tracking": "nav-contact" },
    "selector": "a[data-tracking=\"nav-contact\"]",
    "selector_source": "data",
    "selector_unique": true,
    "placement_id": "header_nav",
    "section_heading": "Main navigation",
    "discovery_id": "abc123…"
  },
  "element_context": {
    "tag_name": "a",
    "href": "https://example.com/contact#form",
    "text": "Contact Us",
    "selector": "a[data-tracking=\"nav-contact\"]"
  }
}
```

Consumers:

| Consumer | Path | Uses |
|----------|------|------|
| Beacon intent | `contract_bridge.resolve_launch_beacon_intent` | `tag_name`, `href` |
| Rule scope | `launch_rule_scope.resolve_element_selector_for_heal` | `selector` (or family override by filter key) |
| Gap / fix | `gap_resolver` | `href`, `text`, tag |
| Runtime proof | `proof_drivers/scripts.py` | `selector` / `placement_id` to re-click |

### 4.2 Family exceptions (do **not** force unique element selectors)

Some subtypes intentionally heal **all matching controls**, not one node:

| Filter key | Heal selector | Rationale |
|------------|---------------|-----------|
| `click_phone` | `a[href^="tel:"]` | Every phone link |
| `click_whatsapp` | WhatsApp href family | Every WA link |
| `click_to_top` | `#` / back-to-top class family | Every back-to-top control |

For these, still capture per-probe `selector` for **proof + audit evidence**, but deploy scopes with the **family** selector from `launch_rule_scope.py`.

### 4.3 Page-level interactions (scroll / page load)

No DOM `elementSelector` for “the page scrolled.” Capture:

| Type | Required address fields |
|------|-------------------------|
| `page_load` | URL, title, Launch container presence (`_satellite`, launch script URL) |
| `scroll` + subtypes | URL, `interaction_filter_key`, optional depth thresholds — not a CSS selector of `document` treated as heal Core Click |

Scroll heal uses scroll trigger / Send Beacon link type `o` — not Core Click elementSelector.

---

## 5. Current architecture (as built)

```text
┌─────────────────────────────────────────────────────────────────┐
│ Playwright page                                                  │
│  Discovery collectors → RawInteractionCandidate                  │
│    element { tag, text, href, class, selector(crude), … }        │
│    element_metadata { placement_id, link_kind, control_label }   │
│  ↓                                                                │
│  DiscoveryEngine → DiscoveredInteraction (+ discovery_id)        │
│  ↓                                                                │
│  Audit probes (CTA / form / search / hover / scroll / …)         │
│    Launch CTA: uses inventory crude selector (no live unique)    │
│    AEP CTA:    build_element_selector() → selector_unique        │
│  ↓                                                                │
│  Scenario row → DB / UI                                          │
│    interaction_filter_key, element_metadata, expected_contract   │
└─────────────────────────────────────────────────────────────────┘
                              │ heal request
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│ launch_auto_heal                                                 │
│  contract_bridge.element_context_from_heal_row()                 │
│  launch_rule_scope.stamp_heal_rule_scope_on_metric()             │
│    → metadata.element_selector                                   │
│  deploy/rules.py + data_elements.py (Reactor upsert)             │
│  runtime_proof (re-interact via selector)                        │
└─────────────────────────────────────────────────────────────────┘

Adobe property plane (parallel, not per click):
  configure → list extensions / DEs
  heal deploy → find rule by name → create or update
  publish → library / environment
```

### 5.1 Critical asymmetry

| Path | File / symbol | Live unique selector? |
|------|---------------|------------------------|
| AEP CTA | `cta_engine.run_cta_tracking_analysis_with_page` → `build_element_selector` | **Yes** |
| Launch CTA | `cta_engine.run_launch_cta_tracking_with_page` → inventory only | **No** |
| Form / search / dropdown / hover | collectors + probes | Crude or missing |
| Scroll | `scroll_signal_collector` | N/A (page-level) |

`element_selector.py` already documents the intended Launch use case (“Core click `elementSelector`”). Implementation for Launch CTA was left incomplete relative to AEP.

---

## 6. Target architecture

### 6.1 Design principles

1. **Capture at the moment of truth** — when the audit exercises the live handle, not only at discovery.
2. **One canonical snapshot builder** — all DOM-scoped probes call the same helper; collectors may stay light.
3. **Fail open** — selector capture must never abort an audit (`{}` / omit fields on detach).
4. **Launch parity with AEP** for click-scoped addresses — same `selector` / `selector_source` / `selector_unique` fields.
5. **Plane A vs Plane B separation** — DOM vs Reactor property.
6. **Family selectors override uniqueness** for phone / WhatsApp / click-to-top at **deploy**, not by deleting probe-level evidence.

### 6.2 New (logical) component: Element Address Capture

**Suggested module:** extend `backend/core/interaction/element_selector.py` (or add `element_snapshot.py` beside it).

```text
capture_element_address(handle) -> ElementAddress
```

**Responsibilities:**

1. Call existing `build_element_selector(handle)` for `selector`, `source`, `unique`.
2. Evaluate a single JS snapshot for structural fields (`tag`, `id`, `class`, `href`, `text`, `aria_label`, capped `data_attrs`).
3. Optionally accept page context (`page_url`, `page_title`, `page_path`) from the caller once per page.
4. Return a dict mergeable into `element_metadata` / `element_context`.

Do **not** invent a second selector algorithm. Extend the existing ladder only if Launch proofs expose a systematic failure mode.

### 6.3 Data flow (target)

```mermaid
flowchart TD
  A[Page ready] --> B[PageContext once: url path title]
  B --> C[Discovery collectors light snapshots]
  C --> D[Probe interacts with live handle]
  D --> E[capture_element_address]
  E --> F[Merge into element_metadata]
  F --> G[Scenario row persisted]
  G --> H[Heal row normalizer]
  H --> I[element_context_from_heal_row]
  I --> J[stamp_heal_rule_scope_on_metric]
  J --> K[Reactor rule elementSelector]
  K --> L[Runtime proof uses same selector]
```

---

## 7. Canonical field schemas

### 7.1 `PageContext` (once per audited URL)

```python
{
  "page_url": str,       # full URL after navigation / redirects
  "page_path": str,      # path + optional query
  "page_host": str,
  "page_title": str,     # document.title
}
```

Attach as top-level detection fields (already partly done in Launch engine) **and** copy `page_url` onto each interaction row as `source_url`.

### 7.2 `ElementAddress` (DOM-scoped interactions)

```python
{
  # structural
  "tag": str,
  "id": str | "",
  "class": str | "",
  "href": str | "",
  "text": str,
  "control_label": str,
  "aria_label": str | "",
  "data_attrs": dict[str, str],   # capped: prefer tracking/testid keys; max N attrs / max value len

  # durable address
  "selector": str,
  "selector_source": str,         # id | data | href | aria | class | position | none
  "selector_unique": bool,

  # classification helpers (existing)
  "placement_id": str | "",
  "section_heading": str | "",
  "parent_container": str | "",
}
```

**Caps (recommended):**

| Cap | Value | Reason |
|-----|-------|--------|
| `data_attrs` entries | ≤ 8 | Payload size |
| Attribute value length | ≤ 80 | Matches selector JS |
| `selector` length | ≤ 400 | Existing `_MAX_SELECTOR_LEN` |
| `text` / headings | ≤ 120–256 | Existing collectors |

### 7.3 Scenario merge rules

When writing a scenario row:

1. Start from inventory `element` + `element_metadata` (if any).
2. **Overwrite** address fields from live `capture_element_address` (inventory is stale / crude).
3. Preserve classification-only fields from inventory (`link_kind`, `interaction_kind`, `discovery_id`) unless live signal contradicts.
4. Mirror heal-critical subset into `element_context` (or ensure `element_context_from_heal_row` already reads them from metadata — it already maps `tag`, `href`, `selector`, `class`, `text`, …).

---

## 8. Implementation by interaction family

### 8.1 Page load (`page_load`)

| Collect | Implementation |
|---------|----------------|
| URL / title / Launch scripts / `_satellite` | Already in `AdvancedAnalyticsAuditEngine` detection |
| Path/host | Normalize via existing `_ga4_page_element_metadata`-style helper; reuse for Launch page scenarios |
| DOM selector | **Out of scope** |

**Validation:** container present vs missing → existing scenarios (`adobe_launch`, analytics JS, beacons).  
**Heal:** page-load rules / Send Beacon `page` — no `elementSelector`.

---

### 8.2 CTA / Button clicks (core Launch gap)

**Subtypes:** `button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `card_click`, `hero_banner`, `popup`, `click_to_top`, fallback `cta`.

#### Discovery (keep light)

Collectors (`button_collector`, `link_collector`, `image_link_collector`) continue lightweight snapshots for classification. Optionally add `id` as an explicit field (today only folded into crude selector).

#### Probe (must change) — `run_launch_cta_tracking_with_page`

**Today:** reads inventory crude selector for logging only.  
**Target:** for each planned click, before/after click (prefer **before click** while handle is still attached):

```python
addr = await capture_element_address(button)
# merge addr into worker_result / inventory_item copy
```

In `_generate_cta_scenarios` / `enrich_cta_scenario_prescriptive`:

- Persist `selector`, `selector_source`, `selector_unique`, `tag`, `href`, `id`, `class`, `data_attrs`, labels.
- Prefer live address over inventory selector (same rule as AEP comment: inventory was empty on real audits).

#### Family keys

Still store live `addr`; deploy continues to use `resolve_element_selector_for_heal(filter_key, element)` which overrides phone/WhatsApp/to-top.

#### Acceptance

| Check | Expected |
|-------|----------|
| Launch FAIL CTA row | `element_metadata.selector` non-empty when unique ladder succeeds |
| `selector_unique` | `true` when source is id/data/href/aria/class (position may be true only if ladder verifies) |
| Heal plan | `metadata.element_selector` equals captured selector (non-family keys) |
| AEP path | Unchanged behavior (already captures) |

---

### 8.3 Form (`form`)

**Discovery:** `form_collector` — `tag`, crude selector, `form_index`, name, `field_count`, `action`.

**Probe / enrich:** `form_engine` + `enrich_form_scenario_prescriptive` currently stores labels/phase, little selector fidelity.

**Target:**

1. On form handle used for phase probes, run `capture_element_address(form)`.
2. Attach to each phase scenario (`formStart` / `formSubmit` / abandon…): `selector`, uniqueness, `form_index`, `control_label`, `section_heading`.
3. Heal form rules typically use **datalayer push / focus / submit** triggers — Core Click selector is secondary. Still persist address for proof and for hybrid “click submit button” proofs.

**Validation:** form exists (visible) before FAIL for missing tracking.

---

### 8.4 Search (`search`)

**Discovery:** `search_collector` — input tag, crude selector, placeholder/name.

**Probe:** `internal_search_probe` — often hardcoded generic selectors + label `"Site search"`.

**Target:**

1. Resolve the actual input handle exercised.
2. `capture_element_address(input)`.
3. Put address on search scenario `element_metadata`.
4. Proof driver prefers captured selector over `SEARCH_SELECTORS` list when present.

---

### 8.5 Dropdown (`dropdown`) and hover subtypes

| Key | Collector / probe | Target capture |
|-----|-------------------|----------------|
| `dropdown` | `dropdown_probe` | Capture on **trigger** (not menu container) — already skips `ul`/`ol` |
| `hover_dropdown` | `hover_subtype_collector` + probes | Live address at hover/click |
| `hover_tooltip` | same | Live address |
| `hover_animation` / `hover_zoom` | same | Live address |
| generic `hover` | hover probe | Live address |

Today probes pass text/aria into `evaluate_probe_interaction` without a durable selector. Wire `_attach_element_metadata` to always receive `element` including live `selector`.

---

### 8.6 Scroll subtypes

| Key | Capture model |
|-----|---------------|
| `scroll` | PageContext + filter key; optional depth % from probe |
| `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll` | Discovery **signals** (already page-level) — keep as signals, **do not** pretend `selector=document` is a Launch Core Click address |

Optional later: for sticky/reveal, capture the **first matching** sticky/reveal node address for evidence only — still heal via scroll trigger, not click selector.

---

### 8.7 Image click (`image_click`)

Same pattern as CTA: discovery light snapshot → at probe time `capture_element_address` → persist on scenario. Include `has_image` / alt text in metadata.

---

## 9. Adobe property plane (Plane B) — implementation note

Keep existing modules; document ownership so engineers do not bolt property lists into Playwright audits.

| Concern | Module direction |
|---------|------------------|
| Extensions | `core/platform/launch/setup_summary.py` (`list_property_extensions`) |
| Rules upsert | `core/heal/launch/deploy/rules.py` (`find_property_resource_by_name`, update vs create) |
| Data elements | `core/heal/launch/deploy/data_elements.py` / `AdobeDataElementService` |
| Libraries / publish | `deploy/library_publish.py` |
| Preflight integrity | `core/platform/launch/integrity.py` |

**“Rule does not already exist”** is implemented as: look up rule by naming convention → if found, **heal_update_existing_rule**; else create. It is **not** a per-element CSS match against all Launch rule conditions.

Optional enhancement (Phase 3): when updating, compare existing event `elementSelector` to heal intent and log drift — do not invent a second duplicate detector at audit crawl time.

---

## 10. Validation rules (audit + heal gates)

### 10.1 Audit-time

| Check | Action |
|-------|--------|
| Element not visible / detached | Skip or WARN — do not emit healable FAIL with fake address |
| Selector empty | Emit scenario with tracking result; mark `selector_unique=false`; heal may fall back to **grouped** / family / non-scoped click |
| Selector unique=false but non-empty | Treat as **weak address** — heal should warn in plan preview; prefer not to stamp as specific `element_selector` unless product accepts broad fire |
| Family filter keys | Always allow heal; proof may use family or captured selector |

### 10.2 Heal-time

| Check | Action |
|-------|--------|
| Missing `interaction_filter_key` | Block heal (existing) |
| Missing selector on scoped click heal | Block **scoped** Core Click; allow family or datalayer-only actions if contract allows |
| Extensions missing Analytics/Core | Preflight block (existing) |
| Rule name exists | Update path (existing) |

Suggested UI copy for weak selector:

> Auto Heal can update Launch rules for this interaction, but the CSS selector could not be verified unique. The rule may match multiple elements.

---

## 11. Phased delivery plan

### Phase 0 — Contract freeze (docs + types)

- Freeze `ElementAddress` + `PageContext` field names (this document).
- Confirm `element_context_from_heal_row` already reads the keys heal needs.
- Add unit tests for `capture_element_address` around selector ladder (extend `test_element_selector.py`).

### Phase 1 — Launch CTA parity with AEP (**P0**) — **DONE (2026-07-15)**

**Files:**

- `backend/core/interaction/element_selector.py` — added `merge_live_selector_into_metadata`.
- `backend/core/interaction/cta_engine.py` — `WorkerResult.selector_info`; capture in `worker` + `run_launch_cta_tracking_with_page` **before click**; stamp on scenarios via `_generate_cta_scenarios`.
- `backend/core/interaction/probes/prescriptive_probe.py` — `enrich_cta_scenario_prescriptive` prefers live selector over inventory.

**Done when:** Launch CTA FAIL/PASS rows show `selector` + `selector_unique` like AEP; heal stamps `element_selector` for non-family keys.

### Phase 2 — Probe coverage — **DONE (2026-07-15)**

Wire live capture into:

- `dropdown_probe.py`
- `hover_subtype_probes.py` / `hover_probe.py`
- `internal_search_probe.py`
- `form_engine.py` (form handle)
- `image_click_probe.py`
- `click_to_top_probe.py` (evidence; deploy stays family)

Shared helper: `stamp_live_selector_on_element` in `element_selector.py`.
`_attach_element_metadata` persists `selector_source` / `selector_unique`.

### Phase 3 — Discovery enrichment — **DONE (2026-07-15)**

- Shared helper: `core/interaction/discovery/snapshot_attrs.py` (`id` + capped `data_attrs`).
- Collectors updated: button, link, image_link, form, search, hover_subtype.
- `stamp_live_selector_on_element` also stamps live `id` / `data_attrs` (probe remains source of truth for selectors).
- Metadata merge paths: `_attach_element_metadata`, Launch CTA scenario / enrich, form enrich, `element_context_from_heal_row`.

### Phase 4 — Property plane polish (optional) — **DONE (2026-07-15)**

- Heal skip stamps scoped `element_selector` when `selector_unique=false` (family keys exempt).
- Deploy plan / send-beacon preview: `warnings[]` + per-rule `create_or_update` summary.
- `heal_update_existing_rule` logs elementSelector / condition drift before refresh.
- Adobe heal UI: amber CSS selector warnings from selected audit rows.

### Out of scope for this program

- Changing interaction classification taxonomy.
- Per-customer hardcoded CSS.
- Collecting full HTML outerHTML blobs.
- Re-querying all Launch rules during every audit page crawl.

---

## 12. Concrete engineering checklist (Phase 1)

1. Implement `async def capture_element_address(element) -> dict` wrapping `build_element_selector` + attribute snapshot JS.
2. In Launch CTA loop, after resolving `button` handle and before click:

   ```python
   addr = await capture_element_address(button)
   # stash on entry or worker result
   ```

3. Propagate through `WorkerResult` (or inventory copy) into `_generate_cta_scenarios`.
4. In `enrich_cta_scenario_prescriptive`, **merge** live selector fields (do not replace wholesale — AEP already hit this wipe bug).
5. Verify heal path:

   ```python
   element = element_context_from_heal_row(row)
   sel = resolve_element_selector_for_heal(filter_key, element)
   ```

6. Tests:

   - Unit: unique id → `#id`, `source=id`, `unique=True`.
   - Unit: two identical class links → href or position wins uniquely.
   - Integration fixture: Launch CTA scenario JSON contains selector fields.
   - Heal unit: non-family row stamps `metadata.element_selector`.

---

## 13. Coverage matrix (target after Phase 1–2)

Legend: **Y** required & implemented · **P** partial / recommended · **N** N/A · **Prop** property plane

| Field | Page load | CTA subtypes | Scroll | Form | Search | Dropdown / Hover | Image |
|-------|-----------|--------------|--------|------|--------|------------------|-------|
| page_url | Y | Y | Y | Y | Y | Y | Y |
| page_title | Y | P | P | P | P | P | P |
| tag | N | Y | N | Y | Y | Y | Y |
| id | N | Y | N | Y | Y | Y | Y |
| class | N | Y | N | P | P | P | P |
| data_attrs | N | Y | N | P | P | P | P |
| text / label | N | Y | Y | Y | Y | Y | Y |
| href | N | Y when a | N | N | N | P | Y |
| selector + unique | N | Y | N | Y | Y | Y | Y |
| interaction_filter_key | Y | Y | Y | Y | Y | Y | Y |
| extensions / rules / DEs | Prop | Prop | Prop | Prop | Prop | Prop | Prop |

---

## 14. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| Detached handle after navigation click | Capture **before** click; stash address; restore page as today |
| Selector uniqueness flapping across SPA re-renders | Prefer id/data/href; flag `position` as weak in UI |
| Oversized metadata | Caps on attrs / text / selector length |
| Breaking audits via evaluate failures | Catch all; return `{}`; never raise into probe |
| Over-scoping heal when unique=false | Grouped heal / warning; family overrides unchanged |
| Confusing Plane A vs B | Keep property fetches out of probe loops |

---

## 15. Glossary

| Term | Meaning |
|------|---------|
| **Crude selector** | Discovery `tag#id` / `tag.class1.class2` — not uniqueness-verified |
| **Durable selector** | Output of `build_element_selector` uniqueness ladder |
| **Family selector** | Shared pattern for phone/WhatsApp/to-top heals |
| **element_context** | Heal-facing subset of DOM fields used for beacon + selector |
| **element_metadata** | Broader audit UI / classification bag including address fields |
| **Plane A / B** | Browser DOM capture vs Adobe Reactor property inventory |

---

## 16. Summary

Adobe Launch heal already knows **how to consume** an element address (`launch_rule_scope`, `contract_bridge`). The missing product piece is **systematically producing that address on Launch audit rows** — especially CTA — the way AEP already does via `build_element_selector`.

Implement **one capture helper**, wire it first into **Launch CTA**, then into form/search/dropdown/hover/image probes. Keep Adobe extensions/rules/libraries on the **property/heal** plane. Treat scroll and page load as **page-scoped**, not Core Click selector problems.

That is the complete addressing implementation for Adobe Launch element collection: require the checklist fields that heal needs, capture them at probe time with uniqueness proof, and leave property inventory where Reactor APIs already own it.
