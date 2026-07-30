# Interaction Auto-Heal — Dynamic Fix Guide (All Interactions & Subtypes)

**Version:** 1.0.0  
**Date:** 2026-06-29  
**Audience:** Backend engineers (primary), frontend engineers, QA  
**Related:** [Interaction-Auto-Heal-Category-Implementation-Plan.md](./Interaction-Auto-Heal-Category-Implementation-Plan.md) · [Auto-Heal.md](./Auto-Heal.md) · [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) · [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) · [Unclassified-And-Click-Key-Fix-Guide.md](./Unclassified-And-Click-Key-Fix-Guide.md) · [tracking-discovery/05-Prescriptive-Audit-Comparator.md](./tracking-discovery/05-Prescriptive-Audit-Comparator.md) · [tracking-discovery/07-Heal-Deploy-Integration.md](./tracking-discovery/07-Heal-Deploy-Integration.md)

---

## 1. Executive summary

**Goal:** Build one **dynamic auto-heal pipeline** that can fix any audited interaction subtype without writing a separate heal function per probe.

Today the product can **diagnose** most active subtypes (30+ keys in `audit_interaction_registry.json`) but **heal** only through coarse buckets (`Form`, `Click`, `Scroll`, `Search`, `Hover`, `Page Load`). Subtype-specific rows (e.g. `hover_dropdown`, `horizontal_scroll`, `image_click`) collapse into those buckets at deploy time, and several gaps block a closed loop:

| Gap | Symptom | Blocks heal? |
|-----|---------|--------------|
| **A — Unclassified keys** | `interaction_filter_key: null` on scenario rows | Yes — heal cannot route the row |
| **B — No blueprint** | `gap_code: no_blueprint` | Yes — no `expected_contract` to deploy |
| **C — Coarse heal mapping** | All click subtypes → `Button / CTA` → same Launch rules | Partial — wrong trigger/event for subtype |
| **D — No gap-aware deploy** | `missing_datalayer` vs `wrong_beacon_type` get same fix | Partial — over- or under-deploys |
| **E — No automated verify** | User re-runs full audit manually | UX — heal success not proven per row |

This guide explains **what to do**, **what to implement**, and **how to make fixes dynamic** for every interaction and subtype.

---

## 2. What “auto heal” means in this codebase

Auto-heal is a **closed loop**, not a single function:

```mermaid
flowchart LR
    A[Audit FAIL row] --> B[Classify subtype]
    B --> C[Detect gap_code]
    C --> D[Resolve expected_contract]
    D --> E[Build scoped deploy plan]
    E --> F[Deploy Launch / GTM]
    F --> G[Runtime proof / re-audit]
    G --> H[Update heal record + score delta]
```

| Step | Existing module | Status |
|------|-----------------|--------|
| Audit + probes | `advanced_analytics_audit_engine.py`, `interaction_probes/*`, `scroll_probes/*` | Production |
| Subtype classification | `audit_interaction_registry.json`, `audit_interaction_filter_mappings.py` | Production (with known null-key bugs — see [Unclassified guide](./Unclassified-And-Click-Key-Fix-Guide.md)) |
| Prescriptive gap detection | `tracking_contract_comparator.py`, `prescriptive_probe.py` | Production (Launch prescriptive MVP) |
| Contract generation | `tracking_contract_generator.py` | Partial — needs blueprint per subtype |
| Heal row → issue type | `audit_interaction_registry.json` → `filter_key_to_issue_type` | Production |
| Heal row → coarse interaction | `heal_interaction_defaults.py`, `adobe_heal_scenario_registry.py` | Production |
| Scoped deploy plan | `adobe_heal_plan.py` | Partial — goals scoping only |
| Deploy execution | `autotag_main.py`, `audit-auto-heal-service.ts` | Partial — often full XDR, not row-scoped |
| Runtime proof | `adobe_heal_runtime_proof.py` | Partial — phone/WhatsApp MVP |
| Verify step logging | `audit_step_tracker.py` → `STEP_AUTO_HEAL`, `STEP_VERIFICATION` | Hooks exist; not wired end-to-end |
| Capabilities API | `audit_diagnosis_capabilities.py` | Production — `heal_supported` per key |

**Rule (from [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)):** Every heal response must be **computed at runtime** from the selected audit row(s), URL, `gap_code`, and `expected_contract` — never from static templates.

---

## 3. What you need to build (high level)

### 3.1 One new orchestrator: `InteractionHealOrchestrator`

A single backend service that accepts a **heal request** and returns a **dynamic heal plan** + executes verify:

