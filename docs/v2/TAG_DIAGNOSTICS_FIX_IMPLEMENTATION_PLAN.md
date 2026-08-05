# Audit Engine Fix Implementation Plan

> **Scope:** Two operational blockers.
>
> - **Part 1 (Phases 0–7):** Tag Diagnostic & Inspection Failures — interaction misclassification (click → hover), missed analytics calls (Launch POST beacons), wildcard Tag Scan matching, wrong-beacon evidence, consent/SPA blind spots, duplicate beacon counting.
> - **Part 2 (Phases 8–13):** High-Volume Crawl Truncation & Freeze — URL-list depth caps cutting off scheduled audits, unknown-depth default of 1 page, 200-page deep-scan discovery cap, quadratic per-page recomputation, unbounded awaits, durable-orchestration deadlocks.
>
> **Dependency rule for Part 2 (practical safety gate):** Phase 8 (uncapping) should be released only with the ability to quickly roll back, and it must not be considered a “complete freeze fix” by itself. If after Phase 8 uncapping you still see audits that stall/freeze, proceed immediately to Phases 9 and 10 (stabilizers). The current caps accidentally protect the in-process engine from the freeze defects; removing them without stabilizers can convert truncation into freezes.
>
> **Test conventions:** Backend unit/integration tests use `pytest` under `backend/tests/`. Frontend-visible regressions covered by existing Playwright e2e specs under `frontend/e2e/` where noted.

---

# Part 1 — Tag Diagnostic & Inspection Failures

---

## Guiding principles

1. **Observed behavior beats text tokens.** Interaction type must be derived from element semantics and runtime signals (dispatched DOM event, beacon `pe`/`eventType`), never solely from CSS-class vocabulary.
2. **Never silently PASS.** When the engine cannot verify (unknown trigger, missing body, consent wall), the verdict is `WARN`/`UNVERIFIABLE`/`CONSENT_BLOCKED` — never a permissive match.
3. **One classification authority.** A single module owns interaction derivation; all subsystems import it.
4. **Every fix lands with tests that reproduce the defect first** (red → green).

---

## Phase 0 — Test Fixtures & Baseline Harness

### Problem
Detection defects were found by code reading, not by failing tests. Without fixtures reproducing each defect, fixes can't be verified and regressions won't be caught.

### Changes

**0.1 Beacon fixture corpus — `backend/tests/fixtures/beacons/`**

Create JSON fixture files with real-shaped captured requests:

- `launch_get_pageview.json` — `/b/ss/` GET, `pageName` in query, no `pe`
- `launch_get_click.json` — `/b/ss/` GET with `pe=lnk_o`, `pev2=ClickAction`
- `launch_post_click.json` — `/b/ss/` POST, empty query, body contains `pe=lnk_o&events=event12&pageName=...` (AppMeasurement form-encoded body)
- `launch_post_pageview.json` — `/b/ss/` POST, body contains `pageName` without `pe`
- `gtm_collect_page_view.json`, `gtm_collect_click.json` — GA4 `g/collect` with `en=page_view` / `en=cta_click`
- `gtm_first_party_collect.json` — GA4 event on a first-party proxy domain (no `google`/`gtm` in URL)
- `aep_interact_pageview.json`, `aep_interact_linkclick.json`, `aep_interact_identity.json` (identity/consent call that must NOT be picked as interaction evidence)

**0.2 Element metadata fixture corpus — `backend/tests/fixtures/elements/`**

- `cta_bootstrap_dropdown_toggle.json` — `{"tag": "button", "class": "btn btn-primary dropdown-toggle", "link_kind": "cta", "href": null}` (currently misclassified hover)
- `cta_inside_dropdown_container.json` — plain CTA whose `parent_container`/`selector` contains `dropdown`/`menu`
- `button_aria_haspopup.json` — `aria-haspopup="true"` action button
- `hamburger_menu_toggle.json` — genuine `menu-toggle` nav opener (should stay hover/nav)
- `true_hover_dropdown.json` — nav item that opens submenu on mouseover (should stay hover)
- `search_box.json`, `logo_link.json` — controls for existing rules

**0.3 Static HTML fixture pages — `backend/tests/fixtures/pages/`**

Self-contained HTML pages served by a local test HTTP server (pytest fixture):

- `page_click_delayed_beacon.html` — button whose click navigates, firing the `lnk_o` beacon ~400 ms after the destination page-view beacon
- `page_spa_route.html` — SPA-style `history.pushState` navigation with virtual page-view push
- `page_consent_gated.html` — simulated CMP banner (button in top document + variant inside iframe); analytics fires only after accept
- `page_post_beacon.html` — page that emits a Launch beacon via POST (large payload)

### Tests
- `backend/tests/test_fixture_server.py` — smoke test: fixture server serves pages; CDP runner can collect from `page_post_beacon.html`.

### Acceptance criteria
- All fixtures load; the defect-reproducing assertions in Phases 1–6 are written against these fixtures and **fail on current code** before each phase's fix.

---

## Phase 1 — Launch Beacon Body Parsing & Capture Integrity

### Problem
`backend/core/audit/cdp_slice/beacon.py` parses only the URL query string. AppMeasurement switches to POST when payloads are large; for POST beacons `pe` is absent from the URL, so:

```python
# beacon.py (current)
if platform == PLATFORM_LAUNCH:
    pe = (params.get("pe") or [""])[0].lower()
    return not pe.startswith("lnk_")   # ← every POST beacon counts as page view
```

`is_click_beacon` returns `False` for all POST beacons → "click fired but no analytics call detected." Additionally `cdp_network_collector.py` reads `request.post_data` directly with no `Network.getRequestPostData` fallback (Chrome omits inline bodies for large payloads), and CDP events plus in-page hook interceptions are recorded twice with no dedupe.

### Changes

**1.1 Unified param extraction — `backend/core/audit/cdp_slice/beacon.py`**

Add one helper and route every classifier through it:

```python
def extract_beacon_params(platform: str, url: str, body: str) -> Dict[str, List[str]]:
    """Merge URL query params with POST body params (AppMeasurement posts
    a form-encoded query string as the body). Body values win on conflict."""
    params = parse_qs(urlparse(url).query)
    if body and platform == PLATFORM_LAUNCH:
        # AppMeasurement POST bodies are usually x-www-form-urlencoded, but
        # other platforms or transports may supply non-query bodies.
        try:
            body_params = parse_qs(body.strip())
            if body_params and any(body_params.values()):
                params = {**params, **body_params}
        except Exception:
            # If body is not parseable, fall back to URL query params only.
            pass
    return params
```

Update to use `extract_beacon_params(platform, url, body)` instead of `parse_qs(urlparse(url).query)`:
- `is_page_view_beacon`
- `is_click_beacon`
- `is_scroll_beacon`
- `extract_payload_summary`
- any other `parse_qs(urlparse(url).query)` call sites in this module

**1.2 Fix the page-view inference rule — same file**

`not pe.startswith("lnk_")` treats "no `pe` anywhere" as proof of page view. Replace with explicit logic:

```python
pe = (params.get("pe") or [""])[0].lower()
if pe.startswith("lnk_"):
    return False              # definitively a link/click beacon
if params.get("pageName") or params.get("g"):
    return True               # page view markers present
return False                  # unknown → not a confirmed page view
```

