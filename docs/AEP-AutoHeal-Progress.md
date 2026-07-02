# AEP Auto-Heal — Progress Tracker

_Live status for the AEP Web SDK auto-heal build. **Check here for where things stand.**
Updated as work proceeds._

**Plan:** [`AEP-AutoHeal-Implementation-Plan.md`](AEP-AutoHeal-Implementation-Plan.md) · **Spec:** [`AEP-AutoHeal-Gap.md`](AEP-AutoHeal-Gap.md)

---

## How to read this
- The **status table** is the single source of truth for progress; kept in sync with each change.
- The **dated log** below records what changed, when, and the test result at that point.
- Decisions locked: **Reference recipe first** (`aep_button_click_tracking`) · **Parallel AEP heal branch** (don't touch the working from-scratch AEP setup).

## Status legend
✅ Done · 🔄 In progress · ⬜ Not started · ⛔ Blocked (live/entitlement) · ➖ N/A

---

## Test baseline (the gate)
| Metric | Value |
|---|---|
| **Baseline (post-merge, 2026-06-29)** | **68 failed · 1275 passed · 9 skipped** (1352 tests, 66.6s) |
| Captured | `backend/pytest-baseline-postmerge.txt` |
| Rule | After every change, failures **must not exceed 68**. If they grow → stop, it's a regression. |
| Nature of the 68 | Pre-existing auth/bcrypt + stale `get_db` mocks; **unrelated to AEP**. All AEP scaffolding tests pass. |

---

## Status table

### Phase 0 — Orientation
| ID | Task | Status |
|---|---|---|
| 0.1 | Read docs (gap / WBS / build-now) | ✅ |
| 0.2 | Map Launch heal template (the model to copy) | ✅ |
| 0.3 | Catalog AEP fix engine (what exists / mock) | ✅ |
| 0.4 | Enumerate `aep_*` detection signals | ✅ |
| 0.5 | Re-establish post-merge test baseline | ✅ (68 failed) |
| 0.6 | Implementation plan + progress docs | ✅ |

### Phase A — Make AEP heal reachable & planned (mock)
| ID | Task | File:symbol | Status |
|---|---|---|---|
| A1 | Parallel AEP heal branch in `execute_implementation` | `backend/autotag_main.py` | ✅ |
| A2 | `build_aep_heal_plan(config, heal_context)` | `backend/services/aep_heal_plan.py` (new) | ✅ |
| A3 | Track AEP heal entities in deploy manifest | `adobe_deploy_manifest.py` (reuse) | ✅ |

### Phase B — Generate + apply the fix (mock)
| ID | Task | File:symbol | Status |
|---|---|---|---|
| B1 | Web SDK rule **trigger/event** component (Core click event) + XDM content for `web.webInteraction.linkClicks` | `backend/services/websdk_rules.py`, `websdk_extension.py`, `autotag_main.py` | ✅ (Core click event added so the rule fires; delegate ids/selectors best-effort, not live-validated) |
| B2 | `run_aep_heal_fix(...)` targeted single-issue applier | `backend/services/aep_heal_setup.py` (new) | ✅ |
| B3 | `TagsClient` lookup for existing alloy extension id | `backend/services/tags_client.py` + `AutotagService` | ✅ |
| B4 | Persist manifest to heal history (for rollback lookup) | `adobe_heal_history.py` (reuse) | 🔄 (stored in `completion_details`; `adobe_heal_history` append pending) |

### Phase C — Reversibility, preview, UI, tests
| ID | Task | File:symbol | Status |
|---|---|---|---|
| C1 | `TagsClient.delete_resources` + AEP rollback engine (`run_aep_heal_rollback`) | `tags_client.py`, `aep_heal_setup.py` | ✅ engine + `POST /aep/rollback` route (reads manifest from `completion_details`); mock-tested, flips live via `TAGS_MODE` |
| C2 | Preview/diff for Web SDK change | `deploy_fix.py:build_fix_preview` (adapt) | ⬜ |
| C3 | Rollback route + frontend "Auto Heal Now" / "Roll Back" (AEP) | `autotag_routes.py`, `audit-auto-heal-service.ts`, `audit-results-real.tsx`, `audit-heal-records.ts` | ✅ (`/aep/trigger-implementation` + `/aep/rollback` routes; heal+undo branches wired; tsc clean) |
| C4 | Per-recipe mock tests; hold ≤68; (deferred) one live run | `backend/tests/` | ⬜ |

### Reference recipe — `aep_button_click_tracking` (end-to-end)
| Stage | Status |
|---|---|
| Detect | ✅ (already detected) |
| Plan (recipe) | ✅ |
| Preview | ⬜ |
| Apply (mock) | ✅ |
| Manifest | ✅ |
| Publish (mock) | ✅ |
| Rollback (mock) | ✅ (engine + `/aep/rollback` route + "Roll Back" button) |

---

## Dated log

### 2026-06-29 — Orientation complete; plan + baseline set
- Read the three source docs; ran three parallel code-exploration agents (Launch heal template, AEP fix engine, detection signals).
- **Re-established the post-merge test baseline: `68 failed · 1275 passed · 9 skipped`** (replaces the stale `67 failed / 995 passed`). Captured to `backend/pytest-baseline-postmerge.txt`.
- **Key finding (refines the gap doc):** there is **no AEP heal path at all** — heal logic is gated `not use_aep_websdk_flow` (`autotag_main.py:7174/7214/7258`); an AEP "heal" today ignores `heal_context` and runs the from-scratch setup (`7308–7420`). So this is a *build*, not a *finish*.
- **Reusable building blocks confirmed:** `adobe_deploy_manifest.py` is generic (reuse directly); `aep_button_click_tracking` already mapped in `heal_interaction_defaults.py:90`; `websdk_rules.py` builders + `TagsClient` mock work. **Gaps found:** no rule trigger/event component builder, no `TagsClient.delete_*`.
- Decisions locked with user: **A** (reference recipe first) + **A** (parallel heal branch).
- Wrote `AEP-AutoHeal-Implementation-Plan.md` and this tracker.
- **Verification (corrects earlier note):** `RealTagsClient` → `AutotagService` Web SDK methods (`autotag_main.py:1665/1749/1774/1822`) are **real Reactor httpx calls, not stubs** — install extension (idempotent), create XDM data element, create send-event rule, create library+build. BUT: never run live; payload shapes best-effort/unvalidated; the rule has a send-event **action with no click trigger** (won't fire yet); `build_and_publish_websdk` only *builds* (full staging transition deferred). `RealAEPClient` (cloud/Platform) still blocked by 403 entitlement.
- **AEP detection confirmed wired:** `AepWebSdkAuditEngine` is invoked from `comprehensive_audit_service.py:1835` (same pipeline as Adobe/GTM); `_generate_aep_scenario_results` emits ~17 of 22 signals (5 filtered at `aep_websdk_audit_engine.py:1790`). Unit tests green. Not yet validated against a live AEP-tagged site (no test URL).
- **Next:** Phase A1 — add the parallel AEP heal branch in `execute_implementation` (behind mocks).

### 2026-06-29 (later) — Live detection verification + crash-bug fix
- **User asked to verify AEP detection works before building heal.** Ran the real `AepWebSdkAuditEngine` live against public URLs (read-only, no Adobe creds, own browser).
- **Found + fixed a real regression** (from the merged `develop` shared-pipeline refactor, commit `95775a4a`): the AEP interaction pipeline crashed with `AttributeError: 'AepWebSdkAuditEngine' object has no attribute '_merge_data_layer_pushes_from_page'`. That method exists only on the Analytics/Launch engine; the **shared** preset hooks (`audit_pipeline/presets.py` `_merge_data_layer` / `_merge_if_value`) called it on *every* engine. **Fix:** guarded both hooks with `getattr(...)` so engines that don't implement the (Analytics-only) data-layer capture skip it — matching the file's existing `_scope_runner` pattern. **AEP audits previously crashed end-to-end; now they complete.** Launch/GTM unaffected (same engine that has the method).
- **Baseline held:** re-ran full suite after the fix → `68 failed · 1275 passed · 9 skipped` (unchanged). AEP/WebSDK/ee/beacon subset: `198 passed`.
- **Live results:**
  - Wikipedia (non-AEP) → engine ran the full pipeline and correctly reported `launch_and_alloy=False, interact_ee=0` = **correct negative detection**.
  - Adobe's own sites (`www.adobe.com`, `business.adobe.com`) → blocked by Akamai bot protection (`ERR_HTTP2_PROTOCOL_ERROR`; goto timeout even with `--disable-http2`) → **cannot demo positive detection on them**.
- **Positive-detection logic** (classify `/ee` XDM → button-click / form / search / page-view; duplicate / excessive firing; stability) is covered by the **198 passing** unit tests.
- **Open item:** a live *positive* demo needs a reachable AEP-tagged URL not behind bot protection, or a controlled local alloy page. The detection engine itself is confirmed working.
- **Probe scripts** (scratchpad, not committed): `aep_detect_probe.py` (full audit), `aep_detect_only.py` (detection-only, own browser w/ `--disable-http2`).

### 2026-06-29 (later still) — ✅ POSITIVE detection confirmed (controlled local page)
Built a local page that loads the **real** Adobe Web SDK (`alloy` 2.34.1, served locally) + a `_satellite` stub, configured with a placeholder datastream, firing a page-view and two link-click `/ee` events. Ran the real engine against `http://127.0.0.1/aep_demo_page.html`:
- `alloy_object_present=True`, `has_alloy_library=True`, `launch_and_alloy=True` (alloy + Launch both detected)
- `has_interact_ee=True`, **3 `/ee` beacons captured**, `config_id=ada1a142-…` extracted from the request URL
- `has_valid_page_view=True`
- **`ee_classification = {page_view: 1, button_click: 2}`**; `event_type_counts = {web.webpagedetails.pageViews: 1, web.webinteraction.linkClicks: 2}` — engine **correctly classified** the page view + button/CTA clicks (the exact signals behind `aep_page_view` and `aep_button_click_tracking`)
- Duplicate/firing analysis ran (0 duplicates / 3 events)
- **Conclusion: AEP detection is confirmed working — negative (Wikipedia) and positive (controlled page) both correct. Auto-heal prerequisite is met.**
- Demo files (scratchpad, not committed): `aep_demo_page.html`, `aep_demo_probe.py`, `dl_alloy.py`, `alloy.min.js`.

### 2026-06-29 (Phase A1) — ✅ AEP heal pipeline built behind mocks (reference recipe)
Built the parallel AEP Web SDK auto-heal path (decisions A+A), mock by default, flips to live via `TAGS_MODE`:
- **A2** `services/aep_heal_plan.py` — `build_aep_heal_plan` + recipe registry (`aep_button_click_tracking` → `web.webInteraction.linkClicks`, click trigger). Skips/reports scenarios without a recipe.
- **B2** `services/aep_heal_setup.py` — `run_aep_heal_fix`: attaches the XDM data element + send-event rule to the existing property/extension via the TagsClient, records both on the deploy manifest (with `scenario_id`), builds/publishes (skips publish when nothing changed).
- **B3** `TagsClient.find_websdk_extension` (base / Mock / Real) + `AutotagService.find_websdk_extension` (real read-only Reactor GET) — heal attaches to the existing alloy extension instead of reinstalling.
- **A1/A3** Wired into `execute_implementation` (`autotag_main.py`): new `if use_aep_websdk_flow and is_heal_deploy` branch → plan → apply → manifest → persist `completion_details` → return. **The from-scratch AEP setup is untouched.**
- **Tests:** `test_aep_heal_plan.py` (6) + `test_aep_heal_setup.py` (3) — all pass. Reference recipe proven end-to-end in mock: plan → apply → manifest (records rule+DE w/ scenario_id) → publish; deterministic ids; no-recipe → no publish.
- **Baseline held:** full suite `68 failed · 1284 passed · 9 skipped` (was 1275 passed; +9 = the new tests; failures unchanged at 68). No regression.
- **Live-readiness (the "works when creds given" requirement):** apply runs through `TagsClient` → the real `AutotagService` Reactor methods, so flipping `TAGS_MODE=live` + a designated test property makes it write for real — the same switch the Adobe/from-scratch path uses. No code change needed at cutover for the apply path.
- **Remaining for full Adobe parity:** **B1** (rule needs a click **trigger** component to actually fire live — today it's the send-event action only), **B4** (append manifest to `adobe_heal_history` so rollback can find it), **C1** (rollback: `delete_*` + republish), **C2** (preview/diff), **C3** (frontend "Auto Heal Now" for AEP), and the remaining Tier-1 recipes (form / scroll / search / page view / commerce — data entries in the recipe registry).

### 2026-06-29 (B1 + C1) — ✅ Rule trigger + rollback (Adobe-style undo)
- **B1 (trigger):** Web SDK rules now create a **Core click event** component so they actually fire live (previously a send-event *action* only — it would never trigger). New builders in `websdk_rules.py` (`build_rule_event_component_payload`, `event_delegate_for_trigger`, `default_event_settings`) + `find_core_extension_id` in `websdk_extension.py`; `AutotagService.create_websdk_rule` now resolves the Core extension and creates the trigger **before** the send-event action. Click → `core::events::click` with an element selector. (Delegate ids/selectors are built to spec but **not yet live-validated** — same caveat as the other Web SDK payloads.)
- **C1 (rollback — Adobe-style undo):** `TagsClient.delete_resources` (base / Mock / Real → reuses `AutotagService.delete_launch_resource`) + `run_aep_heal_rollback` in `aep_heal_setup.py`. Uses the **same manifest helpers as the Adobe rollback** (`filter_manifest_for_rollback` / `manifest_rollback_resource_ids`) to delete the created rule + data element, then republishes. Deleting the rule cascade-removes its trigger + send-event components. Mock by default; flips live via `TAGS_MODE`.
- **Tests:** +7 (4 trigger payload/mapping in `test_websdk_rule_trigger.py`, 2 rollback end-to-end in `test_aep_heal_setup.py`, 1 real delete-delegation in `test_tags_client.py`). Updated one `test_tags_client` assertion for the new `trigger` arg.
- **Baseline held:** `68 failed · 1291 passed · 9 skipped` (failures unchanged at 68; +7 passing). One stale call-args assertion flipped during the change and was corrected — net failures still 68.
- **Remaining:** a **reachable rollback route/endpoint** + persist the manifest to `adobe_heal_history` (so undo is user-invokable like Adobe's), **C2** preview/diff, **C3** frontend "Auto Heal Now" for AEP, and the rest of the Tier-1 recipes.

### 2026-06-29 (C3) — ✅ Rollback route + frontend buttons (heal & undo are clickable)
- **Backend routes** (`backend/routers/autotag_routes.py`): `POST /api/autotag/aep/trigger-implementation` (lean parallel to the Adobe trigger — injects an AEP marker + empty report suites so `execute_implementation` runs the AEP heal branch; reuses the existing background task) and `POST /api/autotag/aep/rollback` (reads the manifest from `completion_details['aep_heal_manifest']`, runs `run_aep_heal_rollback` through the TagsClient, persists `rolled_back`). New models `AepTriggerImplementationRequest` / `AepRollbackRequest`.
- **Manifest key** renamed to `completion_details['aep_heal_manifest']` (AEP-namespaced so it doesn't collide with Adobe's materialization).
- **Frontend** (`audit-auto-heal-service.ts`, `audit-results-real.tsx`, `audit-heal-records.ts`):
  - `runAuditAutoHealDeploy` now has an `aep_websdk` branch → `POST /aep/trigger-implementation` with `heal_context` (previously a generic deploy with no heal_context — so it never reached the heal branch).
  - New `rollbackAepAutoHealDeploy` → `POST /aep/rollback`.
  - `platform` union extended to `"aep_websdk"`; "Roll Back" button enabled for AEP (`isRowActiveHealReadyForRollback`); AEP heal-record save in `handleDeployComplete`; AEP branch in the rollback handler (mirrors Adobe).
- **Verification:** backend full suite `68 failed · 1294 passed · 9 skipped` (held; +3 marker tests); frontend `tsc --noEmit` clean (0 errors); heal-records Jest test 3/3 pass.
- **Not browser-verified** (no e2e harness) — wiring mirrors the Adobe/GTM patterns exactly and type-checks. Live writes still require `TAGS_MODE=live` + a designated test property.
- **Remaining:** **C2** (preview/diff before apply) and the remaining **Tier-1 recipes** (form / scroll / search / page view / commerce — data entries in `aep_heal_plan.AEP_HEAL_RECIPES`). B1 Core-event delegate ids + Web SDK payloads remain best-effort until one supervised live validation.

### 2026-06-29 (Tier-1 recipes) — ✅ 6 AEP heal recipes (click, page view, form, search, scroll, commerce)
Researched the correct XDM per interaction against Adobe's official docs and aligned with the codebase's existing AEP blueprint (`tracking_blueprint_defaults.py:_aep_tracking_blueprint_rows`). Added to `aep_heal_plan.AEP_HEAL_RECIPES`:

| scenario | xdm / eventType | trigger | standard XDM? |
|---|---|---|---|
| `aep_button_click_tracking` | `web.webInteraction.linkClicks` | click | ✅ standard |
| `aep_page_view` | `web.webPageDetails.pageViews` / `web.webpagedetails.pageViews` | pageload | ✅ standard |
| `aep_commerce_events_classified` | `commerce.productViews` | pageload | ✅ standard (needs commerce field group) |
| `aep_form_submit_classified` | `web.webInteraction` + eventType `web.webinteraction.formSubmit` | submit | modeled as webInteraction (no standard form XDM) |
| `aep_internal_search_classified` | `siteSearch.term` / eventType `search` | submit | standard Internal Site Search data type (needs field group) |
| `aep_scroll_depth` | `web.webInteraction` + eventType `web.webinteraction.scroll` | scroll → enters-viewport | no standard scroll XDM/trigger; best-effort |

- **Triggers** extended in `websdk_rules.py`: added `submit` → `core::events::submit` and `scroll` → `core::events::entersViewport` (Core has no native scroll event; click + pageload already present). Core events confirmed via Adobe docs (Click / Submit / Enters Viewport / Window Loaded).
- **Deferred:** `aep_form_start_tracking` (focus — Core has no native focus event; needs a custom field-interaction trigger).
- **Tests:** +9 (parametrized recipe shapes, multi-scenario plan, submit/scroll delegates, submit settings, multi-recipe apply). **Baseline held:** `68 failed · 1303 passed · 9 skipped`.
- **Honest caveats:** click / page view / commerce use standard XDM; form / scroll use custom eventType strings under `web.webInteraction` (eventType is an extensible enum, matching the blueprint); search relies on the Internal Site Search field group being present in the schema; scroll trigger is an enters-viewport approximation. All Web SDK payload shapes + Core delegate ids remain best-effort until one supervised live validation on a throwaway property.
- **Sources:** Adobe XDM docs — [web-interaction](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/data-types/web-interaction), [webpage-details](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/data-types/webpage-details), [commerce](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/data-types/commerce), [internal-site-search](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/data-types/internal-site-search); Tags [Core extension](https://experienceleague.adobe.com/en/docs/experience-platform/tags/extensions/client/core/overview) event types.

### 2026-06-29 (Hover + Tier-2 firing) — ✅ 9 AEP recipes; firing-corrections with restore-on-rollback
- **Hover recipe** (`aep_hover_tracking`): Tier-1 style — `web.webInteraction.linkClicks`, trigger `mouseover` → `core::events::hover`.
- **Tier-2 firing corrections** — a NEW fix type that **corrects an existing rule** instead of adding one: `aep_duplicate_events` (dedupe) + `aep_excessive_firing` (throttle). `fix_type="correct_firing"` records the corrected rule in the manifest's **`updated`** bucket; rollback **restores** it (does not delete). New `TagsClient.correct_firing_rule` / `restore_firing_rule` (Mock = deterministic; **Real raises NotImplementedError** — live correction needs the live rule inventory to find the misfiring rule).
- **Recipe count: 9** — 7 add-rule (click, page view, form submit, search, scroll, commerce, hover) + 2 correct-firing (duplicate, excessive).
- **Tests:** +6 (hover recipe, 2 Tier-2 plan, Tier-2 apply→`updated`, Tier-2 rollback→restore, mouseover→hover delegate). **Baseline held:** `68 failed · 1309 passed · 9 skipped`.
- **Honest caveat:** the Tier-2 *real* correction is deferred — identifying which live rule misfires needs the live rule inventory; the mock pipeline (correct → record `updated` → restore) is proven + tested.

### 2026-06-29 (#7 — label coverage) — ✅ AEP recipe resolver (exact → alias → keyword)
- Mirrored Adobe's `adobe_heal_scenario_registry` pattern: **`resolve_aep_recipe(scenario_id)`** maps a detected label to a recipe via **exact id → alias → keyword fallback**, with `aep_form_start_tracking` excluded (deferred) and **dedup** so two labels for the same interaction produce one fix.
- **Aliases:** `aep_click_tracking_classified`→click, `aep_form_interaction_tracking`→form, `aep_scroll_tracking_classified`→scroll. **Keyword fallback** covers commerce / duplicate / excessive / search / scroll / hover / form / page-view / click variants. Infra signals (alloy / ee / config / datastream / stability) correctly resolve to **no** recipe.
- `build_aep_heal_plan` now records both the detected `scenario_id` and the canonical `recipe_id`.
- **Tests:** +3 (resolver exact/alias/keyword/none; variant healing; variant dedup). **Baseline held:** `68 failed · 1312 passed · 9 skipped`.
- **Closes the one real Adobe-parity gap on label coverage** — Adobe maps ~28 ids + prefix matching; AEP now resolves variants too instead of only 9 exact ids.

### 2026-06-29 (sub-type gap-close) — ✅ dropdown, location, form-start now heal (full parity on the 14 core interactions)
- Code-verified the full interaction inventory: **71 registry `filter_keys`** = 27 active (detected on both Adobe + AEP via shared probes) + 44 `planned` (inert for both). Computed Adobe-vs-AEP heal status by **running** `resolve_aep_recipe` + the Adobe heal map (no guessing) → see [`Interaction-Subtype-Coverage-Adobe-vs-AEP.md`](Interaction-Subtype-Coverage-Adobe-vs-AEP.md).
- **3 AEP-specific sub-type gaps found + closed** (Adobe healed them explicitly, AEP didn't):
  1. **`dropdown`** (`dropdown_menu_tracking`) — added alias → `aep_button_click_tracking` (Adobe maps it to Button/CTA; now AEP does too).
  2. **`location`** (`location_interaction_tracking`) — added alias → `aep_button_click_tracking`.
  3. **Form-start** (`aep_form_start_tracking`) — was deferred (Core has no native `focus` event). Added a **new recipe** that fires a **Core click scoped to form fields** (`form input, form textarea, form select`) as the closest native approximation — arguably *more real* than Adobe's form-start, which is only a data-layer placeholder. New `focus` trigger wired in `websdk_rules` (`event_delegate_for_trigger` + `default_event_settings`). `AEP_DEFERRED_SCENARIOS` is now empty.
- **Files:** `services/aep_heal_plan.py` (2 aliases + form-start recipe; deferred-set emptied), `services/websdk_rules.py` (`focus` → `core::events::click` on form fields).
- **Tests:** +4 (`test_form_start_recipe_closed_gap`, `test_dropdown_location_gaps_closed`×2, `test_focus_trigger_maps_to_click_on_form_fields`); updated the resolver's `None`-expectation test. **Baseline held:** `68 failed · 1345 passed · 9 skipped` (failed count unchanged; +4 passing).
- **Result:** AEP now heals **all 27 active interactions** (full parity with Adobe on the 14 core + the 11 new soft-fallback sub-types; **ahead on commerce**). Remaining gaps are **structural only** — infrastructure heal (403-gated) + one supervised live validation — not the interaction list.

### 2026-06-29 (efficacy hardening) — ✅ dedicated dropdown/location recipes + eventType written to the wire
- **Review caught a real efficacy gap** (post the gap-close above): aliasing dropdown/location to the generic click recipe *resolved + deployed + rolled back*, but the deployed click rule's selector (`a, button, [role=button], input[submit|button]`) **would not fire on the actual dropdown controls** the probe detects (`select, [role=combobox/listbox/menu], [aria-haspopup], [aria-expanded]`). Plan-level parity ≠ fires-on-the-page.
- **Fix — dedicated recipes** `aep_dropdown_tracking` + `aep_location_tracking` (superseding the click aliases), each with a **new trigger** (`dropdown` / `location`) whose `default_event_settings` selector **matches the controls the probe detects** (dropdown selector == `dropdown_probe.DROPDOWN_SELECTOR`; location selector is a superset of `probe_config.DEFAULT_LOCATION_CONTROLS`). Distinct recipe_ids also **fix the silent-dedup collapse** (click + dropdown + location → 3 fixes, not 1). Tests assert the **deployed** selector contains the probe tokens, so it can't silently regress to the generic-click selector.
- **Tidy-up:** seeded `aep_form_submit_classified` + `aep_form_start_tracking → ["Form"]` in `heal_interaction_defaults.py` (were missing → empty issue-types → weaker goal auto-selection).
- **`eventType` now written to the wire** (was metadata-only across ALL recipes). Threaded an optional `event_type` through `build_xdm_data_element_payload` → `create_xdm_data_element` (service + TagsClient base/mock/real) → `run_aep_heal_fix`. The XDM data element now stamps the root `eventType` field so AEP **classifies** the event, not just receives the value. Shape is best-effort to Adobe's spec, confirmed at live validation (same flag as the rest of the module); the from-scratch setup path is unaffected (param defaults to `""`).
- **Files:** `services/aep_heal_plan.py`, `services/websdk_rules.py`, `autotag_main.py`, `services/tags_client.py`, `services/aep_heal_setup.py`, `services/heal_interaction_defaults.py`.
- **Tests:** +8 (dropdown/location selector-match ×2, dedup-not-collapsed, dedicated-recipe resolution, eventType-in-payload, eventType-omitted-when-empty, eventType-posted-to-wire, updated delegation assertion). **Baseline held:** `68 failed · 1351 passed · 9 skipped` (failed count unchanged; +6 passing net).
- **Still deferred (honest):** the exact eventType field placement is confirmed at the **one live-validation run**; the **frontend export filter** (`id.startsWith('aep_')`) still omits `dropdown_menu_tracking`/`location_interaction_tracking` from exported reports (cosmetic, untouched).
