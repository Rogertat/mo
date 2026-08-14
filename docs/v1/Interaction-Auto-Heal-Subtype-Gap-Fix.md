# Interaction Auto-Heal — Subtype Gap Fix (9 + 1)

**Version:** 1.0.0
**Date:** 2026-07-02
**Audience:** Backend, frontend, and QA engineers
**Related:** [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) · [Interaction-Auto-Heal-Category-Implementation-Plan.md](./Interaction-Auto-Heal-Category-Implementation-Plan.md) · [Interaction-Backend-Logic-and-Crawling-Mechanics.md](./Interaction-Backend-Logic-and-Crawling-Mechanics.md) · [Auto-Heal.md](./Auto-Heal.md) · [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) · [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md)

---

## 1. Purpose

This document is the **technical-fix** companion for the **9 interaction subtypes** that are *diagnosis-supported but not yet auto-heal-enabled*, plus the **partial `page_load`** path, on **Adobe Launch** and **GTM**.

It supersedes the bullet lists in the Capability Matrix thread and converts them into:

- Per-subtype **problem statement** (why it is `not_completed`).
- Per-subtype **target behavior** for `POST /api/autotag/{adobe|gtm}/trigger-implementation`.
- **Implementation steps** with concrete file changes.
- **Acceptance criteria** and **test plan**.