`is_click_beacon` for Launch: `pe.startswith("lnk_")` after merged-param extraction.

**1.3 GA4 first-party endpoint detection — same file**

The GA4 URL match currently requires `google`/`analytics`/`gtm` in the URL. Extend detection to also match by **path + params shape**: path ends with `/g/collect` (or `/mp/collect`) AND has `tid=G-`/`en=` params, regardless of host. Keep the existing host check as a fast path.

**1.4 POST body fallback — `backend/core/audit/cdp_slice/cdp_network_collector.py`**

In `on_request` (where `request.post_data` is read): when `post_data` is empty but the CDP event has `hasPostData=True`, fetch the body via `Network.getRequestPostData(requestId)`. Do this asynchronously with a bounded timeout (2 s), storing the result before beacon evaluation. On failure, tag the record `body_unavailable=True` so downstream verdicts can report `UNVERIFIABLE` rather than FAIL (relevant for AEP where verdicts depend on the JSON body).

**1.5 Dedupe CDP vs hook records — same file**

Both `Network.requestWillBeSent` handlers and in-page `sendBeacon`/`fetch` hook drains append to the same bucket. Add dedupe at record time: key = `(normalized_url_without_cachebuster, body_hash, 1s-time-bucket)`. Prefer the CDP record (it has the requestId); mark the hook record as `duplicate_of` instead of appending a second entry. Update any "duplicate/excessive beacon" scenario evaluation to count only non-duplicate records.

### Unit tests — `backend/tests/test_beacon_classification.py`
- `test_launch_post_click_is_click_not_pageview` — `launch_post_click.json` → `is_click_beacon` True, `is_page_view_beacon` False *(fails before fix)*
- `test_launch_post_pageview_detected` — body-only `pageName` → page view True
- `test_launch_get_click_unchanged` / `test_launch_get_pageview_unchanged` — no regression on GET beacons
- `test_launch_empty_pe_and_no_pagename_is_not_pageview` *(fails before fix)*
- `test_ga4_first_party_collect_detected` *(fails before fix)*
- `test_extract_payload_summary_reads_post_body` — events/eVars extracted from POST body
- `test_aep_body_unavailable_flag` — missing body + `hasPostData` → record flagged, not silently empty

### Unit tests — `backend/tests/test_cdp_collector_dedupe.py`
- `test_cdp_and_hook_same_request_recorded_once`
- `test_distinct_beacons_not_deduped` (different bodies/urls within window)

### Integration test — `backend/tests/test_page_scan_post_beacon_integration.py`
- Run page collection against `page_post_beacon.html` fixture; assert the click scenario evaluates with the POST beacon as click evidence.

### Acceptance criteria
- All Launch classifiers consume merged URL+body params.
- Zero POST beacons classified as page views when `pe=lnk_*` is present in the body.
- Duplicate-beacon scenario counts are computed on deduped records only.

---

## Phase 2 — Interaction Classifier Precedence (click → hover fix)

### Problem
`backend/core/interaction/discovery/classifier.py` returns `hover_dropdown` (confidence 0.96) **before** consulting the registry resolver, based on token matches over a haystack that concatenates `class`, `class_name`, `selector`, `aria_label`, and `parent_container` (`gtm_click_segregation.py::_class_haystack`). Any clickable element with `dropdown-toggle` in its class, `aria-haspopup="true"`, or a parent container mentioning dropdown/menu is flipped to hover. The CDP runner then re-classifies click-spec controls through this classifier (`runner.py::_canonical_filter_key_for_control`), and `engines/launch.py` **skips** `hover_dropdown` rows in the CTA prober — so the click's defects are never audited.

### Changes

**2.1 Reorder `classify_interaction` — `backend/core/interaction/discovery/classifier.py`**

New precedence:

1. **Registry resolver first** (`get_audit_interaction_filters(...).resolve_filter_key`) — the authoritative, configurable mapping keeps its existing confidence tiers (`link_kind` 0.98, `interaction_kind` 0.95, `placement` 0.85, resolver 0.8).
2. **Explicit `interaction_kind` values** (`search`, `hover_dropdown`, `dropdown`) — trust the discovery engine's own typed signal.
3. **Class-token heuristics last, and demoted**: `search_class` / `dropdown_class` / `logo_class` run only when steps 1–2 produced nothing, return reduced confidence (≤ 0.6), and match against the element's **own class fields only** (see 2.2).

**2.2 Restrict the heuristic haystack — `backend/core/interaction/discovery/gtm_click_segregation.py`**

- Split `_class_haystack` into `_own_class_haystack` (`class`, `class_name` only) and `_context_haystack` (`selector`, `aria_label`, `parent_container`).
- Dropdown/search/logo class-pattern checks use `_own_class_haystack` only. Context fields may only **support** (raise confidence of) a classification already made from own-class/registry signals — never create one.
- `_matches` / token helpers: enforce word-boundary token matching everywhere (the existing `re.split` tokenizer is acceptable); remove any bare `token in haystack` substring checks (e.g. `DROPDOWN_TOGGLE_CLASS_TOKENS` matching via substring so `nav-toggle` matches `advanced-nav-toggle-wrapper`).

**2.3 Clickability guard**

Add a guard used by both the classifier and the segregator: an element with click evidence (`link_kind` set, `placement_id` set, `href` present, `tag in {a, button}` with a click handler flag) may only be classified `hover_dropdown` when there is a **positive hover signal** (`interaction_kind in {hover_dropdown, dropdown}` from discovery, or `aria-haspopup` **and** no href/submit semantics). `aria-haspopup` alone on a button is not sufficient.

**2.4 Stop dropping flipped rows — `backend/core/audit/engines/launch.py`**

In the CTA scope block that currently does:

```python
if interaction_filter_key in {"hover_dropdown", "dropdown"}:
    skipped_out_of_scope += 1
    continue
```

- Only skip when the hover classification came from a positive hover signal (per 2.3 guard, propagated via classification `signals["rule"]`).
- When an element is excluded from the CTA prober, emit an audit log entry with the element identity, resolved key, rule, and confidence — exclusions must be traceable, never silent.

Apply the same logic to the duplicated inline checks in `engines/launch.py` (`"dropdown-toggle" in class_lower` etc.) — replace the inline heuristics with a call to the shared classifier so there is a single decision point.

**2.5 Runner canonicalization — `backend/core/audit/cdp_slice/runner.py`**

`_canonical_filter_key_for_control`: when the spec key is a click key (`button_click`, `card_click`, `text_link`, `image_click`) and the classifier resolves a **non-click** key with heuristic-level confidence (< 0.8), keep the spec key and record `signals` in the control's metadata for traceability. High-confidence registry results still override.

Also fix the search override (`if "search" in label or "search" in selector`) to require word-boundary match on the element's own attributes (`input_type == "search"`, `name/id/placeholder` token equals `search`), not free substring over label+selector.

### Unit tests — `backend/tests/test_interaction_classifier_precedence.py`
- `test_bootstrap_dropdown_toggle_cta_is_click` — `cta_bootstrap_dropdown_toggle.json` → click key, not hover *(fails before fix)*
- `test_cta_inside_dropdown_container_is_click` *(fails before fix)*
- `test_aria_haspopup_alone_does_not_flip_click` *(fails before fix)*
- `test_true_hover_dropdown_still_hover` — `true_hover_dropdown.json` stays `hover_dropdown`
- `test_hamburger_menu_toggle_classification` — expected key documented and asserted
- `test_registry_resolution_precedes_heuristics` — element with `link_kind` + dropdown class → registry result wins
- `test_heuristic_confidence_capped` — heuristic-only classification confidence ≤ 0.6
- `test_word_boundary_matching` — `advanced-nav-toggle-wrapper` does not match `nav-toggle`

