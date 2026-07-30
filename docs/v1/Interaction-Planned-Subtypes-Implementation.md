# Planned Interaction Subtypes — Implementation Guide

**Version:** 1.0.0  
**Date:** 2026-06-29  
**Audience:** Backend engineers (primary), frontend QA  
**Status:** Implementation spec — **not yet built in runtime**

**Related docs:**

| Document | Use when |
|----------|----------|
| [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) | Taxonomy overview, §13 status table |
| [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) | How live subtypes work today |
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Engine gates, scaling model |
| [Interaction-Engine-Taxonomy-Implementation.md](./Interaction-Engine-Taxonomy-Implementation.md) | Pattern for wiring registry → scope → UI |
| [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) | Discovery data contract |

---

## 1. Executive summary

Eleven interaction subtypes exist in **`audit_interaction_registry.json`** but are marked **`engine_gate: "planned"`** and **`execution_profile: "planned"`**. They appear in the taxonomy UI and heal mappings, but **no collector, probe, analyzer, or pipeline stage runs for them**.

| Category | Pending subtypes | Count |
|----------|------------------|-------|
| Click | `card_click`, `image_click` | 2 |
| Hover | `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom` | 4 |
| Scroll | `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll` | 5 |
| **Total** | | **11** |

This guide defines **what to build**, **in which order**, and **which files to touch** so each subtype becomes a live diagnosis path with discovery, audit crawl, prescriptive compare (where applicable), and `INTERACTION_CRAWL` logs.

---

## 2. Why they are pending today

```text
Registry row (planned)
    → is_diagnosis_supported_filter_key() = false   (audit_diagnosis_capabilities.py)
    → UI disables / warns                           (interaction-scope-picker.tsx)
    → InteractionScopeRunner skips gate             (no engine_gate match)
    → AuditPipeline has no stage                    (audit_pipeline/presets.py)
    → No probe_crawl logs                           (nothing runs)
```

### Partial overlap with live engines (important)

| Pending subtype | What live code already does | Gap |
|-----------------|----------------------------|-----|
| `card_click` | `read_cta_placement()` can return `card_listing` | No `placement_filter_key: card_listing → card_click` mapping; not scoped separately |
| `image_click` | CTA engine clicks `<a>` with images | Classified as `cta` / `text_link`, not `image_click` |
| `hover_dropdown` | `dropdown_probe` (click-open selects) | Different interaction: **hover**-open menus |
| `sticky_scroll` | `cta_placement` detects `sticky_bar` | No scroll beacon audit for sticky behavior |
| All scroll variants | `scroll_depth_analyzer` (vertical %) | Only vertical milestone scroll |

**Do not** assume “planned” means “zero code.” It means **no end-to-end subtype contract** (discovery → scoped audit → scenario row → crawl log).

---

## 3. Target end state (per subtype)

Every implemented subtype must satisfy:

| Layer | Requirement |
|-------|-------------|
| **Registry** | `engine_gate` and `execution_profile` set to live values; `is_active: true` |
| **Mappings** | Resolver rules (`placement_filter_key`, `link_kind_filter_key`, `interaction_kind_filter_key`, or `scenario_filter_key`) |
| **Discovery** | Collector or classifier assigns `interaction_filter_key` on inventory rows |
| **Scope** | `audit_interaction_scope.py` gate constant (new or reuse) + `_scope_keys_for_gate` via DB |
| **Pipeline** | Stage in `audit_pipeline/presets.py` (new stage or extend existing) |
| **Audit** | Probe or analyzer performs Playwright interaction + beacon capture |
| **Prescriptive** | Blueprint row + `evaluate_probe_interaction` or enricher (optional Phase 2) |
| **Crawl logs** | `log_probe_crawl` / `log_discovery_crawl_summary` with correct `subtype_key` |
| **Capabilities** | `GET /api/diagnosis/capabilities` returns `diagnosis_supported: true` per platform |
| **Tests** | Unit tests for classifier + probe; pipeline skip/run tests |

---

## 4. Recommended implementation order

