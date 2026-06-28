# Interaction Discovery Engine

**Version:** 1.1.0  
**Date:** 2026-06-26  
**Parent:** [README](./README.md)  
**Prev:** [Overview & Improved Flow](./01-Overview-and-Improved-Flow.md)  
**Next:** [Tracking Blueprint Registry](./03-Tracking-Blueprint-Registry.md)

**Changelog (1.1.0):** Playwright requirement for JS-rendered DOM; relationship to URL crawl modes.

---

## 1. Feature purpose

The **Interaction Discovery Engine** inventories trackable DOM elements on each crawled page **before** audit verification runs.

### Improvement over today

| Today | Improved |
|-------|----------|
| Probes discover elements only when scoped and during click pass | Light DOM scan produces full inventory up front |
| No persisted list of “what exists on the site” | `discovered_interactions[]` per audit session |
| Classification happens after `scenario_id` is chosen | Classification at discovery using same taxonomy rules |
| Duplicate selector logic in CTA engine vs probes | Shared collectors feed both discovery and probes |

---

## 2. Responsibilities

| In scope | Out of scope |
|----------|--------------|
| Find buttons, links, forms, search UI | Decide event names (Blueprint Registry) |
| Extract element context (text, href, placement) | Click elements or count beacons |
| Assign `interaction_filter_key` when rules match | Emit PASS/FAIL audit status |
| Emit `DiscoveredInteraction` records | Replace `InteractionScopeRunner` |

### Playwright requirement (JavaScript websites)

Discovery collectors operate on a **live Playwright `page`** object — not on HTTP-fetched HTML.

| Input | Works on JS sites? |
|-------|---------------------|
| `aiohttp` response body + BeautifulSoup | **No** — misses client-rendered elements |
| Playwright `page` after `goto` | **Yes** — sees DOM after JS execution |

**Prerequisites:**

1. Audit engine opens the URL in Chromium (`advanced_analytics_audit_engine.py` / `aep_websdk_audit_engine.py`).
2. `run_interaction_discovery_for_engine()` passes that `page` to `discover_interactions_on_page()`.
3. Collectors use `page.locator(...)` — same session as diagnosis.