It does **not** cover AEP Web SDK auto-heal — see [Interaction-Crawl-Heal-Gap-Fix-Guide.md §5](./Interaction-Crawl-Heal-Gap-Fix-Guide.md#5-fix-p2--aep-web-sdk-auto-heal-all-15-keys) for that workstream.

---

## 2. Capability matrix — current state (2026-07-02)

| Platform | Total diagnosis-supported interactions | Auto-heal supported | Auto-heal not yet supported | Completion |
| --- | ---: | ---: | ---: | --- |
| Adobe Launch | 71 | 62 | 9 | Partial |
| GTM | 71 | 62 | 9 | Partial |

The 9 unfinished interactions are **identical** for Launch and GTM because they share the same interaction taxonomy (`interaction_filter_key`) and the same probe layer — only the deploy side (Launch rule vs GTM tag) differs.

| `interaction_filter_key` | Launch status | GTM status |
| --- | --- | --- |
| `horizontal_scroll` | Not completed | Not completed |
| `infinite_scroll` | Not completed | Not completed |
| `sticky_scroll` | Not completed | Not completed |
| `scroll_reveal_animation` | Not completed | Not completed |
| `parallax_scroll` | Not completed | Not completed |
| `hover_animation` | Not completed | Not completed |
| `hover_tooltip` | Not completed | Not completed |
| `hover_dropdown` | Not completed | Not completed |
| `hover_zoom` | Not completed | Not completed |

### 2.1 Special note — `page_load`

| `interaction_filter_key` | Launch status | GTM status |
| --- | --- | --- |
| `page_load` | **Partial** (requires pageload metric + Send Beacon chain + post-heal verify) | **Partial** (scoped GA4/GTM deploy; site embed out of scope) |

`page_load` is treated as a **P0** item alongside the 9 because it is the foundation every other interaction depends on. See [Interaction-Crawl-Heal-Gap-Fix-Guide.md §4](./Interaction-Crawl-Heal-Gap-Fix-Guide.md#4-fix-p1--page_load-auto-heal-closed-loop-launch--gtm) for the high-level architecture; **§3 below extends it with the concrete code steps needed to move it from `Partial` to `Completed`.**

### 2.2 What "diagnosis-supported" and "auto-heal supported" mean here

| Term | Definition |
| --- | --- |
| **diagnosis-supported** | The audit pipeline emits a `scenario_result` row with `interaction_filter_key=<key>` (subtype is wired into the engine/probe) |
| **auto-heal supported** | Selecting the FAIL row, then calling `POST /api/autotag/{adobe|gtm}/trigger-implementation` with `scenario_ids` (or `interaction_filter_keys`) results in a published, scoped deploy + post-heal verify PASS |

The 9 keys above are fully supported for diagnosis but **not yet plumbed through the heal mapping registry → deploy plan → verify loop**.

---

## 3. Fix P0 — `page_load` closed loop on Launch & GTM

### 3.1 Problem recap

`page_load` maps to infrastructure scenarios: `adobe_launch`, `rsid_detection`, `pagename_detection`, `gtm_tag_presence`, `gtm_library_validation`, `ga4_page_view_coverage`, `aep_alloy_*` (out of scope here). Today's auto-heal:

- ✅ Deploys interaction rules (form, CTA, scroll) — irrelevant for `page_load`.
- ⚠️ Surfaces data-layer guidance for some infrastructure rows (manual user action).
- ❌ Does **not** complete the closed loop: **data layer → Launch/GTM rule → Send Beacon / GA4 hit → published container → verified PASS**.

### 3.2 Root-cause summary

| Cause | Location | Fix section |
| --- | --- | --- |
| `page_load` scenarios not in `interaction_requires_rules` the same way as Click/Form/Scroll | `backend/services/heal_interaction_defaults.py` | §3.3 Step 1 |
| `heal_selection_requires_tracking_rules()` returns false for infrastructure-only selection | `backend/services/adobe_heal_plan.py`, `frontend/lib/audit-heal-scenario-registry.ts` | §3.3 Step 2 |
| Heal plan does not inject **pageload metric** + **global rule** + **Send Beacon** when healing `pagename_detection` alone | `backend/services/adobe_heal_plan.py`, `backend/autotag_main.py` | §3.3 Step 3 |
| GTM infrastructure heal limited to tag/variable deploy — not full site embed (CMS out of scope) | `backend/services/gtm_deploy_catalog.py` | §3.3 Step 4 |
| `auto_verify` runs interaction probes but not infrastructure scenarios | `backend/services/adobe_heal_runtime_proof.py`, `backend/services/gtm_heal_runtime_proof.py` | §3.3 Step 5 |

### 3.3 Implementation steps

#### Step 1 — Mark infrastructure scenarios as `requires_rules`

`backend/services/heal_interaction_defaults.py`:

```python
# Add to INTERACTION_REQUIRES_RULES:
INFRASTRUCTURE_REQUIRES_RULES = {
    "adobe_launch",
    "rsid_detection",
    "pagename_detection",
    "send_beacon_validation",
    "gtm_tag_presence",
    "gtm_library_validation",
    "ga4_page_view_coverage",
}

def interaction_requires_rules(scenario_id: str) -> bool:
    if scenario_id in INTERACTION_REQUIRES_RULES:
        return True
    if scenario_id in INFRASTRUCTURE_REQUIRES_RULES:
        return True
    return False
```

Mirror in `frontend/lib/audit-heal-scenario-registry.ts`:

```ts
export const INFRASTRUCTURE_REQUIRES_RULES = new Set([
  "adobe_launch", "rsid_detection", "pagename_detection", "send_beacon_validation",
  "gtm_tag_presence", "gtm_library_validation", "ga4_page_view_coverage",
]);
```

#### Step 2 — Heal-selection gate fix

`backend/services/adobe_heal_plan.py`:

```python
def heal_selection_requires_tracking_rules(selection: list[str]) -> bool:
    """Return True unless selection is exclusively infrastructure scenarios."""
    infra_only = all(s in INFRASTRUCTURE_REQUIRES_RULES for s in selection)
    if infra_only:
        return True  # page_load/infrastructure still needs a rule + beacon
    return True  # default true; only false when no rule is needed (currently nothing)
```

Remove the `return False` branch that gates out infrastructure today.

#### Step 3 — Plan injection: pageload metric + global rule + Send Beacon

`backend/services/adobe_heal_plan.py`:

```python
def infrastructure_heal_requires_pageload_metric(heal_context) -> bool:
    return any(
        s["scenario_id"] in INFRASTRUCTURE_REQUIRES_RULES
        for s in heal_context.selected_scenarios
    )

def build_adobe_deploy_plan(config_data, heal_context):
    plan = ...
    if infrastructure_heal_requires_pageload_metric(heal_context):
        # 1) Ensure pageload metric exists (from Define Goals) else raise 400
        metric = find_or_prompt_pageload_metric(config_data)
        if not metric:
            raise HTTPException(
                status_code=400,
                detail="page_load heal requires a pageload metric in Define Goals. "
                       "Add one (e.g. 'Page View' / 'pageLoad') and retry.",
            )
        plan.metrics.append(metric)

        # 2) Global pageload rule (fires on All Pages - Library Loaded)
        plan.rules.append(build_global_pageload_rule(config_data, metric))

        # 3) Send Beacon so /b/ss/ actually fires
        plan.rules.append(build_send_beacon_rule(config_data, metric))

        plan.skip_global_rule = False  # override any prior false
    return plan
```

For GTM (in `backend/services/gtm_deploy_catalog.py`):

```python
def build_gtm_page_load_plan(heal_context) -> GtmDeployPlan:
    plan = GtmDeployPlan()
    plan.tags.append(build_gtm_ga4_page_view_tag(...))
    plan.triggers.append(build_gtm_all_pages_trigger())
    plan.variables.extend(extract_required_data_layer_variables(heal_context))
    return plan
```

#### Step 4 — Frontend copy + gate

`frontend/components/audit-results-real.tsx`:

- Show infrastructure-specific heal copy when `interaction_filter_key === "page_load"`.
- Block heal when Launch/GTM container not detected on the audited URL.

`frontend/lib/audit-adobe-heal-validation.ts` (new helper):

```ts
export async function assertContainerDetected(source_url: string, platform: "launch"|"gtm"): Promise<void> {
  const detected = await detectContainerOnPage(source_url, platform);
  if (!detected) {
    throw new HealValidationError(
      `${platform === "launch" ? "Adobe Launch" : "GTM"} container not detected on ${source_url}. `
      + "Embed the container snippet on the site before running page_load auto-heal.",
    );
  }
}
```

#### Step 5 — Post-heal verify on infrastructure

`backend/services/adobe_heal_runtime_proof.py`:

```python
async def run_infrastructure_verify(page, scenarios, audit_type="adobe_launch"):
    """Re-run only infrastructure scenarios; compare beacon/pagename state."""
    results = {}
    if "pagename_detection" in scenarios:
        results["pagename"] = await _audit_pagename_detection(page)
    if "send_beacon_validation" in scenarios or "adobe_launch" in scenarios:
        results["beacon"] = await _audit_send_beacon_validation(page)
    return results
```

Wire `auto_verify=True` on the Launch heal request to call this and store `before_health_score` / `after_health_score` on the heal record via `adobe_heal_impact.patch_scenarios_for_heal(...)`.

### 3.4 Acceptance criteria — `page_load`

- [ ] Healing `pagename_detection` alone deploys pageload metric + global rule + Send Beacon.
- [ ] Clear 400 error when pageload metric missing in Define Goals (no silent no-op publish).
- [ ] Post-heal verify moves `pagename_detection` FAIL → PASS when beacon fires.
- [ ] GTM `gtm_tag_presence` / `ga4_page_view_coverage` failures deploy scoped GA4/GTM fixes with rollback.
- [ ] Heal blocked with actionable message when Launch/GTM snippet is missing on audited URL.

---

## 4. Fix P1 — Scroll subtypes (5 interactions)

The 5 scroll subtypes share the **same gap shape**: probes exist, `interaction_filter_key` is persisted on the scenario row, but **no blueprint + no heal scenario mapping + no scoped deploy** is wired.

| `interaction_filter_key` | `scenario_id` | Probe |
| --- | --- | --- |
| `horizontal_scroll` | `horizontal_scroll_tracking` | `_audit_horizontal_scroll` (`scroll_subtype_probes.py:55`) |
| `infinite_scroll` | `infinite_scroll_tracking` | `_audit_infinite_scroll` (`scroll_subtype_probes.py:81`) |
| `sticky_scroll` | `sticky_scroll_tracking` | `_audit_sticky_scroll` (`scroll_subtype_probes.py:99`) |
| `scroll_reveal_animation` | `scroll_reveal_animation_tracking` | `_audit_scroll_reveal` (`scroll_subtype_probes.py`) |
| `parallax_scroll` | `parallax_scroll_tracking` | `_audit_parallax_scroll` (`scroll_subtype_probes.py:153`) |

### 4.1 Common problem

| Layer | Status |
| --- | --- |
| Probe (DOM detection) | ✅ Live in `interaction_probes/scroll_subtype_probes.py` |
| `interaction_filter_key` on row | ✅ Live |
| Blueprint (Launch/GTM/AEP) | ❌ Missing — `tracking_blueprint_defaults.py` has no row for these 5 keys |
| Heal scenario → issue-type mapping | ❌ Missing — `heal_interaction_defaults.py` has no entry |
| `filter_key_to_issue_type` registry | ❌ Missing — `audit_interaction_registry.json` has no entry |
| Scoped deploy (rule + DL + beacon) | ❌ Not generated |
| Runtime proof | ❌ No probe-specific proof action |

### 4.2 Common target behavior

For each subtype, the heal deploy must:

1. **Plan** — Insert a contract-driven rule (Launch) / tag (GTM) firing on the subtype's native event (e.g. `scrollLeft` change, sentinel IntersectionObserver, sticky `position: sticky` pin, reveal intersection, parallax transform delta).
2. **Deploy** — Publish to the target container with a scoped deploy manifest (so rollback removes only these entities).
3. **Verify** — Re-run the subtype probe (DOM action + DL push) and confirm a beacon/collect call fires with the subtype's `datalayer_event_name`.

### 4.3 Shared contract (from [Interaction-Auto-Heal-Category-Implementation-Plan.md §4.4.2](./Interaction-Auto-Heal-Category-Implementation-Plan.md))

All 5 subtypes use `beacon_type: "o"` (`s.tl` other — never `lnk_o`) and `event_trigger_type: scroll`.

| Subtype | `datalayer_event_name` | Trigger condition | Extra fields |
| --- | --- | --- | --- |
| `horizontal_scroll` | `horizontalScroll` | `scrollLeft` delta on overflow-x container | `scroll.axis: horizontal`, `scroll.percent` |
| `infinite_scroll` | `infiniteScroll` | New content appended after bottom reach | `infinite.scrollDepth`, `infinite.batchNumber` |
| `sticky_scroll` | `stickyScroll` | Sticky element reaches pinned state | `sticky.elementId`, `sticky.pinnedAt` |
| `scroll_reveal_animation` | `scrollReveal` | IntersectionObserver reveal milestone | `reveal.elementId`, `reveal.threshold` |
| `parallax_scroll` | `parallaxScroll` | Parallax layer `transform` delta after scroll | `parallax.layerId`, `parallax.speed` |

### 4.4 Implementation steps — scroll subtypes

#### Step 1 — Seed blueprints

`backend/data/tracking_blueprint_defaults.py` — add **15 rows** (5 keys × 3 platforms):

```python
SCROLL_SUBTYPE_BLUEPRINTS = [
    # Launch
    {"interaction_filter_key": "horizontal_scroll",          "platform": "launch", "datalayer_event_name": "horizontalScroll",          "datalayer_root": "scroll",  "event_trigger_type": "scroll", "beacon_type": "o", "required_fields": ["percent"], "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "infinite_scroll",            "platform": "launch", "datalayer_event_name": "infiniteScroll",            "datalayer_root": "scroll",  "event_trigger_type": "scroll", "beacon_type": "o", "required_fields": ["batchNumber"], "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "sticky_scroll",             "platform": "launch", "datalayer_event_name": "stickyScroll",             "datalayer_root": "scroll",  "event_trigger_type": "scroll", "beacon_type": "o", "required_fields": ["pinnedAt"], "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "scroll_reveal_animation",    "platform": "launch", "datalayer_event_name": "scrollReveal",             "datalayer_root": "scroll",  "event_trigger_type": "scroll", "beacon_type": "o", "required_fields": ["threshold"], "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "parallax_scroll",            "platform": "launch", "datalayer_event_name": "parallaxScroll",            "datalayer_root": "scroll",  "event_trigger_type": "scroll", "beacon_type": "o", "required_fields": ["speed"], "issue_types": ["Scroll depth"]},
    # GTM
    {"interaction_filter_key": "horizontal_scroll",          "platform": "gtm",    "datalayer_event_name": "horizontalScroll",          "event_trigger_type": "scroll", "beacon_type": "event", "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "infinite_scroll",            "platform": "gtm",    "datalayer_event_name": "infiniteScroll",            "event_trigger_type": "scroll", "beacon_type": "event", "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "sticky_scroll",             "platform": "gtm",    "datalayer_event_name": "stickyScroll",             "event_trigger_type": "scroll", "beacon_type": "event", "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "scroll_reveal_animation",    "platform": "gtm",    "datalayer_event_name": "scrollReveal",             "event_trigger_type": "scroll", "beacon_type": "event", "issue_types": ["Scroll depth"]},
    {"interaction_filter_key": "parallax_scroll",            "platform": "gtm",    "datalayer_event_name": "parallaxScroll",            "event_trigger_type": "scroll", "beacon_type": "event", "issue_types": ["Scroll depth"]},
    # AEP — out of scope for this doc (see §5 of the gap-fix guide)
]
```

Wire DB seed migration (so deployed instances pick the rows up).

#### Step 2 — Heal scenario mappings

`backend/services/heal_interaction_defaults.py`:

```python
MAPPING_KIND_SCENARIO_ISSUE_TYPE.update({
    "horizontal_scroll_tracking":       ["Scroll depth"],
    "infinite_scroll_tracking":         ["Scroll depth"],
    "sticky_scroll_tracking":           ["Scroll depth"],
    "scroll_reveal_animation_tracking": ["Scroll depth"],
    "parallax_scroll_tracking":         ["Scroll depth"],
})
```

#### Step 3 — Registry `filter_key_to_issue_type`

`backend/data/audit_interaction_registry.json`:

```json
{
  "filter_key_to_issue_type": {
    "horizontal_scroll":          "Scroll depth",
    "infinite_scroll":            "Scroll depth",
    "sticky_scroll":              "Scroll depth",
    "scroll_reveal_animation":    "Scroll depth",
    "parallax_scroll":            "Scroll depth"
  }
}
```

#### Step 4 — Scoped deploy via blueprint

`backend/services/adobe_heal_plan.py` (subtype path):

```python
def build_adobe_subtype_plan(config_data, heal_context, interaction_filter_key: str):
    blueprint = lookup_blueprint(interaction_filter_key, platform="launch")
    plan = AdobeDeployPlan()
    plan.rules.append(build_event_rule(
        event_name=blueprint["datalayer_event_name"],
        trigger=blueprint["event_trigger_type"],
        required_fields=blueprint["required_fields"],
    ))
    plan.data_elements.extend(build_required_data_elements(blueprint["required_fields"]))
    plan.beacon = BeaconSpec(type=blueprint["beacon_type"])  # 'o' → s.tl other
    return plan
```

GTM analog in `backend/services/gtm_deploy_catalog.py`:

```python
def build_gtm_subtype_plan(heal_context, interaction_filter_key: str):
    blueprint = lookup_blueprint(interaction_filter_key, platform="gtm")
    return GtmDeployPlan(
        tags=[build_ga4_event_tag(blueprint)],
        triggers=[build_scroll_trigger(blueprint)],
        variables=extract_required_dl_variables(blueprint),
    )
```

#### Step 5 — Runtime proof

`backend/services/adobe_heal_runtime_proof.py`:

```python
async def prove_scroll_subtype(page, interaction_filter_key: str) -> ProofResult:
    action = SCROLL_SUBTYPE_ACTIONS[interaction_filter_key]
    capture = await capture_tracking_during(page, lambda: action(page))
    return compare_capture_to_blueprint(capture, lookup_blueprint(interaction_filter_key, "launch"))
```

`SCROLL_SUBTYPE_ACTIONS` table (one entry per subtype, each simulates the native DOM event):

```python
SCROLL_SUBTYPE_ACTIONS = {
    "horizontal_scroll":          _drive_horizontal_scroll,           # scrollLeft += 200
    "infinite_scroll":            _drive_infinite_scroll,             # scroll to bottom, wait for new content
    "sticky_scroll":              _drive_sticky_scroll,               # scroll past sticky pin point
    "scroll_reveal_animation":    _drive_scroll_reveal,               # scroll element into viewport
    "parallax_scroll":            _drive_parallax_scroll,             # 300 px scroll on parallax container
}
```

These actions already exist as the probe drivers in `scroll_subtype_probes.py` — reuse them.

### 4.5 Acceptance criteria — scroll subtypes

- [ ] `horizontal_scroll_tracking` FAIL → heal deploys scroll rule → verify PASS.
- [ ] `infinite_scroll_tracking` FAIL → heal deploys InfiniteScroll event rule → verify PASS.
- [ ] `sticky_scroll_tracking`, `scroll_reveal_animation_tracking`, `parallax_scroll_tracking` each heal through same orchestrator.
- [ ] All 5 subtypes emit `interaction_filter_key` (non-null) on the scenario row.
- [ ] Heal produces a **scoped** deploy manifest containing only the subtype's rule + data elements (no full container redeploy).
- [ ] Rollback removes only the manifest-tracked entities.

---

## 5. Fix P1 — Hover subtypes (4 interactions)

The 4 hover subtypes have a different shape from scroll: probes run an **`evaluate_probe_interaction`** path that **already** classifies hover events, but again **no blueprint + no heal scenario mapping + no scoped deploy** is wired.

| `interaction_filter_key` | `scenario_id` | Probe |
| --- | --- | --- |
| `hover_animation` | `hover_animation_tracking` | `hover_subtype_probes._audit_hover_animation` |
| `hover_tooltip` | `hover_tooltip_tracking` | `hover_subtype_probes._audit_hover_tooltip` |
| `hover_dropdown` | `hover_dropdown_tracking` | `hover_subtype_probes._audit_hover_dropdown` |
| `hover_zoom` | `hover_zoom_tracking` | `hover_subtype_probes._audit_hover_zoom` |

### 5.1 Common problem

| Layer | Status |
| --- | --- |
| Probe (DOM detection + DL push capture) | ✅ Live in `interaction_probes/hover_subtype_probes.py` |
| `interaction_filter_key` on row | ✅ Live |
| Blueprint (Launch/GTM/AEP) | ❌ Missing |
| Heal scenario → issue-type mapping | ❌ Missing |
| `filter_key_to_issue_type` registry | ❌ Missing |
| Scoped deploy (rule + DL + beacon) | ❌ Not generated |
| Runtime proof (subtype-specific) | ⚠️ Base hover proof exists; subtype drivers missing |

### 5.2 Common target behavior

For each hover subtype:

1. **Plan** — A `mouseenter`/`mouseover` rule (Launch) or trigger (GTM) wired to fire only when the subtype selector matches (e.g. `[aria-haspopup]` for `hover_dropdown`).
2. **Deploy** — Subtype-specific data layer (`hoverDropdown`, `hover.tooltipText`, etc.) + `s.tl` other beacon (`pe=o`) — hover **never** uses `lnk_o`.
3. **Verify** — Playwright `page.hover(selector)` on a subtype-matching element + capture a tracking event of the subtype's `datalayer_event_name`.

### 5.3 Shared contract (from [Interaction-Auto-Heal-Category-Implementation-Plan.md §6.4.2](./Interaction-Auto-Heal-Category-Implementation-Plan.md))

Base `hover` contract uses `event_trigger_type: mouseover` and `beacon_type: "o"`. Subtypes inherit and add extra fields.

| Subtype | `datalayer_event_name` | Selector focus | Extra fields |
| --- | --- | --- | --- |
| `hover_animation` | `hoverAnimation` | `[class*="animate"]`, `[class*="transition"]` | `hover.subtype: animation` |
| `hover_tooltip` | `hoverTooltip` | `[aria-describedby]`, `[data-tooltip]`, `[title]` | `hover.tooltipText` |
| `hover_dropdown` | `hoverDropdown` | `[aria-haspopup]`, `.dropdown-toggle`, `[data-hover]` | `hover.menuId` |
| `hover_zoom` | `hoverZoom` | `[class*="zoom"]`, `[class*="magnify"]`, `img` | `hover.zoomLevel` |

### 5.4 Implementation steps — hover subtypes

#### Step 1 — Seed blueprints

`backend/data/tracking_blueprint_defaults.py` — add **8 rows** (4 keys × 2 platforms; AEP out of scope):

```python
HOVER_SUBTYPE_BLUEPRINTS = [
    # Launch
    {"interaction_filter_key": "hover_animation", "platform": "launch", "datalayer_event_name": "hoverAnimation", "datalayer_root": "hover", "event_trigger_type": "mouseover", "beacon_type": "o", "required_fields": ["element"], "field_bindings": {"element.text": "element"}, "extra_fields": {"hover.subtype": "animation"}, "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_tooltip",   "platform": "launch", "datalayer_event_name": "hoverTooltip",   "datalayer_root": "hover", "event_trigger_type": "mouseover", "beacon_type": "o", "required_fields": ["element", "hover.tooltipText"], "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_dropdown",  "platform": "launch", "datalayer_event_name": "hoverDropdown",  "datalayer_root": "hover", "event_trigger_type": "mouseover", "beacon_type": "o", "required_fields": ["element", "hover.menuId"],      "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_zoom",      "platform": "launch", "datalayer_event_name": "hoverZoom",      "datalayer_root": "hover", "event_trigger_type": "mouseover", "beacon_type": "o", "required_fields": ["element", "hover.zoomLevel"],   "issue_types": ["Hover"]},
    # GTM
    {"interaction_filter_key": "hover_animation", "platform": "gtm",    "datalayer_event_name": "hoverAnimation", "event_trigger_type": "mouseover", "beacon_type": "event", "extra_fields": {"hover.subtype": "animation"}, "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_tooltip",   "platform": "gtm",    "datalayer_event_name": "hoverTooltip",   "event_trigger_type": "mouseover", "beacon_type": "event", "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_dropdown",  "platform": "gtm",    "datalayer_event_name": "hoverDropdown",  "event_trigger_type": "mouseover", "beacon_type": "event", "issue_types": ["Hover"]},
    {"interaction_filter_key": "hover_zoom",      "platform": "gtm",    "datalayer_event_name": "hoverZoom",      "event_trigger_type": "mouseover", "beacon_type": "event", "issue_types": ["Hover"]},
]
```

> **Product note (carry over from §6 of the Implementation Plan):** many sites do not track hover — surface a `WARN`/blocker in the UI when Define Goals has no Hover metrics.

#### Step 2 — Heal scenario mappings

`backend/services/heal_interaction_defaults.py`:

```python
MAPPING_KIND_SCENARIO_ISSUE_TYPE.update({
    "hover_animation_tracking": ["Hover"],
    "hover_tooltip_tracking":   ["Hover"],
    "hover_dropdown_tracking":  ["Hover"],
    "hover_zoom_tracking":      ["Hover"],
})
```

#### Step 3 — Registry `filter_key_to_issue_type`

`backend/data/audit_interaction_registry.json`:

```json
{
  "filter_key_to_issue_type": {
    "hover_animation": "Hover",
    "hover_tooltip":   "Hover",
    "hover_dropdown":  "Hover",
    "hover_zoom":      "Hover"
  }
}
```

#### Step 4 — Scoped deploy via blueprint

`backend/services/adobe_heal_plan.py`:

```python
def build_adobe_hover_subtype_plan(config_data, heal_context, interaction_filter_key: str):
    blueprint = lookup_blueprint(interaction_filter_key, platform="launch")
    plan = AdobeDeployPlan()
    plan.rules.append(build_event_rule(
        event_name=blueprint["datalayer_event_name"],
        trigger="mouseover",
        selector_condition=SELECTOR_BY_KEY[interaction_filter_key],  # see §5.5
        required_fields=blueprint["required_fields"] + list(blueprint.get("extra_fields", {}).keys()),
    ))
    plan.data_elements.extend(build_required_data_elements(blueprint))
    plan.beacon = BeaconSpec(type="o")  # hover never uses lnk_o
    return plan
```

#### Step 5 — Selector table + runtime proof

`backend/services/interaction_probes/hover_subtype_probes.py` — extract the existing probe selectors into a shared table:

```python
HOVER_SUBTYPE_SELECTORS = {
    "hover_animation": "[class*='animate'], [class*='transition']",
    "hover_tooltip":   "[aria-describedby], [data-tooltip], [title]",
    "hover_dropdown":  "[aria-haspopup], .dropdown-toggle, [data-hover]",
    "hover_zoom":      "[class*='zoom'], [class*='magnify'], img",
}
```

Reuse this table in:

- **Plan:** rule condition (`event.rule.conditions`).
- **Proof:** `adobe_heal_runtime_proof.hover_subtype_proof()` does `page.hover(selector)` on the first matching element and captures the subtype's event.

```python
# adobe_heal_runtime_proof.py
async def prove_hover_subtype(page, interaction_filter_key: str) -> ProofResult:
    selector = HOVER_SUBTYPE_SELECTORS[interaction_filter_key]
    element = await page.query_selector(selector)
    if not element:
        return ProofResult(status="INCONCLUSIVE", reason=f"No {interaction_filter_key} candidate on page")
    capture = await capture_tracking_during(page, lambda: element.hover())
    return compare_capture_to_blueprint(capture, lookup_blueprint(interaction_filter_key, "launch"))
```

For dropdowns, add a `post_hover_check` that waits for the menu element to appear before stopping capture (mirrors how `hover_dropdown` is detected today).

### 5.5 Selector-by-key map

```python
SELECTOR_BY_KEY = {
    "hover_animation": "[class*='animate'], [class*='transition']",
    "hover_tooltip":   "[aria-describedby], [data-tooltip], [title]",
    "hover_dropdown":  "[aria-haspopup], .dropdown-toggle, [data-hover]",
    "hover_zoom":      "[class*='zoom'], [class*='magnify'], img",
}
```

### 5.6 Acceptance criteria — hover subtypes

- [ ] `hover_animation_tracking` FAIL → heal deploys hover animation rule → verify PASS.
- [ ] `hover_tooltip_tracking` FAIL → heal deploys hover tooltip rule + `hover.tooltipText` data element → verify PASS.
- [ ] `hover_dropdown_tracking` FAIL → heal deploys hover dropdown rule + `post_hover_check` in proof → verify PASS.
- [ ] `hover_zoom_tracking` FAIL → heal deploys hover zoom rule + `hover.zoomLevel` data element → verify PASS.
- [ ] All 4 subtypes emit `interaction_filter_key` (non-null) on the scenario row.
- [ ] Heal produces a **scoped** deploy manifest containing only the subtype's rule + data elements.
- [ ] UI surfaces WARN when Define Goals has no Hover metric for the audited site.

---

## 6. Capability API — flip the flags

The `GET /api/diagnosis/capabilities` endpoint today reports all 71 keys as `supported: true` for Launch and GTM. After the fixes above, split into `diagnosis_supported` and `heal_supported` and flip `heal_supported` to `true` only when the corresponding Steps in §3–§5 ship.

`backend/services/audit_diagnosis_capabilities.py`:

```python
HEAL_SUPPORTED_KEYS_LAUNCH = {
    "page_load", "scroll", "cta", "text_link", "logo_home", "hero_banner",
    "popup", "form", "search", "click_phone", "click_whatsapp",
    "dropdown", "location", "click_to_top", "hover",
    # Subtypes — added as Steps in §4 and §5 ship:
    "horizontal_scroll", "infinite_scroll", "sticky_scroll",
    "scroll_reveal_animation", "parallax_scroll",
    "hover_animation", "hover_tooltip", "hover_dropdown", "hover_zoom",
}
HEAL_SUPPORTED_KEYS_GTM = HEAL_SUPPORTED_KEYS_LAUNCH  # same taxonomy

def capabilities_response(audit_type: str):
    return {
        "key": k,
        "diagnosis_supported": True,            # already true for all 71
        "heal_supported": (
            k in HEAL_SUPPORTED_KEYS_LAUNCH
            if audit_type == "adobe_launch"
            else k in HEAL_SUPPORTED_KEYS_GTM
        ),
    }
```

Consume in `frontend/components/interaction-scope-picker.tsx` to disable chips for keys where `heal_supported: false`.

---

## 7. Files to create / modify (summary)

| File | Action | Section |
| --- | --- | --- |
| `backend/services/heal_interaction_defaults.py` | Add infrastructure + 9 subtype `requires_rules` / `scenario_issue_type` entries | §3.3, §4.4, §5.4 |
| `backend/services/adobe_heal_plan.py` | `infrastructure_heal_requires_pageload_metric`, `build_adobe_subtype_plan`, `build_adobe_hover_subtype_plan` | §3.3, §4.4, §5.4 |
| `backend/services/gtm_deploy_catalog.py` | `build_gtm_page_load_plan`, `build_gtm_subtype_plan` | §3.3, §4.4 |
| `backend/services/interaction_probes/scroll_subtype_probes.py` | Reuse probe drivers as proof actions | §4.4 |
| `backend/services/interaction_probes/hover_subtype_probes.py` | Export `HOVER_SUBTYPE_SELECTORS` | §5.4 |
| `backend/services/adobe_heal_runtime_proof.py` | `run_infrastructure_verify`, `prove_scroll_subtype`, `prove_hover_subtype` | §3.3, §4.4, §5.4 |
| `backend/services/gtm_heal_runtime_proof.py` | `prove_gtm_page_load`, `prove_gtm_subtype` | §3.3, §4.4 |
| `backend/services/audit_diagnosis_capabilities.py` | Split `diagnosis_supported` / `heal_supported` | §6 |
| `backend/data/tracking_blueprint_defaults.py` | Add 23 blueprint rows (5 scroll + 4 hover + page_load sanity) × 2 platforms | §3.3, §4.4, §5.4 |
| `backend/data/audit_interaction_registry.json` | Add 10 `filter_key_to_issue_type` rows | §4.4, §5.4 |
| `frontend/lib/audit-heal-scenario-registry.ts` | Add `INFRASTRUCTURE_REQUIRES_RULES` | §3.3 |
| `frontend/lib/audit-adobe-heal-validation.ts` | `assertContainerDetected` | §3.3 |
| `frontend/components/audit-results-real.tsx` | page_load copy + container-missing block | §3.3 |
| `frontend/components/interaction-scope-picker.tsx` | Disable heal when `heal_supported: false` | §6 |

### New files

| File | Purpose |
| --- | --- |
| `backend/tests/test_infrastructure_heal_plan.py` | page_load plan + 400 on missing metric |
| `backend/tests/test_scroll_subtype_heal.py` | 5 scroll subtypes × 2 platforms |
| `backend/tests/test_hover_subtype_heal.py` | 4 hover subtypes × 2 platforms |
| `backend/tests/test_capabilities_split.py` | `heal_supported` truthfulness per key |

---

## 8. Implementation priority

| Priority | Item | Effort | User impact |
| --- | --- | --- | --- |
| **P0** | `page_load` closed loop (§3) | M (3–5 days) | Beacon + pagename heal actually fix the page |
| **P0** | Capabilities API split (§6) | S (½ day) | UI stops over-promising |
| **P1** | 5 scroll subtypes (§4) | M (3–4 days) | horizontal / infinite / sticky / reveal / parallax heal |
| **P1** | 4 hover subtypes (§5) | M (3–4 days) | hover_animation / tooltip / dropdown / zoom heal |
| **P2** | Capabilities UI chip disable (§6) | S | UX polish |

**Recommended order:** §6 (capabilities split) → §3 (page_load) → §4 (scroll) → §5 (hover).

---

## 9. Test plan (QA checklist)

### 9.1 `page_load`

1. Connect Launch with `pagename_detection` FAIL on a page.
2. Heal → confirm plan includes pageload metric + global rule + Send Beacon.
3. Re-audit → `pagename_detection` PASS.
4. Repeat with no pageload metric in Define Goals → expect 400 with actionable message.
5. Repeat on a page where Launch snippet is missing → heal blocked with clear copy.

### 9.2 Scroll subtypes (Launch + GTM)

For each of the 5 keys, on each platform:

1. Start audit scoped to the subtype → expect `interaction_filter_key` populated.
2. Select FAIL row → Auto Heal.
3. Confirm deploy manifest includes **only** the subtype's rule + data elements.
4. Re-audit → row PASS.
5. Roll back → entities removed, row returns to FAIL.

### 9.3 Hover subtypes (Launch + GTM)

For each of the 4 keys, on each platform:

1. Ensure Define Goals has a Hover metric (or accept WARN).
2. Audit scoped to subtype → expect `interaction_filter_key` populated.
3. Select FAIL row → Auto Heal → scoped rule + DL contract deployed.
4. Verify with `page.hover()` → tracking captured.
5. Rollback → entities removed.

### 9.4 Capabilities API

```bash
curl -s "$BASE/api/diagnosis/capabilities?audit_type=adobe_launch" \
  | jq '.[] | select(.key=="horizontal_scroll") | {key, diagnosis_supported, heal_supported}'
```

Expect `heal_supported: false` before §4 ships, `true` after.

---

## 10. Reference — engine gates and probe locations

| `interaction_filter_key` | `engine_gate` | Probe / engine |
| --- | --- | --- |
| `page_load` | `infrastructure_audit` | `advanced_analytics_audit_engine`, `gtm_audit_engine` |
| `horizontal_scroll` | `scroll_depth` | `scroll_subtype_probes._audit_horizontal_scroll` |
| `infinite_scroll` | `scroll_depth` | `_audit_infinite_scroll` |
| `sticky_scroll` | `scroll_depth` | `_audit_sticky_scroll` |
| `scroll_reveal_animation` | `scroll_depth` | `_audit_scroll_reveal` |
| `parallax_scroll` | `scroll_depth` | `_audit_parallax_scroll` |
| `hover_animation` | `hover_probe` | `hover_subtype_probes._audit_hover_animation` |
| `hover_tooltip` | `hover_probe` | `hover_subtype_probes._audit_hover_tooltip` |
| `hover_dropdown` | `hover_probe` | `hover_subtype_probes._audit_hover_dropdown` |
| `hover_zoom` | `hover_probe` | `hover_subtype_probes._audit_hover_zoom` |

Scope gating: `backend/services/audit_interaction_scope.py`
Seed keys: `backend/services/audit_interaction_filter_defaults.py`
Blueprint registry: `backend/data/tracking_blueprint_defaults.py`
Heal registry: `backend/services/heal_interaction_defaults.py`

---

## 11. Document maintenance

Update this guide when:

- Any of the 9 subtypes' `heal_supported` flag flips to `true`.
- `page_load` heal is verified end-to-end on a real Launch/GTM container.
- New subtypes are added to the registry and need similar fixes.
- AEP auto-heal parity is reached for these 9 keys (see [Interaction-Crawl-Heal-Gap-Fix-Guide.md §5](./Interaction-Crawl-Heal-Gap-Fix-Guide.md#5-fix-p2--aep-web-sdk-auto-heal-all-15-keys)).

**Owner:** Platform / Diagnose squad
**Last reviewed:** 2026-07-02