```
POST /api/heal/interaction-fix
{
  "audit_id": 670,
  "platform": "launch",
  "rows": [
    {
      "row_key": "https://xerabank.xerago.com/contact.html::Interaction Tracking Audit::cta_interaction_1::0",
      "scenario_id": "cta_interaction_1",
      "interaction_filter_key": "cta",
      "gap_code": "missing_datalayer",
      "source_url": "https://xerabank.xerago.com/contact.html",
      "expected_contract": { ... },
      "element_context": { "text": "Contact Us", "placement_id": "hero_banner" }
    }
  ]
}
```

**Responsibilities:**

1. Validate row is healable (`audit_diagnosis_capabilities` + platform).
2. Resolve **subtype** → **issue types** → **coarse interaction** (registry, not string matching).
3. Map **`gap_code`** → **fix actions** (see §5).
4. Merge `expected_contract` with Define Goals metrics (`adobe_heal_plan.scope_project_data_for_heal`).
5. Build deploy artifacts (data elements, rules, GTM tags) — reuse autotag extractors.
6. Run **runtime proof** on same URL + scenario (`adobe_heal_runtime_proof.run_heal_runtime_proof`).
7. Log `STEP_AUTO_HEAL` and `STEP_VERIFICATION` via `audit_step_tracker`.

### 3.2 One new resolver: `heal_gap_resolver.py`

Dynamic fix logic lives here — **not** in individual probes.

```python
# backend/services/heal_gap_resolver.py  (NEW)

@dataclass
class HealFixAction:
    action_type: str          # "datalayer_snippet" | "launch_rule" | "gtm_tag" | "send_beacon" | "classify_only"
    priority: int
    payload: Dict[str, Any]   # contract-driven — event name, paths, trigger type
    rationale: str

def resolve_heal_actions(
    *,
    interaction_filter_key: str,
    gap_code: str,
    expected_contract: TrackingContract,
    platform: str,
    element_context: Dict[str, Any],
) -> List[HealFixAction]:
    ...
```

Probes stay dumb: they emit `interaction_filter_key`, `gap_code`, `expected_contract`. The resolver decides **what to deploy**.

#### 3.2.1 Resolver API contract (must implement exactly)

Single source of truth for what `heal_gap_resolver.py` exposes. No silent deviations.

```python
# backend/services/heal_gap_resolver.py  (NEW)

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional
from enum import Enum


class Platform(str, Enum):
    LAUNCH = "launch"
    GTM = "gtm"
    AEP = "aep"  # out of MVP — see §AEP-SCOPE


class GapCode(str, Enum):
    MISSING_TRACKING     = "missing_tracking"
    MISSING_DATALAYER    = "missing_datalayer"
    WRONG_EVENT          = "wrong_event"
    WRONG_BEACON_TYPE    = "wrong_beacon_type"
    MISSING_FIELD        = "missing_field"
    DUPLICATE_TRACKING   = "duplicate_tracking"
    UNCLASSIFIED_ELEMENT = "unclassified_element"
    NO_BLUEPRINT         = "no_blueprint"


FixActionType = Literal[
    "classify_only",          # update taxonomy/registry; no deploy
    "datalayer_snippet",      # documentation-only output to user
    "launch_rule",
    "launch_send_beacon",
    "launch_data_element",
    "gtm_tag",
    "gtm_trigger",
    "aep_rule",               # AEP only — out of MVP
]


@dataclass
class HealFixAction:
    action_type: FixActionType
    priority: int                             # 1 (highest) .. 10
    payload: Dict[str, Any]                   # contract-driven — never hardcoded event names
    rationale: str                            # shown in UI preview
    requires_site_change: bool = False        # True ⇒ site-side snippet, not Launch rule
    rollback_token: Optional[str] = None      # opaque key for `heal_gap_resolver.rollback(token)`


@dataclass
class ResolveContext:
    interaction_filter_key: str               # MUST be non-null — assert at entry
    gap_code: GapCode
    expected_contract: "TrackingContract"
    platform: Platform
    element_context: Dict[str, Any] = field(default_factory=dict)
    registry_profile: Optional[Dict[str, Any]] = None   # row from audit_interaction_registry
    correlation_id: Optional[str] = None                 # threaded into runtime proof


class HealResolutionBlocked(Exception):
    """Raised when heal must not proceed (null key, no_blueprint, unclassified)."""


def resolve_heal_actions(ctx: ResolveContext) -> List[HealFixAction]:
    """Single public entry point.

    Contract:
      - On null `interaction_filter_key` => raise HealResolutionBlocked("null_filter_key").
      - On `no_blueprint` or `unclassified_element` => raise HealResolutionBlocked(gap_code).
      - On AEP platform => raise NotImplementedError (out of MVP, see §AEP-SCOPE).
      - Returns 1..N actions, ordered by `priority` ascending.
      - Always contract-driven: payload.event_name == ctx.expected_contract.datalayer_event_name.
    """


def build_fix_payload(contract: "TrackingContract", element: Dict[str, Any]) -> Dict[str, Any]:
    """Subtype-agnostic. Same for cta, hover_dropdown, image_click — only contract fields differ.
    Keys: datalayer_root, datalayer_event_name, expected_push, event_trigger_type,
          beacon_type, required_field_paths, dimension_mappings, element_bindings.
    """


def rollback(token: str) -> bool:
    """Best-effort rollback using the rollback_token stored at deploy time."""


def is_heal_blocked(gap_code: GapCode, interaction_filter_key: Optional[str]) -> Optional[str]:
    """Returns the reason string if blocked, else None. Used by UI to disable Fix Now."""
```