### Unit tests — `backend/tests/test_launch_engine_cta_scope.py`
- `test_flipped_click_not_skipped_from_cta_prober` *(fails before fix)*
- `test_positive_hover_signal_still_skipped`
- `test_exclusion_is_logged_with_reason`

### Integration test — `backend/tests/test_click_detection_integration.py`
- Serve a fixture page containing a `dropdown-toggle`-classed CTA wired to fire a Launch click beacon; run the CDP slice; assert a click scenario row is produced and evaluated (not skipped, not hover).

### Acceptance criteria
- No element with click evidence is excluded from click auditing by class-token heuristics alone.
- Every exclusion from a prober scope is logged with rule + confidence.
- Existing hover/search/logo true positives keep passing (fixtures in Phase 0 cover them).

---

## Phase 3 — Single Source of Truth for Interaction Derivation

### Problem
Interaction-type derivation is duplicated with **contradictory precedence**:

- `backend/core/heal/launch/core/scenario_registry.py::derive_interaction_type` — checks `hover` **before** `cta`/`button` → "Hover" wins on mixed strings
- `backend/core/contract/goal_generator_from_observed.py` — same order, duplicated verbatim; plus `prefix.rstrip("_") in scenario_id` degrades prefix hints to substring matching (any scenario id *containing* "hover" → hover)
- `backend/core/audit/interaction_timeline.py` — checks cta/click **before** hover (opposite order)

The same row can be "Hover" in one subsystem and "cta_click" in another.

### Changes

**3.1 New canonical module — `backend/core/interaction/derivation.py`**

```python
COARSE_PRECEDENCE = ("Form", "Search", "Video", "Scroll", "Click", "Hover", "Page Load")

def derive_coarse_interaction(category: str = "", scenario_id: str = "",
                              filter_key: str = "") -> str: ...
def scenario_hint_filter_key(scenario_id: str) -> Optional[str]: ...
```

Rules:
- Specific interactions (Form/Search/Video/Scroll) first — unchanged relative order.
- **Click before Hover** (`interaction`, `cta`, `button`, `click` tokens beat `hover`). Rationale: a category mentioning both describes a clickable element inside hover-revealed UI; the measured action is the click. Only a category with hover tokens and **no** click tokens derives Hover.
- Token matching on word boundaries, not substring.
- `scenario_hint_filter_key`: prefix matching **only** (`scenario_id.startswith(prefix)`); remove the `prefix.rstrip("_") in scenario_id` clause.

**3.2 Migrate the three call sites**

- `scenario_registry.py::derive_interaction_type` → delegate to `derivation.derive_coarse_interaction` (keep the public function as a thin wrapper; heal-side callers unchanged).
- `goal_generator_from_observed.py` → delete the duplicated block and hint loop; import from `derivation`.
- `interaction_timeline.py` → import from `derivation` (its click-first order is preserved by the canonical rules).

Grep for further copies before closing the phase: `rg "\"hover\" in" backend --type py` and audit each hit.

### Unit tests — `backend/tests/test_interaction_derivation.py`
- `test_click_beats_hover_in_mixed_category` — `"CTA hover menu click"` → Click *(fails before fix in registry path)*
- `test_pure_hover_category_is_hover`
- `test_scenario_hint_prefix_only` — `product_hover_promo` scenario id no longer resolves via `hover` substring *(fails before fix)*
- `test_form_search_video_scroll_precedence_unchanged`
- Parity suite: for a table of ~30 representative categories/scenario ids, assert `scenario_registry.derive_interaction_type`, the goal generator path, and `interaction_timeline` all return consistent values.

### Acceptance criteria
- One implementation; the three former copies are wrappers or direct imports.
- Parity test locks the precedence table.

---

## Phase 4 — Kind-Aware Beacon Waits & Evidence Selection

### Problem
`backend/core/audit/cdp_slice/runtime.py::wait_for_platform_beacon` returns on the **first beacon of the right platform**, regardless of kind. A click that navigates produces the destination page-view beacon first; the wait exits, hooks are drained, and the real `lnk_o` click beacon (hundreds of ms later) is never captured. `beacon.py::pick_evidence_beacon` then falls back to `candidates[0]` and reports an unrelated beacon as evidence; the AEP branch hard-codes `aep_beacons[0]` (frequently an identity/consent call).

### Changes

**4.1 Kind-aware wait — `backend/core/audit/cdp_slice/runtime.py`**

Add alongside the existing function (keep the old one for page-load waits):

```python
async def wait_for_expected_beacon(
    bucket, platform_id, timeout_s, *,
    kind: str,                      # "click" | "page_view" | "scroll" | "any"
    since: int = 0,
    grace_after_match_s: float = 0.75,
) -> Optional[Dict[str, Any]]:
```

- Poll for a beacon of the right platform **and** kind (via `is_click_beacon` / `is_page_view_beacon` / `is_scroll_beacon` with merged params from Phase 1).
- On first match, keep collecting for `grace_after_match_s` before returning (late duplicate/companion beacons are still captured for evidence).
- On timeout with only wrong-kind beacons present, return `None` and let the caller record `observed_other_kinds` in evidence.

**4.2 Call-site migration — `backend/core/audit/cdp_slice/runner.py`**

Interaction verification paths (click/scroll/etc. probes) call `wait_for_expected_beacon(kind=...)` derived from the scenario's interaction key. Page-load collection keeps `wait_for_platform_beacon`. Grep all `wait_for_platform_beacon(` call sites and classify each.

**4.3 Honest evidence picking — `backend/core/audit/cdp_slice/beacon.py::pick_evidence_beacon`**

- When `prefer="click"` and no click-kind candidate exists: return `None`. Callers must record verdict evidence as "N beacons observed, none of expected kind" — never present `candidates[0]` as the click's evidence.
- AEP: filter out identity/consent/datastream-config calls (no XDM `eventType`, or `eventType in {identity, consent}`) before selection; prefer candidates whose XDM `eventType` matches the expected kind; return `None` when none match.

**4.4 Verdict wiring**

Wherever an evidence beacon of `None` now reaches scenario evaluation, the scenario reports FAIL/WARN with explicit evidence text ("beacon of expected kind not observed within Xs; other kinds seen: page_view×2") rather than passing on the wrong beacon.

### Unit tests — `backend/tests/test_beacon_wait_kind.py`
- `test_wait_ignores_wrong_kind_platform_beacon` — bucket gets page-view first, click at +400 ms → returns the click beacon *(fails before fix)*
- `test_wait_timeout_returns_none_with_wrong_kind_present`
- `test_grace_window_captures_companion_beacon`

### Unit tests — `backend/tests/test_evidence_beacon_selection.py`
- `test_no_click_candidate_returns_none` *(fails before fix — currently returns candidates[0])*
- `test_aep_identity_call_never_selected` *(fails before fix)*
- `test_aep_prefers_matching_event_type`