Build in **waves** to reuse inventory, probes, and scroll infrastructure.

```mermaid
flowchart LR
    W1[Wave 1 — Click refinements] --> W2[Wave 2 — Hover subtypes]
    W2 --> W3[Wave 3 — Scroll subtypes]
    W1 --> card[card_click]
    W1 --> img[image_click]
    W2 --> ht[hover_tooltip]
    W2 --> hd[hover_dropdown]
    W2 --> ha[hover_animation / zoom]
    W3 --> inf[infinite_scroll]
    W3 --> hor[horizontal_scroll]
    W3 --> oth[sticky / reveal / parallax]
```

| Wave | Subtypes | Effort | Rationale |
|------|----------|--------|-----------|
| **1** | `card_click`, `image_click` | 2–3 days | Placement + link collectors mostly exist; extend CTA path |
| **2a** | `hover_tooltip`, `hover_dropdown` | 3–4 days | High UX value; extend `hover_probe` pattern |
| **2b** | `hover_animation`, `hover_zoom` | 2–3 days | CSS/DOM observation after hover |
| **3a** | `infinite_scroll` | 3–5 days | Common on content sites; clear crawl pattern |
| **3b** | `horizontal_scroll` | 2–3 days | Carousel overflow detection |
| **3c** | `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll` | 4–6 days | Weaker beacon contracts; more heuristic |

---

## 5. Shared implementation checklist

Use this checklist **for every subtype** before marking it live.

### 5.1 Registry (`backend/data/audit_interaction_registry.json`)

```json
{
  "key": "card_click",
  "engine_gate": "cta_tracking",
  "execution_profile": "heavy",
  "is_active": true
}
```

- [ ] Change `engine_gate` from `planned` → real gate (see §6–§8 per subtype)
- [ ] Change `execution_profile` → `light` | `medium` | `heavy`
- [ ] Add resolver `mappings` rows (see subtype sections)
- [ ] Run DB sync / migration if keys are seeded via `audit_interaction_filter_defaults.py`

### 5.2 Scope & capabilities

| File | Change |
|------|--------|
| `audit_interaction_scope.py` | Add `GATE_*` if new gate; ensure `_scope_keys_for_gate` picks up DB row |
| `audit_diagnosis_capabilities.py` | No code change if gate/profile no longer `planned` |
| `base_routes.py` | `validate_interaction_scope_for_audit_type` auto-validates via capabilities |

### 5.3 Pipeline

| File | Change |
|------|--------|
| `audit_pipeline/presets.py` | Add or extend stage `run` lambda |
| `interaction_crawl_logging.py` | Add `subtype_key` to `_STAGE_SUBTYPE_KEYS` for `pipeline_stage` logs |

### 5.4 Crawl logging

After audit runs, grep must show:

```text
INTERACTION_CRAWL probe_crawl … subtype_key=<key> … method=interaction_inventory|dom_locator|…
```

Use helpers in `interaction_crawl_logging.py`:

- `log_inventory_subtype_probe_crawls`
- `log_probe_crawl`
- `log_cta_click_completion_crawls` (CTA-backed subtypes)

### 5.5 Tests

| Test file | Coverage |
|-----------|----------|
| `tests/test_interaction_discovery.py` | Classifier → filter key |
| `tests/test_audit_pipeline.py` | Stage runs when key in scope |
| `tests/test_interaction_crawl_logging.py` | Log payload shape |
| New `tests/test_<subtype>_probe.py` | Probe happy path + zero-match |

---

## 6. Wave 1 — Click subtypes

### 6.1 `card_click`

#### Detection strategy

`cta_placement.py` already returns `card_listing` when ancestor blob matches card/product/tile patterns:

```48:50:backend/services/cta_placement.py
  if (/\\b(card|profile|doctor|physician|team-member|listing-item|product-card|tile|grid-item)\\b/.test(blob)) {
    return 'card_listing';
  }
```

**Implementation:**