**`beacon_type` decision logic (does NOT hardcode `link` for every click):**

```python
# In resolve_heal_actions — concrete rules. NO subtype-wide link assumption.
def decide_beacon_type(contract: "TrackingContract", element_context: Dict[str, Any]) -> str:
    tag = element_context.get("tag_name", "").lower()
    href = element_context.get("href")
    if contract.beacon_type:                                   # contract wins
        return contract.beacon_type
    if contract.event_trigger_type == "pageload":
        return "page"
    if tag == "a" and href:                                    # <a href> ⇒ proper link beacon
        return "lnk_o"
    if tag == "button" or not href:                             # <button> / no href ⇒ "other"
        return "o"
    # Scroll/hovers — never `link`. Use "other" to stay correct under AppMeasurement.
    if contract.event_trigger_type in ("scroll", "mouseover"):
        return "o"
    return "o"
```

**Payload requirements per `action_type`:**

| `action_type` | Required payload keys | Source |
|---------------|----------------------|--------|
| `launch_rule` | `event_name`, `event_trigger_type`, `conditions`, `set_variables` | `expected_contract` |
| `launch_send_beacon` | `beacon_type` (page/lnk_o/o), `link_url`, `link_name` | `decide_beacon_type`, `element_context` |
| `launch_data_element` | `name`, `path`, `default_value` | `expected_contract.required_field_paths` |
| `gtm_tag` | `tag_type`, `event_name`, `parameters`, `trigger_id` | `expected_contract` + GTM profile |
| `gtm_trigger` | `trigger_type`, `event_name` | `expected_contract.event_trigger_type` |
| `datalayer_snippet` | `datalayer_root`, `event_name`, `push_statement`, `requires_site_change=true` | `expected_contract` |
| `classify_only` | `interaction_filter_key`, `rationale` | registry |

#### 3.2.2 Phase 0 gate: `interaction_filter_key` regression test

Phase 0 is not done until this test exists and is green in CI:

```python
# backend/tests/test_interaction_filter_key_preservation.py

@pytest.mark.parametrize("row,expected", [
    ({"interaction_filter_key": "cta"},                 "cta"),
    ({"interaction_filter_key": "hover_dropdown"},      "hover_dropdown"),
    ({"interaction_filter_key": None},                  None),
])
def test_taxonomy_preserves_non_null_key(row, expected):
    from backend.services.audit_interaction_taxonomy import apply_interaction_filter_keys
    assert apply_interaction_filter_keys(row).get("interaction_filter_key") == expected
```

### 3.3 Registry extensions (data-driven, not code per subtype)

Extend `audit_interaction_registry.json` (and DB seed) with heal metadata per `filter_key`:

```json
{
  "key": "hover_dropdown",
  "engine_gate": "hover_probe",
  "heal_profile": {
    "coarse_interaction": "Hover",
    "default_trigger": "mouseover",
    "beacon_type": "link",
    "requires_data_layer": true,
    "requires_launch_rules": true,
    "heal_issue_types": ["Hover"],
    "gap_fix_profile": "interaction_click"
  }
}
```

New mapping kinds in `heal_interaction_mappings`:

| `mapping_kind` | Purpose |
|----------------|---------|
| `filter_key_to_coarse_interaction` | `hover_dropdown` → `Hover` |
| `filter_key_to_trigger` | `scroll` → `scroll`, `form` → `focus`/`submit` by phase |
| `gap_code_to_fix_actions` | `missing_datalayer` → `["datalayer_snippet", "launch_rule"]` |
| `filter_key_to_scenario_prefix` | `cta` → `cta_interaction_` (for verify re-audit) |

**Principle:** Adding a new subtype = add registry row + blueprint template — **no new heal Python file**.

---

## 4. Dynamic fix pipeline (detailed)

### 4.1 Universal heal input contract

Every healable scenario row must carry (or be enrichable to):