### Integration test — `backend/tests/test_click_navigation_beacon_integration.py`
- Run the CDP slice against `page_click_delayed_beacon.html`; assert the click scenario's evidence beacon is the `lnk_o` beacon, not the destination page view.

### Acceptance criteria
- Interaction scenarios wait for the expected beacon kind with a post-match grace window.
- Evidence beacons always match the expected kind or the verdict explains why none was found.

---

## Phase 5 — Tag Scan Rule-Matching Hardening

### Problem
`backend/core/audit/tag_scan/xdr_mapper.py` degrades to permissive matching:

- `_infer_rule_trigger_kinds` recognizes only `click` and `custom-code`; rules bound to hover/mouseover/focus/change/blur/media/viewport/time events yield empty kind sets.
- `_trigger_matches` with an unknown `expected_trigger` returns `bool(trigger_kinds)` — "any rule with any trigger matches."
- The canonical alias table (`backend/core/platform/launch/trigger_types.py`) holds ~8 tokens; `_draft_trigger_label` emits free-text labels the canonicalizer cannot round-trip.
- Event-name matching is unbounded substring search over `json.dumps` of the whole rule (`_rule_search_blob`) — a metric named "Click" matches nearly every rule.
- `custom_code_rule and expected_trigger == "scroll"` unconditionally forces `trigger_match = True`.

The net effect: defects are reported as mapped/PASS (silent false negatives).

### Changes

**5.1 Complete trigger-kind inference — `_infer_rule_trigger_kinds`**

Add detection for the missing Launch event module types (match on `module_path`/`delegate_id` tokens): `hover`/`mouseover`/`mouseenter` → `hover`; `focus`/`blur`/`change` → `form_field`; `submit` → `submit`; `media`/`video` → `media`; `enters-viewport` → `viewport`; `time-on-page`/`timer` → `time`; `scroll` (element/window) → `scroll`; `page-bottom`/`dom-ready`/`library-loaded`/`page-top` → `pageload`; `direct-call` → `direct_call`; `data-element-changed` → `data_element_change`; `history-change` → `history_change`.

**5.2 Expand the canonical alias table — `backend/core/platform/launch/trigger_types.py`**

Add aliases for every kind above (e.g. `hover`, `mouseover`, `mouse over`, `mouseenter` → `hover`). Add a round-trip contract: every label `_draft_trigger_label` can emit must canonicalize back to a kind.

**5.3 Fail closed on unknown triggers — `_trigger_matches`**

```python
if not expected_trigger:
    return TriggerMatch.UNVERIFIABLE   # not bool(trigger_kinds)
```

Introduce a three-state result (`MATCH` / `NO_MATCH` / `UNVERIFIABLE`). `UNVERIFIABLE` propagates to the scenario as **WARN** with evidence "expected trigger could not be canonicalized: '<raw>'" — never PASS. Remove the unconditional `custom_code_rule and expected_trigger == "scroll"` override; a custom-code rule may satisfy scroll only when its code blob contains scroll-related tokens (word-boundary), and that path also yields at most WARN-level confidence.

**5.4 Structured event-name matching — replace `_rule_search_blob` substring search**

- Build a structured index per rule: rule name tokens, event names extracted from action settings (`trackAction`, `eventName`, data element references, `s.events` assignments), and data element names referenced.
- Matching requires: minimum term length 4 after normalization; word-boundary token match; and the match must occur in rule name or extracted event fields — not arbitrary JSON values.
- Score matches (name match > event field match > DE reference); expose the matched field in the mapping evidence for traceability.

**5.5 Mapping verdict truthfulness**

`mapped = True` requires `trigger_match == MATCH` **and** a structured event match. `UNVERIFIABLE` trigger + event match → WARN ("rule found, trigger unverifiable"). No match → FAIL as today.

### Unit tests — `backend/tests/test_xdr_mapper_triggers.py`
- `test_hover_rule_trigger_kind_inferred` *(fails before fix — empty set today)*
- `test_all_draft_labels_round_trip` — every `_draft_trigger_label` output canonicalizes to a kind *(fails before fix)*
- `test_unknown_expected_trigger_is_unverifiable_not_match` *(fails before fix)*
- `test_custom_code_scroll_requires_scroll_tokens` *(fails before fix)*

### Unit tests — `backend/tests/test_xdr_mapper_event_matching.py`
- `test_generic_metric_name_does_not_match_all_rules` — metric "Click" vs 10-rule container matches ≤ the rules with click event fields *(fails before fix)*
- `test_min_term_length_enforced`
- `test_match_field_recorded_in_evidence`

### Integration test — `backend/tests/test_tag_scan_mapping_integration.py`
- Feed a captured Launch container fixture (rules with hover/scroll/click/custom-code events) plus an XDR expected set; assert per-scenario verdicts: correct rules map, missing rules FAIL, unverifiable triggers WARN. This is the tag-scan regression gate.

### Acceptance criteria
- No code path can produce `mapped=True` from a wildcard trigger or a blob substring hit.
- Every mapping records which field matched and how the trigger was resolved.

---

## Phase 6 — Consent, SPA, and Readiness Handling

### Problem
`runtime.py::apply_consent` tries a hard-coded selector list (top document only, first match wins, 0.4 s settle) after a fixed 1.5 s sleep in `runner.py`; there is no iframe/shadow-DOM traversal, no post-consent re-collection, and no distinct verdict — consent-gated tags are reported as **missing tracking** (false FAIL). SPA route changes and delayed events rely on the same fixed sleep.

### Changes

**6.1 Consent as a detected state — `backend/core/audit/cdp_slice/runtime.py`**

- `detect_cmp(tab) -> Optional[CmpInfo]`: probe for known CMP globals and containers — OneTrust (`window.OneTrust`, `#onetrust-banner-sdk`), Cookiebot (`window.Cookiebot`), TrustArc (`#truste-consent-track`), Didomi, Usercentrics, plus the existing generic selectors. Traverse same-origin iframes via CDP frame tree; record `cmp_detected`, `cmp_vendor`, `consent_interactable` (true when an accept control is reachable).
- `apply_consent`: use `detect_cmp`; click accept in whichever frame hosts it; wait bounded (≤ 3 s) for banner dismissal; return a structured result `{cmp_detected, accepted, vendor}` instead of `None`.
- When a CMP is detected but not interactable (cross-origin iframe, shadow DOM without open root): return `accepted=False` and record it.

**6.2 Post-consent re-collection — `backend/core/audit/cdp_slice/runner.py`**

When consent was accepted **after** the initial page-load beacon window: reset the `since` cursor and re-run the page-load beacon wait once (bounded), because many setups only fire on the post-consent (re)load; if the platform library loads only on next navigation, perform one `tab.reload()` and collect again. Both behind a config flag `AUDIT_CONSENT_RECOLLECT` (default on).

**6.3 `CONSENT_BLOCKED` verdict**

New scenario status/annotation: when `cmp_detected and not accepted` and the expected beacon was not observed, evaluate the scenario as **WARN with `blocked_reason="consent"`** (not FAIL), evidence naming the CMP vendor. Wire through scenario persistence (`AnalyticsPresenceScenarioDB` evidence JSON — additive field, no schema migration).

**6.4 Readiness instead of fixed sleep — `backend/core/audit/cdp_slice/runner.py`**

