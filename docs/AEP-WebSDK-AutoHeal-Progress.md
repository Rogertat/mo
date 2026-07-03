# AEP Web SDK Auto-Heal — Progress

**Companion to:** [`AEP-WebSDK-AutoHeal-Plan.md`](./AEP-WebSDK-AutoHeal-Plan.md) (the build plan).
**Convention:** one dated entry per item; keep the summary table at the top in sync. Anchor on symbols, not line numbers.
**Test gate:** **68 failed / 1717 passed / 9 skipped** (~91s) on branch `feature/r_ui` after the 2026-07-02 interaction-detection fix campaign (same 68 pre-existing failures, verified test-by-test — `backend/pytest-run3-2026-07-02.txt`). **Hold ≤ 68 failed.** Run with the canonical no-hang command (see `CLAUDE.md`). (Was 68/1675 after the 2026-07-01 form/scroll/search change; 68/1605 after Phase 5; 68/1543 pre-Phase-1.)

---

## Summary table

| Phase | Item | Status | Notes |
|---|---|---|---|
| 0 | Baseline & mock-first safety | ✅ DONE | 68 failed held; `AEP_MODE=auto`→mock (403), `TAGS_MODE=mock` |
| **1** | **AEP runtime-proof engine** | ✅ **DONE (2026-06-30)** | `aep_heal_runtime_proof.py` + 16 tests green |
| **2** | **Resolver seam (`Platform.AEP` behind `AEP_HEAL_ENABLED`)** | ✅ **DONE (2026-06-30)** | flag default OFF; bridge `aep_fix_action_payload`; real `_action_aep_rule`; +14 tests green |
| **3** | **Closed-loop coordinator (deploy→prove→score→rollback→log)** | ✅ **DONE (2026-06-30)** | `aep_heal_orchestrator.py` (`AepHealOrchestrator`); reuses deploy/proof/score/rollback; +10 tests green |
| **4** | **Correlation-field stamping + real Playwright proof driver** | ✅ **DONE (2026-06-30)** | `xdm._{tenant}.healCorrelationId` threaded end-to-end (backward-compatible); `aep_heal_proof_driver.py` (fake-page tested); +14 tests green |
| **5** | **Read-only `/aep/heal-runtime-proof` endpoint + scheduled-recheck wiring** | ✅ **DONE (2026-06-30)** | `aep_heal_proof_service.py`; new endpoint; dark `AEP_HEAL_RECHECK_ENABLED` branch; deploy now persists `correlation_id`/`heal_url`; +8 tests green |
| 6 | **Supervised live validation** (owed) | ⛔ BLOCKED | needs a throwaway test property + a live Adobe session (`TAGS_MODE=live`) + the AEP entitlement; validate the 3 best-effort payload shapes + Core delegate ids read-only first |
| 5 | Capabilities + score-delta | ⬜ TODO | compute `heal_supported_aep`; attach `GapCode` per row |
| 6 | Tier-2 live + heal-path hardening | ⬜ TODO | `correct_firing_rule` live; empty-extension guard; wire verify helpers; async + lock |
| 7 | Tier-3 + supervised live validation | ⛔ BLOCKED | needs "Adobe Experience Platform API" entitlement + throwaway test property |

Legend: ✅ done · 🔄 in progress · ⬜ todo · ⛔ blocked.

---

## Dated log

### 2026-07-02 (later) — vasopotweb.netlify.app live diagnosis: 6 more detection fixes ✅

User ran two scoped AEP diagnoses on their own demo shop (Launch dev lib + alloy, datastream
`80fbf240…`) and got wildly different results (33 vs 8). Ground truth was established with a
read-only probe (per-control Edge payload capture), each defect root-caused and fixed:

1. **Detection click-sampler navigated the audited page** (`_try_click_interactions` plain-clicked
   nav links → landed on shop.html → false page_load failure, blank /ee capture, discovery ran on
   the wrong page). Now skips navigating elements (`_element_navigates_document`) + restores the
   URL if a JS handler still navigates.