1. **Registry mapping**

   ```json
   {
     "mapping_kind": "placement_filter_key",
     "source_key": "card_listing",
     "target_key": "card_click",
     "is_active": true
   }
   ```

2. **Discovery** — No new collector required if `button_collector` / `link_collector` already call `read_cta_placement()` and classifier uses `placement_filter_key` (verify in `classifier.py` + `audit_interaction_filter_mappings.py`).

3. **Audit** — Reuse `cta_tracking` engine:
   - Add `card_click` to `inventory_utils._CTA_FILTER_KEYS` or dedicated `filter_inventory_for_card_click()`
   - When `interaction_scope` includes only `card_click`, CTA resolver should prefer inventory rows with `interaction_filter_key == "card_click"`
   - Optional: cap clicks to **max 3** card elements (match phone probe pattern)

4. **Engine gate** — `cta_tracking`, `execution_profile: heavy` (same family as `cta`, `button_click`)

5. **Scenario IDs** — `card_click_tracking` (Launch), `gtm_card_click_tracking`, `aep_card_click_tracking`

6. **Prescriptive** — Add blueprint row in `tracking_blueprint_defaults.py` for `card_click`

7. **Crawl logs** — Per-subtype via existing CTA inventory grouping + `log_cta_click_completion_crawls`

#### Acceptance criteria

- [ ] Scoped audit with `["card_click"]` runs CTA stage only for card inventory rows
- [ ] `discovery_summary` includes `card_click` when cards present on page
- [ ] `probe_crawl` shows `subtype_key=card_click`
- [ ] Scenario rows have `interaction_filter_key: card_click`

---

### 6.2 `image_click`

#### Detection strategy

Image-as-link pattern: clickable image inside or as anchor.

| Signal | Selector / rule |
|--------|-----------------|
| Image link | `a:has(img[src])` |
| Image map / button image | `input[type="image"]`, `button:has(img)` |
| `link_kind` | New resolver kind `image_click` |

**Implementation:**

1. **Collector** — Extend `link_collector.py` or add `image_link_collector.py`:
   - Scan `a:has(img)`, `button:has(img)`, `input[type="image"]`
   - Set `element_metadata.link_kind = "image_click"` or `interaction_kind = "image_click"`

2. **Registry mappings**

   ```json
   {
     "mapping_kind": "link_kind_filter_key",
     "source_key": "image_click",
     "target_key": "image_click",
     "is_active": true
   }
   ```

3. **Audit** — Two options (pick **A** for Wave 1):

   | Option | Approach |
   |--------|----------|
   | **A (recommended)** | Light probe `image_click_probe.py` — max 3 image links, `evaluate_probe_interaction` |
   | B | Extend CTA engine with image-priority resolver |

   Gate: `cta_tracking` (light profile) **or** new `GATE_IMAGE_CLICK_PROBE` under `interaction_probes` (mirrors phone probe).

4. **Pipeline** — If light probe: add to `interaction_probes` runner; if CTA: no pipeline change

5. **Crawl logs** — `log_probe_crawl(stage="interaction_probes", subtype_key="image_click", …)`

#### Acceptance criteria

- [ ] Image links discovered with `interaction_filter_key: image_click`
- [ ] Probe clicks ≤3 visible image controls
- [ ] PASS/FAIL from beacon / dataLayer capture
- [ ] `INTERACTION_CRAWL probe_crawl` for `image_click`

---

## 7. Wave 2 — Hover subtypes

Today only **`hover`** (highlight) is live via `hover_probe.py` — generic `control.hover()` on links/buttons.

### 7.1 Architecture choice

| Approach | Pros | Cons |
|----------|------|------|
| **A. Single `hover_probe` with subtype mode** | One pipeline stage; shared inventory | Large probe file |
| **B. Separate probe per subtype** | Clear ownership | 4 pipeline hooks / runner branches |
| **C. `hover_probe` + subtype classifier post-hover** | One hover action, classify outcome | Harder to test |

**Recommendation:** **A** for Wave 2 — extend `hover_probe.py` with `subtype_key` parameter and post-hover DOM/CSS checks.