Replace the bare `await asyncio.sleep(1.5)` after `tab.get(url)` with a bounded readiness wait (max 5 s): document readyState complete AND (platform library present — `window._satellite` / `window.dataLayer` / `window.alloy` — OR network quiet ≥ 500 ms). Fall back to the current 1.5 s only when probing fails. No unbounded waits (aligned with the CDP plan's no-networkidle rule).

**6.5 SPA route-change capture — `backend/core/audit/cdp_slice/runtime.py` hooks**

Extend the installed page hooks to record `history.pushState`/`replaceState`/`popstate` transitions with timestamps into `window.__cdpAuditRouteChanges`; drain alongside beacons. Scenario evaluation for page-view coverage on SPA fixtures can then correlate virtual page views with route changes (evidence enrichment; no verdict change in this phase beyond making the data available).

### Unit tests — `backend/tests/test_consent_detection.py`
- `test_detect_onetrust_banner` / `test_detect_cookiebot_global` (DOM fixtures via local pages or mocked evaluate)
- `test_cmp_in_iframe_detected`
- `test_consent_result_structured`

### Unit tests — `backend/tests/test_consent_verdict.py`
- `test_blocked_consent_yields_warn_not_fail` *(fails before fix)*
- `test_no_cmp_missing_beacon_still_fail`

### Integration tests — `backend/tests/test_consent_spa_integration.py`
- Against `page_consent_gated.html`: default run accepts consent, re-collects, page-view scenario PASSes *(fails before fix)*; with accept forced off, scenario is WARN/`consent`.
- Against `page_spa_route.html`: route changes recorded in evidence.

### Acceptance criteria
- Consent-gated pages no longer produce false "missing tracking" FAILs.
- All new waits are bounded; the fixed 1.5 s sleep survives only as fallback.

---

## Phase 7 — Regression Gate & Traceability

### Problem
Nothing prevents these defects from regressing, and current exclusions/mis-waits are invisible in audit logs.

### Changes

**7.1 Detection regression suite — `backend/tests/test_detection_regression_suite.py`**

One parametrized suite running the Phase 0 fixture pages end-to-end through the page-scan CDP path, asserting a golden expectations file (`backend/tests/fixtures/expected/detection_golden.json`): per page → expected scenario keys, statuses, evidence-beacon kinds, and classification keys. Any future change that flips a classification or verdict fails this gate loudly with a diff.

**7.2 Classification traceability**

Everywhere `classify_interaction` / derivation results are consumed (runner canonicalization, launch engine scoping, scenario building), persist the classification `signals` (`rule`, `confidence`) into scenario/inventory evidence JSON. The audit UI and exports gain the ability to answer "why was this called hover?" without code archaeology.

**7.3 Structured detection logging**

Add `audit_logger` events (existing logger, additive):
- `element_excluded_from_scope` (element, key, rule, confidence)
- `beacon_wait_result` (kind expected, matched/timeout, other kinds seen)
- `consent_state` (vendor, accepted, recollected)
- `mapping_resolution` (metric, matched rule, matched field, trigger resolution)

**7.4 CI wiring**

Add the new test modules to the backend test run; the integration fixtures use the local fixture server only (no external network), keeping them CI-safe. Frontend: extend `frontend/e2e/audit.spec.ts` mock-data checks only if scenario status vocabulary changed (the `blocked_reason` field is additive; verify the results table renders WARN rows unchanged).

### Acceptance criteria
- The golden regression suite passes on the fixed code and fails if any phase's behavior regresses.
- Every classification, exclusion, wait outcome, and mapping decision is traceable in evidence/logs.

---

## Phase execution order & dependencies

```
Phase 0 (fixtures)
  ├─→ Phase 1 (beacon body parsing)      — independent
  ├─→ Phase 2 (classifier precedence)    — independent
  │       └─→ Phase 3 (unified derivation, builds on 2's guard/signals)
  ├─→ Phase 4 (kind-aware waits)         — depends on Phase 1 (kind checks need merged params)
  ├─→ Phase 5 (tag scan matching)        — independent
  └─→ Phase 6 (consent/SPA)              — depends on Phase 4 (re-collection uses kind-aware waits)
              └─→ Phase 7 (regression gate) — last, locks all behavior
```

Phases 1, 2, and 5 deliver the largest recall gains and can proceed in parallel.

## Risk notes (Part 1)

- **Phase 2** changes classification for existing audits; expect health-score shifts on re-audit (previously skipped click rows now evaluated — scores may drop, truthfully). Communicate before rollout.
- **Phase 5** converts silent PASSes to WARN/FAIL; same score-shift caveat for tag scans.
- **Phase 6** post-consent re-collection adds bounded per-page time (≤ ~5 s on consent-gated pages only).
- All evidence-JSON additions are additive; **Phase 12 adds an additive DB table** (`audit_page_collections`) and requires a non-destructive migration (create table + indexes). No destructive migration is expected.

---

# Part 2 — High-Volume Crawl Truncation & Freeze

> **The two failure modes (do not conflate):**
>
> 1. **Truncation** — audits complete but cover far fewer pages than scheduled. Causes: the explicit-list depth slice (`orchestrator.py:673`), unknown depth values defaulting to 1 page (`orchestrator.py::_convert_audit_depth_to_limit`), and the deep-scan CDP discovery cap defaulting to 200 (`env_defaults.py::AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES`).
> 2. **Freeze** — audits that are *not* sliced (manual-entry schedules mapped to depth `single` with large explicit lists; deep scans at depth `all`) hang or stall mid-run. Causes: quadratic per-page recomputation on the event loop, unbounded CDP/browser awaits, O(N²) JSON-blob persistence, and durable-path task-consumption deadlocks.
>
> Fixing (1) without (2) increases exposure to (2). Phases below are ordered so the stabilizers land before or with the uncapping.

---

## Phase 8 — Depth & Cap Correctness (truncation fix)

### Problem
Three independent caps silently shrink large scheduled audits:

1. **Explicit-list slice** — `backend/core/audit/orchestrator.py:671-675`:

```python
if audit_depth_normalized != "single" and len(urls_to_process) > url_limit:
    urls_to_process = urls_to_process[:url_limit]
```

Schedules pass explicit URL lists (`scheduler.py::_build_request_from_schedule` forwards `target_urls_json` as `urls`), so a 1,500-URL schedule with depth `"100"` audits 100 pages. Depth tiers were designed for *crawl discovery* sizing; applying them to a user-provided explicit list overrides explicit user intent.

2. **Unknown depth defaults to 1** — `orchestrator.py::_convert_audit_depth_to_limit` recognizes only `single/10/25/50/100/all`; anything else (e.g. numeric `"1500"`) logs a warning and returns **1**. A whole scheduled audit silently becomes one page.

3. **Deep-scan discovery cap 200** — `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES` defaults to 200 in `backend/env_defaults.py`; a deep scan of an 11,000-page site freezes its inventory at 200 and reports "complete."

### Changes

**8.1 Explicit URL lists are authoritative — `backend/core/audit/orchestrator.py`**

- Remove the depth slice for explicit lists. Replace with a single **safety cap** from config: `AUDIT_MAX_PAGES_PER_RUN` (new env var, generous default e.g. 20,000). When the explicit list exceeds it, truncate at the safety cap and log at **WARNING** with counts (`requested=N, capped=M`) — and record the truncation in `evidence_summary` so the UI can show "audited M of N requested pages."
- Depth continues to size **crawl expansion** only (the `len(urls_to_process) < url_limit` branch is unchanged).

**8.2 Numeric depth support — `_convert_audit_depth_to_limit`**

```python
if depth.isdigit():
    return max(1, min(int(depth), AUDIT_MAX_PAGES_PER_RUN))
```

before the unknown-value fallback. Change the unknown-value fallback from `return 1` to raising a request-validation error at the API layer (`analytics-presence-audit/run` request validation and schedule creation validation in `base_controller.py`) so bad depth values are rejected at submission time, not silently shrunk at execution time. For defense in depth, the execution-time fallback becomes the safety cap (not 1) with an ERROR log.

**8.3 Deep-scan discovery cap — `backend/env_defaults.py` + `backend/core/audit/deep_scan/`**

- Make the effective BFS discovery limit `max(AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES, requested_page_target)` where the page target derives from the schedule/request, so a deep scan requested for a large site is not silently pinned at 200.
- When discovery stops due to the cap (frontier not empty), persist `inventory_truncated=true` + the cap value in the audit's discovery metadata, and surface it in the coverage summary — "complete" must never be claimed on a capped inventory (aligns with the coverage ledger's completeness-gate principle).

