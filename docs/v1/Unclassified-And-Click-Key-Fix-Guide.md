# Unclassified Interactions & Click Key Loss — Technical Fix Guide

**Version:** 1.0.0  
**Date:** 2026-06-29  
**Case study:** Audit **670** — `audit_44aa6a37-b92b-495d-a0d2-821669fa152a` — `https://xerabank.xerago.com/contact.html`  
**Audience:** Backend engineers (primary), frontend engineers (display layer)  
**Related:** [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) · [Interaction-Engine-Taxonomy-Implementation.md](./Interaction-Engine-Taxonomy-Implementation.md) · [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) · [tracking-discovery/05-Prescriptive-Audit-Comparator.md](./tracking-discovery/05-Prescriptive-Audit-Comparator.md)

---

## 1. Executive summary

Audit 670 exposed **two separate problems** that both surface as **“Unclassified”** in the UI:

| # | Problem | Symptom | Fix layer |
|---|---------|---------|-----------|
| **A** | Discovery cannot subtype generic nav buttons | 6/27 inventory rows have `interaction_filter_key: null` at crawl time | Discovery classifier + registry mappings |
| **B** | Emit-time taxonomy **overwrites** keys set by probes | `cta_interaction_*`, scroll subtypes, `image_click_tracking` stored with `null` key | `apply_interaction_filter_keys()` + registry |

**Click FAIL rows** (e.g. `cta_interaction_1`–`4`, phone/WhatsApp) are **not** classification bugs. Prescriptive comparison failed because the site fires Adobe Analytics page beacons but not the **datalayer / link-tracking contract** expected by the blueprint (`missing_tracking`, `missing_datalayer`).

This document maps **where** each issue originates in backend code and **what to change**.

---

## 2. End-to-end pipeline (where keys are set and lost)

```mermaid
flowchart TD
    A[POST audit] --> B[AdvancedAnalyticsAuditEngine.run_comprehensive_audit]
    B --> C[Discovery: collect_all_candidates + classify_interaction]
    C --> D[interaction_inventory with keys or null]
    D --> E[Probes / CTA / scroll engines]
    E --> F[Scenario dicts with status + gap_code]
    F --> G[Prescriptive enrich_* sets interaction_filter_key]
    G --> H["_apply_interaction_filter_keys() ← BUG: overwrites to null"]
    H --> I[filter_out_of_scope_interaction_scenarios]
    I --> J[comprehensive_audit_service saves AnalyticsPresenceScenarioDB]
    J --> K[Frontend enrichAuditRow → Unclassified if key null]
```

### 2.1 Key files in order of execution

| Stage | File | Function / entry |
|-------|------|------------------|
| Audit orchestration | `backend/services/advanced_analytics_audit_engine.py` | `run_comprehensive_audit()` |
| Discovery | `backend/services/interaction_discovery/discovery_engine.py` | `candidates_to_discoveries()` |
| Classification | `backend/services/interaction_discovery/classifier.py` | `classify_interaction()` |
| Resolver (shared) | `backend/services/audit_interaction_filter_mappings.py` | `AuditInteractionFilters.resolve_filter_key()` |
| CTA scenarios | `backend/services/cta_tracking_engine.py` | `_generate_cta_scenarios()` |
| CTA prescriptive | `backend/services/interaction_probes/prescriptive_probe.py` | `enrich_cta_scenario_prescriptive()` |
| Scroll subtypes | `backend/services/scroll_probes/scroll_subtype_probes.py` | `_build_scenario()` |
| Image click | `backend/services/interaction_probes/image_click_probe.py` | `run_image_click_probe()` |
| **Key overwrite** | `backend/services/audit_interaction_taxonomy.py` | `apply_interaction_filter_keys()` |
| Persist | `backend/services/comprehensive_audit_service.py` | `_save_audit_data()` → `AnalyticsPresenceScenarioDB.interaction_filter_key` |
| UI label | `frontend/lib/audit-interaction-utils.ts` | `enrichAuditRow()` |

Engines call taxonomy apply at the end of scenario assembly, for example:

```1452:1456:backend/services/advanced_analytics_audit_engine.py
            scenario_results = self._apply_interaction_filter_keys(scenario_results)
            scenario_results = filter_out_of_scope_interaction_scenarios(
                scenario_results,
                scope_runner,
            )
```