| Field | Source | Required for dynamic heal |
|-------|--------|---------------------------|
| `interaction_filter_key` | Discovery / probe / taxonomy | **Yes** — routes subtype |
| `gap_code` | Prescriptive comparator | **Yes** — routes fix type |
| `expected_contract` | `tracking_contract_generator.generate_contract()` | **Yes** for prescriptive heal |
| `scenario_id` | Probe / engine | **Yes** — verify target |
| `source_url` | Audit context | **Yes** — proof session |
| `element_context` | Discovery inventory | Recommended — dynamic bindings |
| `discovery_id` | Discovery row | Optional — tie to blueprint |

If `interaction_filter_key` is `null`, heal **must not** proceed — fix classification first ([Unclassified guide](./Unclassified-And-Click-Key-Fix-Guide.md) Problem A/B).

### 4.2 End-to-end flow

```mermaid
sequenceDiagram
    participant UI as Audit Results UI
    participant Orch as InteractionHealOrchestrator
    participant Reg as audit_interaction_registry
    participant Gap as heal_gap_resolver
    participant Plan as adobe_heal_plan
    participant Tag as autotag_main
    participant Proof as adobe_heal_runtime_proof

    UI->>Orch: heal request (rows + gap_code + contract)
    Orch->>Reg: resolve heal_profile for filter_key
    Orch->>Gap: resolve_heal_actions(key, gap_code, contract)
    Gap-->>Orch: [datalayer_snippet, launch_rule, send_beacon]
    Orch->>Plan: scope_project_data_for_heal(goals, heal_context)
    Plan-->>Orch: scoped goals + metric keys
    Orch->>Tag: trigger-implementation (scoped)
    Tag-->>Orch: implementation_id
    Orch->>Proof: run_heal_runtime_proof(page, heal_rows)
    Proof-->>Orch: per-row PASS/FAIL + evidence
    Orch-->>UI: heal result + score delta
```

### 4.3 Fix classification vs tracking classification

| Layer | Question | Module |
|-------|----------|--------|
| **Tracking taxonomy** | What interaction is this? | `interaction_filter_key` (65 subtypes) |
| **Heal taxonomy** | What deploy bucket? | `coarse_interaction`: Form, Click, Scroll, Search, Hover, Video, Page Load |
| **Gap taxonomy** | What is broken? | `gap_code` (8 values) |
| **Fix taxonomy** | What do we deploy? | `HealFixAction.action_type` |

Dynamic heal = **4-dimensional lookup** (subtype × platform × gap × contract), implemented via registry + resolver — not `if scenario_id == "dropdown_menu_tracking"`.

---

## 5. Gap code → dynamic fix actions

Map each `gap_code` from `tracking_contract_comparator.py` to deploy actions. The resolver uses `expected_contract` to fill payloads.

| `gap_code` | Meaning | Dynamic fix actions (Launch) | Dynamic fix actions (GTM) |
|------------|---------|------------------------------|---------------------------|
| `missing_tracking` | No beacon/GA4/AEP activity | Full chain: site DL push guidance + Launch rule + Send Beacon | dataLayer push + GA4 event tag |
| `missing_datalayer` | Beacon may fire but no DL push | DL push snippet + rule trigger on push | Custom event trigger + GA4 tag |
| `wrong_event` | Activity fires with wrong event name | Fix rule event condition + Set Variables | Fix GA4 event name param |
| `wrong_beacon_type` | Page view instead of link (`s.tl`) | Send Beacon action → `link` not `page` | N/A (GA4 uses events) |
| `missing_field` | Event fires but paths missing | Add data elements for `required_field_paths` | Add event parameters |
| `duplicate_tracking` | Double fire | Dedupe rule / single-fire guard | One-tag-per-event policy |
| `unclassified_element` | Discovery could not subtype | **Classification fix only** — update registry/collector; no deploy | Same |
| `no_blueprint` | No contract template | Run Goal Generator from industry KPIs OR block heal with blocker UI | Same |

#### 5.0.1 Boundary: what the system deploys vs. what the site must do

**The system CAN do (Launch / GTM property auto-deploy):**

- Add Launch rules, data elements, Send Beacon actions, triggers.
- Add GTM tags, triggers, variables — within the user's GTM container.
- Reconfigure click triggers, event names, beacon type (page vs. link vs. other).

**The system CANNOT do without manual site change — emit `requires_site_change: true`:**

- Inject a `dataLayer.push(...)` into third-party site JavaScript / CMS templates.
- Modify React/Vue component handlers that emit DL pushes programmatically.
- Add a new GTM container snippet if none exists.
- Force a CMS to publish a custom HTML tag.

**Gap → action table (updated — explicit site-change flag):**