**8.4 Schedule validation — `backend/controllers/base_controller.py` (schedule endpoints)**

On schedule create/update: validate `audit_depth` against the accepted vocabulary (tiers or numeric), and when `target_urls_json` is provided with a tier depth, warn/normalize (explicit list + tier depth is the ambiguous combination that produced this bug).

### Unit tests — `backend/tests/test_audit_depth_limits.py`
- `test_numeric_depth_parsed` — `"1500"` → 1500 *(fails before fix — returns 1)*
- `test_unknown_depth_rejected_at_api` / `test_execution_fallback_is_safety_cap_not_one`
- `test_explicit_list_not_sliced_by_tier_depth` — 1,500 explicit URLs + depth `"100"` → all 1,500 kept *(fails before fix)*
- `test_safety_cap_applies_with_warning_and_evidence`
- `test_crawl_expansion_still_respects_depth` — no regression on the discovery branch

### Unit tests — `backend/tests/test_deep_scan_discovery_cap.py`
- `test_discovery_limit_scales_with_request`
- `test_truncated_inventory_flagged` — capped frontier → `inventory_truncated=true` in metadata

### Integration test — `backend/tests/test_scheduled_audit_url_count.py`
- Build a schedule with 300 explicit fixture URLs and depth `"100"`; run through `_build_request_from_schedule` → orchestrator URL-resolution (mock the page executor); assert all 300 enter processing and evidence reports no truncation.

### Acceptance criteria
- No code path reduces a scheduled audit's page set except the single named safety cap, and every reduction is logged and visible in audit evidence.

---

### Verification checkpoint (avoid unnecessary refactors)

After shipping Phase 8 in isolation (staged rollout), run one scheduled audit that previously hit the 1,500–11,000 page range and confirm:

- The audit terminal state is reached (no “RUNNING forever” / no mid-run hang).
- The evidence/summary reports an audited page count close to the schedule (minus the safety cap only).

If audits still stall/freeze after Phase 8, proceed with Phases 9 and 10 immediately. If truncation was the only issue, you can stop after Phase 8 and avoid the heavier O(N²)/storage refactors.

---

## Phase 9 — Incremental Aggregation (kills the progressive stall)

### Problem
`backend/core/audit/orchestrator.py` (~line 2004, `_persist_completed_url_live`): after **every** page, all scenario rows persisted so far are reloaded and rescored:

```python
persisted = live_db.exec(
    select(AnalyticsPresenceScenarioDB).where(
        AnalyticsPresenceScenarioDB.audit_id == audit.id
    )
).all()
```

At ~50 scenarios/page this is O(N²) row-loads across a run (page 5,000 reloads 250,000 rows), executed synchronously **on the audit's event loop** — blocking the other in-flight pages, WebSocket progress, and cancel checks. Past MySQL's 60 s read timeout the SELECT starts failing; the exception is swallowed at `warning` level, and the audit "runs" with frozen progress. This is the primary freeze signature.

### Changes

**9.1 Incremental counters — `backend/core/audit/orchestrator.py`**

Maintain running aggregates instead of recomputing from all rows:

- Keep an in-memory accumulator on the audit run (`total/passed/failed/warn` counts, per-category weighted-score components) updated from each page's `scenario_results` as it completes. The weighted health score in `core/audit/scoring.py` must expose an incremental form: `update_weighted_accumulator(acc, new_scenarios)` + `finalize_weighted_score(acc)` producing identical output to `calculate_weighted_health_score` over the concatenation (add a property test asserting parity).
- DB write per page becomes a single UPDATE of the audit row from the accumulator — no scenario SELECT.
- Guard for concurrent-page correctness: page scans may complete concurrently within the same event loop, so ensure accumulator updates happen in a single “done-task processing” section (or protect with an `asyncio.Lock`). No cross-thread locking is needed, but mutation must be deterministic.

**9.2 Reconciliation at completion**

At audit end (and on resume paths), do **one** full recompute from DB rows as today, compare with the accumulator, log any drift at WARNING. This keeps the final stored score authoritative while removing the per-page O(N) reads.

**9.3 Offload the per-page persistence — same file**

The per-page persistence call (`_persist_completed_url_live`) runs via `asyncio.to_thread(...)` so scenario INSERTs and the audit-row UPDATE never block the event loop.

**9.4 Fail loudly**

Replace the swallow (`logger.warning("Live partial persistence failed (non-fatal)...")`) with: increment a consecutive-failure counter; at 3 consecutive persistence failures, mark the audit `FAILED` with the persistence error in `evidence_summary` and stop the run. A run that cannot persist progress must not keep burning hours invisibly.

### Unit tests — `backend/tests/test_incremental_scoring.py`
- `test_incremental_matches_full_recompute` — property test over randomized scenario batches: accumulator result == `calculate_weighted_health_score(all)` *(new invariant)*
- `test_per_page_update_no_scenario_select` — assert (via query counter/mock session) that page completion issues no `SELECT` over `AnalyticsPresenceScenarioDB`
- `test_three_persistence_failures_fail_audit` *(fails before fix — currently infinite tolerance)*

### Integration test — `backend/tests/test_large_audit_constant_page_cost.py`
- Simulated 300-page audit with stub page executor; assert per-page completion wall time does not grow with page index (bounded variance), and event-loop responsiveness (a heartbeat coroutine) never starves > 1 s.

### Acceptance criteria
- Per-page cost is O(1) in pages completed; event loop never blocked by aggregation; persistence failure is terminal and visible, not silent.

---

## Phase 10 — Bounded Awaits & Page Isolation

### Problem
No timeout exists on: `tab.get(url)` (`cdp_slice/runner.py`, `deep_scan/cdp_bfs_crawler.py`), CDP `evaluate` calls, browser teardown `browser.aclose()` (`core/browser/nodriver_pool.py`), or browser-slot acquisition (`nodriver_pool.py::checkout` — `self._slots.acquire` blocks forever; 6 leaked slots deadlock the pool silently). One page that never fires `load` can hang an entire audit — permanently under the durable path's `--pool=solo` worker where Celery time limits are not enforced.