### 7.2 `hover_tooltip`

| Step | Detail |
|------|--------|
| Discovery | Inventory rows with `aria-describedby`, `title`, or `data-tooltip`; optional `interaction_kind: hover_tooltip` |
| Audit | Hover control → wait 300–500ms → assert tooltip node visible (`[role="tooltip"]`, `.tooltip`, `[data-popper]`, `#id` from `aria-describedby`) |
| Tracking | Capture beacons during hover + tooltip visible window |
| Gate | `hover_probe`, `execution_profile: light` |
| Scenario ID | `hover_tooltip_tracking` |

### 7.3 `hover_dropdown`

| Step | Detail |
|------|--------|
| Discovery | Nav items with `aria-haspopup="true"`, `.dropdown`, `[data-hover-menu]` |
| Audit | Hover parent → assert child menu `visible` (not click — distinguishes from `dropdown_probe`) |
| Gate | `hover_probe` |
| Note | Document difference from live **`dropdown`** key (click probe) in UI help text |

### 7.4 `hover_animation` & `hover_zoom`

| Step | Detail |
|------|--------|
| Discovery | Elements with CSS `transition`/`animation` on hover, or `transform: scale` |
| Audit | Hover → `page.evaluate` compare computed style before/after (animation-name, transform scale) |
| Tracking | Optional — many sites fire no analytics on pure CSS hover |
| Status | May ship as **WARN**-only when no beacon unless prescriptive contract exists |

### 7.5 Registry changes (hover wave)

For each of `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom`:

```json
{
  "engine_gate": "hover_probe",
  "execution_profile": "light",
  "is_active": true
}
```

Add `interaction_kind_filter_key` mappings where discovery sets `interaction_kind`.

### 7.6 Pipeline & scope

| File | Change |
|------|--------|
| `hover_probe.py` | `run_hover_probe(..., subtype_keys: Optional[Set[str]])` — run only scoped hover subtypes |
| `runner.py` / presets | Pass scoped hover subtype keys from `InteractionScopeRunner` |
| `interaction_crawl_logging.py` | Extend `_STAGE_SUBTYPE_KEYS["hover_probe"]` list |

### 7.7 Acceptance criteria (hover wave)

- [ ] Each hover subtype can be scoped independently: `["hover_tooltip"]` does not run zoom checks
- [ ] `probe_crawl` per subtype with `method=interaction_inventory` or `dom_locator`
- [ ] Cap probes at **3 elements** per subtype (match `MAX_HOVER_PROBES`)

---

## 8. Wave 3 — Scroll subtypes

Today **`scroll`** uses `scroll_depth_analyzer.py` — vertical milestones at 25/50/75/90/100%.

### 8.1 Architecture choice

Create **`backend/services/scroll_probes/`** package (or extend `scroll_depth_analyzer.py`):

```text
scroll_probes/
  __init__.py
  runner.py              # orchestrate by subtype key
  vertical_depth.py      # existing logic (re-export)
  horizontal_scroll.py
  infinite_scroll.py
  sticky_scroll.py
  scroll_reveal.py
  parallax_scroll.py
```

New pipeline stage: **`scroll_probes`** (or keep `scroll_depth` gate and dispatch by scope key).

### 8.2 `horizontal_scroll`

| Step | Detail |
|------|--------|
| Detection | `overflow-x: auto/scroll` containers, `.swiper`, `.slick-track`, `[data-horizontal-scroll]` |
| Audit | `element.evaluate` scrollLeft += N; listen for scroll/interaction beacons |
| Gate | New `GATE_HORIZONTAL_SCROLL` or extend `scroll_depth` with dispatcher |
| Profile | `medium` |

### 8.3 `infinite_scroll`

| Step | Detail |
|------|--------|
| Detection | Tall pages + lazy-load markers (`loading="lazy"`, sentinel divs, “Load more” absent) |
| Audit | Repeated `window.scrollBy(0, viewport)` until network idle or max 5 steps; count new DOM nodes / beacons |
| PASS | At least one scroll analytics event after initial load |
| Profile | `medium` |

