# Launch Auto-Heal — Modular Architecture Plan

**Version:** 1.0.0  
**Date:** 2026-07-06  
**Status:** Plan only — no implementation until approved  
**Audience:** Backend engineers, architects, QA  
**Related:** [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) · [Interaction-Auto-Heal-Dynamic-Fix-Guide.md](./Interaction-Auto-Heal-Dynamic-Fix-Guide.md) · [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) · [tracking-discovery/07-Heal-Deploy-Integration.md](./tracking-discovery/07-Heal-Deploy-Integration.md)

---

## 1. Purpose

Restructure Adobe Launch Auto-Heal into a dedicated package under `backend/services/launch_auto_heal/`, organized by **interaction family**, while keeping one **dynamic** resolver (no per-subtype heal functions).

This plan covers:

1. Current-state analysis  
2. Interaction classification (taxonomy → coarse heal bucket)  
3. Target folder structure  
4. Per-interaction technical design  
5. Phased backend implementation roadmap  
6. Migration and risk controls  

**Out of scope for this plan:** AEP Web SDK heal, GTM heal (separate `gtm_auto_heal/` later), frontend UI changes.

---

## 2. Current-state analysis

### 2.1 Where heal logic lives today

| Layer | Files | Responsibility |
|-------|-------|----------------|
| **Deploy execution** | `autotag_main.py` (~8k lines) | Reactor upsert: data elements, rules, library publish, heal rollback |
| **Deploy planning** | `adobe_heal_plan.py`, `adobe_heal_metrics.py` | Scope Define Goals to selected audit rows |
| **Scenario routing** | `adobe_heal_scenario_registry.py`, `heal_interaction_defaults.py` | `scenario_id` → issue type → coarse interaction |
| **Contract bridge** | `adobe_heal_contract.py` | `expected_contract` → goals + Launch beacon intent |
| **Gap resolution** | `heal_gap_resolver.py` | `gap_code` → `HealFixAction[]` (platform-aware) |
| **Orchestration** | `interaction_heal_orchestrator.py` | Row validate → resolve → deploy → proof → score delta |
| **Rule shape** | `adobe_launch_rule_components.py` | Event → Set Variables → Send Beacon → Clear Variables |
| **Proof / history** | `adobe_heal_runtime_proof.py`, `adobe_heal_history.py` | Post-deploy verification, manifest persistence |
| **Routes** | `routers/autotag_routes.py` | `POST /adobe/trigger-implementation`, heal context |
| **Frontend** | `audit-auto-heal-service.ts`, `audit-heal-goals-resolver.ts` | Prereq checks, scoped goals, progress polling |

### 2.2 Problems motivating the refactor

| Problem | Impact |
|---------|--------|
| Heal code split across 10+ root-level `services/` files | Hard to navigate; no clear ownership boundary |
| `autotag_main.py` owns both greenfield deploy and heal deploy | Heal changes risk breaking standard autotag |
| Coarse heal buckets collapse 71 subtypes | Subtype-specific trigger/beacon/proof differences are implicit |
| No package-level index or per-interaction spec | Onboarding and QA lack a single map |
| Tests scattered | `test_heal_*`, `test_interaction_heal_orchestrator`, adobe tests |

### 2.3 What already works (do not rewrite)

- **Dynamic Fix Guide pattern:** `heal_gap_resolver.resolve_heal_actions()` is subtype-agnostic; contracts drive payloads.  
- **DB-backed mappings:** `heal_interaction_mappings` + `audit_interaction_registry.json`.  
- **Three-module deploy flow:** Orchestration → Library publish → Verification (see Adobe-Launch-Heal-Deploy-Modules).  
- **Send Beacon chain:** `adobe_launch_rule_components.py` is the single rule-component builder.

---

## 3. Interaction classification

### 3.1 Two-level model

```mermaid
flowchart LR
    subgraph discovery [Discovery layer — 71 filter keys]
        FK[interaction_filter_key]
    end
    subgraph taxonomy [Taxonomy — 12 categories]
        TC[taxonomy_category_key]
    end
    subgraph heal [Heal layer — 7 coarse buckets]
        HB[Coarse heal bucket]
    end
    FK --> TC
    TC --> HB
    FK -->|filter_key_to_issue_type| IT[issue_type]
    IT --> HB
```