### Changes

**10.1 Timeout wrapper — `backend/core/audit/cdp_slice/` (new `waits.py` or in `runtime.py`)**

```python
async def bounded(awaitable, timeout_s: float, *, label: str, on_timeout: str = "raise"):
    try:
        return await asyncio.wait_for(awaitable, timeout=timeout_s)
    except asyncio.TimeoutError:
        raise PageStepTimeout(label, timeout_s)   # typed, catchable per page
```

Apply to every unbounded await, with config-backed budgets (new env vars, defaults in `env_defaults.py`):
- `tab.get(url)` → `AUDIT_PAGE_NAV_TIMEOUT_S` (default 30)
- CDP `evaluate` / snapshot calls → `AUDIT_CDP_EVAL_TIMEOUT_S` (default 10)
- `browser.aclose()` in `nodriver_pool.py::_teardown_browser` → 10 s, then kill the Chromium process by PID (the lease already knows it) and **always release the slot** in a `finally`
- `self._slots.acquire` in `checkout()` → bounded acquire (default 120 s) that raises `BrowserPoolExhausted` with pool diagnostics instead of waiting forever

**10.2 Per-page hard deadline — `orchestrator.py` page task + `page_scan/cdp_runner.py`**

Wrap each page's full execution in `asyncio.wait_for(..., AUDIT_PAGE_TOTAL_BUDGET_S)` (default 180). On timeout: the page is marked FAILED with reason `page_budget_exceeded`, its browser lease force-recycled, and the audit **continues**. This gives the in-process path the page-level enforcement the solo Celery pool cannot provide.

Timeout handling must be **truth-preserving**: scenarios on that page should end as `UNVERIFIABLE`/`WARN` (evidence: "timed out before expected beacon/interaction evidence was observed"), not as misleading PASS/FAIL.

**10.3 Deep-scan BFS navigation — `deep_scan/cdp_bfs_crawler.py`**

`await tab.get(current)` gets the nav timeout; a timed-out URL is recorded in the frontier's `failed` set and the loop continues (today an exception path can end discovery silently).

### Unit tests — `backend/tests/test_bounded_awaits.py`
- `test_bounded_raises_typed_timeout`
- `test_slot_acquire_timeout_raises_pool_exhausted` *(fails before fix — blocks forever)*
- `test_teardown_timeout_kills_and_releases_slot` — slot count restored after a wedged `aclose`

### Integration test — `backend/tests/test_hung_page_isolation.py`
- Fixture server route that accepts the connection and never completes the response; run a 3-page audit where page 2 is the hanging URL; assert page 2 FAILs with `page_budget_exceeded`, pages 1 and 3 complete, audit reaches a terminal state *(fails before fix — audit hangs)*.

### Acceptance criteria
- No await in the page-execution path can block longer than its configured budget; a hung page costs its budget, never the audit.

---

## Phase 11 — Discovery Budget, Progress & Cancellation

### Problem
Depth-`all` discovery crawls up to 50,000 URLs (`orchestrator.py:700-704`) through `crawler.py::crawl_page` with **no time budget and no cancel check** in the loop; reachability probing then HEAD/GETs every candidate (concurrency 12, 8 s timeout, doubled on 403/405). Hours can pass with the UI stuck at "Discovering URLs… 0%" and Cancel non-functional — indistinguishable from a hang.

### Changes

**11.1 Discovery budget — `backend/core/audit/crawler.py`**