2. **Prescriptive false PASS on non-click events**: `has_web_interaction_link_click` counted ANY
   `web.webInteraction` payload — a scroll-depth beacon satisfied the click contract (W wishlist
   button). Now: eventType match, or the `linkClicks` metric present; a declared different
   `web.webinteraction.*` subtype never matches.
3. **No-blueprint = fabricated FAIL**: prescriptive probes for subtypes without contract rows
   (image_click etc.) never performed the interaction and scored FAIL "0 tracking calls". AEP now
   falls back to the legacy capture verdict (gap_code kept when tracking is absent); other
   platforms unchanged.
4. **Prescriptive CTA enrich re-keyed every row to "cta"** (dropping the inventory's card_click…)
   and forced FAIL on missing contracts. Now respects the classified subtype, tries the generic
   cta contract as fallback, and keeps the legacy verdict when no contract exists.
5. **link_collector missed RELATIVE hrefs** (`shop.html`) — text_link/logo_home/nav/footer
   candidates never existed on relative-href sites; `index.html` now also matches the logo rule.
   (Shared collector — additive for Launch/GTM too.) Scoped CTA collection additionally picks up
   unclassified generic buttons/links by tag (the classifier deliberately leaves them keyless).
6. **Ctrl+click dead-end**: JS-handled links (preventDefault + location.href) never open a tab —
   8/9 clicks burned 10 s each and produced NO row. Fallback: plain click + Launch-style restore;
   page-view/decisioning events are now excluded from CTA hit evidence (positive-ID parity with
   the probes) so the restore's page view can't read as CTA tracking.

Frontend: INFO rows are now VISIBLE in the default results view (label "Not Present") — a scoped
audit no longer looks like the selection was ignored; the label extractor no longer leaks the
tracking count as the CTA label (`CTA: "2"`), and probe rows use their `Control:` evidence line.

**Verified end-to-end on the live site**: final scoped prescriptive run reports exactly the ground
truth — W=FAIL wrong_event (only a scroll event fires), ADD TO CART=FAIL missing_field (linkClicks
w/o name/value), logo=FAIL missing_field (empty link name), HOME + category cards=WARN
duplicate_tracking (the site genuinely fires linkClicks twice per click), image clicks=PASS,
phone/whatsapp/back-to-top=Not Present. Tests: `tests/test_aep_vasopot_fixes.py` (21) + 2 frontend
tests; suite **68 failed / 1758 passed / 9 skipped** (identical failure set).

### 2026-07-02 — AEP interaction-detection fix campaign (hands-free session) ✅

User-reported: per-interaction detection "didn't work properly" across the 27 interaction types on
real sites. Root causes located and fixed on the **AEP side only** (Launch/Analytics paths untouched):

1. **Per-subtype CTA attribution** (`cta_tracking_engine._aep_cta_subtype_key`): AEP CTA rows were
   hardcoded `interaction_filter_key="cta"`, folding button_click / text_link / logo_home /
   card_click / hero_banner / popup into one bucket — a subtype-scoped audit dropped every row and
   reported NOTHING. Now: inventory-classified key → registry resolver over discovery signals
   (placement/link_kind/nav_role) → label keywords → element tag (button→button_click, a→text_link)
   → "cta"; scoped audits remap to the in-scope click-family key when the element plausibly matches
   (never faking specific subtypes like hero_banner). **Live-verified on ibm.com: rows now emit
   `button_click` and `hero_banner` keys.**
2. **Scope pass-through**: `AepWebSdkAuditEngine._run_cta_tracking_analysis` now passes
   `scoped_cta_filter_keys(scope_runner)` (parity with the Launch engine, which always did).
3. **Scoped-audit empty results**: new `_add_scoped_no_target_rows` emits a score-neutral INFO row
   per in-scope key with no scenario ("no matching control found") — a scoped audit can no longer
   come back empty and look like detection never ran.
4. **Flag flips (kill switches kept)**: `AEP_UNIFIED_PRESENCE` and `AEP_HEAL_EDGE_VALIDATION` now
   **default ON** (`env_defaults.py`). The deep audit adopts the shared presence verdict (alloy /
   `__alloyNS` alone = present; live-verified on intel.com where zero Edge calls fired in the load
   window yet alloy was present), and Edge delivery receipts count: an AEP beacon whose every
   observed response was HTTP ≥ 400 no longer proves an interaction (probe layer
   `beacon_positively_rejected` + CTA `_drop_positively_rejected_aep_hits`; 'unreadable ≠ failure'
   rule preserved — sendBeacon /collect never downgrades).
5. **AEP internal-search was structurally broken**: `count_aep_search_hits_during` parsed the Edge
   RESPONSE envelope (`handle`/`errors`) for request-shaped XDM (`events[]`) — could never match on
   a live site. Now reads `response.request.post_data` + a status guard.
6. **Scroll analyzer missed first-party CNAME edges**: `_is_websdk_scroll_url` now tries the strict
   `is_aep_tracking_url` first (sanalytics.verizon.com / edgedc.ibm.com count), keeping the legacy
   Adobe-host test as a net. AEP scroll was a guaranteed FAIL on first-party-edge sites before.
7. **Late-Edge-call staleness**: `aep_interact_ee` / `aep_page_view` scenario rows derived from
   booleans frozen before late Edge calls landed (the listener stays attached; the request list
   keeps growing — observed live on ibm.com: verdict said 0, beacon step said 2). Rows now derive
   from the live lists.
8. **Cleanup**: removed the dead brittle `AEP_WEBSDK_PATHS` substring constant (quick_scan/config +
   the legacy shim re-export).

**Tests:** new `tests/test_aep_interaction_detection_fixes.py` (31 tests) + `test_aep_presence.py`
default-flag tests updated (defaults now ON). Full suite **68 failed / 1717 passed / 9 skipped** —
identical failure set to baseline (diffed test-by-test). Live read-only verification runs:
intel.com + ibm.com (`backend/audit-verify-*-2026-07-02.txt`).

**New doc:** [`AEP-AutoHeal-How-It-Works.md`](./AEP-AutoHeal-How-It-Works.md) — plain-language
end-to-end explanation of the Auto Heal flow (credentials asked/held, every hop, what's mock vs
real, the gap list before live).

### 2026-07-01 — Search reshape + Layer-2 on scroll/form + 5-phase form parity (auto-heal quality) ✅
Follow-up to the hover change, extending the same "don't masquerade as a click" + Adobe-parity work to forms, scroll and search.

**What shipped:**
- **Search reshaped to a valid XDM shape.** `aep_internal_search_classified` moved off the non-standard `xdm_path: siteSearch.term` / `eventType: search` (which the Edge would likely drop) onto `web.webInteraction.linkClicks` + `eventType: web.webinteraction.internalSearch` + `type=other` + name — the link-click model Plan §4.1 recommends. (Capturing the actual search TERM dynamically is a follow-up: needs a value data element / a tenant term field, the latter schema-gated.)
- **Layer-2 (`web.webInteraction.type="other"` + descriptive name)** applied to `aep_scroll_depth`, `aep_form_submit_classified`, `aep_form_start_tracking` (hover already had it) — so every non-click interaction that rides the linkClicks metric is separable from real clicks in reporting.
- **Form-phase parity with Adobe (5 phases).** Added 3 new recipes — `aep_form_field_error_tracking` (native Core `change`), `aep_form_load_tracking` (native `entersViewport` scoped to a `form`), `aep_form_abandon_tracking` (**best-effort placeholder** — Core has no blur/beforeunload, so it maps to a scoped form-field click and overlaps form-start; true abandon needs the site's data layer / custom code). New builder triggers `change` / `formview` / `blur` (`websdk_rules.TRIGGER_EVENT_DELEGATES` + `default_event_settings`; new `CORE_CHANGE_EVENT_DELEGATE = core::events::change`). New phases routed by keyword (specific form-phase keywords ordered before the generic `("form",)` fallback).

**Tests:** parametrized `test_tier1_recipe_shapes` extended (search eventType updated + 3 new phase rows); +`test_non_click_interactions_carry_distinct_web_interaction_type`, `test_search_recipe_uses_standard_xdm_shape`, `test_new_form_phases_present_and_healable`; +3 trigger tests (`change`/`formview`/`blur`). Files: `aep_heal_plan.py`, `websdk_rules.py` + `test_aep_heal_plan.py`, `test_websdk_rule_trigger.py`.

**Verification:** targeted 120/120 green; full suite **68 failed / 1675 passed / 9 skipped** (122s) — failed count unchanged (no regression). Captured to `backend/pytest-form-scroll-search-full.txt`. **Not live-validated** — the custom eventTypes/types, the search reshape, and the new triggers (esp. form-abandon) are best-effort-to-spec until the one supervised live run (Phase 6).

### 2026-07-01 — Hover distinguished from clicks in healed data (auto-heal polish) ✅
**Problem:** the `aep_hover_tracking` recipe stamped `eventType: web.webinteraction.linkClicks` — the SAME classifier as a real click (`aep_button_click_tracking`) — so a *healed* hover was indistinguishable from a healed click in AEP reporting. The mature Adobe/Analytics heal separates them at the beacon level (click = `pe=lnk_o`, hover = `pe=o` "other"). This is an auto-heal **output-quality** gap, NOT a detection gap (detection already treats hover/click as separate scenarios + probes).

**What shipped (two layers; both no-schema, buildable without live access):**
- **Layer 1 — hover gets its own eventType.** `aep_heal_plan.py` `aep_hover_tracking.event_type` → `web.webinteraction.hover` (was `…linkClicks`), mirroring how scroll/form already use custom extensible-enum eventType strings.
- **Layer 2 — the XDM analog of Adobe's `pe=o`.** The hover recipe now also carries `web_interaction_type: "other"` + `web_interaction_name: "Hover interaction"`; `websdk_rules.build_xdm_data_element_payload` gained optional `web_interaction_type`/`web_interaction_name` params that stamp the standard `web.webInteraction.type` / `web.webInteraction.name` fields (standard Web-Details fields — no schema change). Threaded through the full 6-layer `create_xdm_data_element` chain (recipe → `run_aep_heal_fix` → `TagsClient` ABC/Mock/Real → `AutotagService.create_xdm_data_element` → builder); all new params optional + `""`-default → byte-identical payload for clicks and the from-scratch setup path. No change needed in `build_aep_heal_plan`/the resolver bridge (both already spread the whole recipe) or the runtime proof (it matches on the correlation id, not eventType).
- **Ceiling (honest):** hover still increments the standard `linkClicks` metric (tagged distinctly, so filterable/segmentable). A fully separate hover metric/dimension needs a custom schema field → Tier-3, entitlement-gated (403).

**Tests:** +2 builder tests (`test_websdk_rules`: stamps type/name when provided; omits when absent) + updated `test_aep_heal_plan.test_hover_recipe_is_healable` (asserts distinct eventType + `type=other`) + updated `test_tags_client` delegation assertion (2 new trailing optional args). Files touched: `aep_heal_plan.py`, `websdk_rules.py`, `tags_client.py`, `autotag_main.py`, `aep_heal_setup.py` + 3 test files.

**Verification:** targeted 111/111 green; full suite **68 failed / 1635 passed / 9 skipped** (88s) — failed count unchanged (no regression). Captured to `backend/pytest-hover-distinct-full.txt`. **Not live-validated** — the custom eventType/type are best-effort-to-spec until the one supervised live run (Phase 6). Same treatment for scroll/form (they have distinct eventTypes but no `web.webInteraction.type`/name yet) is a candidate follow-up.

### 2026-06-30 — Phase 5: Read-only proof endpoint + scheduled-recheck wiring ✅
**What shipped**
- **`services/aep_heal_proof_service.py`** — `run_aep_heal_proof_for_config(completion_details, *, page_factory, verify=verify_aep_heal, …)`, the shared read-only entry for both the endpoint and the re-check. Loads `heal_plan`/`heal_url`/`correlation_id` from a finished heal's `completion_details`, opens a page via the injected `page_factory`, runs `verify_aep_heal`. **Read-only: drives a headless browser, reads beacons, writes nothing to Adobe, never rolls back.** Guards the degenerate cases gracefully (no fixes → `skipped`; no correlation id / no URL → `unverifiable`) instead of letting `AepHealRuntimeProof.run` raise on an empty id. Also `real_audit_page_factory` (leases the audit-browser pool + installs capture hooks).
- **Endpoint `POST /aep/heal-runtime-proof`** (`autotag_routes.py`) — mirrors `/adobe/heal/runtime-proof`; same auth/DB deps + 404/400 ladder as `/aep/rollback`; loads the config, calls the service with the real page-factory, returns `{"status","proof","negative_control"}`. Invoke **after** publish/propagation.
- **Scheduled-recheck wiring** (`deploy_scheduler.py`) — new dark flag `env_aep_heal_recheck_enabled()` (`AEP_HEAL_RECHECK_ENABLED`, default OFF, **separate** from the master recheck flag). Additive `_maybe_run_aep_heal_proof(db, req, page_factory=…)` branch in `run_scheduled_rechecks`: dark unless the flag is on AND the request's config carries `flow == "aep_websdk_heal"`; when it runs it does the read-only proof and persists `recheck_proof` onto the config. `page_factory` threaded through `execute_scheduled_recheck_run`. Existing Analytics/Launch scan re-check is byte-identical when off.
- **Deploy now persists what the proof needs** (`autotag_main.py` heal branch, 3 small additive edits): mints `correlation_id` via `new_correlation_id()`, threads it into `run_aep_heal_fix(..., correlation_id=…)` (so the deployed XDM stamps it live), and adds `correlation_id` + `heal_url` to `completion_details`. Without this the proof had nothing to match (it predated correlation tracking).
- **Tests:** `test_aep_heal_proof_service.py` (5) + `test_aep_heal_recheck_dispatch.py` (3) — all mock-only (fake page-factory / fake verify / fake DB; no Chromium, no real DB). Existing `test_deploy_scheduler.py` stays green (additive params + dark branch).

**Verification:** full suite **68 failed / 1605 passed / 9 skipped** (84s) — failed unchanged (the +8 are the new passing tests). `autotag_routes.py` + `autotag_main.py` collect cleanly. Captured to `backend/pytest-after-phase5.txt`.

**Owed (Phase 6 — needs you):** one **supervised live validation** against a throwaway test property (`TAGS_MODE=live`) + the AEP entitlement: read-only validate the 3 best-effort payload shapes (alloy DE/send-event field shapes + Core delegate ids; publish-to-staging; datastream Edge Config) before any live write, then a single guarded deploy→prove cycle. The real tenant for `_{tenant}.healCorrelationId` is resolved at that point (today the deploy threads the id but mock doesn't build a real XDM).

### 2026-06-30 — Phase 4: Correlation stamping + real Playwright proof driver ✅
**What shipped**
- **Correlation-field stamping (backward-compatible, end-to-end).** The runtime proof matches `xdm._{tenant}.healCorrelationId`; the deploy now stamps it. Threaded through, all new params optional and defaulting `""` (→ byte-identical payload when absent):
  - `websdk_rules.build_xdm_data_element_payload(..., correlation_id="", tenant="")` adds a `_{tenant}.healCorrelationId` leaf only when supplied (tenant normalized to one leading `_`).
  - `tags_client.create_xdm_data_element` (ABC + Mock + Real) + `autotag_main.AutotagService.create_xdm_data_element` carry/forward the new params (sole live call site updated).
  - `aep_heal_setup.run_aep_heal_fix(..., correlation_id="", tenant="")` forwards to the data-element create.
  - `aep_heal_orchestrator.execute(..., tenant="")` passes the **same** `correlation_id` it uses for proof into deploy (default tenant `_xerago` = `DEFAULT_AEP_TENANT`). This is the line that closes the deploy↔proof loop.
- **Real Playwright proof driver — `services/aep_heal_proof_driver.py`.** `build_aep_proof_driver(page, *, settle_seconds, navigate, actions, control_action, capture)` returns the async `driver(payload)` the runner calls: navigate (only if the page isn't already there) → perform the row's DOM interaction (per-`trigger` default actions: click/hover/scroll/pageload/submit, all best-effort + exception-isolated) → capture AEP Edge beacons → return `{"beacons":[...]}`. Negative control dwells without the interaction and flags any interaction beacon that fires WITHOUT our correlation id (page-views excluded) → `{"fired_filters":[...]}`. Both browser seams (`actions`, `capture`) are injectable, so it's unit-tested with a **fake page (no Chromium)**. Also `verify_aep_heal(page, heal_plan, *, url, correlation_id)` — a read-only proof entry (no deploy/rollback) for the future endpoint/re-check.
- **Tests:** `test_aep_correlation_stamping.py` (7) + `test_aep_heal_proof_driver.py` (7). Updated one existing assertion (`test_tags_client.test_real_xdm_data_element_delegates_with_extension_id`) for the new trailing optional args (still all default `""`).

**Integration decision (evidence-backed):** the live wiring is **deliberately deferred to Phase 5**, NOT wired inline in `execute_implementation`. Adobe Tags build/publish + datastream edge propagation isn't instant, so a synchronous post-deploy proof would see the *old* config and FAIL — and with the coordinator's default `rollback_on_fail=True` that false-FAIL would **roll back a good deploy** (a write path). The mature Adobe heal already runs its proof out-of-band as a separate `POST /adobe/heal-runtime-proof` endpoint. So the AEP proof should ship as (a) a read-only `POST /aep/heal-runtime-proof` endpoint (`verify_aep_heal`, zero Reactor writes) the user invokes after propagation, and/or (b) the dark scheduled re-check (`env_scheduled_recheck_enabled`, default OFF, 24h interval absorbs propagation). That wiring needs the owed supervised live validation + a throwaway test property, so it's Phase 5.

**Verification:** full suite **68 failed / 1597 passed / 9 skipped** (83s) — failed unchanged (the +14 are the new passing tests). Captured to `backend/pytest-after-phase4.txt`. SAFETY: the driver is read-only against the target site and writes nothing to Adobe; live Reactor writes still require `TAGS_MODE=live` + a throwaway property.

### 2026-06-30 — Phase 3: Closed-loop coordinator ✅
**Decision (from parallel analysis):** build a **dedicated `aep_heal_orchestrator.py`** rather than route AEP through the generic `InteractionHealOrchestrator`. Evidence: the generic orchestrator's proof-row builder hard-codes `scenario_id=""` and never sets `expected_event_type`, so injecting `AepHealRuntimeProof` would mark **every AEP row FAIL**; its driver evidence contract (`{beacon_count, matched_event_name, has_correlation_id}` / `control_fired`) differs from AEP's (`{beacons:[{url,post_data}]}` / `fired_filters`); and AEP rollback is manifest-driven (a concept the generic path lacks). So the coordinator owns only the *sequencing* and **reuses every shared piece**.

**What shipped**
- **`services/aep_heal_orchestrator.py`** — `AepHealOrchestrator(tags_client, *, audit_logger=None, proof_runner=None)` + `async execute(*, heal_plan, url, property_id, datastream_id="", environment="staging", proof_driver, correlation_id=None, rollback_on_fail=True, max_attempts=None, retry_delay_s=None, manifest=None) -> AepHealJobResult`. Sequence: **deploy** (`run_aep_heal_fix`) → **prove** (`proof_rows_from_heal_plan` + `AepHealRuntimeProof.run` + `run_negative_control`) → **score** (`compute_score_delta`, mapping each proof row back to its plan fix's `gap_code`/`interaction_filter_key`) → **rollback-on-fail** (`run_aep_heal_rollback` when proof isn't all-PASS or the negative control bleeds) → **log**. Statuses: `HEALED` / `PROOF_FAILED_ROLLED_BACK` / `PROOF_FAILED` / `DEPLOY_FAILED` / `DEPLOYED_UNVERIFIED` (Tier-2 firing-corrections, no event-presence proof) / `NOTHING_TO_HEAL`.
- **`tests/test_aep_heal_orchestrator.py`** — 10 tests, all green, **fully behind mocks**: a real `MockTagsClient` drives deploy/rollback (no network) and a scripted async fake `proof_driver` drives the proof (no browser). Covers happy-path HEALED + positive score, proof-FAIL→rollback, LOW_CONFIDENCE(no-correlation)→rollback, negative-control bleed→rollback, proof-fail-without-rollback, nothing-to-heal, Tier-2→DEPLOYED_UNVERIFIED, deploy-failure isolation, auto-minted correlation id.

**Rollback note (resolves the Phase-2 deferral):** AEP rollback is handled **directly by the coordinator** (`await run_aep_heal_rollback(...)`), which holds the deploy manifest + `TagsClient`. We deliberately **do not** register an `aep_rule` handler on the generic resolver's *synchronous* rollback registry — that would need a fragile async→sync bridge (`asyncio.run` from inside a running loop crashes) and only matters for the generic-orchestrator path we chose not to use for AEP.

**Verification:** full suite **68 failed / 1583 passed / 9 skipped** (84s) — failed count unchanged (the +10 are the new passing tests). Captured to `backend/pytest-after-phase3.txt`.

**Next (Phase 4):** the real Playwright `proof_driver` (navigate → perform the row's DOM interaction → capture Edge `/ee` beacons → return `{"beacons":[...]}`, reusing the `cta_tracking_engine`/`aep_websdk_audit_engine` request-capture pattern) + stamping `xdm._{tenant}.healCorrelationId` on the deployed rule, then wiring the coordinator into the `/aep/trigger-implementation` route.

### 2026-06-30 — Phase 2: Resolver seam (AEP through the generic framework) ✅
**What shipped**
- **`env_defaults.py`** — new `env_aep_heal_enabled()` flag (`AEP_HEAL_ENABLED`, **default OFF**, matching the existing `env_*_enabled` ship-dark pattern). Note: this enables *resolution/planning* only — going live still additionally requires `TAGS_MODE=live` + a throwaway test property.
- **`services/aep_heal_plan.py`** — new pure bridge **`aep_fix_action_payload(interaction_filter_key, gap_code, *, correlation_id, scenario_id)`** + the `_AEP_FILTER_KEY_RECIPE` (filter_key→recipe, with click/scroll/hover families fanning in) and `_AEP_GAP_TIER2_RECIPE` (gap-driven `duplicate_tracking`→`aep_duplicate_events`) maps. Returns a payload that is **both** a `HealFixAction.payload` **and** a 1:1 drop-in `fixes[]` entry for `run_aep_heal_fix` (it spreads exactly the recipe keys the deploy reads), or `None` when no recipe resolves.
- **`services/heal_gap_resolver.py`** (the colleague's framework — two surgical edits + one helper): `_aep_heal_enabled()` (lazy env read, monkeypatchable); `_raise_if_blocked` now raises `AEPNotSupported` for AEP **only when the flag is OFF** (flag ON → AEP honours the universal block guards like LAUNCH/GTM); `_action_aep_rule` now emits a **real** `aep_rule` action via the bridge (raising `HealResolutionBlocked` when no recipe), replacing the "out of MVP" stub.
- **`tests/test_aep_resolver_seam.py`** — 14 tests: bridge (Tier-1, gap-driven Tier-2, click-family fan-in, page/scroll/hover, scenario-id precedence, no-recipe→None, correlation passthrough) + resolver (flag OFF → `AEPNotSupported`; flag ON → real `aep_rule` action with correlation id + rollback token; Tier-2; no-recipe→`HealResolutionBlocked`; unclassified/no_blueprint still blocked; scenario-hint from contract) + the env flag default.

**Regression safety:** flag defaults OFF, so `_action_aep_rule` is never reached and the existing AEP-pinning tests stay valid — verified by running `test_heal_gap_resolver.py` (incl. `test_resolve_blocked_for_aep`) and `test_interaction_heal_orchestrator.py` (incl. `test_aep_unsupported`) green alongside the new file (**137 passed** in the targeted run).

**Verification:** full suite **68 failed / 1573 passed / 9 skipped** (86s) — failed count unchanged vs. Phase 1 (the +14 are the new passing tests). Captured to `backend/pytest-after-phase2.txt`.

**Scope note (deliberate):** the `aep_rule` **rollback handler is NOT registered in Phase 2** — a real AEP rollback needs the deploy manifest + `TagsClient` (created at deploy time), so it moves to Phase 3 where the deploy adapter can `register_rollback_handler("aep_rule", …)` with a closure over the manifest. Until then `rollback()` no-ops for `aep_rule` (harmless; preserves `test_deploy_failure_triggers_rollback_attempt`).

### 2026-06-30 — Phase 1: AEP runtime-proof engine ✅
**What shipped**
- **`backend/services/aep_heal_runtime_proof.py`** — the closed-loop verifier AEP was missing. Mirrors `services.runtime_proof_runner` (the colleague's generic VERIFY-SPEC) but for the Web SDK:
  - Per-row status `PASS / LOW_CONFIDENCE / FAIL`, `pass_threshold=2`, up to 3 attempts 1.5s apart, with a **negative control** (an interaction the heal didn't touch must not start firing).
  - AEP has no AppMeasurement eVar, so the heal correlation id rides in a **tenant-namespaced XDM field** (`xdm._{tenant}.healCorrelationId`) and is matched inside captured Edge `/ee/.../v2/interact` beacons. **PASS requires the correlation id** — this is the guard against a false PASS from legacy tracking (Adobe-docs–confirmed risk).
  - Transport-agnostic: an injected async `driver` does the real DOM interaction + beacon capture; tests inject a scripted fake (no Playwright). Reuses `aep_xdm_utils.is_aep_tracking_url`; adds raw-XDM extraction (`iter_xdm_events`) so custom tenant fields survive (the existing parser dropped them).
  - `proof_rows_from_heal_plan()` bridges `build_aep_heal_plan` Tier-1 fixes → proof rows; Tier-2 firing corrections (dedupe/throttle) are intentionally skipped (need a count-based proof — Phase 6).
- **`backend/tests/test_aep_heal_runtime_proof.py`** — 16 tests, all green: helper purity (correlation extraction, eventType normalize, Edge-url filtering incl. Google-Ads `/pagead/interaction/` false-positive guard and location-hint urls, exact + webInteraction-fallback matching), PASS/LOW_CONFIDENCE/FAIL paths (incl. matched-without-correlation → LOW_CONFIDENCE, below-threshold → LOW_CONFIDENCE), correlation-id-required, driver-error isolation, negative-control bleed detection, and the heal-plan bridge.

**Why this first:** biggest gap (it closes the loop and makes AEP parity-or-better vs. the Launch heal); a new isolated file → **zero regression risk** to the just-merged framework or the existing AEP fork; reuses existing AEP parsing; demonstrates the integration pattern.

**Verification**
- `pytest tests/test_aep_heal_runtime_proof.py` → **16 passed** (1.3s).
- Full suite → **68 failed / 1559 passed / 9 skipped** (1627 tests, 82.7s). Failed count unchanged vs. the 2026-06-30 post-merge baseline (the +16 are the new passing tests). **No regression.** Captured to `backend/pytest-after-runtime-proof.txt`.

**Not done / next:** wire this into the orchestrator as the `proof_driver` (Phase 3) with a real Playwright driver on `aep_websdk_audit_engine`; deploy side must stamp the correlation field (Phase 4).

### 2026-06-30 — Research & strategy (3 parallel high-end agents)
- Mapped the full AEP code state (11 recipes, apply/rollback, mock/real clients), the AEP docs inventory + the colleague's framework interfaces, and internet-verified Adobe Web SDK specifics (alloy `sendEvent`/eventTypes, tenant XDM correlation field, datastream Edge config, Reactor `adobe-alloy` delegate ids, Edge `/ee/v2/interact` payload, gotchas). Captured into `AEP-WebSDK-AutoHeal-Plan.md` §4.
- **Key strategic decision:** integrate AEP into the colleague's generic framework via its reserved seams (`Platform.AEP`, `aep_rule`, `heal_supported_aep`) rather than keep the standalone fork; the comparator already speaks AEP (`_compare_aep` emits `GapCode`s). See Plan §1.1 + §3.2.