For **URL crawl** (building `urls_to_process[]`), JS-heavy sites also need Playwright link extraction so every routable page is in scope before discovery runs. See [crawl-flow.md §3.1](../crawl-flow.md#31-crawl-fetch-modes--http-vs-playwright).

**Browser config:** `backend/services/playwright_audit_browser.py`  
**Setup:** `playwright install chromium` in the backend environment.

---

## 3. Module layout (target code)

```text
backend/services/interaction_discovery/
    __init__.py
    discovery_engine.py       # discover_interactions(page, config) → List[DiscoveredInteraction]
    classifier.py             # element facts → interaction_filter_key
    models.py                 # DiscoveredInteraction dataclass
    collectors/
        link_collector.py     # anchors: tel, whatsapp, generic
        button_collector.py   # button, [role=button], .btn, .cta
        form_collector.py     # <form> + field counts
        search_collector.py   # search inputs, role=search
        placement_detector.py # hero_banner, header_nav, carousel
```

---

## 4. Data contract — `DiscoveredInteraction`

```python
@dataclass
class DiscoveredInteraction:
    discovery_id: str              # hash(page_url + selector + href + text)
    page_url: str
    interaction_filter_key: Optional[str]
    classification_confidence: float
    classification_signals: Dict[str, Any]
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    discovered_at: str
    discovery_source: str
```

### 4.1 `element` (minimum fields)

| Field | Example |
|-------|---------|
| `tag` | `a`, `button` |
| `text` | `Apply Now` |
| `href` | `tel:+91…` |
| `selector` | `header a[href^='tel:']` |
| `aria_label` | `Call support` |
| `nearest_heading` | `Contact us today` |
| `placement_id` | `hero_banner`, `header_nav` |
| `is_visible` | `true` |
| `bounding_box` | `{top, left, width, height}` |

### 4.2 `element_metadata` (feeds existing resolver)

Same shape as audit scenario rows — enables reuse of `AuditInteractionFilters.resolve_filter_key()`:

| Field | Example | Mapping kind |
|-------|---------|--------------|
| `link_kind` | `tel`, `whatsapp` | `link_kind_filter_key` |
| `placement_id` | `hero_banner` | `placement_filter_key` |
| `interaction_kind` | `dropdown`, `popup` | `interaction_kind_filter_key` |
| `nav_role` | `logo_home` | `logo_home_rule` |
| `control_label` | `Call Us` | contract field binding |

---

## 5. Execution flow

```mermaid
sequenceDiagram
    participant CAS as ComprehensiveAuditService
    participant DE as discovery_engine
    participant Col as collectors
    participant Cls as classifier
    participant DB as discovered_interactions

    CAS->>DE: discover_interactions(page, scope, config)
    par Parallel collectors
        DE->>Col: link_collector
        DE->>Col: button_collector
        DE->>Col: form_collector
        DE->>Col: search_collector
    end
    Col-->>DE: raw candidates[]
    DE->>Cls: classify each candidate
    Cls-->>DE: interaction_filter_key + signals
    DE->>DE: dedupe by discovery_id
  DE-->>CAS: DiscoveredInteraction[]
    CAS->>DB: persist (optional)
```

---

## 6. Classifier rules

Uses **same priority** as `resolve_filter_key()` in `audit_interaction_filter_mappings.py`:

| Priority | Input | Output subtype |
|----------|-------|----------------|
| 1 | `link_kind: tel` | `click_phone` |
| 2 | `link_kind: whatsapp` | `click_whatsapp` |
| 3 | `interaction_kind` | `dropdown`, `location`, `popup`, … |
| 4 | `placement_id` + `nav_role` logo rule | `logo_home` |
| 5 | `placement_id: hero_banner` | `hero_banner` |
| 6 | No match | **`null`** (unclassified) |

### Critical rule — no silent default

`default_click_filter_key` (`cta`) in taxonomy is **not** applied during discovery. Generic buttons without placement signals remain unclassified until explicit rules are added.

---

## 7. Collector reference

### 7.1 Link collector

**Selectors (seed):**

```text
a[href^="tel:"], a[href*="tel:"]
a[href*="wa.me"], a[href^="whatsapp:"], …
a[href]  (generic — lower priority)
```

**Reuse:** `interaction_probes/link_utils.resolve_link_kind()`

### 7.2 Button collector

**Selectors (from CTA engine):**

```text
button, input[type='button'], input[type='submit'],
[role='button'], a.button, a.btn, a[href]
```

**Reuse:** `cta_tracking_engine.get_comprehensive_button_info()` for context

### 7.3 Placement detector

**Reuse:** `services/cta_placement.py` patterns

| Signal | `placement_id` |
|--------|----------------|
| Element in hero/carousel region | `hero_banner` |
| Logo link in header nav | `header_nav` + `nav_role: logo_home` |

### 7.4 Form collector

- Visible `<form>` with ≥1 input
- Metadata: `form_index`, field count, submit button label
- Subtype: `form` (phase split deferred to contract generator)

### 7.5 Search collector

- `input[type=search]`, `[role=searchbox]`, common search class patterns
- Subtype: `search`

---

## 8. Integration with existing probes

```text
BEFORE (today):
  phone_whatsapp_probe → own DOM query → click → scenario

AFTER (improved):
  discovery → inventory includes tel links
  phone_whatsapp_probe → receives matching DiscoveredInteraction[]
                      → click + compare against contract
```

**Benefits:**

- Probes skip re-querying DOM
- One classification path
- Audit row links to `discovery_id`

---

## 9. Scope interaction

| `interaction_scope` | Discovery behavior |
|---------------------|-------------------|
| Unrestricted | All collectors run |
| `["click_phone"]` | Only tel links in inventory (filter post-collect) |
| `["page_load"]` | Discovery optional / minimal |

Discovery respects scope for **reporting** but can optionally run broader inventory when `discovery_mode: inventory_only` for admin preview.

---

## 10. API & persistence

| Endpoint | Purpose |
|----------|---------|
| `GET /api/audit/{session}/discovered-interactions` | List inventory for audit run |

**Table:** `discovered_interactions` (optional Phase 2)

| Column | Notes |
|--------|-------|
| `audit_session_id` | FK |
| `discovery_id` | Unique per element |
| `interaction_filter_key` | Nullable |
| `element`, `element_metadata` | JSON |
| `tracking_contract` | Filled by Contract Generator |

MVP alternative: store in `analytics_presence_audits.technical_details.discovered_interactions`.

---

## 11. UI (future)

**Discovered Interactions panel** on audit results:

- Group by taxonomy category
- Show classified vs unclassified buckets
- Link each item to scenario row when probe ran
- “Manual classify” (future admin action)

---

## 12. Tests (required)

| Test | Assertion |
|------|-----------|
| `tel:` link on fixture HTML | `interaction_filter_key == click_phone` |
| `wa.me` link | `click_whatsapp` |
| Generic button, no placement | `interaction_filter_key is null` |
| Hero region button + placement | `hero_banner` |
| Dedup | Same element → one `discovery_id` |

**Fixtures:** `backend/tests/fixtures/discovery/*.html`

---

## 13. Implementation checklist

- [ ] `models.py` — `DiscoveredInteraction`
- [ ] `link_collector.py` — tel/whatsapp/generic
- [ ] `button_collector.py` — CTA candidates
- [ ] `placement_detector.py` — hero/header
- [ ] `classifier.py` — reuse mapping priority
- [ ] `discovery_engine.py` — orchestrator
- [ ] Wire in `comprehensive_audit_service.py` before engine run
- [ ] Unit tests + HTML fixtures
- [ ] `GET discovered-interactions` API

---

## 14. Related documents

- [Tracking Blueprint Registry](./03-Tracking-Blueprint-Registry.md) — next step after classification
- [Program Structure](./08-Program-Structure-and-File-Map.md) — folder layout