Add `deadline` parameter to `crawl_page` (config `AUDIT_DISCOVERY_BUDGET_S`, default 900). The BFS loop checks the deadline and `is_audit_cancelled(audit_session_id)` each batch iteration; on budget expiry it returns what it has, flagged `discovery_truncated=true` (consistent with Phase 8.3's truncation transparency).

**11.2 Reachability budget — `orchestrator.py::_filter_deduped_urls_by_reachability`**

Wrap the `asyncio.gather` in an overall `asyncio.wait_for` (`AUDIT_REACHABILITY_BUDGET_S`, default 300); on expiry, treat unprobed candidates as reachable (current backfill philosophy already prefers keeping depth usable) and log the shortfall.

**11.3 Discovery progress heartbeat**

Emit a WebSocket progress event (existing `websocket_manager.send_audit_status_update`) every N discovered URLs / every 15 s from within the crawl loop: `{"current_activity": "Discovering URLs… {found} found"}`. The frozen-at-0% experience disappears even when discovery is legitimately long.

**11.4 Cancellation propagation**

`is_audit_cancelled` checks added inside: the crawl batch loop, the reachability semaphore worker, and between page batches (already exists) — so Cancel takes effect within one batch interval anywhere in the run.

### Unit tests — `backend/tests/test_discovery_budget.py`
- `test_crawl_stops_at_deadline_returns_partial`
- `test_crawl_checks_cancellation` *(fails before fix)*
- `test_reachability_overall_budget`

### Integration test — `backend/tests/test_discovery_progress_events.py`
- Crawl a 50-page fixture site; assert ≥ 2 progress events emitted during discovery and `discovery_truncated` absent; repeat with a 1 s budget and assert truncation flagged.

### Acceptance criteria
- Discovery always terminates within its budget, reports progress while running, and honors Cancel.

---

## Phase 12 — Storage Scalability (per-page persistence)

### Problem
Two O(N²) persistence patterns:

1. **Durable path** — `backend/core/audit/page_scan/cdp_runner.py::persist_page_collection_to_audit`: each page reads the audit's entire `technical_details` JSON, appends its collection, **re-concatenates all inventory from all pages**, writes the whole blob back. ~220 MB by page 11,000 (past MySQL `max_allowed_packet`), failures swallowed at `debug`, and all page tasks serialize on the one audit row.
2. **In-process path** — `orchestrator.py` accumulates `all_scenario_results` / `all_technical_details` / `all_discovered_interactions` in RAM for the whole run (multi-GB at 11k pages).

### Changes

**12.1 Per-page collection rows**

New table `audit_page_collections` (SQLModel in `backend/models/analytics_presence.py`): `audit_id`, `audit_session_id`, `source_url`, `scenarios_json`, `inventory_json`, `status`, `created_at`, unique on `(audit_id, source_url)`. `persist_page_collection_to_audit` writes **one insert/upsert per page** — no read-modify-write, no cross-page concatenation. Migration note: additive table; `technical_details["page_collections"]` writing is removed, readers fall back to it for historical audits.

**12.2 Aggregate on read**

Consumers of `technical_details["discovered_interactions"]` / `page_collections` (dashboard/results endpoints in `base_controller.py`, coverage summary) read from `audit_page_collections` for new audits, with pagination for large runs. Search call sites via `rg "page_collections|discovered_interactions" backend frontend` and migrate each; keep response shapes unchanged for the frontend.

**12.3 Bound in-process accumulation — `orchestrator.py`**

`all_scenario_results` etc. are flushed per batch: after each batch's scenarios are persisted (they already are, per-page), drop the in-memory copies and retain only the Phase 9 accumulator + lightweight per-URL status list. Final response assembly reads from DB (bounded query) rather than RAM.

**12.4 Persistence failures are loud**

All `except Exception: logger.debug(...)` swallows in `cdp_runner.py` persistence and `audit_progress_bridge.py::_persist_progress_to_db` are raised to ERROR with the audit id, and feed the Phase 9.4 consecutive-failure circuit breaker.

### Unit tests — `backend/tests/test_page_collection_rows.py`
- `test_page_persist_is_single_upsert_no_blob_read` *(fails before fix)*
- `test_duplicate_page_upsert_idempotent`
- `test_reader_fallback_for_legacy_audits`

### Integration test — `backend/tests/test_storage_scale_smoke.py`
- Simulate 500 page collections; assert `technical_details` size stays bounded (< 1 MB), memory of the run process stays flat across batches (tracemalloc snapshot comparison), dashboard endpoint returns paginated interactions.

### Acceptance criteria
- Bytes written per page is O(page), not O(audit); RAM per run is O(batch), not O(run).

---

## Phase 13 — Durable Path Completion & Run-Level Guardianship

### Problem
The Celery durable path (`AUDIT_DEEP_DURABLE_ORCHESTRATION=1`) has the right architecture but three deadlock paths and no guardian:

1. `aggregate_scan_task` is dispatched **only** by the last successful `scan_page_task` (`core/jobs/audit_tasks.py:553`); nothing else ever finalizes.
2. Three paths consume a page task without re-dispatching a replacement: lease/URL mismatch (`no_lease` return), `domain_concurrency_busy` (`ledger.fail(requeue=True)` re-queues state but enqueues no task — and the default per-domain limit of 2 guarantees constant rejections since all pages share one domain), and cancel.
3. `run-audit-worker.bat` runs `-c 1 --pool=solo`: time limits unenforced, strictly serial pages, one hung page = permanent freeze. Redis failure silently downgrades the ledger/frontier to process-local memory.
Plus, run-level: no whole-audit deadline, no startup reaper for audits left `RUNNING` by a crash (in-process path loses everything on restart).

### Changes

**13.1 Watchdog task — `backend/core/jobs/audit_tasks.py` (new `audit.watchdog`)**

Celery Beat task every 60 s, for each non-terminal durable audit:
- `reconcile_stale_leases()` on its ledger
- For every `queued` page with no in-flight task (track dispatched task ids in the ledger entry), dispatch `scan_page_task.delay(...)` — this makes `requeue=True` actually mean requeue
- If `is_drain_complete()` and no aggregate has run → dispatch `aggregate_scan_task`
- If audit age > `AUDIT_RUN_DEADLINE_S` (config, default site-size-scaled) → mark FAILED with reason `run_deadline_exceeded`, DLQ remaining pages
This single mechanism closes all three deadlock paths.

**13.2 Domain gate without task loss — `audit_tasks.py`**

Replace the `fail(requeue=True)`-and-return on `domain_concurrency_busy` with Celery retry: `raise self.retry(countdown=jittered_backoff, max_retries=None_until_deadline)` so the task itself returns to the queue instead of relying on a replacement dispatch. Raise the default per-domain limit rationale into config review (single-domain audits should size it to the page-worker count).

**13.3 Worker topology — `run-audit-worker.bat` + `backend/core/jobs/audit_celery_app.py`**

- Windows dev: keep `--pool=solo` but start **N worker processes** (one per queue role; page queue gets multiple solo workers) so pages run in parallel and one hung page doesn't stop the audit — the Phase 10 per-page budget provides the enforcement solo pools lack.
- Linux prod: document/provide `--pool=prefork -c {AUDIT_PAGE_WORKERS}` so Celery hard time limits actually enforce.

**13.4 Fail-loud durability — `page_ledger.py`, `frontier.py`, `audit_progress_bridge.py`**

When a durable run's Redis is unreachable: **abort the run** with a clear FAILED reason instead of silently downgrading to `MemoryPageLedger`/in-memory frontier (memory fallback remains only for explicitly non-durable/local runs). Reuse one Redis client in the progress bridge instead of a new connection per event.

**13.5 Startup reaper — `backend/main.py` (or scheduler startup hook)**

On backend start: audits in `RUNNING` with no live heartbeat (new `last_progress_at` column, updated by the Phase 9 per-page UPDATE and progress bridge) older than a threshold → mark `FAILED` reason `orphaned_by_restart` (in-process runs) or hand to the watchdog (durable runs). No audit stays `RUNNING` forever again.

### Unit tests — `backend/tests/test_audit_watchdog.py`
- `test_watchdog_redispatches_queued_pages` *(fails before fix — no dispatcher exists)*
- `test_watchdog_triggers_aggregate_on_drain`
- `test_watchdog_enforces_run_deadline`
- `test_domain_busy_retries_instead_of_losing_task` *(fails before fix)*

### Unit tests — `backend/tests/test_durable_fail_loud.py`
- `test_redis_unreachable_aborts_durable_run` *(fails before fix — silent memory downgrade)*
- `test_reaper_fails_orphaned_running_audits`

### Integration test — `backend/tests/test_durable_kill_resume.py`
- With a fake/local Redis: enqueue a 20-page durable audit, kill the page worker after page 8, restart; assert the watchdog re-leases and the audit reaches `COMPLETED` with all 20 pages terminal — the kill/resume proof the CDP plan requires before enabling durable by default.

### Acceptance criteria
- A durable audit always reaches a terminal state: pages drain via watchdog redispatch, aggregation always fires, deadlines bound the whole run, and infrastructure failure aborts loudly instead of hanging silently.

---

## Part 2 execution order & dependencies

```
Phase 9 (incremental aggregation)  ─┐
Phase 10 (bounded awaits)          ─┼─→ Phase 8 (uncapping) safe to enable at scale
Phase 11 (discovery budget)        ─┘
Phase 12 (storage scalability)     — required before routinely running > ~2,000 pages
Phase 13 (durable completion)      — required before enabling AUDIT_DEEP_DURABLE_ORCHESTRATION by default
```

- Phases 9, 10, 11 are independent of each other and of Part 1; start in parallel.
- Phase 8's code changes can land early behind accurate logging, but the safety cap should stay conservative until 9 + 10 are verified by the `test_large_audit_constant_page_cost` and `test_hung_page_isolation` gates.
- Phase 13 is the strategic end-state for 1,500–11,000-page runs: the in-process path (even stabilized) remains a single process and should be considered bounded to ~2,000 pages; beyond that, durable orchestration with multiple workers is the correct execution model.

## Risk notes (Part 2)

- **Phase 8** will expose real workloads to real durations: an 11,000-page audit is legitimately hours of work. Pair the rollout with the Phase 11 progress heartbeats so long ≠ frozen for operators.
- **Phase 9** changes live partial scores from recomputed-truth to accumulator-with-final-reconciliation; interim scores may differ by rounding until the completion reconciliation. Final scores are unchanged (parity-tested).
- **Phase 12** adds one table; legacy audits remain readable via fallback. No destructive migration.
- **Phase 13** changes worker deployment topology; update `run-audit-worker.bat` and prod deployment docs together to avoid a config/code mismatch.

## Cross-part dependency

Part 1 and Part 2 are independently shippable. One shared surface: `backend/core/audit/cdp_slice/` — Part 1's kind-aware waits (Phase 4) and Part 2's bounded awaits (Phase 10) touch the same wait/runtime code. Land Phase 10's `bounded()` wrapper first or together with Phase 4 so all new waits are budget-bounded from the start; a wait that is kind-aware but unbounded reintroduces the freeze risk.