Same pattern exists in `aep_websdk_audit_engine.py` (lines ~547, ~1477, ~1536, ~1560).

---

## 3. Problem A — Discovery unclassified (inventory crawl)

### 3.1 Observed behavior (audit 670)

From `INTERACTION_CRAWL discovery_summary` in the audit log:

- **total:** 27  
- **classified:** 21  
- **unclassified:** 6  
- **source:** all 6 from `button_collector`  
- **samples:** `button.nav-dropdown-toggle` (Products, Help & Support), `button.search-toggle` (Open search)  
- **placement:** `header_nav` — no `link_kind`, no `interaction_kind`

### 3.2 Classification logic

`classify_interaction()` delegates to the same resolver as scenarios, but **never** applies `default_click_filter_key`:

```48:72:backend/services/interaction_discovery/classifier.py
    filters = get_audit_interaction_filters(session)
    ...
    resolved = filters.resolve_filter_key("", meta)
    ...
    signals["reason"] = "no_matching_rule"
    return None, 0.0, signals
```

Resolver priority (`audit_interaction_filter_mappings.py` → `resolve_filter_key`):

1. `link_kind` → map  
2. `interaction_kind` → map  
3. `logo_home_rule` (placement + nav_role)  
4. `placement_id` → map (`card_listing` → `card_click`, `hero_banner` → `hero_banner`, …)  
5. `scenario_id` exact map  
6. `scenario_id` prefix map  
7. **`return None`** — no silent `cta` default in discovery

`header_nav` is **not** in `placement_filter_key` today, so generic nav toggles stay `null`. This is **by design** (fail-closed taxonomy).

### 3.3 Fix options (pick one or combine)

| Priority | Approach | Where to change |
|----------|----------|-----------------|
| **P1** | Map nav UI patterns to subtypes | `backend/data/audit_interaction_registry.json` — add `placement_filter_key`: `header_nav` → `dropdown` **only if** product accepts that semantics; or new placement ids from collector |
| **P1** | Teach button collector to emit `interaction_kind` | `backend/services/interaction_discovery/collectors/button_collector.py` — detect `.nav-dropdown-toggle` → `interaction_kind: hover_dropdown` or `dropdown`; `.search-toggle` → `search` |
| **P2** | Admin-configurable rules | DB table `audit_interaction_filter_mappings` — same mapping kinds as JSON seed |
| **Do not** | Default all buttons to `cta` in discovery | Violates architecture; documented in `tracking-discovery/README.md` |

### 3.4 Verification

- Unit: `backend/tests/test_interaction_discovery.py` — extend `test_classify_generic_button_unclassified` with new cases when rules are added  
- Log: `INTERACTION_CRAWL discovery_summary` → `unclassified` should drop for contact.html nav buttons  
- API: discovery payload `by_subtype` should show `dropdown` / `search` instead of `_uncategorized`

---

## 4. Problem B — Scenario key wiped after probes (UI “Unclassified” on FAIL rows)

### 4.1 Observed behavior (audit 670)

Scenarios that **probes already classified** are stored with `interaction_filter_key: null`:

| scenario_id | Set by probe/enrich | After `apply_interaction_filter_keys` | gap_code |
|-------------|---------------------|----------------------------------------|----------|
| `cta_interaction_1` | `cta` (enrich) | **null** | `missing_tracking` |
| `cta_interaction_2` | `cta` or `card_click` | **null** | `missing_tracking` |
| `cta_interaction_3` | `cta` | **null** | `missing_datalayer` |
| `cta_interaction_4` | `logo_home` | **null** | `missing_datalayer` |
| `horizontal_scroll_tracking` | `horizontal_scroll` in `_build_scenario` | **null** | — |
| `infinite_scroll_tracking` | `infinite_scroll` | **null** | — |
| `image_click_tracking` | `image_click` | **null** | `no_blueprint` |

### 4.2 Root cause

`apply_interaction_filter_keys()` **always assigns** the resolver result, with no merge:

```36:57:backend/services/audit_interaction_taxonomy.py
def apply_interaction_filter_keys(
    scenarios: list[Dict[str, Any]],
    ...
) -> list[Dict[str, Any]]:
    filters = get_audit_interaction_filters(session)
    for scenario in scenarios:
        ...
        scenario["interaction_filter_key"] = filters.resolve_filter_key(
            scenario_id=str(scenario.get("scenario_id") or ""),
            element_metadata=element_metadata,
        )
    return scenarios
```

For `cta_interaction_1`:

- `enrich_cta_scenario_prescriptive()` sets `interaction_filter_key = "cta"` and `element_metadata = { control_label, placement_id, section_heading }`  
- Resolver gets `scenario_id = "cta_interaction_1"` — **no** entry in `scenario_filter_key` or `scenario_filter_key_prefix` (only `form_tracking_` exists today)  
- `placement_id` may be `header_nav` — not in `placement_filter_key`  
- Resolver returns **`None`** → overwrites `"cta"`

Registry gap — current `scenario_filter_key_prefix` entries:

```1011:1018:backend/data/audit_interaction_registry.json
    {
      "mapping_kind": "scenario_filter_key_prefix",
      "source_key": "form_tracking_",
      "target_key": "form",
      ...
    }
```

**Missing prefixes / exact ids** (confirmed absent from registry grep):

- `cta_interaction_`  
- `horizontal_scroll_tracking`, `infinite_scroll_tracking`, `sticky_scroll_tracking`, `parallax_scroll_tracking`, `scroll_reveal_animation_tracking`  
- `hover_animation_tracking`, `hover_dropdown_tracking`, `hover_tooltip_tracking`, `hover_zoom_tracking`  
- `image_click_tracking`

### 4.3 Recommended fixes (backend)

#### Fix B1 — **P0: Merge, do not blind overwrite** (single choke point)

**File:** `backend/services/audit_interaction_taxonomy.py`

**Logic:**

```python
resolved = filters.resolve_filter_key(scenario_id, element_metadata)
existing = str(scenario.get("interaction_filter_key") or "").strip()
scenario["interaction_filter_key"] = resolved or existing or None
```

Optionally also read `scenario.get("gap_code")` / prescriptive fields — but **existing key preservation** fixes CTA + scroll subtype probes immediately.

**Tests:** add `backend/tests/test_audit_interaction_taxonomy.py`:

- Scenario with `interaction_filter_key="cta"` + unmapped `scenario_id` → key stays `cta`  
- Scenario with no existing key + mapped `scenario_id` → resolver wins  
- Scenario with conflicting keys → document precedence (resolver wins if non-null)

#### Fix B2 — **P1: Registry mappings** (DB + JSON seed)

**File:** `backend/data/audit_interaction_registry.json` (and DB seed / admin UI)

Add `scenario_filter_key` rows:

| source_key | target_key |
|------------|------------|
| `horizontal_scroll_tracking` | `horizontal_scroll` |
| `infinite_scroll_tracking` | `infinite_scroll` |
| `sticky_scroll_tracking` | `sticky_scroll` |
| `parallax_scroll_tracking` | `parallax_scroll` |
| `scroll_reveal_animation_tracking` | `scroll_reveal_animation` |
| `hover_animation_tracking` | `hover_animation` |
| `hover_dropdown_tracking` | `hover_dropdown` |
| `hover_tooltip_tracking` | `hover_tooltip` |
| `hover_zoom_tracking` | `hover_zoom` |
| `image_click_tracking` | `image_click` |

Add `scenario_filter_key_prefix`:

| source_key | target_key | Notes |
|------------|------------|-------|
| `cta_interaction_` | — | **Insufficient alone** — all CTAs would show as one subtype; prefer B1 + richer metadata |

For `cta_interaction_*`, prefer **B1 + B3** over a single prefix → `cta`.

#### Fix B3 — **P1: Richer `element_metadata` on CTA scenarios**

**File:** `backend/services/interaction_probes/prescriptive_probe.py` → `enrich_cta_scenario_prescriptive()`

Today metadata is minimal:

```447:452:backend/services/interaction_probes/prescriptive_probe.py
    scenario["element_metadata"] = {
        "control_label": element["text"],
        "placement_id": placement,
        "section_heading": section,
    }
```

**Changes:**