| Layer | Count | Source | Example |
|-------|-------|--------|---------|
| **Filter key** | 71 | `audit_interaction_registry.json` → `filter_keys` | `hover_dropdown`, `click_phone` |
| **Taxonomy category** | 12 | `taxonomy_category_key` on each filter key | `click`, `hover`, `scroll` |
| **Issue type** | ~20 | `filter_key_to_issue_type` mappings | `Button / CTA`, `Internal search` |
| **Coarse heal bucket** | 7 | `heal_interaction_defaults.py` | `Click`, `Form`, `Page Load` |

### 3.2 Taxonomy categories → coarse heal buckets

| Taxonomy `taxonomy_category_key` | Filter keys (count) | Coarse heal bucket | Launch rules required? |
|-----------------------------------|---------------------|--------------------|------------------------|
| `page_lifecycle` | 1 (`page_load`) + 18 infra `scenario_id`s | **Page Load** | Infra only (no interaction rules) |
| `click` | 9 | **Click** | Yes |
| `hover` | 5 | **Hover** | Yes |
| `scroll` | 6 | **Scroll** | Yes |
| `input` | 8 (includes `form`, `search`) | **Form** or **Search** | Yes |
| `selection` | 7 | **Click** | Yes |
| `popup_overlay` | 6 | **Click** | Yes |
| `navigation` | 6 | **Click** | Yes |
| `gesture` | 5 | **Hover** | Yes |
| `media` | 6 | **Video** | Yes |
| `feedback` | 6 | **Click** | Yes |
| `authentication` | 6 | **Form** | Yes |

### 3.3 Coarse heal bucket reference

| Coarse bucket | Canonical triggers | Default beacon (`pe`) | DL path root | Proof strategy |
|---------------|-------------------|----------------------|--------------|----------------|
| **Page Load** | `pageload` | `page` (`s.t()`) | `page` | Pageload beacon on URL reload |
| **Click** | `click`, `interaction` | `lnk_o` or `o` (element-driven) | `internalcampaign`, `interaction` | Click element + capture `/b/ss/` |
| **Scroll** | `scroll`, `interaction` | `o` | `scroll` | Scroll to depth threshold |
| **Search** | `click`, `submit`, `pageload` | `o` | `search`, `searches` | Submit search form |
| **Form** | `focus`, `submit`, `blur`, `change` | `o` | `form` | Phase-specific (start/submit/error) |
| **Hover** | `mouseover`, `click`, `interaction` | `o` | `interaction` | Hover target element |
| **Video** | `click`, `pageload`, `interaction` | `o` | `video` | Play/pause media element |

### 3.4 Infrastructure scenarios (Page Load family)

These bypass interaction rules and heal Launch/Analytics **presence** only:

`adobe_launch`, `aep_alloy_launch`, `adobe_analytics_beacons`, `adobe_analytics_js`, `rsid_detection`, `pagename_detection`, `multiple_report_suite`, `multiple_server_calls`, `gtm_tag_presence`, `gtm_library_validation`, `gtm_error_detection`, `page404_error_tagging`, AEP infra scenarios.

Handled by: `launch_infrastructure_scenario_ids()` + pageload metric scoping in `adobe_heal_plan.py`.

---

## 4. Target package structure

```
backend/services/launch_auto_heal/
│
├── __init__.py                         # Public API re-exports (backward compat)
├── README.md                           # Package index
│
├── core/                               # Interaction-agnostic shared logic
│   ├── __init__.py
│   ├── gap_resolver.py                 # ← heal_gap_resolver.py
│   ├── contract_bridge.py              # ← adobe_heal_contract.py
│   ├── deploy_plan.py                  # ← adobe_heal_plan.py
│   ├── metrics_matcher.py              # ← adobe_heal_metrics.py
│   ├── scenario_registry.py            # ← adobe_heal_scenario_registry.py
│   ├── history.py                      # ← adobe_heal_history.py
│   ├── runtime_proof.py                # ← adobe_heal_runtime_proof.py
│   ├── validation_logging.py           # ← adobe_heal_validation_logging.py
│   ├── impact.py                       # ← adobe_heal_impact.py
│   └── rule_components.py              # thin facade → adobe_launch_rule_components
│
├── orchestrator/
│   ├── __init__.py
│   ├── interaction_heal_orchestrator.py  # ← interaction_heal_orchestrator.py
│   └── deploy_orchestrator.py            # NEW — extracted from autotag_main heal path
│
├── deploy/                               # Reactor API operations (extracted)
│   ├── __init__.py
│   ├── data_elements.py                  # heal-aware create/update
│   ├── rules.py                          # heal-aware create/update
│   ├── library_publish.py              # staging publish gate
│   ├── rollback.py                       # manifest-driven rollback
│   └── manifest.py                       # deploy_manifest helpers
│
├── interactions/                         # One folder per coarse heal bucket
│   ├── __init__.py
│   ├── base.py                           # InteractionHealProfile protocol
│   ├── registry.py                       # Load profiles from config
│   │
│   ├── page_load/
│   │   ├── profile.py                    # Infra + pageload metric rules
│   │   └── TECHNICAL.md
│   ├── click/
│   │   ├── profile.py
│   │   └── TECHNICAL.md
│   ├── scroll/
│   │   ├── profile.py
│   │   └── TECHNICAL.md
│   ├── search/
│   │   ├── profile.py
│   │   └── TECHNICAL.md
│   ├── form/
│   │   ├── profile.py
│   │   └── TECHNICAL.md
│   ├── hover/
│   │   ├── profile.py
│   │   └── TECHNICAL.md
│   └── video/
│       ├── profile.py
│       └── TECHNICAL.md
│
└── config/
    └── interaction_profiles.json         # Config-driven profiles (no hardcoded subtypes)
```