### 8.4 `sticky_scroll`

| Step | Detail |
|------|--------|
| Detection | `position: sticky/fixed` header/nav (reuse placement blob from `cta_placement`) |
| Audit | Scroll past threshold → assert element still visible + optional scroll beacon |
| Overlap | `sticky_bar` placement exists — map to `sticky_scroll` filter key |

### 8.5 `scroll_reveal_animation` & `parallax_scroll`

| Step | Detail |
|------|--------|
| Detection | `[data-aos]`, `.reveal`, `.parallax`, `transform: translateY` on scroll |
| Audit | Scroll into view → check class/DOM change + analytics |
| Risk | **Low beacon standardization** — prefer WARN + evidence screenshot over hard FAIL |

### 8.6 Registry changes (scroll wave)

```json
{
  "key": "infinite_scroll",
  "engine_gate": "scroll_depth",
  "execution_profile": "medium",
  "is_active": true
}
```

Alternative: introduce `engine_gate: "scroll_probes"` for all non-vertical subtypes.

### 8.7 Dispatcher pattern (`_run_scroll_depth_analysis`)

Refactor `advanced_analytics_audit_engine._run_scroll_depth_analysis`:

```python
async def _run_scroll_analysis(self, url: str) -> Optional[Dict]:
    scope = self.interaction_scope_runner
    if scope and scope.is_scoped:
        if "scroll" in scope.interaction_scope:
            return await run_vertical_scroll(...)
        if "infinite_scroll" in scope.interaction_scope:
            return await run_infinite_scroll_probe(self.page, url, ...)
        # ...
    return await run_vertical_scroll(...)  # default full audit
```

### 8.8 Crawl logs (scroll wave)

Use `log_scroll_depth_crawl` pattern — generalize to:

```python
log_probe_crawl(
    stage="scroll_depth",
    subtype_key="infinite_scroll",
    method="scroll_sequence",
    matched_count=<steps>,
    probed_count=<beacon_count>,
    extra={"steps": 5, "new_nodes": 12},
)
```

### 8.9 Acceptance criteria (scroll wave)

- [ ] Vertical `scroll` unchanged when only `scroll` scoped
- [ ] `infinite_scroll` scoped audit does not run vertical milestone logic
- [ ] Each scroll subtype emits `probe_crawl`
- [ ] GTM / Launch / AEP modes pass correct `audit_mode` to analyzers

---

## 9. File touchpoint matrix

| Concern | Files |
|---------|-------|
| Registry & mappings | `data/audit_interaction_registry.json`, `audit_interaction_filter_defaults.py` |
| Discovery | `interaction_discovery/collectors/*.py`, `classifier.py`, `collector_registry.py` |
| Placement | `cta_placement.py` (card), new image rules in `link_collector.py` |
| Scope gates | `audit_interaction_scope.py` |
| Pipeline | `audit_pipeline/presets.py`, `pipeline.py` |
| Click audit | `cta_tracking_engine.py`, `inventory_utils.py`, new `image_click_probe.py` |
| Hover audit | `interaction_probes/hover_probe.py`, `runner.py` |
| Scroll audit | `scroll_depth_analyzer.py`, new `scroll_probes/*` |
| Prescriptive | `tracking_blueprint_defaults.py`, `prescriptive_probe.py` |
| Crawl logs | `interaction_crawl_logging.py` |
| Capabilities | `audit_diagnosis_capabilities.py` (automatic when registry live) |
| API validation | `base_routes.py`, `schemas.py` |
| Frontend | `interaction-scope-picker.tsx` (enable chips when supported) |
| Tests | `tests/test_*` per §5.5 |
| Docs | `Interaction-Categories-Technical-Guide.md` §13, `Interaction-Categories-Backend-Logic.md` |

---

## 10. Per-subtype summary table