| `gap_code` | System deploys (auto) | Site must do (manual — `requires_site_change: true`) |
|------------|----------------------|------------------------------------------------------|
| `missing_tracking` | Launch rule + Send Beacon | Site DL push on the interaction (e.g. CTA component) |
| `missing_datalayer` | Rule on custom event from existing push | None if site already pushes; else site push |
| `wrong_event` | Fix rule event condition | None |
| `wrong_beacon_type` | Switch Send Beacon to correct type | None |
| `missing_field` | Add data elements + Set Variables | None if site pushes the field; else site push |
| `duplicate_tracking` | Add single-fire guard (dedupe logic) | Investigate duplicates source |
| `unclassified_element` | None | Fix discovery collector / classification |
| `no_blueprint` | Block heal (Goal Generator manual fallback) | Provide site context for blueprint |

> UI must show both columns clearly: "What we'll deploy automatically" vs. "What you must change on your site". The `HealFixAction.requires_site_change` flag is what drives that split.

### 5.1 Subtype-agnostic fix builder

```python
def build_fix_payload(contract: TrackingContract, element: Dict[str, Any]) -> Dict[str, Any]:
  """Same for cta, hover_dropdown, image_click — only contract fields differ."""
  return {
    "datalayer_root": contract.datalayer_root,
    "datalayer_event_name": contract.datalayer_event_name,
    "expected_push": contract.expected_datalayer_push,
    "event_trigger_type": contract.event_trigger_type,
    "beacon_type": contract.beacon_type,
    "required_field_paths": contract.required_field_paths,
    "dimension_mappings": contract.dimension_mappings,
    "element_bindings": {
      "text": element.get("text"),
      "href": element.get("href"),
      "placement_id": element.get("placement_id"),
    },
  }
```

Site-side snippet (for UI “Technical fix”) and Launch rule definitions both derive from this payload — see [tracking-discovery/07-Heal-Deploy-Integration.md](./tracking-discovery/07-Heal-Deploy-Integration.md).

---

## 6. Interaction & subtype matrix

### 6.1 Active subtypes (diagnosis + heal target)

These have a real `engine_gate` today. All should use the **same** dynamic heal path once blueprints exist.