### 4.1 Design rules

1. **No per-subtype Python modules** — 71 filter keys resolve through `interaction_profiles.json` + blueprint registry.  
2. **Each `interactions/<bucket>/profile.py` ≤ 200 lines** — only bucket-specific overrides (beacon default, proof driver hook, form phase handling).  
3. **Each file ≤ 350 lines** (project rule) — split `deploy_orchestrator.py` if needed.  
4. **Backward-compatible imports** — old paths re-export from `services/adobe_heal_*.py` shims during migration.  
5. **JSON spec per bucket** in `docs/spec/launch_auto_heal/` after implementation (per project rules).

### 4.2 `InteractionHealProfile` contract

```python
@dataclass(frozen=True)
class InteractionHealProfile:
    coarse_bucket: str                    # "Click", "Scroll", ...
    allowed_triggers: frozenset[str]
    default_beacon_type: str                # "page" | "lnk_o" | "o"
    datalayer_path_roots: frozenset[str]
    requires_send_beacon: bool
    requires_data_layer: bool
    proof_driver_key: str                   # maps to runtime_proof_runner driver
    infrastructure_only: bool = False       # Page Load infra scenarios
```

Profiles are loaded from `config/interaction_profiles.json`, validated at startup, and matched via `scenario_registry.derive_interaction_type()`.

---

## 5. Per-interaction technical design

### 5.1 Page Load (`interactions/page_load/`)

**Scope:** Global pageload beacon + Launch/Analytics infrastructure.

| Aspect | Design |
|--------|--------|
| **Audit scenarios** | `page_load`, `adobe_launch`, `adobe_analytics_js`, `rsid_detection`, `pagename_detection`, `page404_error_tagging`, etc. |
| **Heal actions** | Ensure global page rule (Event: `pageLoad` / DOM Ready) → Set Variables → Send Beacon (`page`) |
| **Gap codes** | `missing_tracking` → pageload rule; infra FAIL → extension + embed only |
| **Deploy** | `skip_global_rule=False` for pageload metric; infra heals may skip interaction rules |
| **Proof** | Reload URL; assert `s.t()` page beacon with `pageName` / RSID |
| **Key modules** | `adobe_launch_pageload_baseline.py`, `deploy_plan.infrastructure_heal_requires_pageload_metric` |
| **Blockers** | Missing RSID, Launch script not on site, no pageload metric in goals |

**Implementation notes:**
- Extract pageload rule logic from `autotag_main.create_rules` global rule branch.
- Profile sets `infrastructure_only=True` for infra scenario_ids.

---

### 5.2 Click (`interactions/click/`)

**Scope:** CTA, navigation, selection, overlay, feedback — anything mapped to `Button / CTA` or `Navigation` issue types.

| Aspect | Design |
|--------|--------|
| **Subtype examples** | `button_click`, `cta`, `image_click`, `menu_navigation`, `modal_interaction`, `toast_notifications` |
| **Triggers** | `click`, `interaction` |
| **Beacon** | `<a href>` → `lnk_o`; button/div → `o` via `decide_beacon_type()` |
| **Rule chain** | Data Layer Push event condition → Set Variables → Send Beacon → Clear |
| **Gap codes** | All 8 gap codes supported via `gap_resolver` |
| **Proof** | Replay click on `element_context.placement_id`; correlation eVar in beacon |
| **Key probes** | `cta_tracking_engine`, `navigation_probe`, `popup_overlay_probe`, `selection_probe` |