1. Pass discovery inventory item into CTA worker / enrich (from `interaction_inventory` match by selector or `discovery_id`).  
2. Copy `placement_id`, `link_kind`, `interaction_kind`, `discovery_id` from inventory into `element_metadata`.  
3. Then `resolve_filter_key()` can return `card_click` for `placement_id: card_listing` even when `scenario_id` is `cta_interaction_2`.

**Upstream:** `backend/services/cta_tracking_engine.py` — `_generate_cta_scenarios()` / worker path should attach inventory reference to `worker_result`.

#### Fix B4 — **P2: Align `_resolve_cta_filter_key` with discovery classifier**

**File:** `backend/services/interaction_probes/prescriptive_probe.py` → `_resolve_cta_filter_key()`

Current heuristic is title-only (hero/logo/popup → else `cta`):

```456:464:backend/services/interaction_probes/prescriptive_probe.py
def _resolve_cta_filter_key(button_name: str, section: str, placement: str) -> str:
    haystack = f"{button_name} {section} {placement}".lower()
    if "hero" in haystack or "banner" in haystack:
        return "hero_banner"
    ...
    return "cta"
```

Replace or supplement with `classify_interaction(element_metadata)` so CTA prescriptive uses the **same** rules as discovery.

---

## 5. Click FAIL vs Unclassified (prescriptive tracking gaps)

These are **correct audit findings** for audit 670, not key bugs.

### 5.1 Flow

```mermaid
sequenceDiagram
    participant P as prescriptive_probe
    participant G as tracking_contract_generator
    participant C as tracking_contract_comparator
    participant S as Scenario row

    P->>G: generate_contract(filter_key, platform, element)
    G-->>P: ExpectedContract or None
    P->>P: capture_tracking_during(click)
    P->>C: compare(expected, observed)
    C-->>P: status + gap_code
    P->>S: status FAIL, gap_code missing_*
```

### 5.2 Audit 670 click gaps

| Scenario | gap_code | Meaning | Primary module |
|----------|----------|---------|----------------|
| `cta_interaction_1`, `_2` | `missing_tracking` | No qualifying link/beacon after click | `tracking_contract_comparator.py` |
| `cta_interaction_3`, `_4` | `missing_datalayer` | Activity detected but datalayer contract not met | same |
| `click_to_phone_tracking` | `missing_datalayer` | `evaluate_probe_interaction()` prescriptive path | `prescriptive_probe.py` |
| `click_to_whatsapp_tracking` | `missing_datalayer` | same | same |
| `image_click_tracking` | `no_blueprint` | No blueprint row for platform + key | `tracking_contract_generator.py` |

Gap constants: `backend/services/tracking_contract_comparator.py` — `GAP_MISSING_TRACKING`, `GAP_MISSING_DATALAYER`, `GAP_NO_BLUEPRINT`.

### 5.3 Site-side vs product-side

| Issue | Fix on site (Xerabank) | Fix in product |
|-------|--------------------------|----------------|
| `missing_tracking` | Implement `s.tl()` / link tracking for nav + form CTA | — |
| `missing_datalayer` | Push expected datalayer events per blueprint | Or adjust blueprint for AA-only clients |
| `no_blueprint` | — | Seed `tracking_blueprint` rows for `hover_*`, `image_click` on `adobe_launch` in `tracking_blueprint_defaults.py` / DB |

---

## 6. Persistence and frontend (downstream of backend fix)

### 6.1 DB write

**File:** `backend/services/comprehensive_audit_service.py` (~line 1395)

```python
interaction_filter_key=scenario_data.get("interaction_filter_key"),
```

No transformation — whatever `apply_interaction_filter_keys` leaves is what the UI gets. **Fix B1 is sufficient** for stored audits if applied before save.

### 6.2 Frontend display

**File:** `frontend/lib/audit-interaction-utils.ts` → `enrichAuditRow()`

```761:766:frontend/lib/audit-interaction-utils.ts
  const storedKey = String(row.interaction_filter_key || "").trim()
  const resolvedKey =
    storedKey ||
    resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) ||
    ""
  const interactionType = resolvedKey ? getFilterKeyLabelSync(resolvedKey) : "Unclassified"
```