| Category | Subtype keys | Engine / probe | Coarse heal | Launch heal | GTM heal | AEP heal |
|----------|--------------|----------------|-------------|-------------|----------|----------|
| **Click** | `button_click`, `text_link`, `logo_home`, `cta`, `card_click`, `hero_banner`, `popup` | `cta_tracking` | Click | Yes | Yes | No |
| **Click probes** | `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top`, `image_click` | `*_probe` | Click | Yes | Yes | No |
| **Hover** | `hover`, `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom` | `hover_probe` | Hover | Yes | Yes | No |
| **Scroll** | `scroll`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll` | `scroll_depth` | Scroll | Yes | Yes | No |
| **Input** | `search`, `form` | `internal_search`, `form_tracking` | Search / Form | Yes | Yes | No |
| **Lifecycle** | `page_load` | `infrastructure_audit` | Page Load | Partial | Partial | No |

### 6.2 Planned subtypes (diagnosis not built yet)

Keys with `engine_gate: "planned"` (e.g. `tabs`, `video_play_pause`, `login`) — **do not** add heal logic until:

1. Collector + classifier emit the key on discovery.
2. A probe or engine produces a scenario row.
3. A blueprint template exists in `TrackingBlueprintDB`.

Until then, `audit_diagnosis_capabilities` correctly reports `diagnosis_supported: false`.

### 6.3 Per-subtype implementation checklist (active keys)

For **each** active `filter_key`, complete these rows (automate via registry validation test):

| # | Task | Owner layer |
|---|------|-------------|
| 1 | Discovery/collector sets `interaction_kind` or `placement_id` so key is not null | Discovery |
| 2 | Probe/engine emits `scenario_id` with `interaction_filter_key` preserved after taxonomy | Engines + `audit_interaction_taxonomy.py` |
| 3 | Blueprint row in DB for subtype + platform | Blueprint service |
| 4 | `filter_key_to_issue_type` mapping in registry | Registry |
| 5 | `heal_issue_types` populated on filter key | Registry |
| 6 | Prescriptive probe uses `evaluate_probe_interaction()` | Probes |
| 7 | Runtime proof contract in `adobe_heal_runtime_proof.build_runtime_proof_contracts()` | Heal proof |
| 8 | Capabilities API `heal_supported: true` for Launch/GTM | `audit_diagnosis_capabilities.py` |

---

## 7. Implementation plan (phased)

### Phase 0 — Unblock routing (prerequisite)

**Fix null `interaction_filter_key`** before any heal work.

| Item | File | Action |
|------|------|--------|
| Stop taxonomy overwrite | `audit_interaction_taxonomy.py` → `apply_interaction_filter_keys()` | Preserve non-null keys set by probes |
| Discovery nav buttons | `button_collector.py`, registry `placement_filter_key` | Emit `interaction_kind` for toggles |
| CTA prescriptive keys | `prescriptive_probe.py` | Set key before taxonomy pass |

See [Unclassified-And-Click-Key-Fix-Guide.md](./Unclassified-And-Click-Key-Fix-Guide.md).

### Phase 1 — Dynamic heal core (backend)

| # | Deliverable | File(s) |
|---|-------------|---------|
| 1.1 | `HealFixAction` + `resolve_heal_actions()` | `backend/services/heal_gap_resolver.py` **NEW** |
| 1.2 | `InteractionHealOrchestrator` | `backend/services/interaction_heal_orchestrator.py` **NEW** |
| 1.3 | API route | `backend/routers/heal_interaction_routes.py` (extend) |
| 1.4 | Registry `heal_profile` seed | `audit_interaction_registry.json` + migration |
| 1.5 | Wire step logging | `comprehensive_audit_service.py` or heal route → `log_auto_heal_step` |

### Phase 2 — Contract coverage (all active subtypes)

| # | Deliverable | File(s) |
|---|-------------|---------|
| 2.1 | Blueprint templates per active `filter_key` | `TrackingBlueprintDB` seeds / admin UI |
| 2.2 | `generate_contract()` returns non-null for each key | `tracking_contract_generator.py` |
| 2.3 | Goal Generator fallback when no saved goals | `goal_generator` (see tracking-discovery/06) |
| 2.4 | Subtype-specific scenario IDs in heal mappings | `heal_interaction_defaults.py` — add scroll/hover subtype scenario IDs |

**New scenario → key mappings to add** (examples):

```text
hover_animation_tracking     → hover_animation
hover_tooltip_tracking       → hover_tooltip
horizontal_scroll_tracking   → horizontal_scroll
image_click_tracking         → image_click   (registry has mapping; heal scenario_issue_type missing)
cta_interaction_*            → cta / button_click (prefix map)
```

### Phase 3 — Scoped deploy (Launch + GTM)

| # | Deliverable | File(s) |
|---|-------------|---------|
| 3.1 | Pass `heal_context` with `expected_contract` per row | `audit-auto-heal-service.ts` |
| 3.2 | `build_adobe_deploy_plan()` consumes contracts | `adobe_heal_plan.py` |
| 3.3 | Gap-aware rule building (link vs page beacon) | `adobe_launch_rule_components.py` |
| 3.4 | GTM: map contract → tag + trigger | `autotag` GTM branch |

### Phase 4 — Verify loop

| # | Deliverable | File(s) |
|---|-------------|---------|
| 4.1 | Proof driver for all coarse interactions | `adobe_heal_runtime_proof.py` |
| 4.2 | Re-run scoped scenarios only (not full audit) | `InteractionHealOrchestrator.verify()` |
| 4.3 | Store `before_status` / `after_status` on heal record | `audit-heal-records.ts`, `adobe_heal_history.py` |
| 4.4 | Score delta (formula — see §VERIFY-SPEC) | `audit-heal-score-delta.ts` |

#### VERIFY-SPEC — runtime proof is not a single click

A single programmatic interaction is **not proof** that the deployed rule is the one we intended (legacy rules on the page can fire beacons that match expected_contract and yield a false PASS). Required:

| Mechanism | Implementation |
|-----------|----------------|
| **Correlation ID** | Resolver generates `correlation_id`; `launch_rule` sets a custom eVar (`eVarNN`) to `correlation_id` for the heal row; runtime proof matches beacon payload contains that eVar |
| **Retry policy** | Up to `N=3` attempts per row, `1.5 s` apart; beacon-network jitter tolerance |
| **Confidence** | Per-row `PASS / FAIL / LOW_CONFIDENCE`; LOW_CONFIDENCE if `< 2` of 3 attempts succeed **OR** beacons matched expected event name but **lacked** the correlation eVar |
| **Negative control** | For each row, assert that an unrelated filter_key does **not** fire (e.g. healing `cta` must not make `hover_dropdown` start firing) |

`PROOF_RESULT = { row_key, attempts, passed_attempts, has_correlation_id, status: PASS|FAIL|LOW_CONFIDENCE, beacon_count, evidence: List[Beacon] }`

A row counts as healed **only** when `status == PASS`. `LOW_CONFIDENCE` is **not** a healed row — UI shows it as "verify inconclusive, manual re-audit recommended".

#### SCORE-DELTA — formula

```
delta_score = sum over healed_rows( severity_weight(gap_code) )
            - sum over regressions( severity_weight(gap_code) ) * 1.5

severity_weight:
  missing_tracking   = 5
  missing_datalayer  = 4
  wrong_beacon_type  = 3
  wrong_event        = 3
  missing_field      = 2
  duplicate_tracking = 2
  unclassified_element = 0  (classification fix is non-scoring)
  no_blueprint       = 0