**Implementation notes:**
- Largest bucket (40+ subtypes); profile is config-only differentiation.
- `click_phone` / `click_whatsapp` reuse light proof driver (already in `adobe_heal_runtime_proof.py`).

---

### 5.3 Scroll (`interactions/scroll/`)

**Scope:** Vertical, horizontal, infinite, sticky, parallax, scroll-reveal.

| Aspect | Design |
|--------|--------|
| **Subtype examples** | `scroll`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll` |
| **Triggers** | `scroll`, `interaction` |
| **Beacon** | Always `o` — never `link` |
| **Rule chain** | Custom event or scroll listener → Set Variables (depth %) → Send Beacon |
| **Gap codes** | `wrong_beacon_type` common when site uses link beacon for scroll |
| **Proof** | Programmatic scroll to configured depth; wait for scroll event beacon |
| **Key modules** | `scroll_depth_analyzer.py`, `scroll_probes/` |

**Implementation notes:**
- Scroll proof driver needs configurable depth threshold from `expected_contract`.
- Multiple scroll subtypes share one Launch rule per metric (not per subtype).

---

### 5.4 Search (`interactions/search/`)

**Scope:** Internal site search (`search` filter key, `internal_search_tracking` scenario).

| Aspect | Design |
|--------|--------|
| **Triggers** | `click`, `submit`, `pageload` (results page) |
| **DL roots** | `search`, `searches` |
| **Beacon** | `o` for search submit; optional pageload for results page |
| **Rule chain** | Search submit event + optional results page load rule |
| **Proof** | Fill search input, submit, capture search term eVar |
| **Key probes** | `internal_search_probe.py` |

**Implementation notes:**
- Split from `input` taxonomy because heal bucket and path roots differ from Form.
- May produce **two rules** per search metric (submit + results).

---

### 5.5 Form (`interactions/form/`)

**Scope:** Form lifecycle phases + authentication inputs.

| Aspect | Design |
|--------|--------|
| **Subtype examples** | `form`, `text_input`, `login_tracking`, `otp_verification` |
| **Scenario pattern** | `form_tracking_{index}_{phase}` → `formstart`, `formsubmit`, `fielderror`, etc. |
| **Triggers** | `focus`, `submit`, `blur`, `change`, `click` |
| **Beacon** | `o` for all phases |
| **Rule chain** | One rule per form phase metric |
| **Gap codes** | `missing_field` frequent (field-level eVars) |
| **Proof** | Phase-specific: focus first field, submit form, trigger validation error |
| **Key modules** | `form_tracking_engine.py`, `form_phase_trigger_types_map()` |

**Implementation notes:**
- `parse_form_tracking_scenario()` stays in `scenario_registry`.
- Profile exposes `form_phase_handlers` map in config.

---

### 5.6 Hover (`interactions/hover/`)

**Scope:** Hover highlight, tooltip, dropdown, zoom, animation + gesture bucket overlap.

| Aspect | Design |
|--------|--------|
| **Subtype examples** | `hover`, `hover_tooltip`, `hover_dropdown`, `swipe`, `long_press` |
| **Triggers** | `mouseover`, `click`, `interaction` |
| **Beacon** | Always `o` |
| **Rule chain** | Mouseover / custom hover event → Set Variables → Send Beacon |
| **Proof** | `page.hover(selector)` + short wait for beacon |
| **Key probes** | `hover_probe.py`, `hover_subtype_probes.py`, `gesture_probe.py` |

**Implementation notes:**
- Gesture subtypes (`swipe`, `pinch_zoom`) map to Hover coarse bucket per `heal_interaction_defaults`.
- Proof timing is sensitive — profile sets `proof_wait_ms`.

---

### 5.7 Video (`interactions/video/`)

**Scope:** Video play/pause, hero media, gallery, lightbox, image zoom.

| Aspect | Design |
|--------|--------|
| **Subtype examples** | `video_play`, `hero_banner`, `gallery_interaction`, `image_zoom` |
| **Triggers** | `click`, `pageload`, `interaction` |
| **DL roots** | `video` |
| **Beacon** | `o` |
| **Rule chain** | Media interaction event → Set Variables (media name, duration) → Send Beacon |
| **Proof** | Click play button or trigger video `play` event |
| **Key probes** | `hero_media_probe.py` |

**Implementation notes:**
- Hero banner may overlap Click bucket in taxonomy (`media` category) but heal bucket is Video.
- Autoplay scenarios may need pageload + interaction dual rules.

---

## 6. End-to-end flow (target)

```mermaid
sequenceDiagram
    participant UI as Audit UI
    participant Orch as launch_auto_heal.orchestrator
    participant Reg as interactions.registry
    participant Gap as core.gap_resolver
    participant Plan as core.deploy_plan
    participant Dep as deploy.*
    participant Proof as core.runtime_proof

    UI->>Orch: heal request (rows + heal_context)
    Orch->>Reg: derive_interaction_type(row) → profile
    Orch->>Gap: resolve_heal_actions(ctx)
    Gap-->>Orch: HealFixAction[]
    Orch->>Plan: build_adobe_deploy_plan(scoped goals)
    Plan-->>Orch: scoped_project_data + actions
    Orch->>Dep: upsert data_elements + rules
    Dep->>Dep: publish_launch_library_to_staging
    Orch->>Proof: run profile.proof_driver_key
    Proof-->>Orch: ProofReport
    Orch-->>UI: HealJobResult + score_delta