Frontend already retries resolution from `element_metadata` when stored key is null. Audit 670 CTA rows have **sparse metadata** (`placement_id` often empty), so UI still shows Unclassified until backend fixes B1/B3.

**Optional P2 frontend:** If `gap_code` is set and `prescriptive_mode`, show subtype from `element_metadata.interaction_kind` — only after backend emits it.

---

## 7. Implementation checklist

### Phase 1 — Stop key loss (1–2 hours)

- [ ] **B1** Patch `apply_interaction_filter_key` + `apply_interaction_filter_keys` to preserve existing non-empty key  
- [ ] Add unit tests in `backend/tests/test_audit_interaction_taxonomy.py`  
- [ ] Re-run audit on contact.html → `cta_interaction_*` should persist `cta` / `logo_home` / `card_click`

### Phase 2 — Registry completeness (2–4 hours)

- [ ] **B2** Add scroll + hover + image_click `scenario_filter_key` rows to `audit_interaction_registry.json`  
- [ ] Migrate/seed DB mappings if production uses DB-only registry  
- [ ] Extend `test_interaction_crawl_logging` / filter mapping tests

### Phase 3 — CTA ↔ discovery alignment (1–2 days)

- [ ] **B3** Thread `discovery_id` / inventory metadata into CTA worker results  
- [ ] **B4** Unify `_resolve_cta_filter_key` with `classify_interaction()`  
- [ ] Verify `INTERACTION_CRAWL probe_crawl` matched vs probed counts stay consistent

### Phase 4 — Reduce discovery unclassified (product decision)

- [ ] **A** Button collector emits `interaction_kind` for nav dropdown / search toggle  
- [ ] Or placement rules for `header_nav` subpatterns  
- [ ] Update `test_classify_generic_button_unclassified` expectations

### Phase 5 — Blueprint gaps (separate track)

- [ ] Seed `no_blueprint` subtypes for `adobe_launch`  
- [ ] Project 464 Define Goals / blueprint admin if prescriptive contracts are custom

---

## 8. How to verify locally

```bash
# Backend tests
cd backend
pytest tests/test_interaction_discovery.py tests/test_audit_interaction_taxonomy.py -q

# Run audit on contact page (same as audit 670)
# Then query scenarios:
curl -s http://localhost:8000/api/analytics-presence-audit/{audit_id}/scenarios

# Check keys on click rows — interaction_filter_key should NOT be null after Phase 1
```

Log markers:

- `INTERACTION_CRAWL discovery_summary` — unclassified count  
- `INTERACTION_CRAWL probe_crawl` — subtype_key vs probed_count  
- `{scenario_title} prescriptive probe: … status=… gap=…`

---

## 9. Decision log (for reviewers)

| Question | Decision |
|----------|----------|
| Should generic nav buttons default to `cta` in discovery? | **No** — explicit rules or `interaction_kind` from collector |
| Should `apply_interaction_filter_keys` overwrite probe keys? | **No** — merge resolver result with existing key (B1) |
| Is click FAIL on audit 670 a false positive? | **No** — prescriptive gaps reflect missing datalayer/link tracking on site |
| Single prefix `cta_interaction_` → `cta`? | **Insufficient** — use metadata + classifier for per-button subtypes |

---

## 10. File index (quick reference)

| Concern | Path |
|---------|------|
| Taxonomy overwrite bug | `backend/services/audit_interaction_taxonomy.py` |
| Resolver rules | `backend/services/audit_interaction_filter_mappings.py` |
| Registry seed | `backend/data/audit_interaction_registry.json` |
| Discovery classify | `backend/services/interaction_discovery/classifier.py` |
| CTA prescriptive enrich | `backend/services/interaction_probes/prescriptive_probe.py` |
| CTA scenario emit | `backend/services/cta_tracking_engine.py` |
| Scroll subtype scenarios | `backend/services/scroll_probes/scroll_subtype_probes.py` |
| Audit engine finalize | `backend/services/advanced_analytics_audit_engine.py` |
| Scenario persist | `backend/services/comprehensive_audit_service.py` |
| Gap comparison | `backend/services/tracking_contract_comparator.py` |
| UI Unclassified label | `frontend/lib/audit-interaction-utils.ts` |