```

Only `status == PASS` from `VERIFY-SPEC` contributes. Regression weight `1.5×` is an explicit anti-pattern: deploying a fix that breaks another row is **worse** than not deploying.

### Phase 5 — AEP + planned subtypes

| # | Deliverable | Notes |
|---|-------------|-------|
| 5.1 | AEP scoped heal | New path in `autotag_main` — **out of scope for Launch MVP** (see §AEP-SCOPE) |
| 5.2 | Planned subtype engines | Follow [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md); heal follows automatically once §6.3 checklist passes |

#### AEP-SCOPE — explicit decision

**Decision:** AEP heal is **out of scope for this MVP**. Concretely:

- `audit_diagnosis_capabilities.heal_supported_aep = false` for every key (including page-load infra).
- The resolver raises `NotImplementedError` on `Platform.AEP`.
- AEP infra scenarios (`aep_alloy_launch`, `aep_config_id`, etc.) appear in the diagnosis report with `heal_supported: false` and a clear "Manual fix required" badge — they do NOT silently disappear.
- The §6.1 "AEP heal: No" column is authoritative; the §3.2 page-load infra scenario list in the Category Plan is *diagnosis-only* for AEP.
- AEP scoping work begins in a follow-up epic after Phase 4 ships green.

### Phase 6 — Operational hardening (mandatory before production)

| # | Deliverable | Notes |
|---|-------------|-------|
| 6.1 | **Rollback** — `heal_gap_resolver.rollback(token)` wired into orchestrator failure path | If proof fails OR autotag returns error, revoke last deploy |
| 6.2 | **Concurrency lock** on Adobe property ID during heal | Block parallel heals; queue with 60 s timeout |
| 6.3 | **Async execution** — orchestrator returns `heal_job_id`; UI polls / streams | Prevents 1–5 min UI hang on multi-row heals |
| 6.4 | **Per-platform capabilities** | `heal_supported_interaction_keys_launch` ≠ `..._gtm` |
| 6.5 | **Step-log wiring** — explicit list of files that call `log_auto_heal_step` and `log_verification_step` | See §8.2 update below |

---

## 8. Files to create or modify

### 8.1 New files

| File | Purpose |
|------|---------|
| `backend/services/heal_gap_resolver.py` | Gap + contract → fix actions |
| `backend/services/interaction_heal_orchestrator.py` | End-to-end heal + verify |
| `backend/tests/test_heal_gap_resolver.py` | Matrix test: all gap_codes × sample keys |
| `backend/tests/test_interaction_heal_orchestrator.py` | Integration with mocked autotag |
| `docs/Interaction-Auto-Heal-Dynamic-Fix-Guide.md` | This document |

### 8.2 Modify (priority order)

| File | Change |
|------|--------|
| `audit_interaction_taxonomy.py` | Preserve probe-set `interaction_filter_key` |
| `audit_interaction_registry.json` | Add `heal_profile`, complete `filter_key_to_issue_type` for scroll/hover subtypes |
| `heal_interaction_defaults.py` | Scenario IDs for subtype probes; `filter_key_to_coarse_interaction` |
| `adobe_heal_scenario_registry.py` | `is_cta_interaction_scenario_id` — already handles `cta_interaction_*` |
| `adobe_heal_plan.py` | Accept `expected_contracts[]` in heal_context; wire `correlation_id` into generated rules |
| `adobe_heal_runtime_proof.py` | Generalize proof beyond phone/WhatsApp; enforce VERIFY-SPEC (retries, correlation, LOW_CONFIDENCE) |
| `audit-auto-heal-service.ts` | Call new orchestrator; pass contracts |
| `audit-adobe-heal-validation.ts` | Block `no_blueprint` / `unclassified_element` with clear messages; hide Fix Now when AEP for key |
| `audit-results-real.tsx` | Show gap-specific heal preview from resolver; show "site-side change required" badge when `requires_site_change` |
| `audit_diagnosis_capabilities.py` | Split `heal_supported_*` per platform; AEP false for all keys (§AEP-SCOPE) |
| `comprehensive_audit_service.py` | Call `audit_step_tracker.log_auto_heal_step(...)` from orchestrator entry (matches §3.1 #7 acceptance criterion) |
| `backend/routers/heal_interaction_routes.py` | Wrap orchestrator calls with `log_auto_heal_step` + `log_verification_step` |
| `audit-heal-score-delta.ts` | Implement SCORE-DELTA formula; regressions weighted 1.5× |

### 8.3 Do not duplicate

| Anti-pattern | Instead |
|--------------|---------|
| `heal_cta.py`, `heal_hover_dropdown.py`, … | One resolver + registry |
| Hardcoded event names per probe | `TrackingContract.datalayer_event_name` |
| Per-subtype deploy in frontend | Backend plan from `build_adobe_deploy_plan` |
| Full audit re-run for verify | Scoped proof via `run_heal_runtime_proof` |

---

## 9. Frontend integration

### 9.1 When to show “Fix Now”

Use existing `GET /api/diagnosis/capabilities?audit_type=launch`:

```typescript
const healable =
  row.status === "FAIL" &&
  row.interaction_filter_key &&
  capabilities.heal_supported_interaction_keys.includes(row.interaction_filter_key) &&
  row.gap_code !== "unclassified_element" &&
  row.gap_code !== "no_blueprint"