```

---

## 7. Phased implementation roadmap

### Phase 0 — Plan approval (current)

- [ ] Review this document  
- [ ] Confirm coarse bucket list (7) vs taxonomy folders (12)  
- [ ] Confirm `autotag_main.py` extraction scope  

### Phase 1 — Scaffold + move core (low risk)

**Goal:** Create package skeleton; move files with re-export shims.

| Task | Files | Est. |
|------|-------|------|
| Create `launch_auto_heal/` tree | `__init__.py`, `README.md` | 0.5d |
| Move 8 `adobe_heal_*.py` → `core/` | git mv + shim imports | 1d |
| Move `heal_gap_resolver.py` → `core/gap_resolver.py` | shim | 0.5d |
| Move `interaction_heal_orchestrator.py` → `orchestrator/` | shim | 0.5d |
| Update test imports | `tests/test_heal_*` | 0.5d |
| Add `config/interaction_profiles.json` | seed from `heal_interaction_defaults.py` | 1d |

**Exit criteria:** All existing heal tests pass; no behavior change.

### Phase 2 — Interaction profiles (medium risk)

**Goal:** Config-driven profiles; `interactions/registry.py` resolves bucket.

| Task | Est. |
|------|------|
| Define `InteractionHealProfile` + JSON schema | 0.5d |
| Implement 7 `profile.py` modules (stubs → full) | 2d |
| Wire `registry.get_profile(row)` into orchestrator | 1d |
| Write `TECHNICAL.md` per interaction folder | 1d |
| Add `docs/spec/launch_auto_heal/*.json` specs | 1d |

**Exit criteria:** Orchestrator logs resolved profile per row; profiles unit-tested.

### Phase 3 — Extract deploy from autotag_main (high risk)

**Goal:** `launch_auto_heal/deploy/` owns Reactor heal operations.

| Task | Est. |
|------|------|
| Extract `create_data_elements` heal branches | 2d |
| Extract `create_rules` + `_heal_update_existing_rule` | 2d |
| Extract `publish_launch_library_to_staging` heal path | 1d |
| Extract rollback (`publish_launch_rollback*`) | 1d |
| `deploy_orchestrator.py` coordinates steps 0–6 | 1d |
| `autotag_main.py` delegates to `deploy_orchestrator` | 1d |

**Exit criteria:** Full heal E2E on staging property; `autotag_main.py` reduced by ~1,500 lines.

### Phase 4 — Per-interaction proof drivers (medium risk)

**Goal:** Each profile registers a proof driver; close verify loop.

| Task | Est. |
|------|------|
| Proof driver interface in `runtime_proof.py` | 0.5d |
| Implement drivers: page_load, click, scroll, form, search, hover, video | 3d |
| Wire correlation eVar + negative control | 1d |
| Integrate `audit_step_tracker.log_auto_heal_step` | 0.5d |

**Exit criteria:** Runtime proof passes for MVP subtypes per bucket (see §8).

### Phase 5 — Cleanup + docs (low risk)

| Task | Est. |
|------|------|
| Remove import shims (deprecation window) | 0.5d |
| Update `docs/tracking-discovery/08-Program-Structure-and-File-Map.md` | 0.5d |
| Add integration test per coarse bucket | 2d |

---

## 8. MVP subtype coverage per bucket

Prioritize proof drivers and blueprints for these subtypes first:

| Bucket | MVP subtypes | Scenario IDs |
|--------|-------------|--------------|
| Page Load | pageload + infra | `adobe_launch`, `pagename_detection` |
| Click | CTA + phone | `button_click_tracking`, `click_to_phone_tracking` |
| Scroll | vertical depth | `scroll_depth_tracking` |
| Search | internal search | `internal_search_tracking` |
| Form | start + submit | `form_tracking_0_formstart`, `form_tracking_0_formsubmit` |
| Hover | basic hover | `hover_interaction_tracking` |
| Video | play/pause | `video_play_pause_tracking` |

Remaining subtypes inherit the same profile until blueprint gaps are closed (`gap_code: no_blueprint`).

---

## 9. Gap code → action matrix (all interactions)

| `gap_code` | Launch action | Site change? |
|------------|---------------|--------------|
| `missing_tracking` | `launch_rule` + `launch_send_beacon` + optional `datalayer_snippet` | Sometimes |
| `missing_datalayer` | `launch_rule` on custom event | Often (CMS push) |
| `wrong_event` | Update rule event condition | No |
| `wrong_beacon_type` | Fix Send Beacon `beaconType` | No |
| `missing_field` | Add `launch_data_element` for paths | No |
| `duplicate_tracking` | Single-fire guard on rule | No |
| `no_blueprint` | **BLOCK** — run Goal Generator | N/A |
| `unclassified_element` | `classify_only` — **BLOCK** deploy | Discovery fix |

Source: `heal_gap_resolver.py` — unchanged logic, only moved to `core/`.

---

## 10. API surface (unchanged externally)

| Endpoint | Handler | Notes |
|----------|---------|-------|
| `POST /adobe/trigger-implementation` | `autotag_routes.py` | Passes `heal_context` |
| `GET /adobe/implementation-status/{id}` | progress polling | Unchanged |
| `POST /adobe/rollback` | manifest rollback | Moves to `deploy/rollback.py` |
| `POST /api/heal/interaction-fix` | future orchestrator route | Optional Phase 4 |

---

## 11. Testing strategy

| Level | Location | Coverage |
|-------|----------|----------|
| Unit | `tests/launch_auto_heal/core/` | gap_resolver, deploy_plan, profiles |
| Unit | `tests/launch_auto_heal/interactions/` | per-bucket profile matching |
| Integration | `tests/launch_auto_heal/deploy/` | mock Reactor responses |
| E2E | existing `test_interaction_heal_orchestrator.py` | full row → dry-run deploy |

Regression gate: **all existing `test_heal_*` and `test_adobe_heal_*` must pass** after each phase.

---

## 12. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| Breaking `autotag_main` greenfield deploy | Extract only heal-guarded branches (`is_heal_deploy`); feature flag |
| Import churn across codebase | 2-release shim re-exports from old paths |
| Duplicate logic in 7 profiles | Profiles only override; shared logic stays in `core/` |
| File size limit (350 lines) | Split `deploy/rules.py` from `deploy/data_elements.py` early |
| Subtype explosion | Config-driven profiles, not 71 Python modules |

---

## 13. Decision log (for review)

| # | Decision | Rationale |
|---|----------|-----------|
| D1 | 7 interaction folders, not 12 taxonomy folders | Matches existing coarse heal buckets and `heal_interaction_mappings` |
| D2 | No per-subtype heal services | Aligns with Dynamic Fix Guide — blueprint + contract drive deploy |
| D3 | Extract deploy from `autotag_main` in Phase 3, not Phase 1 | Reduces risk; core move is mechanical |
| D4 | `interaction_profiles.json` as config source | Project rule: never hardcode interaction mappings |
| D5 | Keep `adobe_launch_rule_components.py` at `services/` root | Shared with non-heal autotag; facade in `core/rule_components.py` |

---

## 14. Open questions for approval

1. **GTM heal:** Include `launch_auto_heal/` name or rename to `adobe_launch_auto_heal/` to distinguish from future GTM package?  
2. **Phase 3 timing:** Extract deploy before or after interaction profiles are wired?  
3. **API route:** Add dedicated `POST /api/heal/interaction-fix` or keep only `trigger-implementation`?  
4. **Spec location:** `docs/spec/launch_auto_heal/` vs co-located `interactions/*/TECHNICAL.md` — use both?  

---

## 15. Approval checklist

- [ ] Architecture aligns with Dynamic Fix Guide (one resolver, contract-driven)  
- [ ] Folder structure approved  
- [ ] Phase order approved  
- [ ] MVP subtype list approved  
- [ ] Ready to begin Phase 1 implementation  