| Subtype | Proposed gate | Profile | Primary module | Discovery source | Audit method |
|---------|---------------|---------|----------------|------------------|--------------|
| `card_click` | `cta_tracking` | heavy | `cta_tracking_engine` | `placement_id: card_listing` | Click + beacon |
| `image_click` | `interaction_probes` or `cta_tracking` | light | `image_click_probe.py` | `link_kind: image_click` | Click image link |
| `hover_tooltip` | `hover_probe` | light | `hover_probe.py` | `interaction_kind` / ARIA | Hover + assert tooltip |
| `hover_dropdown` | `hover_probe` | light | `hover_probe.py` | `aria-haspopup` | Hover + assert menu |
| `hover_animation` | `hover_probe` | light | `hover_probe.py` | CSS signals | Hover + style diff |
| `hover_zoom` | `hover_probe` | light | `hover_probe.py` | transform/zoom class | Hover + scale check |
| `horizontal_scroll` | `scroll_depth` | medium | `scroll_probes/horizontal_scroll.py` | overflow container | scrollLeft sequence |
| `infinite_scroll` | `scroll_depth` | medium | `scroll_probes/infinite_scroll.py` | page height / lazy | repeated scrollBy |
| `sticky_scroll` | `scroll_depth` | medium | `scroll_probes/sticky_scroll.py` | sticky header detect | scroll + sticky assert |
| `scroll_reveal_animation` | `scroll_depth` | medium | `scroll_probes/scroll_reveal.py` | data-aos / reveal class | scroll into view |
| `parallax_scroll` | `scroll_depth` | medium | `scroll_probes/parallax_scroll.py` | parallax layer | scroll + transform |

---

## 11. Testing & rollout plan

### 11.1 Test URLs (fixture pages)

Maintain an internal list of pages per subtype (or HTML fixtures under `backend/tests/fixtures/interactions/`):

| Subtype | Fixture idea |
|---------|--------------|
| `card_click` | Grid of product cards with “Learn more” |
| `image_click` | Banner image wrapped in `<a>` |
| `hover_tooltip` | Bootstrap / Material tooltip |
| `hover_dropdown` | CSS hover nav menu |
| `infinite_scroll` | Long blog with lazy images |
| `horizontal_scroll` | Product carousel |

### 11.2 Rollout flags

1. Ship registry + discovery only (`discovery_mode=inventory_only`) — verify classification  
2. Enable audit for Launch → GTM → AEP  
3. Enable prescriptive + heal mappings last  

### 11.3 Verification commands

```powershell
cd backend
python -m pytest tests/test_interaction_discovery.py tests/test_audit_pipeline.py tests/test_interaction_crawl_logging.py -o addopts= -q
```

After manual audit, grep logs:

```text
INTERACTION_CRAWL probe_crawl … subtype_key=card_click
```

---

## 12. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Card/image clicks double-counted as `cta` | Strict scope filter + inventory filter before CTA loop |
| Hover subtypes flaky on headless | Increase timeouts; prefer `force=True` hover; max 3 probes |
| Infinite scroll never triggers (consent wall) | Cookie consent before scroll; WARN not FAIL |
| No analytics on CSS-only hover/parallax | Prescriptive optional; status WARN with evidence |
| Registry/DB drift | Single source: JSON → migration script → `get_audit_interaction_filters()` |

---

## 13. Effort estimate (engineering days)

| Wave | Subtypes | Backend | Tests + docs |
|------|----------|---------|--------------|
| 1 | card + image click | 2–3 | 0.5 |
| 2 | 4 hover subtypes | 5–7 | 1 |
| 3 | 5 scroll subtypes | 8–12 | 1.5 |
| **Total** | **11** | **~15–22 days** | **~3 days** |

---

## 14. Next step

Start **Wave 1 — `card_click`**: smallest diff because `card_listing` placement already exists. Concrete first PR:

1. Add `placement_filter_key` mapping `card_listing → card_click`  
2. Flip registry `engine_gate` / `execution_profile`  
3. Filter CTA inventory by `card_click` when scoped  
4. Add tests + crawl log assertion  
5. Update `Interaction-Categories-Technical-Guide.md` §13 row to **Live**

---

*Complements [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) and [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md).*