```

### 9.2 Heal preview (dynamic)

Before confirm dialog:

1. `POST /api/heal/preview` → orchestrator dry-run.
2. Show: subtype label, `gap_code`, human recommendation (from comparator), deploy scope (# rules, # data elements), technical DL snippet from contract.

### 9.3 Heal execution

Reuse `runAuditAutoHealDeploy()` but pass:

```typescript
heal_context: {
  row_keys: [...],
  scenario_ids: [...],
  expected_contracts: rows.map(r => r.expected_contract),
  interaction_filter_keys: [...],
  gap_codes: [...],
}
```

---

## 10. Testing strategy

### 10.1 Unit tests

| Test | Coverage |
|------|----------|
| `test_heal_gap_resolver.py` | Each `gap_code` × `launch`/`gtm` produces correct `HealFixAction` list |
| `test_heal_gap_resolver_subtypes.py` | Parametrize all active `filter_keys` — resolver returns non-empty actions when contract present |
| `test_registry_heal_coverage.py` | Every active key has `filter_key_to_issue_type` + blueprint |

### 10.2 Integration tests

| Test | Coverage |
|------|----------|
| Prescriptive FAIL → heal plan → mock deploy | `cta`, `click_phone`, `hover_dropdown`, `horizontal_scroll`, `form_tracking_1_formStart` |
| Verify proof PASS after mock deploy | Runtime proof contracts |
| Unclassified row → heal blocked | `interaction_filter_key: null` |

### 10.3 Manual QA matrix

For Xerabank (or client site), one FAIL row per active subtype → heal → verify PASS on same URL.

---

## 11. Acceptance criteria

- [ ] **Dynamic:** Heal plan for `hover_tooltip` and `cta` uses the same code path; only registry + contract differ.
- [ ] **Scoped:** Deploy includes only metrics/rules for selected rows, not full XDR catalog.
- [ ] **Gap-aware:** `wrong_beacon_type` deploy differs from `missing_datalayer`.
- [ ] **Subtype-complete:** All 30 active `filter_keys` can produce `expected_contract` (or clear `no_blueprint` blocker).
- [ ] **Key-safe:** No heal attempt when `interaction_filter_key` is null.
- [ ] **Verified:** Post-heal proof runs on same `source_url` + `scenario_id`; result stored on heal record.
- [ ] **Observable:** `STEP_AUTO_HEAL` and `STEP_VERIFICATION` appear in audit logs.
- [ ] **Capabilities honest:** `heal_supported` false for AEP and planned subtypes.

---

## 12. Quick reference — existing code entry points

| Concern | Location |
|---------|----------|
| All subtype definitions | `backend/data/audit_interaction_registry.json` |
| Heal mapping seeds | `backend/services/heal_interaction_defaults.py` |
| Scenario → issue type | `adobe_heal_scenario_registry.scenario_to_issue_types()` |
| Scoped goals | `adobe_heal_plan.build_adobe_deploy_plan()` |
| Gap detection | `tracking_contract_comparator.compare()` |
| Contract generation | `tracking_contract_generator.generate_contract()` |
| Prescriptive probes | `interaction_probes/prescriptive_probe.py` |
| Runtime proof | `adobe_heal_runtime_proof.run_heal_runtime_proof()` |
| Frontend heal deploy | `frontend/lib/audit-auto-heal-service.ts` |
| Capabilities matrix | `audit_diagnosis_capabilities.get_diagnosis_capabilities()` |
| Step tracking | `audit_step_tracker.log_auto_heal_step()` |

---

## 13. Summary — what to do first

1. **Fix classification** — null keys make every downstream step guess ([Unclassified guide](./Unclassified-And-Click-Key-Fix-Guide.md)).
2. **Add `heal_gap_resolver.py`** — central dynamic fix brain (gap × contract → actions).
3. **Extend registry** — `heal_profile` + missing subtype scenario mappings.
4. **Seed blueprints** — one template per active subtype per platform.
5. **Wire orchestrator** — connect resolver → `adobe_heal_plan` → autotag → runtime proof.
6. **Frontend** — pass `expected_contract` + `gap_code` in heal context; show dynamic preview.

Adding a new interaction subtype after this work = **registry row + blueprint + collector** — not a new heal module.
