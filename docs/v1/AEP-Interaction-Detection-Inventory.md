# AEP Interaction Detection — Phase 1 Inventory (70 interactions)

> Generated 2026-07-12 from the CURRENT working tree on branch `feature/aep-approval-rebuild`.
> Every `file:line` reference was read from the code as it exists today — no line numbers were copied from older docs.
> Method: one inventory agent per UI category, each followed by an adversarial verifier that re-opened every cited
> file:line and actively tried to refute the status. Per-row verification tags: **CONFIRMED** (adversarial verifier
> checked, stands), **CORRECTED** (verifier changed something material), **UNCERTAIN** (could not fully establish),
> **SPOT-VERIFIED** (the adversarial verifier agent died on a session usage limit; the decisive citations —
> comparator gate, blueprint contracts, probe actions, CTA verdict + subtype ladder — were then re-read and
> confirmed manually in the main session; a full adversarial pass can be re-run on demand).

**Scope of "status":** AEP Web SDK (alloy) *detection* only — can the audit correctly detect, for this interaction
on an alloy-instrumented page, whether tracking fires? Heal recipes are inventoried per row but do not affect status.

| Status | Meaning |
|---|---|
| ✅ WORKING | Complete AEP evidence path wired end-to-end for this sub-interaction; no defect identified |
| 🟡 PARTIAL | An AEP path exists but is incomplete (subtype not distinguished, generic capture only, flag-gated, edge cases) |
| ❌ BROKEN | Intended path exists but has an identifiable defect (named, with file:line) |
| ⬜ NOT IMPLEMENTED | No AEP-specific detection path for this key |

## Summary

**Overall:** 14 WORKING · 34 PARTIAL · 17 BROKEN · 5 NOT IMPLEMENTED (of 70).

| UI Category | ✅ | 🟡 | ❌ | ⬜ | Verified |
|---|---|---|---|---|---|
| Page Lifecycle Interactions | 1 | 0 | 0 | 0 | yes |
| Click Interactions | 6 | 2 | 0 | 0 | spot-verified |
| Hover Interactions | 1 | 4 | 0 | 0 | yes |
| Scroll Interactions | 0 | 0 | 1 | 5 | yes |
| Input Interactions | 1 | 1 | 6 | 0 | yes |
| Selection Interactions | 2 | 5 | 0 | 0 | yes |
| Popup & Overlay Interactions | 0 | 6 | 0 | 0 | yes |
| Navigation Interactions | 2 | 4 | 0 | 0 | yes |
| Gesture Interactions | 0 | 5 | 0 | 0 | spot-verified |
| Media Interactions | 1 | 5 | 0 | 0 | spot-verified |
| Feedback Interactions | 0 | 2 | 4 | 0 | spot-verified |
| Authentication Interactions | 0 | 0 | 6 | 0 | spot-verified |

## Why the count is 70, not 71

The UI displays exactly 70 sub-interactions; the '71' is a stale pre-2026-07-09 count. Commit c4e7a745 ("refactor: retire legacy CTA filter key...", mohamed.suhail, 2026-07-09) removed the legacy key `cta` / label "CTA click" (Click Interactions, sort_order 5, engine_gate cta_tracking) from backend/data/audit_interaction_registry.json — verified via git: the parent commit's registry has 71 filter_keys (none inactive), the commit's has 70. Click Interactions went 9 -> 8 items and click_to_top was renumbered 6 -> 5. References were repointed to button_click, and because the endpoint serves DB-backed config (not the JSON directly), the sync explicitly deactivates any lingering DB row: _RETIRED_FILTER_KEYS = frozenset({"cta"}) at backend/db/query/audit_interaction_filter_queries.py:20 with deactivation at lines 289-295 (mappings at 297-304); the frontend then filters to is_active keys (audit-interaction-filter-taxonomy.ts:66-72), so even a stale DB shows 70. There is no extra UI-only item and nothing is added at serve time. The user's 71 almost certainly comes from the pre-retirement taxonomy — e.g. the interactions.html test bench ("all 71 interactions") was built 2026-07-07, two days before the cta key was retired.

Taxonomy endpoint: GET /api/audit/interaction-filters — backend/controllers/audit_interaction_filter_controller.py:46-53 (read_audit_interaction_filters; router prefix "/api/audit" defined at line 33). It returns get_goals_manager().get_interaction_scope().to_api_dict() from the DB tables (AuditInteractionFilterKeyDB / AuditInteractionFilterMappingDB), which are seeded/synced from the registry JSON loaded at backend/core/audit/interaction_filter_defaults.py:21-40 from backend/core/constants/audit_interaction_registry.json (byte-identical to backend/data/audit_interaction_registry.json, both 70 keys). A keys-only variant exists at GET /api/audit/interaction-filters/keys (controller lines 72-80), but the frontend picker uses the full endpoint via frontend/lib/audit-interaction-filter-config.ts:142.

## Architecture primer (how AEP detection works today)

<details><summary>Full pipeline walkthrough (click to expand)</summary>

AEP INTERACTION-DETECTION ARCHITECTURE (current code, branch feature/aep-approval-rebuild)

1) PIPELINE. core/audit/orchestrator.py:2070-2088 instantiates AepWebSdkAuditEngine for audit_type "aep_websdk" and stamps engine.interaction_scope_runner + discovery_mode. AepWebSdkAuditEngine.run_comprehensive_audit (core/audit/engines/aep.py:668) runs: (a) _detect_aep_websdk (aep.py:1166) — page load with request/response/console listeners, alloy/Launch JS poll, interaction "nudges", internal-search nudge (aep.py:1623-1632), page restore if a nudge navigated (aep.py:1639-1648); (b) the interaction pipeline via run_interaction_pipeline (util/audit_pipeline.py:9) with build_aep_interaction_specs (core/audit/pipeline/presets.py:150-159). Stages in order: discovery, hover_probe, cta_tracking (hard time bound via _run_cta_with_timeout presets.py:57-74), form_tracking, scroll_depth, interaction_probes, internal_search (presets.py:90-135). Each stage's enabled= lambda calls a gate helper in core/audit/interaction_scope.py: full_cta_tracking_enabled:373 (needs a "heavy" execution_profile key in scope), form_tracking_enabled:393, scroll_depth_enabled:411, internal_search_enabled:429, interaction_probes_enabled:455 (probe-gate keys OR light cta_tracking keys, _probe_scope_keys:122), infrastructure_enabled:354, generic gate_enabled:501. InteractionScopeRunner (interaction_scope.py:307-351) maps scope filter keys → engine gates via engine_gates_for_scope:288 using each registry key's engine_gate. Stage impls: _run_cta_tracking_analysis (aep.py:1896) → cta_engine.run_cta_tracking_analysis_with_page (core/interaction/cta_engine.py:2569); _run_form_tracking_analysis (aep.py:1924) → form_engine.run_form_tracking_analysis; _run_scroll_depth_analysis (aep.py:2021) → scroll_engine.run_scroll_depth_analysis(audit_mode="aep_websdk") + scroll_subtype audits; _run_interaction_probes (aep.py:2058) → probes/runner.run_interaction_probes (core/interaction/probes/runner.py:92) with audit_type="aep_websdk"; _run_hover_probe (aep.py:2079); _run_internal_search_probe (aep.py:2138). runner.py dispatches 14+ probes each behind gate_enabled(scope_runner, GATE_*) (runner.py:120-508; GATE constants interaction_scope.py:11-28). Every probe verdicts through evaluate_probe_interaction (core/interaction/probes/prescriptive_probe.py:96): it wraps the click/hover/etc. action in capture_tracking_during (core/interaction/probes/beacon_capture.py:325-398 — network request+response listeners, sendBeacon merge, per-URL best Edge status), then PASS iff CaptureResult.interaction_count>0 (beacon_capture.py:258-270; status default probe_common.py:159). interaction_count counts only beacons where beacon_is_interaction (beacon_capture.py:173-194) is True AND not beacon_positively_rejected (beacon_capture.py:228-244, HTTP>=400 receipt, flag AEP_HEAL_EDGE_VALIDATION default ON, env_defaults.py:136).

VERDICT ASSEMBLY: aep.py:814-871 builds scenario_results from _generate_aep_scenario_results (aep.py:2446 — baseline rows aep_ee_interact_active/aep_alloy_launch/aep_interact_ee/aep_config_id/aep_page_view:2466-2570, plus /ee-classified rows aep_click_tracking_classified/aep_internal_search_classified/aep_form_submit_classified/aep_commerce_events_classified:2576-2652 driven by ee_classification_counts, and aep_scroll_depth:2693), appends per-CTA rows (cta_results.cta_scenarios, scenario_id "aep_cta_N" cta_engine.py:3025), probe/search/scroll-subtype rows, then _apply_interaction_filter_keys (aep.py:562/860), scope filtering (filter_out_of_scope_interaction_scenarios interaction_scope.py:745), scoped "not found on page" INFO rows (_add_scoped_no_target_rows aep.py:608 → emit_scoped_missing_interaction_rows interaction_scope.py:662), heal stamping, and _calculate_aep_weighted_score (aep.py:3144 — category weights, PASS=1/WARN=0.5, INFO neutral in numerator AND denominator aep.py:3183-3187).

2) AEP SIGNALS. Canonical Edge URL predicate: util/aep_xdm_utils.py:21-30 regex /ee/(…/)*v\d+/(interact|collect), host-agnostic (first-party CNAMEs count; Google Ads//pagead/interaction, /ee/v1/identity|privacy excluded), re-exported as core/platform/aep_websdk/xdm_utils.py:1. Consumers: beacon_capture.is_tracking_request:19-25, aep.py:1296/1431/1487, cta_engine:2606-2609, scroll_engine._is_websdk_scroll_url:21-31, internal_search_probe:192. alloy globals: aep.py:1669-1696 polls window.alloy, window.__alloyNS (custom instance names), window._satellite; Launch loader regex launch-*.min.js/adobedtm.com aep.py:1426. Presence verdict single source: core/platform/aep_websdk/scan_detector.py:26-32 (alloy alone suffices, else Launch AND live /ee), shared with quick_scan (core/quick_scan/detection.py:266-279); the audit adopts it when AEP_UNIFIED_PRESENCE is on (aep.py:1727-1742, env_defaults.py:151). XDM eventType parsing: aep_event_types + aep_event_type_is_interaction (beacon_capture.py:50-114 — page-view spellings pageView/pageViews/page-view/page_view and decisioning.proposition* are NON-interactions); link-click evidence has_web_interaction_link_click (util/aep_xdm_utils.py:85-110) requires eventType web.webinteraction.linkclicks or a webInteraction.linkClicks object; /ee event classifier _classify_ee_event (aep.py:220-288) buckets page_view/button|cta|link_click/commerce/internal_search/form phases (form_start/error/view/abandon/submit)/scroll_tracking; form phases also in form_engine._classify_aep_event:106-133; search-shaped XDM internal_search_probe.aep_payload_looks_like_search:159-181 (eventType contains "search" or xdm.siteSearch); scroll percent from XDM/AA mapping scroll_engine.py:318. sendBeacon Blob bodies (invisible to Playwright) are recovered from window.__aepSendBeaconCapture (core/audit/sendbeacon_hook.py:28-41, installed by new_audit_browser_context core/browser/audit_browser.py:135-147) in beacon_capture.py:297-322, cta_engine.py:2481-2519, and aep.py:1783-1812 (page-view recovery).

3) DIRECTORY ROLES. core/platform/aep_websdk/ is primarily the HEAL/deploy side (aep_client, rules, publish, heal_executor, proof/rollback drivers) plus 4 audit-relevant shims: scan_detector.py (presence single-source), xdm_utils.py (re-export of util/aep_xdm_utils), edge_response.py (pure Edge receipt ACCEPTED/REJECTED/UNKNOWN classifier, non-degrading rule), audit_adapter.py (aep.py:1-5 re-export of core.audit.engines.aep). core/interaction/ holds the platform-shared engines (cta/form/scroll/404) and probes; they consume AEP signals only through xdm_utils/beacon_capture, keyed by platform="aep_websdk". core/interaction/scroll_probes/ is the live scroll-subtype module; core/core/scroll_probes/ is an empty leftover (only __pycache__).

4) prescriptive_probe.py: the shared verdict layer for ALL probes. Legacy path (prescriptive off): capture + interaction_count PASS/FAIL (lines 229-253). Prescriptive path: generate_contract(filter_key, platform, element) then compare(expected, observed) (lines 118-227). AEP special case: when a subtype has NO blueprint, aep_websdk falls back to the legacy observed-tracking verdict instead of hard-FAIL no_blueprint (lines 126-167). AEP CTA enrichment enrich_aep_cta_scenario_prescriptive (549-640) preserves the row's classified subtype key and ALWAYS downgrades to FAIL when no link-click XDM was captured (_downgrade_aep_cta_without_link_click_evidence:512-546) — a destination page-view can never PASS a click.

5) REGISTRY ROUTING. backend/data/audit_interaction_registry.json: 70 filter_keys (fields key/label/engine_gate/execution_profile/taxonomy_*; gates: cta_tracking 8, scroll_depth 6, input/navigation/feedback/auth 6 each, hover/selection/popup/gesture/hero_media 5 each, form/search/dropdown/location/click_to_top/image_click/infrastructure 1 each; profiles heavy 6/medium 8/light 56) + 208 mappings (scenario_filter_key 91, filter_key_to_issue_type 71, interaction_kind_filter_key 35, link_kind 5, placement 3, prefix/logo_home_rule/default_click 1 each). Synced into DB at startup and cached: interaction_filter_service.bootstrap_audit_interaction_filters:87, get_audit_interaction_filters:59. Forward routing (scope key → which engine runs) = engine_gate, in interaction_scope.py (see §1). Reverse routing (scenario row → filter key) at emit time: apply_interaction_filter_keys (core/audit/interaction_taxonomy.py:59-78) calls AuditInteractionFilters.resolve_filter_key (core/audit/interaction_filter_mappings.py:293-338) — ladder: link_kind → interaction_kind → logo_home rule → placement_id → scenario_id exact → scenario_id prefix → default click key for click-like scenario ids; merge prefers explicit subtype over generic button_click (interaction_taxonomy.py:15-34). AEP CTA rows get their subtype earlier from the discovery inventory via _aep_cta_subtype_key (cta_engine.py:226-300, with scoped remap). Some rows pre-stamp keys the resolver lacks (aep_form_submit_classified → "form" aep.py:2636; scroll subtype rows scroll_subtype_probes.py:45; baseline rows → "page_load" aep.py:571-576).

6) AEP-DETECTABLE VS NOT. (a) Beacon-evidence detection exists for: CTA/click family (strict linkClicks verdict cta_engine.py:3084-3209: window-scoped hits, page-view excluded, eventType+linkClicks.value=1 for PASS, rejected receipts dropped:3104), all runner probes + hover + phone/WhatsApp (via capture_tracking_during/interaction_count), internal search (AEP-specific payload check internal_search_probe.py:306-312), vertical scroll (websdk_scroll>0 OR classic AA PASS, scroll_engine.py:1091-1093 with milestone WARN aep.py:2682-2691), forms (XDM phase classification form_engine.py:455-457), page-view/infrastructure (_detect_aep_websdk evidence). (b) NOT beacon-evidence: the 5 scroll-subtype keys (horizontal/infinite/sticky/reveal/parallax) PASS on DOM behavior alone with no tracking capture (scroll_subtype_probes.py:50-96) — behavior presence, not AEP tracking detection. (c) Capability matrix: core/audit/diagnosis_capabilities.py:56-97 — a key is diagnosis_supported iff active AND engine_gate/execution_profile not in planned/none/empty; for aep_websdk heal_supported is always False ("AEP heal not implemented", line 89-90); supported_interaction_keys gate scope validation (interaction_scope.py:267-285). (d) Flags: AEP_HEAL_EDGE_VALIDATION (env_defaults.py:136, default ON) makes rejected Edge receipts disqualify beacons; AEP_UNIFIED_PRESENCE (env_defaults.py:151) switches the audit presence gate to the unified definition. (e) Site-absent interactions in a scoped audit emit score-neutral INFO rows (interaction_scope.py:662-725); classified /ee rows for search/forms/commerce are INFO when absent (aep.py:2607-2652) and INFO is score-neutral (aep.py:3183-3187).

</details>

**AEP signal recognition points:**

- `backend/util/aep_xdm_utils.py:21-30` — Canonical AEP Edge URL predicate: regex /ee/(segment/)*v{N}/(interact|collect), host-agnostic (first-party CNAMEs match); excludes Google Ads /pagead/interaction, /ee inside UUIDs, Adobe /ee/v1/identity|privacy. is_aep_tracking_url is the single source re-exported by core/platform/aep_websdk/xdm_utils.py:1.
- `backend/core/platform/aep_websdk/scan_detector.py:26-32` — Authoritative 'AEP Web SDK present' verdict shared by quick_scan and the audit engine: has_alloy OR (has_launch AND has_interact_ee).
- `backend/core/audit/engines/aep.py:1669-1696` — In-page JS poll (12s) for window.alloy, window.__alloyNS (custom instance names), window._satellite, _satellite.company.orgId; alloy_object_present = hasAlloy OR has_alloy_configured OR hasAlloyNS.
- `backend/core/audit/engines/aep.py:1296-1422` — Network handler: strict is_aep_tracking_url gate, /interact vs /collect split, datastreamId/configId extraction from URL query and POST body, per-request XDM eventType records for duplicate detection.
- `backend/core/audit/engines/aep.py:1426-1428` — Launch library signal: launch-*.min.js script URL regex or adobedtm.com host.
- `backend/core/audit/engines/aep.py:220-288` — _classify_ee_event: XDM eventType -> page_view / button_click|cta_click|link_click / commerce (purchase, add_to_cart, product_view) / internal_search / form_start|form_error|form_view|form_abandon|form_submit / scroll_tracking; feeds ee_classification_counts and the aep_*_classified scenario rows.
- `backend/core/audit/engines/aep.py:1727-1742` — Unified presence adoption: aep_websdk_present recorded always; adopted as the audit's has_alloy_library gate when AEP_UNIFIED_PRESENCE (env_defaults.py:151) is on.
- `backend/core/interaction/probes/beacon_capture.py:19-35` — is_tracking_request: AEP via is_aep_tracking_url, Adobe Analytics via /b/ss/, GA4 via host+path — the capture filter for all probe windows.
- `backend/core/interaction/probes/beacon_capture.py:50-114` — AEP non-interaction eventTypes (page-view in all spellings pageView/pageViews/page-view/page_view via separator-stripped normalization, decisioning.propositionDisplay/Fetch) and aep_event_types POST-body parser; aep_event_type_is_interaction is the positive-identification rule that stops navigation page-views false-passing click/scroll/form/hover probes.
- `backend/core/interaction/probes/beacon_capture.py:228-270` — beacon_positively_rejected (every observed Edge receipt HTTP>=400 disqualifies an AEP beacon, gated by AEP_HEAL_EDGE_VALIDATION default ON) and CaptureResult.interaction_count — the PASS/FAIL counter all probes use.
- `backend/util/aep_xdm_utils.py:85-161` — Link-click XDM evidence: has_web_interaction_link_click (eventType web.webinteraction.linkclicks, or a webInteraction.linkClicks object under custom/absent eventType; other webinteraction subtypes never count) + extract_link_click_fields_from_post_data (not-first-event bias for batched payloads).
- `backend/core/interaction/cta_engine.py:3084-3209` — Per-CTA verdict: click-window hits filtered to positive link-click XDM, sendBeacon recovery merged (2481-2519), rejected receipts dropped (2522-2554, 3104); PASS requires eventType=web.webinteraction.linkClicks AND linkClicks.value=1; page-view-during-non-navigating-click = WARN 'wrongly tracked'.
- `backend/core/audit/sendbeacon_hook.py:28-41` — In-page navigator.sendBeacon hook (window.__aepSendBeaconCapture) recovering alloy /collect Blob bodies Chromium hides from Playwright; installed on every audit context by core/browser/audit_browser.py:135-147.
- `backend/core/interaction/scroll_engine.py:21-31, 318, 1091-1093` — _is_websdk_scroll_url (structured Edge path first), _extract_websdk_scroll_percent_from_request, and the aep_websdk audit-mode verdict: PASS when websdk_scroll>0 or classic AA scroll fired during the scroll pass; milestone completeness (25/50/75/100) computed at 227-259.
- `backend/core/interaction/probes/internal_search_probe.py:159-181, 306-312` — aep_payload_looks_like_search (eventType contains 'search', xdm.siteSearch present, or webInteraction name/URL search-shaped) and the aep_websdk branch counting search-shaped /ee payloads during the search attempt (outbound request body, HTTP>=400 skipped when edge validation on).
- `backend/core/interaction/form_engine.py:99-133, 455-457` — _platform tags /collect|/interact|/ee/ requests as AEP; _classify_aep_event maps XDM eventType keywords to formStart/formSubmit/fieldError for the form stage.
- `backend/core/platform/aep_websdk/edge_response.py:1-34` — Pure Edge 'delivery receipt' classifier ACCEPTED/REJECTED/UNKNOWN with the non-degrading rule (unreadable never REJECTED); the audit-side mirror of this rule is beacon_positively_rejected.
- `backend/core/interaction/probes/prescriptive_probe.py:126-167, 512-546, 584-604` — AEP-specific verdict policies: no-blueprint subtypes fall back to legacy observed-tracking (not fabricated FAIL); CTA rows are force-FAILed when no link-click XDM was captured regardless of comparator outcome; generic button_click contract tried before giving up on unmapped subtypes.
- `backend/core/quick_scan/detection.py:21-22, 72-73, 266-279` — Quick-scan alloy/__alloyNS/_satellite JS checks and the shared aep_websdk_present call — the second consumer of the unified presence definition.

**Load-bearing files:**

| File | Role |
|---|---|
| `backend/core/audit/engines/aep.py` | AEP Web SDK audit engine (3269 lines): detection (_detect_aep_websdk), stage wrappers, /ee event classification, scenario generation, weighted scoring. |
| `backend/core/audit/orchestrator.py` | Audit orchestration: selects AepWebSdkAuditEngine for audit_type aep_websdk (2070-2088), injects scope runner/discovery mode, persists per-URL results live. |
| `backend/core/audit/pipeline/presets.py` | Ordered stage specs per platform; build_aep_interaction_specs wires discovery/hover/cta/form/scroll/probes/search with scope-gate enabled= lambdas. |
| `backend/util/audit_pipeline.py` | run_interaction_pipeline: runs the stage specs through AuditPipeline with the engine's stage timer. |
| `backend/core/audit/interaction_scope.py` | Filter-key -> engine-gate scoping: GATE_* constants, InteractionScopeRunner, per-gate enabled helpers, out-of-scope row filtering, scoped 'not found on page' INFO rows. |
| `backend/data/audit_interaction_registry.json` | Registry of 70 filter_keys (engine_gate, execution_profile, taxonomy) + 208 mappings (scenario/link_kind/placement/interaction_kind/issue-type routing); synced to DB at startup. |
| `backend/core/audit/interaction_filter_mappings.py` | AuditInteractionFilters model + resolve_filter_key ladder (link_kind -> interaction_kind -> logo rule -> placement -> scenario_id -> prefix -> default click). |
| `backend/core/audit/interaction_filter_service.py` | DB-backed, cached access to the filter registry; bootstrap/sync/invalidations. |
| `backend/core/audit/interaction_taxonomy.py` | Applies interaction_filter_key to scenario rows at emit time; explicit subtype keys beat generic button_click. |
| `backend/core/audit/diagnosis_capabilities.py` | Per-platform capability matrix: diagnosis_supported (gate/profile not planned), heal_supported always False for aep_websdk; feeds scope validation and the UI. |
| `backend/core/interaction/probes/runner.py` | Interaction-probe dispatcher: runs phone/WhatsApp/dropdown/location/image/click-to-top/navigation/input/selection/popup/hero-media/feedback/auth/gesture probes behind per-gate scope checks. |
| `backend/core/interaction/probes/prescriptive_probe.py` | Shared probe verdict layer: legacy interaction_count vs blueprint-contract comparison; AEP no-blueprint fallback and CTA link-click hard-downgrade. |
| `backend/core/interaction/probes/beacon_capture.py` | Beacon evidence capture during an interaction window: tracking-request filter, AEP eventType interaction classification, sendBeacon recovery, Edge-receipt rejection, interaction_count. |
| `backend/util/aep_xdm_utils.py` | AEP XDM parsing single source: strict Edge URL regex, POST-body event extraction, link-click evidence, page-view spellings, hit dedupe, miss-reason text (re-exported as core/platform/aep_websdk/xdm_utils.py). |
| `backend/core/interaction/cta_engine.py` | CTA click engine (AEP path run_cta_tracking_analysis_with_page): clicks discovered CTAs, windows /ee hits, strict linkClicks verdict, per-row subtype keys (_aep_cta_subtype_key), emits aep_cta_N scenarios. |
| `backend/core/interaction/scroll_engine.py` | Vertical scroll-depth analysis; aep_websdk mode counts structured Edge scroll hits + milestone extraction (25/50/75/100). |
| `backend/core/interaction/scroll_probes/scroll_subtype_probes.py` | Scroll subtype audits (horizontal/infinite/sticky/reveal/parallax) — DOM-behavior checks only, no beacon evidence captured. |
| `backend/core/interaction/form_engine.py` | Form tracking analysis shared across platforms; classifies AEP XDM form eventTypes (formStart/formSubmit/fieldError) from /collect\|/interact\|/ee payloads. |
| `backend/core/interaction/probes/internal_search_probe.py` | Internal-search probe; aep_websdk branch counts search-shaped XDM payloads (eventType 'search' / xdm.siteSearch) during the search attempt. |
| `backend/core/platform/aep_websdk/scan_detector.py` | Single-source AEP presence verdict (alloy alone, or Launch AND live /ee) shared by quick_scan and the audit engine. |
| `backend/core/platform/aep_websdk/edge_response.py` | Pure Edge Network response classifier (ACCEPTED/REJECTED/UNKNOWN) with the non-degrading rule; heal-proof seam, mirrored by audit-side rejection checks. |
| `backend/core/audit/sendbeacon_hook.py` | In-page navigator.sendBeacon hook capturing Blob /collect bodies to window.__aepSendBeaconCapture; installed by core/browser/audit_browser.py new_audit_browser_context. |
| `backend/core/quick_scan/detection.py` | Quick-scan platform detection: alloy/__alloyNS/_satellite JS checks + unified aep_websdk_present verdict. |
| `backend/env_defaults.py` | AEP feature flags: AEP_HEAL_EDGE_VALIDATION (receipts affect PASS/FAIL, default ON), AEP_UNIFIED_PRESENCE (audit adopts unified presence), heal/re-check flags. |
| `backend/core/audit/pipeline/pipeline.py` | Generic staged pipeline executor (StageContext/StageSpec) shared by Launch/GTM/AEP engines. |

---

## Page Lifecycle Interactions

1 WORKING · 0 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Page Load | ✅ WORKING | CONFIRMED | The audit itself performs the interaction: _detect_aep_websdk runs unconditionally in run_comprehensive_audit (backend/core/audit/engines/aep.py:701), attaches request/r… |

### Page Lifecycle Interactions → Page Load

**Status: ✅ WORKING** · registry key `page_load` · verification: CONFIRMED

The audit itself performs the interaction: _detect_aep_websdk runs unconditionally in run_comprehensive_audit (backend/core/audit/engines/aep.py:701), attaches request/response/console listeners before page.goto (aep.py:1539-1545), polls up to 8s for page-view evidence plus a networkidle settle (aep.py:1561-1577, 1650-1658), and polls window.alloy/__alloyNS/_satellite for 12s (aep.py:1666-1703). Captured evidence is asserted page-view-SPECIFICALLY (web.webPageDetails.pageViews.value=1 or a page-view eventType, not just any /ee traffic; aep.py:1019-1065), with sendBeacon Blob recovery when Playwright cannot read the body (aep.py:1783-1812), and it flows directly into the aep_page_view PASS/WARN/FAIL row plus the aep_alloy_launch / aep_interact_ee / aep_config_id / aep_ee_interact_active baseline rows, all carrying interaction_filter_key=page_load (aep.py:2466-2570 and 571-576; registry mappings). Duplicate page-view sends within 1.0s downgrade PASS to WARN (aep.py:2290-2371, 2542-2550), and the detection cannot be scoped off: baseline rows survive out-of-scope filtering via AEP_BASELINE_SCENARIO_IDS (aep.py:818-822, 861-865). No defect found; remaining items are refinements, not breaks.

**Detection signal (what the current code looks for):**

(1) Edge call: URL path matches regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$) — host-agnostic so first-party CNAME edges count; /ee/v1/identity|privacy and Google /pagead/interaction excluded (backend/util/aep_xdm_utils.py:21-30). (2) Page-view XDM in the POST body (events[].xdm or top-level xdm): web.webPageDetails.pageViews.value == 1 (or pageViews == 1), OR eventType whose lowercase separator-stripped form is in {webwebpagedetailspageview, webwebpagedetailspageviews, pageview, pageviews} (aep.py:1032-1050). (3) JS globals polled 12s: typeof window.alloy !== 'undefined', non-empty window.__alloyNS array, window._satellite and _satellite.company.orgId (aep.py:1669-1696); Launch loader via regex launch-[a-zA-Z0-9]+\.min\.js or adobedtm.com host (aep.py:1426). (4) Datastream id: datastreamId (preferred) or configId from the Edge URL query, else configId/datastreamId/datasetId from the POST body incl. meta/config nesting (aep.py:1303-1357, 1452-1478). (5) sendBeacon /collect Blob bodies recovered from window.__aepSendBeaconCapture and re-run through the page-view check (aep.py:1783-1812; hook backend/core/audit/sendbeacon_hook.py:28-41, installed by backend/core/browser/audit_browser.py:147-152). (6) Duplicate page-view: same normalized path + config_id + eventType within 1.0s (payload xdm.timestamp preferred over capture time) sets duplicate_page_view_events, turning aep_page_view PASS into WARN (aep.py:2267-2371, 2542-2550); page-view classification via _classify_ee_event (aep.py:220-288). (7) Presence verdict: has_alloy OR (has_launch AND has_interact_ee) (backend/core/platform/aep_websdk/scan_detector.py:26-32), adopted because AEP_UNIFIED_PRESENCE defaults ON (backend/env_defaults.py:151-163). (8) Failed Edge responses (HTTP >= 400) recorded to failed_requests for the stability analysis (aep.py:1484-1494).

**Detector / probe code:**
  - `backend/core/audit/engines/aep.py:1166-1852` — _detect_aep_websdk — the page-load detection pass itself: navigation with request/response/console listeners, 8s page-view poll, cookie-consent click, nudges, 12s alloy/Launch JS poll, sendBeacon page-view recovery, returns all page-load evidence
  - `backend/core/audit/interaction_scope.py:354-370` — infrastructure_enabled — the engine gate for page_load; the key is additionally hard-wired into scope_keys_include_gate at 213-214 (scope containing 'page_load' always enables GATE_INFRASTRUCTURE)
  - `backend/core/audit/engines/aep.py:799-822` — run_comprehensive_audit gates 404-tagging + infra-row emission on infrastructure_enabled, but preserves the AEP baseline page-load rows even when page_load is out of scope (AEP_BASELINE_SCENARIO_IDS, infrastructure_scenarios.py:43-52)
  - `backend/core/audit/engines/aep.py:2446-2570` — _generate_aep_scenario_results — builds the page-load verdict rows: aep_ee_interact_active (2466-2479), aep_ee_events_present (2482-2493), aep_alloy_launch (2496-2506), aep_interact_ee (2513-2522), aep_config_id (2525-2533), aep_page_view PASS/WARN-on-duplicate/FAIL (2535-2570)
  - `backend/core/audit/engines/aep.py:1019-1065` — _has_valid_page_view_in_xdm — the page-load-specific assertion (pageViews.value=1 or page-view eventType spellings) used by both the live network handler (1439-1441) and the sendBeacon recovery (1804)
  - `backend/core/audit/engines/aep.py:571-576` — _apply_interaction_filter_keys fallback stamps interaction_filter_key='page_load' on any baseline row the resolver missed
  - `backend/data/audit_interaction_registry.json:693-702, 889-920` — page_load key definition (engine_gate=infrastructure_audit, profile=light, taxonomy Page Lifecycle Interactions) + scenario_filter_key mappings routing aep_alloy_launch/aep_config_id/aep_interact_ee/aep_page_view rows to page_load

**AEP evidence path:**
  - `backend/util/aep_xdm_utils.py:21-30` — Strict host-agnostic Edge URL predicate is_aep_tracking_url (path regex for /ee/.../v{N}/(interact|collect)) — the single gate for every captured page-load beacon
  - `backend/core/audit/engines/aep.py:1282-1423` — handle_request: on is_aep_tracking_url hits, records interact_ee_requests, splits /interact vs /collect, extracts datastreamId/configId and per-event XDM eventType records for duplicate detection, classifies /ee events (ee_classification_counts)
  - `backend/core/audit/engines/aep.py:1431-1482` — POST-body XDM path: parses the Edge payload, runs _has_valid_page_view_in_xdm to append page_view_evidence, extracts webPageDetails name/URL/siteSection for per-URL distinct evidence
  - `backend/core/audit/engines/aep.py:1669-1696` — 12s in-page poll for window.alloy / window.__alloyNS (custom instance names) / window._satellite / orgId — the alloy-globals half of the presence verdict
  - `backend/core/audit/engines/aep.py:1722-1742` — Presence assembly: has_alloy_library = (Launch AND alloy AND live /ee), replaced by the unified verdict aep_websdk_present when AEP_UNIFIED_PRESENCE is on (default ON)
  - `backend/core/platform/aep_websdk/scan_detector.py:26-32` — aep_websdk_present: has_alloy OR (has_launch AND has_interact_ee) — single source shared with quick_scan
  - `backend/core/audit/engines/aep.py:1783-1812` — sendBeacon recovery: reads window.__aepSendBeaconCapture, filters via is_aep_tracking_url, re-runs the page-view check so Blob-delivered /collect page views still PASS (BUG N1 fix)
  - `backend/core/audit/sendbeacon_hook.py:28-41` — In-page navigator.sendBeacon hook capturing Blob bodies to window.__aepSendBeaconCapture (installed on every audit context by audit_browser.py:147-152)
  - `backend/core/audit/engines/aep.py:2267-2371` — _analyze_aep_tag_firing_behavior duplicate detection: (normalized path, config_id, eventType) within 1.0s => duplicate; page-view classified duplicates set duplicate_page_view_events which downgrades aep_page_view to WARN (2542-2550)
  - `backend/core/audit/engines/aep.py:1484-1494` — handle_response: /ee responses with HTTP >= 400 recorded as failed_requests (feeds the stability analysis, not the aep_page_view verdict)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:42-49` — AEP_HEAL_RECIPES['aep_page_view']: Web SDK sendEvent rule with xdm_path web.webPageDetails.pageViews, eventType web.webpagedetails.pageViews, trigger 'pageload'
  - `backend/core/heal/aep/plan.py:259-272` — _AEP_FILTER_KEY_RECIPE maps interaction_filter_key 'page_load' -> recipe 'aep_page_view' (line 272); keyword fallback ('page_view', 'pageview', 'page_views') at 250
  - `backend/core/platform/aep_websdk/rules.py:194-221` — pageload trigger resolves to core::events::library-loaded (live-verified 2026-07-06: window-loaded fired zero /ee); this recipe was deployed live 2026-07-08
  - `backend/core/heal/aep/plan.py:324-339` — stamp_heal_supported marks page-load rows healable per-scenario (aep_page_view resolves to a recipe); note the capability MATRIX still reports heal_supported=False for all aep_websdk keys (backend/core/audit/diagnosis_capabilities.py:89-90, 'AEP heal not implemented')

**Gaps:**
- Edge-receipt rejection is not applied to the aep_page_view verdict: probes disqualify beacons whose only Edge responses are HTTP >= 400 (beacon_capture.beacon_positively_rejected, backend/core/interaction/probes/beacon_capture.py:228), but _detect_aep_websdk collects page_view_evidence from REQUESTS only — a page-view rejected by the Edge (all receipts >= 400) still PASSes aep_page_view; failures land only in the separate stability analysis (aep.py:1484-1494, 1770-1772).
- Stale comment: aep.py:1727-1730 says AEP_UNIFIED_PRESENCE is 'default OFF', but env_defaults.py:162 defaults it to true — documentation drift only, behavior is the unified presence verdict by default.
- sendBeacon-recovered page views bypass duplicate detection: the recovery loop breaks on the first matching entry and its events are never added to interact_ee_requests_with_timestamps (aep.py:1793-1810), so duplicate page-views delivered exclusively via sendBeacon Blobs cannot set duplicate_page_view_events.
- The nudge phase inside the detection pass (best-effort clicks + internal-search typing, aep.py:1600-1632) fires before the final evidence snapshot; interaction beacons it generates cannot false-PASS the page-view assertion (eventType-specific), but they do inflate interact_ee_requests / ee_interact_calls (recomputed from the full URL list at aep.py:1816) counted by aep_ee_interact_active and aep_interact_ee, so those page_load-keyed rows measure 'page load + nudges', not the bare page load.

---

## Click Interactions

> ℹ️ **Spot-verified category** — the adversarial verifier agent died on a session usage limit; the decisive
> citations for every row below were then re-read and confirmed manually in the main session (see per-row notes).

6 WORKING · 2 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Button click | ✅ WORKING | SPOT-VERIFIED | The heavy CTA engine really clicks each candidate (DOM scan merged with discovery inventory), windows Edge traffic per click, and issues a per-row verdict that PASSes on… |
| Text link click | ✅ WORKING | SPOT-VERIFIED | Same heavy CTA engine and identical strict linkClicks-XDM verdict; text_link is a first-class subtype in the resolution ladder (tag 'a' -> text_link, cta_engine.py:221-2… |
| Logo/Home click | ✅ WORKING | SPOT-VERIFIED | Same heavy CTA engine and strict linkClicks verdict; logo_home is distinguished by multiple dedicated rungs: registry logo_home_rule (header_nav -> logo_home, audit_inte… |
| Click to phone | ✅ WORKING | SPOT-VERIFIED | Dedicated probe clicks real tel: links (inventory link_kind 'tel' -> click_phone via registry mapping, else DOM selector fallback) and verdicts through evaluate_probe_in… |
| Click to WhatsApp | ✅ WORKING | SPOT-VERIFIED | Same dedicated probe file as phone: WhatsApp targets resolved by scheme whatsapp:, hosts wa.me/api.whatsapp.com/web.whatsapp.com (link_utils.py:9-31, probe_config.py:19-… |
| Click to top | ✅ WORKING | SPOT-VERIFIED | Dedicated probe behind its own engine gate (click_to_top_probe): it pre-scrolls to mid-page, resolves controls from discovery inventory (filter_key/interaction_kind clic… |
| Card click | 🟡 PARTIAL | SPOT-VERIFIED | Once a card is clicked, the AEP evidence and verdict are the same complete strict-linkClicks path as Button click, and prescriptive enrich preserves the classified card_… |
| Image click | 🟡 PARTIAL | SPOT-VERIFIED | A dedicated probe exists behind its own gate (image_click_probe) with a robust target supply (inventory link_kind/key image_click, else the always-available IMAGE_LINK_S… |

### Click Interactions → Button click

**Status: ✅ WORKING** · registry key `button_click` · verification: SPOT-VERIFIED

The heavy CTA engine really clicks each candidate (DOM scan merged with discovery inventory), windows Edge traffic per click, and issues a per-row verdict that PASSes only on eventType=web.webinteraction.linkClicks AND linkClicks.value=1 (cta_engine.py:3169-3172); page-view-only payloads, other webinteraction subtypes, and Edge-rejected (HTTP>=400) beacons are positively excluded. Subtype attribution has a complete ladder ending in the tag fallback button/input/role=button -> button_click (cta_engine.py:215-223), and the registry's default_click mapping is button_click. Prescriptive enrichment additionally compares against the aep_websdk button_click blueprint and force-FAILs any row without link-click XDM (prescriptive_probe.py:512-546, 584-586). No defect found in the path; live-verified per project history.

**Detection signal (what the current code looks for):**

Within a [t0,t1] window around the real click: a POST whose URL path matches /ee/(<segment>/)*v\d+/(interact|collect) (host-agnostic regex, util/aep_xdm_utils.py:21-30) whose JSON body carries positive link-click XDM — eventType == 'web.webinteraction.linkClicks' or a web.webInteraction.linkClicks object under a custom/absent eventType (page-view spellings and other web.webinteraction.* subtypes never count). PASS requires eventType match AND xdm.web.webInteraction.linkClicks.value == 1; one-of-two -> WARN; page-view /ee call on a NON-navigating click -> WARN 'wrongly tracked'; beacons whose every observed Edge receipt is HTTP>=400 are dropped (AEP_HEAL_EDGE_VALIDATION default ON, env_defaults.py:136). sendBeacon Blob bodies recovered from window.__aepSendBeaconCapture.

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-3380` — run_cta_tracking_analysis_with_page — AEP CTA click engine: clicks candidates, windows /ee hits, per-CTA verdict rows aep_cta_N
  - `backend/core/interaction/cta_engine.py:494-624` — collect_merged_cta_button_entries — DOM scan + discovery-inventory merge, scoped filtering by cta_filter_keys, main-content-first ordering
  - `backend/core/interaction/cta_engine.py:215-223, 226-300` — _tag_based_click_key + _aep_cta_subtype_key — per-row subtype resolution ladder ending button/input->button_click
  - `backend/core/audit/interaction_scope.py:114-119, 373-390` — heavy execution-profile keys gate the full CTA stage (full_cta_tracking_enabled)
  - `backend/core/audit/engines/aep.py:1896-1919` — AEP engine wrapper: passes live page, inventory, scoped CTA keys, prescriptive context (platform=aep_websdk)
  - `backend/core/audit/pipeline/presets.py:57-74, 106-111` — cta_tracking stage spec with hard 300s time bound (engine CTA_ANALYSIS_TIMEOUT_SECONDS, aep.py:535)

**AEP evidence path:**
  - `backend/util/aep_xdm_utils.py:21-30` — canonical Edge URL predicate is_aep_tracking_url (strict /ee/.../vN/(interact|collect) path regex, first-party CNAMEs included)
  - `backend/core/interaction/cta_engine.py:2750-2772` — context-level POST listener parsing XDM eventType, webInteraction name/URL, linkClicks.value from each /ee body
  - `backend/core/interaction/cta_engine.py:2481-2519, 3083` — sendBeacon /collect Blob-body recovery via window.__aepSendBeaconCapture, time-windowed into the click window
  - `backend/core/interaction/cta_engine.py:3097-3104` — hit filter: aep_post_data_is_link_click_evidence + payload dedupe + Edge-receipt rejection drop (2522-2554)
  - `backend/core/interaction/cta_engine.py:3154-3192` — verdict ladder: PASS/WARN/FAIL on eventType + linkClicks.value=1; WARN for page-view on non-navigating click
  - `backend/util/aep_xdm_utils.py:85-110, 128-136` — has_web_interaction_link_click / aep_post_data_is_link_click_evidence — positive link-click XDM identification
  - `backend/core/interaction/probes/prescriptive_probe.py:549-640` — enrich_aep_cta_scenario_prescriptive: blueprint compare (_compare_aep) + hard FAIL when no link-click XDM captured (512-546)
  - `backend/core/contract/blueprint/catalog.py:35, 303-314` — aep_websdk button_click blueprint row (event web.webinteraction.linkClicks, required field name)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:34-41` — aep_button_click_tracking recipe: XDM data element web.webInteraction.linkClicks + Core click-triggered sendEvent rule
  - `backend/core/heal/aep/plan.py:260, 441-524` — button_click -> aep_button_click_tracking mapping; per-element scoped-rule fan-out from element_metadata.selector
  - `backend/core/heal/aep/setup.py:181` — run_aep_heal_fix executes the recipe against Reactor (live-proven click heal)

**Gaps:**
- Candidate collection capped at 40 unscoped (MAX_CTA_PROBES, cta_engine.py:2604/2847) and the whole stage at 300s (aep.py:535 + presets.py:57-74) — large pages get partial CTA coverage.
- sendBeacon-only linkClicks flushed during a same-tab navigation can be lost: the in-page hook array resets on navigation and is read only after page restore (cta_engine.py:3079-3083) — potential false FAIL on sites that fire the click beacon exclusively via sendBeacon at unload.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Text link click

**Status: ✅ WORKING** · registry key `text_link` · verification: SPOT-VERIFIED

Same heavy CTA engine and identical strict linkClicks-XDM verdict; text_link is a first-class subtype in the resolution ladder (tag 'a' -> text_link, cta_engine.py:221-222; classifier rules gtm_click_segregation.py:246-254; registry link_kind text_link mapping). A scoped text_link audit also picks up unclassified anchor-shaped inventory items by tag (inventory_utils.py:472-489), so it does not depend solely on discovery classification. A dedicated aep_websdk text_link blueprint exists for the prescriptive comparator (defaults.py:504).

**Detection signal (what the current code looks for):**

Identical to Button click: POST matching /ee/(<segment>/)*v\d+/(interact|collect) inside the click window carrying eventType 'web.webinteraction.linkClicks' with web.webInteraction.linkClicks.value == 1 (PASS), partial match WARN, page-view-only WARN/'wrongly tracked' on non-navigating clicks, Edge-rejected beacons dropped; row keyed text_link via inventory classification or the tag-'a' fallback.

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-3380` — same AEP CTA click engine; text_link rows are per-CTA aep_cta_N scenarios
  - `backend/core/interaction/cta_engine.py:221-222, 226-300` — tag 'a' -> text_link fallback inside _aep_cta_subtype_key
  - `backend/core/interaction/discovery/gtm_click_segregation.py:246-254` — classifier: link_kind/class tokens/nav placement -> text_link (incl. generic-anchor default)
  - `backend/util/inventory_utils.py:461-489` — scoped candidate selection; generic pickup of unclassified anchors covers text_link scope
  - `backend/core/audit/interaction_scope.py:114-119, 373-390` — heavy profile -> full CTA stage gate

**AEP evidence path:**
  - `backend/core/interaction/cta_engine.py:2750-2772, 3083-3113` — same /ee capture + link-click-evidence filter + sendBeacon recovery + receipt-rejection drop
  - `backend/core/interaction/cta_engine.py:3154-3192` — same PASS/WARN/FAIL ladder on eventType + linkClicks.value
  - `backend/core/interaction/probes/prescriptive_probe.py:549-640` — prescriptive enrich preserves the classified text_link key (571-575) and hard-FAILs without link-click XDM
  - `backend/core/contract/blueprint/defaults.py:497-531` — aep_websdk text_link blueprint (click_keys list line 504: event web.webinteraction.linkClicks)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:262, 34-41` — text_link -> aep_button_click_tracking (shared generic click sendEvent recipe)

**Gaps:**
- text_link is the generic anchor bucket (gtm_click_segregation.py:253-254): misclassified cards/logos drift into it, so text_link rows can over-count sibling subtypes.
- On non-base URLs the DOM scan strips header/nav anchors (include_nav_ctas only true on base URL, aep.py:1903-1904; filter_menu_elements cta_engine.py:483-486) — nav text links there are covered only via discovery inventory.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Logo/Home click

**Status: ✅ WORKING** · registry key `logo_home` · verification: SPOT-VERIFIED

Same heavy CTA engine and strict linkClicks verdict; logo_home is distinguished by multiple dedicated rungs: registry logo_home_rule (header_nav -> logo_home, audit_interaction_registry.json:1785-1792), classifier logo rules (nav_role/logo class tokens + home href, gtm_click_segregation.py:222-231), and a label-keyword fallback ('logo'/'home', cta_engine.py:283-284); logo_home is also first in CTA_SUBTYPE_PRIORITY (cta_engine.py:70-72). Dedicated aep_websdk blueprint exists (defaults.py:505). Evidence and verdict paths are the shared, complete linkClicks path.

**Detection signal (what the current code looks for):**

Same strict signal as Button click (windowed /ee POST with eventType 'web.webinteraction.linkClicks' + linkClicks.value=1; page-view excluded; Edge-rejected dropped), with the row keyed logo_home via nav_role=logo_home / header_nav placement / logo class tokens / 'logo'|'home' label keywords. Note a logo click normally navigates home, so the destination page-view is explicitly non-evidence.

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-3380` — same AEP CTA click engine
  - `backend/core/interaction/cta_engine.py:279-300` — _aep_cta_subtype_key label-keyword rung: 'logo'/'home' -> logo_home
  - `backend/core/interaction/discovery/gtm_click_segregation.py:222-231` — classifier logo_home rules (nav_role, LOGO class tokens + home href, header_nav placement)
  - `backend/data/audit_interaction_registry.json:1785-1792` — logo_home_rule mapping: header_nav -> logo_home (used by resolve_filter_key)
  - `backend/core/audit/engines/aep.py:1903-1904` — include_nav_ctas true only when audited URL == base URL (logo lives in header nav)

**AEP evidence path:**
  - `backend/core/interaction/cta_engine.py:2750-2772, 3097-3192` — same /ee capture, link-click-evidence filter, sendBeacon recovery, receipt drop, PASS/WARN/FAIL ladder
  - `backend/core/interaction/probes/prescriptive_probe.py:549-640` — prescriptive enrich preserves classified logo_home key; force-FAIL without link-click XDM
  - `backend/core/contract/blueprint/defaults.py:497-531` — aep_websdk logo_home blueprint (click_keys line 505)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:264, 34-41` — logo_home -> aep_button_click_tracking (shared click sendEvent recipe)

**Gaps:**
- On non-base URLs the DOM scan filters out header/nav elements (cta_engine.py:483-486), so logo coverage there depends entirely on the discovery inventory having classified the logo.
- Label-keyword fallback matches 'home' anywhere in label/section (cta_engine.py:283-284) — a 'Homeware' link can be misattributed logo_home.
- Logo clicks navigate; same sendBeacon-at-unload loss caveat as Button click (hook array resets on navigation, read after restore).

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Click to phone

**Status: ✅ WORKING** · registry key `click_phone` · verification: SPOT-VERIFIED

Dedicated probe clicks real tel: links (inventory link_kind 'tel' -> click_phone via registry mapping, else DOM selector fallback) and verdicts through evaluate_probe_interaction. With the default discovery_mode='prescriptive' (core/constants/discovery.py:4) the click_phone aep_websdk blueprint (defaults.py:506) drives _compare_aep, which requires a positive link-click XDM push (eventType web.webinteraction.linkClicks, or a linkClicks object) plus the required web.webInteraction.name field; legacy fallback still requires a non-page-view AEP interaction eventType and honors Edge-receipt rejections. tel: clicks do not navigate, so the capture window is clean.

**Detection signal (what the current code looks for):**

During capture_tracking_during's window (click + 1.5s settle): a request matching /ee/(<segment>/)*v\d+/(interact|collect). Prescriptive (default): >=1 XDM push with positive link-click evidence AND eventType 'web.webinteraction.linkClicks' (linkClicks-object fallback accepted), with required XDM field path web.webInteraction.name present (comparator.py:752-805). Legacy (discovery off): interaction_count>0 — any AEP beacon whose XDM eventType is not a page-view spelling (pageView/pageViews/page-view/page_view) or decisioning.proposition*, and not Edge-rejected (HTTP>=400 with AEP_HEAL_EDGE_VALIDATION on).

**Detector / probe code:**
  - `backend/core/interaction/probes/runner.py:61-65, 120, 187-203` — scope check ('click_phone' in scope; always-on unscoped) and probe dispatch (parallel with dropdown)
  - `backend/core/interaction/probes/phone_whatsapp_probe.py:305-364` — run_phone_whatsapp_probes: inventory-first (link_kind tel), DOM fallback
  - `backend/core/interaction/probes/phone_whatsapp_probe.py:166-221` — DOM fallback: a[href^="tel:"] etc., resolve_link_kind gate, up to 3 links
  - `backend/core/interaction/probes/phone_whatsapp_probe.py:74-98` — _probe_link: real link.click() wrapped in evaluate_probe_interaction, filter key click_phone
  - `backend/data/audit_interaction_registry.json:1442-1448` — link_kind_filter_key mapping tel -> click_phone (drives inventory selection + reverse routing)
  - `backend/util/link_utils.py:9-31` — resolve_link_kind: href startswith tel: -> 'tel'

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during: request+response listeners, sendBeacon merge, per-URL best Edge status
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 72-114, 173-194, 228-270` — is_aep_tracking_url gate; XDM eventType interaction classification; rejection rule; interaction_count
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive path: generate_contract('click_phone','aep_websdk') then compare(expected, observed)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: FAIL without link-click XDM; wrong-eventType FAIL; required-XDM-field check
  - `backend/core/contract/blueprint/defaults.py:497-531` — aep_websdk click_phone blueprint (click_keys line 506, scenario click_to_phone_tracking)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:269, 34-41` — click_phone -> aep_button_click_tracking (shared click sendEvent recipe); scenario id 'click_to_phone_tracking' also resolves via the 'click' keyword (plan.py:251)

**Gaps:**
- Contract check is presence-only for web.webInteraction.name — it never asserts the XDM names the phone link, so any linkClicks event in the window passes (comparator.py:792-796).
- Max 3 tel: links probed per page (MAX_LINK_PROBES_PER_KIND, phone_whatsapp_probe.py:21).
- In legacy mode (discovery_mode=off) any non-page-view AEP event in the 1.5s window passes — no tel-specific assertion.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Click to WhatsApp

**Status: ✅ WORKING** · registry key `click_whatsapp` · verification: SPOT-VERIFIED

Same dedicated probe file as phone: WhatsApp targets resolved by scheme whatsapp:, hosts wa.me/api.whatsapp.com/web.whatsapp.com (link_utils.py:9-31, probe_config.py:19-20) from inventory (registry link_kind whatsapp -> click_whatsapp) or a DOM selector that also matches class/aria/title 'whatsapp' widgets; real clicks verdict through evaluate_probe_interaction with the click_whatsapp aep_websdk blueprint (defaults.py:507) -> _compare_aep requiring link-click XDM, legacy fallback on interaction_count. Complete end-to-end.

**Detection signal (what the current code looks for):**

Same as Click to phone: windowed /ee/(...)vN/(interact|collect) POST; prescriptive default requires positive link-click XDM with eventType 'web.webinteraction.linkClicks' + required field web.webInteraction.name; legacy requires any non-page-view/non-decisioning XDM eventType not Edge-rejected. Target selection signal: href scheme 'whatsapp:', hosts wa.me|api.whatsapp.com|web.whatsapp.com (subdomains included), or class/aria-label/title containing 'whatsapp'.

**Detector / probe code:**
  - `backend/core/interaction/probes/runner.py:68-72, 121, 187-203` — scope check ('click_whatsapp' in scope) and dispatch
  - `backend/core/interaction/probes/phone_whatsapp_probe.py:366-404` — WhatsApp branch: inventory-first, DOM fallback
  - `backend/core/interaction/probes/phone_whatsapp_probe.py:224-302` — DOM fallback selector (wa.me/whatsapp.com/api.whatsapp.com + class/aria/title), href-less widget heuristic, href dedupe
  - `backend/util/link_utils.py:9-31` — resolve_link_kind whatsapp scheme/host resolution
  - `backend/data/audit_interaction_registry.json:1450-1456` — link_kind_filter_key mapping whatsapp -> click_whatsapp

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270` — same AEP capture window + interaction_count with page-view exclusion and Edge-receipt rejection
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path for click_whatsapp; AEP no-blueprint legacy fallback would apply only if the DB row were missing (126-167)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep link-click XDM requirement
  - `backend/core/contract/blueprint/defaults.py:497-531` — aep_websdk click_whatsapp blueprint (click_keys line 507, scenario click_to_whatsapp_tracking)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:270, 34-41` — click_whatsapp -> aep_button_click_tracking (shared click sendEvent recipe)

**Gaps:**
- Same-tab wa.me navigation has no page-restore between candidates, and sendBeacon-flushed payloads are lost on navigation (hook array resets; beacon_capture.py:297-322) — later candidates and sendBeacon-only tracking degrade.
- href-less chat widgets are accepted purely on class/aria/label containing 'whatsapp' (phone_whatsapp_probe.py:282-286) — heuristic targeting.
- Presence-only required-field assertion, as with click_phone.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Click to top

**Status: ✅ WORKING** · registry key `click_to_top` · verification: SPOT-VERIFIED

Dedicated probe behind its own engine gate (click_to_top_probe): it pre-scrolls to mid-page, resolves controls from discovery inventory (filter_key/interaction_kind click_to_top) with a config/DOM selector fallback, clicks up to 2 controls, and verdicts through evaluate_probe_interaction with the click_to_top aep_websdk blueprint (defaults.py:508) -> _compare_aep requiring link-click XDM; legacy fallback counts non-page-view AEP interaction beacons. Back-to-top clicks are hash/JS scrolls (no document navigation), so the capture window stays intact. Path is complete end-to-end.

**Detection signal (what the current code looks for):**

During the click window: /ee/(...)vN/(interact|collect) POST. Prescriptive default: positive link-click XDM with eventType 'web.webinteraction.linkClicks' + web.webInteraction.name present; a site emitting only web.webinteraction.scroll for the control FAILs with wrong_event. Legacy: any non-page-view/non-decisioning XDM eventType (a scroll beacon would count), not Edge-rejected. Target signal: inventory key click_to_top, else selectors a[href='#top'], .back-to-top/[class*='back-to-top'], [aria-label/title*='back to top'].

**Detector / probe code:**
  - `backend/core/interaction/probes/runner.py:294-308` — gate_enabled(GATE_CLICK_TO_TOP_PROBE) dispatch (gate defined interaction_scope.py:19; registry engine_gate click_to_top_probe)
  - `backend/core/interaction/probes/click_to_top_probe.py:44-159` — run_click_to_top_probe: pre-scroll (62-66), inventory candidates (69-94), config/DOM fallback (96-98, 21-41), click + verdict (114-135), max 2 probes
  - `backend/core/interaction/probes/probe_config.py:13-17` — DEFAULT_BACK_TO_TOP_CONTROLS DOM fallback selectors
  - `backend/util/inventory_utils.py:265-285` — filter_inventory_for_filter_key('click_to_top') — matches filter_key or meta interaction_kind/link_kind

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270` — AEP capture window; interaction_count excludes page-views and Edge-rejected beacons
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227, 229-253` — contract compare (default) / legacy observed-tracking verdict
  - `backend/core/contract/comparator.py:742-813` — _compare_aep requires link-click XDM push + eventType match
  - `backend/core/contract/blueprint/defaults.py:497-531` — aep_websdk click_to_top blueprint (click_keys line 508, scenario click_to_top_tracking)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:271, 34-41` — click_to_top -> aep_button_click_tracking; scenario 'click_to_top_tracking' also resolves via the 'click' keyword (plan.py:251)

**Gaps:**
- DOM fallback covers only three selector families (probe_config.py:13-17) — JS scroll-top buttons without those tokens are invisible unless discovery classified them.
- Contract insists on linkClicks XDM for a scroll control: a site legitimately tracking back-to-top as web.webinteraction.scroll is verdicted FAIL/wrong_event; conversely in legacy mode a scroll-depth beacon triggered by the jump itself can pass the probe without any click-specific tracking.
- Only 2 controls probed per page (MAX_BACK_TO_TOP_PROBES, click_to_top_probe.py:18).

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Card click

**Status: 🟡 PARTIAL** · registry key `card_click` · verification: SPOT-VERIFIED

Once a card is clicked, the AEP evidence and verdict are the same complete strict-linkClicks path as Button click, and prescriptive enrich preserves the classified card_click key (prescriptive_probe.py:571-575). But card_click is exercised only when discovery's heuristics classify the element (placement card_listing / parent 'card' / <article> / CARD class tokens, gtm_click_segregation.py:233-240): the subtype ladder has NO tag or label fallback that ever yields card_click (cta_engine.py:279-290 resolves unclassified card anchors to text_link), and scoped candidate selection excludes card_click from the generic unclassified pickup (inventory_utils.py:472-489). A card_click-scoped audit on a page whose cards carry no card-shaped signals therefore reports the score-neutral 'not found on page' INFO row despite real cards being present.

**Detection signal (what the current code looks for):**

Same strict signal as Button click — windowed /ee POST with eventType 'web.webinteraction.linkClicks' AND linkClicks.value=1 for PASS, page-view excluded, Edge-rejected dropped — with the row keyed card_click ONLY via discovery classification signals: placement_id=card_listing, parent_container=card, tag article, or card/tile/tile-card CSS class tokens (also 'team-card' class / card_listing placement in the coverage heuristic, interaction_scope.py:621-622).

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-3380` — same heavy AEP CTA click engine (card_click is a heavy cta_tracking key)
  - `backend/core/interaction/cta_engine.py:64-66, 251-259` — _AEP_CTA_SUBTYPE_KEYS includes card_click; key taken from the discovery item's interaction_filter_key/interaction_kind
  - `backend/core/interaction/discovery/gtm_click_segregation.py:233-240` — card_click classification rules (card_listing placement / card parent / article tag / CARD class tokens)
  - `backend/util/inventory_utils.py:461-489` — scoped selection: card_click candidates come only from classified inventory; generic fallback covers button_click/text_link only
  - `backend/core/audit/interaction_scope.py:144-153` — scoped_cta_filter_keys feeds the CTA engine the in-scope click keys

**AEP evidence path:**
  - `backend/core/interaction/cta_engine.py:2750-2772, 3097-3192` — same /ee capture, link-click-evidence filter, sendBeacon recovery, Edge-receipt drop, PASS/WARN/FAIL ladder
  - `backend/core/interaction/probes/prescriptive_probe.py:549-640` — enrich preserves card_click key (571-575); tries generic button_click contract if the card_click row is missing (584-586); force-FAIL without link-click XDM
  - `backend/core/contract/blueprint/catalog.py:36, 303-314` — aep_websdk card_click blueprint row (extended catalog, event web.webinteraction.linkClicks)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:265, 34-41` — card_click -> aep_button_click_tracking (shared click sendEvent recipe, per-element fan-out when the row has a selector)

**Gaps:**
- No DOM-locator or tag/label fallback ever resolves card_click (cta_engine.py:215-223, 279-290) — unclassified cards are attributed text_link/button_click, so card_click coverage is fully hostage to CARD class-token/placement heuristics.
- Scoped card_click runs pick candidates exclusively from classified inventory (inventory_utils.py:464-467; generic pickup at 472 excludes card_click) — heuristic misses produce a false 'Card click — not found on page' INFO row.
- Card clicks usually navigate — same sendBeacon-at-unload loss caveat as the other heavy click keys.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

### Click Interactions → Image click

**Status: 🟡 PARTIAL** · registry key `image_click` · verification: SPOT-VERIFIED

A dedicated probe exists behind its own gate (image_click_probe) with a robust target supply (inventory link_kind/key image_click, else the always-available IMAGE_LINK_SELECTOR DOM fallback), and the verdict consumes AEP evidence via evaluate_probe_interaction — prescriptive compare against the aep_websdk image_click blueprint (catalog.py:37), legacy interaction_count otherwise. However image links navigate in the common case and the probe has no page-restore between its up-to-3 candidates (unlike the CTA engine's _restore_page_after_cta_click, cta_engine.py:2728-2748): after the first navigating click the remaining locators re-resolve against the destination document (exceptions swallowed at image_click_probe.py:103-104), and any linkClicks payload flushed via sendBeacon at unload is unrecoverable because the in-page hook array resets with the new document (beacon_capture.py:297-322 slices from the pre-click count) — a false-FAIL/coverage defect specific to this probe's navigation profile.

**Detection signal (what the current code looks for):**

During the click window (click + 1.5s settle): /ee/(...)vN/(interact|collect) POST. Prescriptive default: positive link-click XDM (eventType 'web.webinteraction.linkClicks' or linkClicks object) + required field web.webInteraction.name -> PASS, wrong eventType -> FAIL wrong_event, none -> FAIL missing_tracking; destination page-view XDM (all spellings) never counts. Legacy: any non-page-view/non-decisioning XDM eventType not Edge-rejected. Target signal: inventory items with filter_key/link_kind image_click, else DOM selector a:has(img[src]), button:has(img[src]), input[type=image], [role=button|link]:has(img[src]).

**Detector / probe code:**
  - `backend/core/interaction/probes/runner.py:279-292` — gate_enabled(GATE_IMAGE_CLICK_PROBE) dispatch (registry engine_gate image_click_probe)
  - `backend/core/interaction/probes/image_click_probe.py:23-125` — run_image_click_probe: inventory candidates (41), DOM fallback via IMAGE_LINK_SELECTOR (54-64), click + verdict (80-101), max 3
  - `backend/core/interaction/discovery/collectors/image_link_collector.py:14-17` — IMAGE_LINK_SELECTOR shared by discovery and the probe's DOM fallback
  - `backend/util/inventory_utils.py:20-24, 88-118` — _FILTER_KEY_BY_LINK_KIND image_click mapping + filter_inventory_for_link_kind
  - `backend/data/audit_interaction_registry.json:1497-1504` — link_kind_filter_key mapping image_click -> image_click

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270` — AEP capture window; interaction_count excludes page-view-only and Edge-rejected beacons
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227, 126-167` — contract compare when the image_click aep_websdk blueprint row is present; AEP-specific legacy fallback (no fabricated no_blueprint FAIL) otherwise
  - `backend/core/contract/comparator.py:742-813` — _compare_aep link-click XDM requirement
  - `backend/core/contract/blueprint/catalog.py:37, 303-314` — aep_websdk image_click blueprint row (scenario image_click_tracking)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:266, 34-41` — image_click -> aep_button_click_tracking; scenario 'image_click_tracking' also resolves via the 'click' keyword (plan.py:251)

**Gaps:**
- No page restore after a navigating image click: 2nd/3rd candidates re-resolve on the destination document and fail or probe the wrong page; failures are swallowed as debug logs (image_click_probe.py:66-104) — effective coverage is often one image per page.
- sendBeacon-only linkClicks flushed during the navigation are lost (window.__aepSendBeaconCapture resets on the new document; beacon_capture.py:286-322 reads it after the action) and the network copy has an unreadable Blob body — false-FAIL risk for sendBeacon-at-unload tracking.
- Stale comment at prescriptive_probe.py:126-132 still claims image_click has no contract rows even though catalog.py:37 seeds one — behavior depends on the DB blueprint registry actually containing the extended rows.

**Verifier notes:** Decisive citations re-verified manually in the main session: strict PASS rule (cta_engine.py:3169-3172), subtype ladder incl. missing card_click fallback (cta_engine.py:215-300), image_click_probe no-restore (whole file), phone/whatsapp inventory-first probing, click_to_top probe end-to-end.

---

## Hover Interactions

1 WORKING · 4 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Hover highlight | ✅ WORKING | CONFIRMED | A dedicated generic hover probe (backend/core/interaction/probes/hover_probe.py:220-276) performs a real Playwright locator.hover() on up to 3 visible clickable controls… |
| Hover animation | 🟡 PARTIAL | CONFIRMED | The subtype is exercised: run_hover_subtype_probes hovers up to 2 elements selected for 'hover_animation' (discovery collector requires computed transition/animation or… |
| Hover tooltip | 🟡 PARTIAL | CONFIRMED | Exercised end-to-end: elements with tooltip markers ([aria-describedby], [data-tooltip], [data-bs-toggle="tooltip"], [title] — hover_subtype_probes.py:32-34; discovery s… |
| Hover dropdown | 🟡 PARTIAL | CORRECTED | Exercised: hover-menu owners ([aria-haspopup="true"], .dropdown-toggle, [data-hover], .dropdown > a, .dropdown > button — hover_subtype_probes.py:35-37) are hovered and… |
| Hover zoom | 🟡 PARTIAL | CONFIRMED | Exercised: zoom-styled elements ([class*="zoom"], [class*="magnify"], img, a:has(img) — hover_subtype_probes.py:41; discovery requires class /zoom\|magnify\|scale/ or co… |

### Hover Interactions → Hover highlight

**Status: ✅ WORKING** · registry key `hover` · verification: CONFIRMED

A dedicated generic hover probe (backend/core/interaction/probes/hover_probe.py:220-276) performs a real Playwright locator.hover() on up to 3 visible clickable controls (inventory path util/inventory_utils.py:56-85, DOM fallback selector hover_probe.py:27-30) and verdicts through the full AEP evidence chain: capture window around the hover, /ee URL-regex beacon filter, XDM eventType positive-identification, Edge-receipt rejection, sendBeacon Blob recovery; PASS iff interaction_count>0 (prescriptive_probe.py:229-242, probe_common.py:159). The AEP engine dispatches it behind the hover_probe gate when 'hover' is in scope (aep.py:2121-2131, interaction_scope.py:171-176, 447-452) and its aep_hover_tracking scenario resolves back to key 'hover' via the registry (audit_interaction_registry.json:769-776). No defect identified; the only weaknesses are the generic (non-hover-typed) beacon assertion and the fixed 1.5s settle window, listed as gaps.

**Detection signal (what the current code looks for):**

Playwright hover on a clickable control (inventory items with filter key 'hover' or tag a/button/input or CTA-family filter keys logo_home/hero_banner/button_click, excluding tel/whatsapp — util/inventory_utils.py:56-85; DOM fallback "a[href]:not([href^='javascript:']), button, [role='button'], [role='link'], input[type='submit'], input[type='button']" — hover_probe.py:27-30; max 3 probes / 6 attempts). During hover + 1.5s settle: PASS iff >=1 captured request whose URL path matches regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$) (host-agnostic, util/aep_xdm_utils.py:21-30) AND whose JSON body contains events[].xdm.eventType that is non-empty and not a page-view spelling (pageView/pageViews/page-view/page_view, separator-stripped) nor decisioning.propositionDisplay/Fetch (beacon_capture.py:50-114), AND whose best observed Edge HTTP status (if any) is <400 (beacon_capture.py:228-245, flag AEP_HEAL_EDGE_VALIDATION default ON, env_defaults.py:136-148). sendBeacon Blob bodies recovered from window.__aepSendBeaconCapture are merged (beacon_capture.py:297-322, 387). No hover-specific eventType is required — any non-page-view AEP interaction event in the window passes.

**Detector / probe code:**
  - `backend/core/interaction/probes/hover_probe.py:220-276` — run_hover_probe entry: scroll to top, inventory-first then DOM-fallback hover loop, scenario_id aep_hover_tracking for audit_type aep_websdk (map at 32-36)
  - `backend/core/interaction/probes/hover_probe.py:39-76` — _probe_hover_control: scroll-into-view + locator.hover(timeout=5000) wrapped by evaluate_probe_interaction with interaction_filter_key='hover', interaction_kind='hover'
  - `backend/core/audit/engines/aep.py:2079-2136` — _run_hover_probe AEP stage wrapper: runs generic hover when should_run_generic_hover (scope has 'hover' or unscoped), applies filter keys at 2132
  - `backend/core/audit/pipeline/presets.py:99-104, 150-159` — hover_probe pipeline stage (runs before CTA/form mutate the page), gated by hover_probe_enabled; wired for AEP by build_aep_interaction_specs
  - `backend/core/audit/interaction_scope.py:16, 171-176, 447-452` — GATE_HOVER_PROBE constant; should_run_generic_hover ('hover' in scope or unscoped); hover_probe_enabled gate helper
  - `backend/util/inventory_utils.py:56-85` — filter_inventory_for_hover: discovery-inventory candidate selection (key 'hover' or clickable tags; skips phone/whatsapp/scroll/form/search)

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — Legacy (default, prescriptive off) verdict: capture_tracking_during around the hover action; PASS iff CaptureResult.interaction_count>0 (page-view beacons excluded)
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during: request+response listeners during hover + 1.5s settle; per-URL best Edge status; sendBeacon merge at 387
  - `backend/util/aep_xdm_utils.py:21-30` — is_aep_tracking_url — the canonical /ee/(…/)*vN/(interact|collect) Edge URL regex used as the capture filter (beacon_capture.py:19-35)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 258-270` — aep_event_type_is_interaction + interaction_count: only beacons with a readable non-page-view, non-decisioning XDM eventType count as hover-tracking proof
  - `backend/core/interaction/probes/beacon_capture.py:228-245` — beacon_positively_rejected: AEP beacon disqualified when every observed Edge receipt is HTTP>=400 (AEP_HEAL_EDGE_VALIDATION default ON)
  - `backend/data/audit_interaction_registry.json:769-776` — scenario_filter_key mapping aep_hover_tracking -> hover (verdict row attributed to this key at emit time via aep.py:2132 + interaction_filter_mappings.py:293-338)
  - `backend/core/audit/engines/aep.py:781-784, 3124-3127` — hover_probe stage output merged into probe scenarios; 'hover' ids weighted 1.2x in the Interaction category of the AEP score

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:158-172` — aep_hover_tracking recipe: XDM path web.webInteraction.linkClicks with dedicated eventType web.webinteraction.hover, type 'other', trigger mouseover
  - `backend/core/heal/aep/plan.py:280` — _AEP_FILTER_KEY_RECIPE routes filter key 'hover' to aep_hover_tracking (keyword fallback ('hover',) at 241)
  - `backend/core/platform/aep_websdk/rules.py:219-227, 311-312` — trigger 'mouseover' -> Core hover event delegate with elementSelector 'a, button, [role="button"]', delay 0
  - `backend/core/contract/blueprint/defaults.py:513, 516-531` — AEP blueprint row for key 'hover' (scenario hover_interaction_tracking): eventType web.webinteraction.linkClicks, trigger mouseover, coarse Hover

**Gaps:**
- No hover-specific XDM assertion: PASS accepts ANY non-page-view AEP event during the hover+1.5s window (prescriptive_probe.py:229-242), so a coincidental beacon (delayed scroll milestone, enters-viewport event) firing in the window can false-pass.
- Fixed 1.5s settle window (beacon_capture.py:329) can miss hover tracking debounced/delayed beyond 1.5s.
- The 'highlight' behavior itself is never verified — no CSS :hover style-change check; the probe only hovers generic clickable controls, so the row measures 'any AEP event on hover', not that a highlight exists.
- Playwright's synthetic hover may not trigger implementations that require real pointer movement (documented live caveat from the 2026-07-06 overnight run).
- Prescriptive mode only: the AEP blueprint expects eventType web.webinteraction.linkClicks (defaults.py:521 via click_event) while the heal deploys web.webinteraction.hover (plan.py:166) — a healed page would fail the prescriptive contract (comparator.py:746-781 enforces the blueprint eventType); default/legacy mode is unaffected (and prescriptive is flagged unsupported for aep_websdk in diagnosis_capabilities.py:160-167).

### Hover Interactions → Hover animation

**Status: 🟡 PARTIAL** · registry key `hover_animation` · verification: CONFIRMED

The subtype is exercised: run_hover_subtype_probes hovers up to 2 elements selected for 'hover_animation' (discovery collector requires computed transition/animation or animate/transition class, hover_subtype_collector.py:44-54; DOM fallback selector hover_subtype_probes.py:38-40) and verdicts through the same complete AEP beacon chain as generic hover. But the verdict is indistinguishable from its siblings — identical interaction_count>0 rule with no animation-specific assertion, no post-hover check at all (_post_hover_check_for_subtype returns None for this key, hover_subtype_probes.py:226-239) — and the DOM fallback selector ('a, button, [role="button"], img, [class*="animate"], [class*="transition"]') matches essentially every link/button/image, so the probed element may have no animation. AEP evidence path exists end-to-end, but subtype identity rests purely on element-selection heuristics.

**Detection signal (what the current code looks for):**

Playwright hover on an element classified 'hover_animation' — inventory: interaction_filter_key/interaction_kind == hover_animation (util/inventory_utils.py:265-285), stamped by discovery when computed transitionProperty/animationName != 'none' or class matches /animate|transition|hover-effect/ (hover_subtype_collector.py:44-54); DOM fallback selector 'a, button, [role="button"], img, [class*="animate"], [class*="transition"]' (hover_subtype_probes.py:38-40); max 2 probes / 4 attempts (19-29). AEP verdict identical to generic hover: >=1 beacon in the hover+1.5s window matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) with a non-page-view, non-decisioning events[].xdm.eventType and no all-rejected (HTTP>=400) Edge receipts. No animation-run or animation-specific eventType check. Scenario id hover_animation_tracking -> key hover_animation (registry:1043-1048; interaction_kind mapping 1506-1512).

**Detector / probe code:**
  - `backend/core/interaction/probes/hover_subtype_probes.py:242-290` — run_hover_subtype_probes: per-subtype inventory-first then DOM-fallback loop; 'hover_animation' in the default allowed set (255-260)
  - `backend/core/interaction/probes/hover_subtype_probes.py:38-40, 52-86` — hover_animation DOM selector; _probe_hover_subtype_control hovers and evaluates with interaction_filter_key/interaction_kind = 'hover_animation', scenario_id hover_animation_tracking (44-49)
  - `backend/core/audit/engines/aep.py:2098-2119` — AEP stage runs subtype probes when scoped_hover_subtype_keys includes this key, or unscoped (all four)
  - `backend/core/audit/interaction_scope.py:156-168` — scoped_hover_subtype_keys: scope-to-subtype intersection ({hover_animation, hover_tooltip, hover_dropdown, hover_zoom})
  - `backend/core/interaction/discovery/collectors/hover_subtype_collector.py:44-54, 64-113` — Discovery classification: computed-style/class animation signals -> interaction_kind hover_animation candidates (max 4) feeding the inventory path

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — Legacy verdict shared with all probes: PASS iff interaction_count>0 during the hover window
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270` — capture_tracking_during + interaction_count: /ee beacon capture with XDM eventType interaction classification and Edge-receipt rejection
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL regex used as the capture filter
  - `backend/data/audit_interaction_registry.json:1043-1048, 1506-1512` — hover_animation_tracking scenario and interaction_kind mappings -> key hover_animation for verdict attribution

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:281` — filter key hover_animation fans in to the shared aep_hover_tracking recipe (recipe body 163-172: eventType web.webinteraction.hover, trigger mouseover)
  - `backend/core/contract/blueprint/catalog.py:19-24, 229-242` — AEP blueprint row for hover_animation via _aep_interaction_row: eventType web.webinteraction.linkClicks, trigger mouseover, coarse Hover

**Gaps:**
- No post-hover verification that an animation actually ran (_post_hover_check_for_subtype returns None for hover_animation, hover_subtype_probes.py:226-239) — the row PASSes on any AEP interaction beacon while hovering a heuristically-selected element.
- DOM fallback selector matches virtually all a/button/img elements without checking computed styles (hover_subtype_probes.py:38-40), unlike the discovery collector — on inventory-less runs the 'animation' subtype degenerates to a second generic hover probe.
- No subtype-distinguishing AEP assertion: verdict rule is byte-identical to hover/hover_tooltip/hover_dropdown/hover_zoom, so network evidence cannot attribute tracking to THIS subtype; overlapping selectors can double-count the same element across sibling rows.
- Prescriptive-mode blueprint expects web.webinteraction.linkClicks (catalog.py:234) vs heal's web.webinteraction.hover (plan.py:166) — contract/heal eventType divergence.

### Hover Interactions → Hover tooltip

**Status: 🟡 PARTIAL** · registry key `hover_tooltip` · verification: CONFIRMED

Exercised end-to-end: elements with tooltip markers ([aria-describedby], [data-tooltip], [data-bs-toggle="tooltip"], [title] — hover_subtype_probes.py:32-34; discovery signal 'tooltip_marker' hover_subtype_collector.py:38-40) are hovered and verdicted through the full AEP beacon chain. However the tooltip-appearance check is an explicit no-op stub — _check_tooltip does nothing (hover_subtype_probes.py:227-232) — and the AEP assertion is the same generic interaction_count>0 as every other hover key, so a PASS only proves 'some AEP interaction event fired while hovering an element that carries a tooltip attribute'. Subtype selected, not verified or evidence-distinguished.

**Detection signal (what the current code looks for):**

Playwright hover on an element classified 'hover_tooltip' — inventory: interaction_filter_key/interaction_kind == hover_tooltip (util/inventory_utils.py:265-285), stamped by discovery for '[aria-describedby], [data-tooltip], [data-bs-toggle="tooltip"], [title]' matches (hover_subtype_collector.py:38-40); identical DOM fallback selector (hover_subtype_probes.py:32-34); max 2 probes / 4 attempts. post_hover_check is a no-op (227-232). AEP verdict identical to generic hover: >=1 /ee/(?:[^/]+/)*v\d+/(?:interact|collect) beacon in the hover+1.5s window with non-page-view, non-decisioning events[].xdm.eventType and no all-rejected Edge receipts. No tooltip-shown DOM check, no tooltip-specific eventType. Scenario id hover_tooltip_tracking -> key hover_tooltip (registry:1059-1064; interaction_kind 1514-1520).

**Detector / probe code:**
  - `backend/core/interaction/probes/hover_subtype_probes.py:242-290` — run_hover_subtype_probes loop; 'hover_tooltip' in default allowed set
  - `backend/core/interaction/probes/hover_subtype_probes.py:32-34, 52-86` — tooltip selector; hover + evaluate with interaction_filter_key='hover_tooltip', scenario_id hover_tooltip_tracking
  - `backend/core/interaction/probes/hover_subtype_probes.py:226-232` — _post_hover_check_for_subtype('hover_tooltip') — the tooltip-appearance check, currently an async no-op stub
  - `backend/core/audit/engines/aep.py:2098-2119` — AEP stage dispatch via scoped_hover_subtype_keys / unscoped default
  - `backend/core/interaction/discovery/collectors/hover_subtype_collector.py:38-40, 64-113` — Discovery: tooltip_marker candidates (max 4) feeding the inventory path

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — Legacy verdict: PASS iff interaction_count>0 during the hover window
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270, 228-245` — AEP beacon capture, XDM eventType interaction filter, Edge-receipt rejection
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL regex
  - `backend/data/audit_interaction_registry.json:1059-1064, 1514-1520` — hover_tooltip_tracking scenario and interaction_kind mappings -> key hover_tooltip

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:282` — filter key hover_tooltip fans in to shared aep_hover_tracking recipe (163-172)
  - `backend/core/contract/blueprint/catalog.py:19-24, 229-242` — AEP blueprint row for hover_tooltip (eventType web.webinteraction.linkClicks, trigger mouseover)

**Gaps:**
- Tooltip-appearance verification is an unimplemented no-op stub (hover_subtype_probes.py:227-232) — nothing confirms a tooltip rendered after hover.
- No tooltip-specific AEP assertion: same generic interaction_count rule as all hover keys, so evidence cannot distinguish this subtype from siblings.
- The bare [title] selector matches large numbers of ordinary elements, so the 2 probed elements may be arbitrary title-attributed links rather than real tooltip components.
- Prescriptive-mode blueprint (web.webinteraction.linkClicks, catalog.py:234) diverges from the heal's deployed eventType (web.webinteraction.hover, plan.py:166).

### Hover Interactions → Hover dropdown

**Status: 🟡 PARTIAL** · registry key `hover_dropdown` · verification: CORRECTED

Exercised: hover-menu owners ([aria-haspopup="true"], .dropdown-toggle, [data-hover], .dropdown > a, .dropdown > button — hover_subtype_probes.py:35-37) are hovered and verdicted through the full AEP beacon chain; discovery also stamps interaction_kind hover_dropdown on dropdown markers ([aria-haspopup="true"], [data-hover], .dropdown, [class*="dropdown"] — hover_subtype_collector.py:41-43) and on button-like elements whose selector/class/href contains 'nav-dropdown-toggle' (button_collector.py:116-123), feeding the inventory path. But the menu-open check is an explicit no-op stub (_check_menu, hover_subtype_probes.py:233-238) and the AEP assertion is the same generic interaction_count>0 shared by all hover keys, so a PASS never proves a dropdown opened or that the beacon was dropdown-typed. Note the separate click-based 'dropdown' key runs a different probe under its own dropdown_probe gate (registry:274-281) inside the interaction_probes stage — subtype separation here rests only on registry keys and selectors.

**Detection signal (what the current code looks for):**

Playwright hover on an element classified 'hover_dropdown' — inventory: interaction_filter_key/interaction_kind == hover_dropdown (util/inventory_utils.py:265-285), from discovery '[aria-haspopup="true"], [data-hover], .dropdown, [class*="dropdown"]' (hover_subtype_collector.py:41-43) or button-like elements whose selector/class/href contains 'nav-dropdown-toggle' (button_collector.py:116-123); DOM fallback '[aria-haspopup="true"], .dropdown-toggle, [data-hover], .dropdown > a, .dropdown > button' (hover_subtype_probes.py:35-37); max 2 probes / 4 attempts. post_hover_check is a no-op (233-238). AEP verdict identical to generic hover: >=1 /ee/(?:[^/]+/)*v\d+/(?:interact|collect) beacon in the hover+1.5s window with non-page-view, non-decisioning events[].xdm.eventType and no all-rejected Edge receipts. No menu-opened DOM check, no dropdown-specific eventType. Scenario id hover_dropdown_tracking -> key hover_dropdown (registry:1051-1056; interaction_kind 1522-1528).

**Detector / probe code:**
  - `backend/core/interaction/probes/hover_subtype_probes.py:242-290` — run_hover_subtype_probes loop; 'hover_dropdown' in default allowed set
  - `backend/core/interaction/probes/hover_subtype_probes.py:35-37, 52-86` — dropdown selector; hover + evaluate with interaction_filter_key='hover_dropdown', scenario_id hover_dropdown_tracking
  - `backend/core/interaction/probes/hover_subtype_probes.py:233-238` — _check_menu — the menu-open verification, currently an async no-op stub
  - `backend/core/audit/engines/aep.py:2098-2119` — AEP stage dispatch via scoped_hover_subtype_keys / unscoped default
  - `backend/core/interaction/discovery/collectors/button_collector.py:116-123` — Discovery stamps interaction_kind='hover_dropdown' on button-like elements whose selector/class/href haystack contains 'nav-dropdown-toggle' (NOT on aria-haspopup buttons — those come only from hover_subtype_collector.py:41); second inventory source
  - `backend/core/interaction/discovery/collectors/hover_subtype_collector.py:41-43, 64-113` — Discovery: dropdown_marker candidates (max 4) feeding the inventory path

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — Legacy verdict: PASS iff interaction_count>0 during the hover window
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270, 228-245` — AEP beacon capture, XDM eventType interaction filter, Edge-receipt rejection
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL regex
  - `backend/data/audit_interaction_registry.json:1051-1056, 1522-1528` — hover_dropdown_tracking scenario and interaction_kind mappings -> key hover_dropdown

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:283` — filter key hover_dropdown fans in to shared aep_hover_tracking recipe (163-172); NOTE the click-based 'dropdown' key has its own aep_dropdown_tracking recipe (177-184) — the hover variant heals as generic hover
  - `backend/core/contract/blueprint/catalog.py:19-24, 229-242` — AEP blueprint row for hover_dropdown (eventType web.webinteraction.linkClicks, trigger mouseover)

**Gaps:**
- Menu-open verification is an unimplemented no-op stub (hover_subtype_probes.py:233-238) — nothing confirms the dropdown actually expanded on hover.
- No dropdown-specific AEP assertion: same generic interaction_count rule; a beacon fired by any hover handler (or a coincidental event) passes this row.
- Sites with CLICK-opened menus will be probed here too (selectors overlap the click 'dropdown' key's targets), so a FAIL may mean 'menu opens on click, not hover' rather than missing tracking.
- Heal fans in to the generic hover recipe (mouseover on 'a, button, [role=button]', rules.py:311-312) rather than a dropdown-scoped selector, unlike the click dropdown key's dedicated recipe.
- Prescriptive-mode blueprint (web.webinteraction.linkClicks) diverges from the heal's web.webinteraction.hover eventType.

**Verifier notes:** Status PARTIAL stands (no-op _check_menu stub and generic verdict confirmed at the cited lines), but one evidence claim was wrong: button_collector.py:123 does NOT stamp hover_dropdown on aria-haspopup buttons — the stamp fires only when the element's selector/class/href haystack contains the literal token 'nav-dropdown-toggle' (lines 116-123); the button collector's BUTTON_SELECTOR (lines 15-18) never selects by aria-haspopup at all. aria-haspopup coverage comes solely from hover_subtype_collector.py:41. Corrected the detector entry, detection_signal, and status_rationale accordingly; also tightened the rationale's gate wording — the click 'dropdown' key runs under its own dropdown_probe engine_gate (registry:274-281) within the interaction_probes stage.

### Hover Interactions → Hover zoom

**Status: 🟡 PARTIAL** · registry key `hover_zoom` · verification: CONFIRMED

Exercised: zoom-styled elements ([class*="zoom"], [class*="magnify"], img, a:has(img) — hover_subtype_probes.py:41; discovery requires class /zoom|magnify|scale/ or computed transform containing scale, hover_subtype_collector.py:55-57) are hovered and verdicted through the full AEP beacon chain. But there is no post-hover check at all for this subtype (_post_hover_check_for_subtype returns None, hover_subtype_probes.py:226-239), the DOM fallback's bare 'img' term matches every image regardless of zoom behavior, and the AEP assertion is the generic interaction_count>0 shared by all hover keys — so the subtype is neither behaviorally verified nor distinguishable in the captured evidence.

**Detection signal (what the current code looks for):**

Playwright hover on an element classified 'hover_zoom' — inventory: interaction_filter_key/interaction_kind == hover_zoom (util/inventory_utils.py:265-285), stamped by discovery when class matches /zoom|magnify|scale/ or computed transform includes 'scale' (hover_subtype_collector.py:55-57); DOM fallback '[class*="zoom"], [class*="magnify"], img, a:has(img)' (hover_subtype_probes.py:41); max 2 probes / 4 attempts. No post-hover check. AEP verdict identical to generic hover: >=1 /ee/(?:[^/]+/)*v\d+/(?:interact|collect) beacon in the hover+1.5s window with non-page-view, non-decisioning events[].xdm.eventType and no all-rejected Edge receipts. No zoom-effect DOM check, no zoom-specific eventType. Scenario id hover_zoom_tracking -> key hover_zoom (registry:1067-1072; interaction_kind 1530-1536).

**Detector / probe code:**
  - `backend/core/interaction/probes/hover_subtype_probes.py:242-290` — run_hover_subtype_probes loop; 'hover_zoom' in default allowed set
  - `backend/core/interaction/probes/hover_subtype_probes.py:41, 52-86` — zoom selector; hover + evaluate with interaction_filter_key='hover_zoom', scenario_id hover_zoom_tracking
  - `backend/core/interaction/probes/hover_subtype_probes.py:226-239` — _post_hover_check_for_subtype: returns None for hover_zoom — no zoom-effect verification
  - `backend/core/audit/engines/aep.py:2098-2119` — AEP stage dispatch via scoped_hover_subtype_keys / unscoped default
  - `backend/core/interaction/discovery/collectors/hover_subtype_collector.py:55-57, 64-113` — Discovery: zoom_marker candidates (class/transform scale signals, max 4) feeding the inventory path

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — Legacy verdict: PASS iff interaction_count>0 during the hover window
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 258-270, 228-245` — AEP beacon capture, XDM eventType interaction filter, Edge-receipt rejection
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL regex
  - `backend/data/audit_interaction_registry.json:1067-1072, 1530-1536` — hover_zoom_tracking scenario and interaction_kind mappings -> key hover_zoom

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:284` — filter key hover_zoom fans in to shared aep_hover_tracking recipe (163-172)
  - `backend/core/contract/blueprint/catalog.py:19-24, 229-242` — AEP blueprint row for hover_zoom (eventType web.webinteraction.linkClicks, trigger mouseover)

**Gaps:**
- No post-hover verification of a zoom/scale effect (no check exists for this key, hover_subtype_probes.py:226-239).
- DOM fallback selector includes bare 'img' and 'a:has(img)' (hover_subtype_probes.py:41), so on inventory-less runs the probe hovers arbitrary images with no zoom behavior at all.
- No zoom-specific AEP assertion: same generic interaction_count rule as all hover keys; evidence cannot attribute a beacon to zoom vs any other hover subtype.
- Prescriptive-mode blueprint (web.webinteraction.linkClicks, catalog.py:234) diverges from the heal's web.webinteraction.hover eventType (plan.py:166).

---

## Scroll Interactions

0 WORKING · 0 PARTIAL · 1 BROKEN · 5 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Vertical scroll | ❌ BROKEN | CORRECTED | The AEP evidence path is fully wired: the engine scrolls 25/50/75/90/100%, captures Edge /ee interact\|collect requests fired during the scroll window, extracts scroll-p… |
| Horizontal scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | The subtype probe is pure DOM behavior: it finds up to 3 elements with computed overflowX auto\|scroll and scrollWidth > clientWidth+8, nudges scrollLeft by 200px, and v… |
| Infinite scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | Pure DOM-growth heuristic: scroll to bottom, wait 2s, scroll one viewport further, wait 2s, PASS iff document.body.scrollHeight grew by more than 50px, otherwise WARN (s… |
| Sticky scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | The probe selects up to 2 elements matching header, nav, [class*="sticky"], [class*="fixed"], records their bounding rects before and after a 600px scroll — then IGNORES… |
| Scroll reveal animation | ⬜ NOT IMPLEMENTED | CONFIRMED | The probe scrolls up to 3 candidates ([data-aos], class*=reveal\|fade-in\|scroll-reveal) into view and verdicts PASS if any element's className gains show\|visible\|in-v… |
| Parallax scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | The probe compares getComputedStyle(el).transform before/after a 300px scroll on up to 2 [class*="parallax"]/[data-parallax] candidates and PASSes if the transform strin… |

### Scroll Interactions → Vertical scroll

**Status: ❌ BROKEN** · registry key `scroll` · verification: CORRECTED

The AEP evidence path is fully wired: the engine scrolls 25/50/75/90/100%, captures Edge /ee interact|collect requests fired during the scroll window, extracts scroll-percent from the XDM body, and verdicts the aep_scroll_depth row from those counts (scroll_engine.py:1091-1093, aep.py:2682-2691). But under the DEFAULT discovery_mode="prescriptive" (analytics_presence_schemas.py:137-140, DEFAULT_DISCOVERY_MODE="prescriptive" core/constants/discovery.py:4), enrich_scroll_scenario_prescriptive overwrites that status with _compare_aep's result (comparator.py:825), and _compare_aep's activity gate at comparator.py:752-770 only counts pushes with linkClicks evidence — has_web_interaction_link_click (util/aep_xdm_utils.py:101-102) positively EXCLUDES pushes whose eventType is web.webinteraction.scroll. Re-executed the comparator against the exact payload shape this project's own heal rule deploys (eventType web.webinteraction.scroll + webInteraction.linkClicks + name): result FAIL/missing_tracking ("No AEP /interact or /ee XDM payloads captured"), same for a scroll payload without linkClicks; only an accidental batched genuine link-click alongside the scroll event passes. So in the default configuration a correctly-tracking scroll site is verdicted FAIL with a misleading gap code; only discovery_mode=off or inventory_only (prescriptive override requires mode == "prescriptive", platform_utils.py prescriptive_probe_context) yields the working (but coarse) legacy verdict.

**Detection signal (what the current code looks for):**

Legacy path (discovery_mode=off or inventory_only): PASS iff >=1 request during the scripted scroll sequence (window.scrollTo to 25/50/75/90/100% of scrollHeight, 2s apart, after a 3s post-consent buffer) matches the host-agnostic Edge regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect) (util/aep_xdm_utils.py:21-30 via _is_websdk_scroll_url, with legacy fallback: URL contains interact|collect|edge AND adobe.com|adobedc.net|adobedtm.com|experiencecloud.adobe.com), OR any classic AA /b/ss/ beacon — no XDM eventType assertion at all. Row downgraded to WARN when Edge hits exist but 25/50/75/100 milestones are not all inferable from the POST JSON via key ladder prop71/eVar171 -> eVar27 -> scrollDepthPercentage|scrollPercentage|percentScrolled|scroll_percent (scroll_engine.py:332-357, milestones 227-260; WARN policy aep.py:2682-2691; engine-FAIL also becomes WARN, so the row is never FAIL on this path). Prescriptive path (DEFAULT): contract from the aep_websdk 'scroll' blueprint = XDM eventType 'web.webinteraction.scroll' + required field web.webInteraction.name (blueprint defaults.py:566-581, core/contract/generator.py:102-134); comparator first requires a linkClicks-evidence push (web.webinteraction.linkClicks eventType or a webInteraction.linkClicks object under a non-subtype eventType) before it even checks the scroll eventType — structurally contradictory for scroll payloads.

**Detector / probe code:**
  - `backend/core/interaction/scroll_engine.py:1126-1273` — run_scroll_depth_analysis: request listener (AA /b/ss/, WebSDK /ee, GA4), cookie consent, 3s buffer, then scripted scroll; events after page_loaded become scroll_events
  - `backend/core/interaction/scroll_engine.py:895-904` — _perform_scroll_sequence: smooth window.scrollTo at 25/50/75/90/100% of scrollHeight with 2s pauses
  - `backend/core/interaction/scroll_engine.py:988-1123` — _build_analysis_result: aep_websdk verdict PASS iff websdk_scroll>0 or adobe /b/ss/>0 (1091-1093), milestone metadata
  - `backend/core/audit/engines/aep.py:2021-2056` — _run_scroll_depth_analysis stage wrapper (audit_mode=aep_websdk); vertical runs only when unscoped or 'scroll' in scope (2037-2042)
  - `backend/core/audit/engines/aep.py:2654-2714` — aep_scroll_depth scenario assembly: PASS/WARN policy 2682-2691, prescriptive enrichment override 2701-2714
  - `backend/core/audit/interaction_scope.py:411-426` — scroll_depth_enabled gate (GATE_SCROLL_DEPTH='scroll_depth' line 13); stage wired in core/audit/pipeline/presets.py:118-123,150-159

**AEP evidence path:**
  - `backend/util/aep_xdm_utils.py:21-30` — Canonical Edge URL regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect), host-agnostic (first-party CNAME edges count)
  - `backend/core/interaction/scroll_engine.py:21-34` — _is_websdk_scroll_url: structured Edge path match first (via core/platform/aep_websdk/xdm_utils re-export of util.aep_xdm_utils), Adobe-host substring fallback
  - `backend/core/interaction/scroll_engine.py:1171-1186` — WEBSDK-typed scroll_events captured during the scroll window with per-request percent extraction
  - `backend/core/interaction/scroll_engine.py:318-399` — _extract_websdk_scroll_percent_from_request: deep-scan POST JSON for prop71/eVar171 -> eVar27 -> scrollDepthPercentage/scrollPercentage/percentScrolled/scroll_percent; buckets 25/50/75/100
  - `backend/core/audit/engines/aep.py:2682-2691` — WARN when WebSDK hits exist but not all 25/50/75/100 milestones visible in payloads
  - `backend/core/interaction/probes/prescriptive_probe.py:458-509` — enrich_scroll_scenario_prescriptive: feeds all scroll_events (url+post_data) to the AEP blueprint comparator and stamps interaction_filter_key='scroll'
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: synthetic XDM pushes from /ee bodies (aep_events_from_beacon), eventType match + required web.webInteraction.name check — but gated on linkClicks evidence (752-770)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:140-149` — aep_scroll_depth recipe: eventType web.webinteraction.scroll, xdm_path web.webInteraction.linkClicks, type 'other', name 'Scroll depth', trigger 'scroll'
  - `backend/core/heal/aep/plan.py:273` — filter key 'scroll' -> recipe aep_scroll_depth in _AEP_FILTER_KEY_RECIPE
  - `backend/core/platform/aep_websdk/rules.py:223, 308-310` — trigger 'scroll' maps to Core enters-viewport delegate with 'footer, .footer, [data-scroll-sentinel]' selector, firstEntry frequency
  - `backend/core/contract/blueprint/defaults.py:566-581` — aep_websdk blueprint for key 'scroll' (event_type web.webinteraction.scroll, required field name)

**Gaps:**
- DEFECT (default mode): _compare_aep gates on link_click_pushes before checking the expected eventType (comparator.py:752-770), and has_web_interaction_link_click skips any push whose eventType is a non-linkClicks web.webinteraction subtype (util/aep_xdm_utils.py:101-102) — so a canonical scroll payload (including the project's own healed-rule shape) always verdicts FAIL/missing_tracking; the gate should accept pushes matching the contract's own eventType
- Legacy verdict has no scroll-specific assertion: ANY Edge /ee interact|collect request during the scroll window passes (e.g. a late-batched page-view), scroll_engine.py:1091-1093; percent extraction only demotes to WARN, never validates that the hit was a scroll event
- Registry mismatch: scenario_filter_key mappings exist for 'aep_scroll_depth_tracking'/'scroll_depth_tracking' (audit_interaction_registry.json:707-716) but the emitted id is 'aep_scroll_depth' (aep.py:2694), no prefix mapping catches it (only 'form_tracking_' exists) and it is not in AEP_BASELINE_SCENARIO_IDS; with prescriptive OFF in a scoped audit the row resolves no filter key and is dropped by filter_out_of_scope_interaction_scenarios (interaction_scope.py:767-780) — only the prescriptive enrich stamps 'scroll' (prescriptive_probe.py:507)
- Legacy path can never emit FAIL on the aep_scroll_depth row (engine FAIL is mapped to WARN at aep.py:2689-2691), diluting severity for sites with zero scroll tracking
- The /ee classifier has a scroll_tracking bucket (aep.py:284-285) but no aep_scroll_tracking_classified scenario row is emitted — a deliberate omission (log message at aep.py:2455-2458 lists it among rows intentionally not generated), so passively-observed scroll events on page load are not surfaced

**Verifier notes:** Status BROKEN stands — independently re-executed the comparator in the repo venv: healed-rule shape (web.webinteraction.scroll + webInteraction.linkClicks + name) -> FAIL/missing_tracking; plain scroll payload -> FAIL/missing_tracking; scroll batched with a genuine web.webinteraction.linkClicks event -> PASS. Exactly as claimed. Non-material corrections: (1) 'only discovery_mode=off yields the legacy verdict' was incomplete — inventory_only also bypasses the prescriptive override (prescriptive_probe_context requires mode=='prescriptive', core/interaction/discovery/platform_utils.py); (2) 'generator.py:102-134' clarified to backend/core/contract/generator.py (backend/core/contract/blueprint/generator.py does not exist; lines 102-134 = _required_field_paths + generate_contract_from_blueprint, verified); (3) presets path clarified to core/audit/pipeline/presets.py (line numbers 118-123/150-159 verified correct there); (4) blueprint scroll row is 566-581; (5) registry-mismatch gap tightened with verified registry line numbers, and the scroll_tracking-bucket gap now records that the omission is deliberate per the aep.py:2455-2458 log. scroll_engine's _is_websdk_scroll_url imports is_aep_tracking_url via core/platform/aep_websdk/xdm_utils.py, which is a star re-export of util.aep_xdm_utils — the util citation is substantively correct.

### Scroll Interactions → Horizontal scroll

**Status: ⬜ NOT IMPLEMENTED** · registry key `horizontal_scroll` · verification: CONFIRMED

The subtype probe is pure DOM behavior: it finds up to 3 elements with computed overflowX auto|scroll and scrollWidth > clientWidth+8, nudges scrollLeft by 200px, and verdicts PASS if any element actually moved (scroll_subtype_probes.py:50-78). No request listener, no capture_tracking_during, no Edge URL or XDM check anywhere in the path — the row is appended to scenario_results untouched by any beacon or prescriptive logic (aep.py:845-847), and the vertical engine's request listener is already detached (scroll_engine.py:1268-1273 finally block) before the subtype audits run. An alloy site that fires perfect scroll XDM and one that fires nothing get identical verdicts; there is no AEP detection for this key.

**Detection signal (what the current code looks for):**

DOM-only heuristic, no network signal consulted: candidates = elements where getComputedStyle(el).overflowX (or overflow) is 'auto'|'scroll' AND el.scrollWidth > el.clientWidth+8 (first 3); action = el.scrollLeft += 200; PASS iff scrollLeft changed on >=1 candidate, WARN if candidates exist but none moved, FAIL if zero candidates. No /ee, /interact, /collect, or XDM eventType is examined for this row.

**Detector / probe code:**
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:50-78` — _audit_horizontal_scroll: overflow-x container discovery + 200px scrollLeft nudge, PASS/WARN/FAIL on DOM movement (status line 71)
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:30-47` — _build_scenario: emits scenario_id horizontal_scroll_tracking with interaction_filter_key pre-stamped (line 45)
  - `backend/core/audit/engines/aep.py:2043-2052` — subtype dispatch inside the scroll_depth stage: runs for in-scope subtype keys (all 5 when unscoped)
  - `backend/core/audit/engines/aep.py:845-847` — subtype rows appended to scenario_results with no beacon/prescriptive processing

**AEP evidence path:**
  - (none)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:274` — 'horizontal_scroll' -> aep_scroll_depth recipe in _AEP_FILTER_KEY_RECIPE (generic scroll heal, not subtype-specific)
  - `backend/core/heal/aep/plan.py:240, 299-339` — keyword ('scroll',) routes scenario id horizontal_scroll_tracking to aep_scroll_depth; stamp_heal_supported (324-339) marks the row healable
  - `backend/core/contract/blueprint/catalog.py:26-32, 244-264` — AEP blueprint row exists for this key (eventType web.webinteraction.scroll) but nothing consumes it at audit time for this row

**Gaps:**
- No AEP evidence capture: the scrollLeft nudge is not wrapped in capture_tracking_during / a request listener, so tracking fired by the horizontal scroll is never observed
- Row is titled 'Horizontal Scroll Tracking' and its PASS/WARN/FAIL enters the weighted score (Scroll category 1.1x, aep.py:3134-3152) although PASS only means the DOM pattern scrolled — misleading as a tracking verdict
- Site-absent pattern yields FAIL (zero candidates -> FAIL, line 71) instead of the score-neutral INFO used elsewhere for interactions not present on the page
- The existing AEP blueprint for this key (catalog.py:244-264) is unused for detection — wiring the comparator over beacons captured during the nudge would give a real per-subtype verdict (blocked today by the same _compare_aep linkClicks gate as vertical scroll)

### Scroll Interactions → Infinite scroll

**Status: ⬜ NOT IMPLEMENTED** · registry key `infinite_scroll` · verification: CONFIRMED

Pure DOM-growth heuristic: scroll to bottom, wait 2s, scroll one viewport further, wait 2s, PASS iff document.body.scrollHeight grew by more than 50px, otherwise WARN (scroll_subtype_probes.py:81-96). It never captures a network request or inspects XDM, and the row bypasses all beacon/prescriptive processing (aep.py:845-847). Whether AEP fired events during the content load plays no part in the verdict — no AEP detection path exists for this key.

**Detection signal (what the current code looks for):**

DOM-only heuristic, no network signal consulted: before = document.body.scrollHeight; window.scrollTo(0, scrollHeight); sleep 2s; window.scrollBy(0, innerHeight); sleep 2s; PASS iff after > before+50, else WARN (never FAIL on the verdict path; a probe exception yields a synthetic FAIL row, scroll_subtype_probes.py:223-232). No /ee, /interact, /collect, or XDM eventType is examined for this row.

**Detector / probe code:**
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:81-96` — _audit_infinite_scroll: bottom-scroll + height-growth (>50px) check, PASS/WARN
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:30-47` — _build_scenario: scenario_id infinite_scroll_tracking, interaction_filter_key pre-stamped (line 45)
  - `backend/core/audit/engines/aep.py:2043-2052` — dispatched inside the scroll_depth stage for in-scope subtype keys
  - `backend/core/audit/engines/aep.py:845-847` — appended to scenario_results with no beacon or prescriptive processing

**AEP evidence path:**
  - (none)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:275` — 'infinite_scroll' -> aep_scroll_depth recipe (generic scroll heal); seam test tests/test_aep_resolver_seam.py:75 confirms the bridge
  - `backend/core/heal/aep/plan.py:240, 299-339` — keyword ('scroll',) routes infinite_scroll_tracking to aep_scroll_depth; stamp_heal_supported (324-339) stamps heal_supported True
  - `backend/core/contract/blueprint/catalog.py:26-32, 244-264` — AEP blueprint row exists (eventType web.webinteraction.scroll) but is not consumed at audit time

**Gaps:**
- No AEP evidence capture: content-load events (page-view batches, scroll XDM) fired while the feed grows are never observed for this row's verdict
- WARN floor — the verdict logic can never emit FAIL (only a probe exception produces a FAIL row), and PASS cannot distinguish an infinite feed from lazy-loaded images or any late layout growth (>50px is trivially met on many pages)
- PASS/WARN feeds the weighted score as 'Tracking' although no tracking is asserted
- The AEP blueprint for this key is unused for detection; no per-subtype XDM assertion exists even after heal (the healed rule is one generic enters-viewport scroll rule, plan.py:140-149)

### Scroll Interactions → Sticky scroll

**Status: ⬜ NOT IMPLEMENTED** · registry key `sticky_scroll` · verification: CONFIRMED

The probe selects up to 2 elements matching header, nav, [class*="sticky"], [class*="fixed"], records their bounding rects before and after a 600px scroll — then IGNORES the rects and verdicts PASS solely on candidate count>0 (scroll_subtype_probes.py:99-124: status='PASS' if count else 'WARN', line 117). No network request or XDM is ever inspected, and the row bypasses all beacon/prescriptive processing (aep.py:845-847). This is not AEP detection, and it is barely even sticky-behavior detection: nearly every page has a header or nav, so the row is effectively always PASS.

**Detection signal (what the current code looks for):**

DOM-only heuristic, no network signal consulted: candidates = first 2 of document.querySelectorAll('header, nav, [class*="sticky"], [class*="fixed"]'); getBoundingClientRect before/after window.scrollBy(0,600)+400ms is COLLECTED BUT UNUSED; PASS iff candidate count>0, WARN otherwise (never FAIL on the verdict path; a probe exception yields a synthetic FAIL row, scroll_subtype_probes.py:223-232). No /ee, /interact, /collect, or XDM eventType is examined for this row.

**Detector / probe code:**
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:99-124` — _audit_sticky_scroll: header/nav/sticky/fixed selector census; PASS on count>0 (line 117), before/after rects captured but not evaluated
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:30-47` — _build_scenario: scenario_id sticky_scroll_tracking, interaction_filter_key pre-stamped (line 45)
  - `backend/core/audit/engines/aep.py:2043-2052` — dispatched inside the scroll_depth stage for in-scope subtype keys
  - `backend/core/audit/engines/aep.py:845-847` — appended to scenario_results with no beacon or prescriptive processing

**AEP evidence path:**
  - (none)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:276` — 'sticky_scroll' -> aep_scroll_depth recipe (generic scroll heal)
  - `backend/core/heal/aep/plan.py:240, 299-339` — keyword ('scroll',) routes sticky_scroll_tracking to aep_scroll_depth; stamp_heal_supported (324-339) stamps heal_supported True
  - `backend/core/contract/blueprint/catalog.py:26-32, 244-264` — AEP blueprint row exists (eventType web.webinteraction.scroll) but is not consumed at audit time

**Gaps:**
- No AEP evidence capture at all for this row
- Verdict defect within the DOM check itself: the before/after getBoundingClientRect samples are computed and discarded — PASS requires only that a header/nav-like element EXISTS, so the row is a near-constant PASS that inflates the Scroll category score with zero tracking (or even stickiness) evidence
- Never FAILs on the verdict path (only PASS/WARN; a probe exception is the sole FAIL source), so a site with sticky UI and no tracking still shows green
- AEP blueprint for the key unused; sticky-region visibility events (e.g. sendEvent on sticky-nav engagement) are neither simulated nor asserted

### Scroll Interactions → Scroll reveal animation

**Status: ⬜ NOT IMPLEMENTED** · registry key `scroll_reveal_animation` · verification: CONFIRMED

The probe scrolls up to 3 candidates ([data-aos], class*=reveal|fade-in|scroll-reveal) into view and verdicts PASS if any element's className gains show|visible|in-view|aos-animate within 300ms (scroll_subtype_probes.py:127-150). That is animation-library behavior detection, not tracking detection: no request listener, no Edge URL or XDM eventType is consulted, and the emitted row bypasses all beacon/prescriptive processing (aep.py:845-847). There is no AEP-specific detection path for this key.

**Detection signal (what the current code looks for):**

DOM-only heuristic, no network signal consulted: candidates = first 3 of document.querySelectorAll('[data-aos], [class*="reveal"], [class*="fade-in"], [class*="scroll-reveal"]'); each scrollIntoView({block:'center'}) + 300ms; PASS iff /show|visible|in-view|aos-animate/i matches the element's className afterwards; WARN if candidates exist but none revealed; FAIL if zero candidates. No /ee, /interact, /collect, or XDM eventType is examined for this row.

**Detector / probe code:**
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:127-150` — _audit_scroll_reveal: reveal-candidate scrollIntoView + className regex check, PASS/WARN/FAIL (status line 143)
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:30-47` — _build_scenario: scenario_id scroll_reveal_animation_tracking, interaction_filter_key pre-stamped (line 45)
  - `backend/core/audit/engines/aep.py:2043-2052` — dispatched inside the scroll_depth stage for in-scope subtype keys
  - `backend/core/audit/engines/aep.py:845-847` — appended to scenario_results with no beacon or prescriptive processing

**AEP evidence path:**
  - (none)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:277` — 'scroll_reveal_animation' -> aep_scroll_depth recipe (generic scroll heal)
  - `backend/core/heal/aep/plan.py:240, 299-339` — keyword ('scroll',) routes scroll_reveal_animation_tracking to aep_scroll_depth; stamp_heal_supported (324-339) stamps heal_supported True
  - `backend/core/contract/blueprint/catalog.py:26-32, 244-264` — AEP blueprint row exists (eventType web.webinteraction.scroll) but is not consumed at audit time

**Gaps:**
- No AEP evidence capture: reveal-into-view is exactly the enters-viewport moment the heal rule fires on, yet the probe never listens for the resulting /ee beacon
- Site-absent pattern yields FAIL (zero candidates -> FAIL, line 143) instead of score-neutral INFO
- Class-name heuristic misses IntersectionObserver-driven reveals that animate via inline styles/opacity rather than class toggles (false WARN), and misses reveal libraries with other class conventions
- PASS is a DOM-animation verdict presented as 'Tracking' and scored in the Scroll category (aep.py:3134-3152)

### Scroll Interactions → Parallax scroll

**Status: ⬜ NOT IMPLEMENTED** · registry key `parallax_scroll` · verification: CONFIRMED

The probe compares getComputedStyle(el).transform before/after a 300px scroll on up to 2 [class*="parallax"]/[data-parallax] candidates and PASSes if the transform string changed (scroll_subtype_probes.py:153-177). It is a visual-effect behavior check with zero network/XDM inspection; the row is appended without any beacon or prescriptive processing (aep.py:845-847). No AEP-specific detection path exists for this key.

**Detection signal (what the current code looks for):**

DOM-only heuristic, no network signal consulted: candidates = first 2 of document.querySelectorAll('[class*="parallax"], [data-parallax]'); per candidate: transform_before = getComputedStyle(el).transform, window.scrollBy(0,300), 200ms wait, transform_after; PASS iff any transform string changed; WARN if candidates exist but none changed; FAIL if zero candidates. No /ee, /interact, /collect, or XDM eventType is examined for this row.

**Detector / probe code:**
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:153-177` — _audit_parallax_scroll: transform-delta check across a 300px scroll on parallax-classed candidates, PASS/WARN/FAIL (status line 170)
  - `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:30-47` — _build_scenario: scenario_id parallax_scroll_tracking, interaction_filter_key pre-stamped (line 45)
  - `backend/core/audit/engines/aep.py:2043-2052` — dispatched inside the scroll_depth stage for in-scope subtype keys
  - `backend/core/audit/engines/aep.py:845-847` — appended to scenario_results with no beacon or prescriptive processing

**AEP evidence path:**
  - (none)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:278` — 'parallax_scroll' -> aep_scroll_depth recipe (generic scroll heal)
  - `backend/core/heal/aep/plan.py:240, 299-339` — keyword ('scroll',) routes parallax_scroll_tracking to aep_scroll_depth; stamp_heal_supported (324-339) stamps heal_supported True
  - `backend/core/contract/blueprint/catalog.py:26-32, 244-264` — AEP blueprint row exists (eventType web.webinteraction.scroll) but is not consumed at audit time

**Gaps:**
- No AEP evidence capture during the parallax scroll — tracking fired (or not fired) while the effect animates is invisible to the verdict
- Site-absent pattern yields FAIL (zero candidates -> FAIL, line 170) instead of score-neutral INFO
- Selector heuristic only finds class/data-attribute-named parallax; CSS background-attachment:fixed or transform-on-scroll via JS without 'parallax' naming is missed entirely (false FAIL)
- Subtype not distinguishable in AEP evidence even post-heal: all six scroll keys fan into the single generic aep_scroll_depth enters-viewport rule (plan.py:140-149, 273-278)

---

## Input Interactions

1 WORKING · 1 PARTIAL · 6 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Text input | ❌ BROKEN | CONFIRMED | The probe genuinely finds text controls, clicks/fills/Tabs them, and captures AEP Edge beacons (input_probe.py:175-182 via evaluate_probe_interaction). |
| Search input | 🟡 PARTIAL | CONFIRMED | A genuine AEP-specific path exists and works: the probe types 'test'+Enter and counts search-shaped /ee POST payloads (eventType contains 'search', xdm.siteSearch, or se… |
| Form | ✅ WORKING | CONFIRMED | Form-start is actively simulated per visible form (focus/input/change/blur, form_engine.py:188-214) inside a capture window whose AEP hits are identified by URL (/collec… |
| Checkbox selection | ❌ BROKEN | CONFIRMED | Same shared path and same defect as Text input: the probe clicks real checkboxes (input_probe.py:38, 184-189) and captures AEP Edge beacons, but the default prescriptive… |
| Radio button selection | ❌ BROKEN | CORRECTED | Identical shared defect: the probe clicks unchecked radios (input_probe.py:39, 191-198) and captures Edge beacons, but the default prescriptive verdict uses the shared A… |
| Date picker | ❌ BROKEN | CONFIRMED | Shared defect again: the probe fills native date/datetime-local inputs with '2026-01-01' or clicks widget-based pickers (input_probe.py:40, 200-209) and captures Edge be… |
| File upload | ❌ BROKEN | CORRECTED | Shared defect: the probe attaches a real temp file via set_input_files (input_probe.py:41, 211-225) and captures Edge beacons, but the default prescriptive verdict uses… |
| OTP input | ❌ BROKEN | CONFIRMED | Shared defect: the probe clicks and fills '1' into OTP-shaped inputs (input_probe.py:42-45, 227-233) and captures Edge beacons, but the default prescriptive verdict uses… |

### Input Interactions → Text input

**Status: ❌ BROKEN** · registry key `text_input` · verification: CONFIRMED

The probe genuinely finds text controls, clicks/fills/Tabs them, and captures AEP Edge beacons (input_probe.py:175-182 via evaluate_probe_interaction). But in the DEFAULT discovery mode ('prescriptive', core/constants/discovery.py:4; API default models/analytics_presence_schemas.py:137-140) a seeded AEP blueprint exists for this key (catalog.py:73 + 265-285, eventType web.webinteraction.formStart, seeded into the blueprint registry via defaults.py:245-247), so the verdict goes through _compare_aep (comparator.py:742-813), whose activity gate only counts pushes with link-click evidence (comparator.py:752-770) — and has_web_interaction_link_click positively SKIPS any push whose eventType is another web.webinteraction subtype, including the expected formStart (util/aep_xdm_utils.py:101-102). A site firing the exact expected contract event therefore still returns FAIL/missing_tracking with the false message 'No AEP /interact or /ee XDM payloads captured after interaction' (comparator.py:767). The working interaction_count path (prescriptive_probe.py:229-253) only runs in non-prescriptive modes ('off'/'inventory_only'), neither of which is the default.

**Detection signal (what the current code looks for):**

Capture window: Playwright request+response listeners plus the in-page sendBeacon hook, filtered by the Edge URL regex /ee/(segment/)*v\d+/(interact|collect) (host-agnostic; util/aep_xdm_utils.py:21-30). DEFAULT prescriptive verdict: expects events[].xdm.eventType == 'web.webinteraction.formStart' (lowercased exact match, comparator.py:251-257) plus required XDM field web.webInteraction.name — but is gated on >=1 captured push carrying link-click XDM (eventType web.webinteraction.linkClicks or a webInteraction.linkClicks object), which the expected formStart event can never satisfy. Legacy (discovery_mode 'off'/'inventory_only') verdict: PASS iff >=1 beacon whose XDM eventType is non-empty, non-page-view (all spellings) and non-decisioning, with no all-HTTP>=400 Edge receipts (AEP_HEAL_EDGE_VALIDATION default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:33-37, 175-182, 236-245` — text_input selector (input[type=text]/untyped/textarea, searchbox excluded) and click+fill('test')+Tab interaction
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147, 156-319` — per-control probe via evaluate_probe_interaction; visibility filter, max 2 controls/subtype, scenario_id text_input_tracking
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind gate_enabled(GATE_INPUT_PROBE) inside run_interaction_probes
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine wrapper (interaction_probes stage, core/audit/pipeline/presets.py:124-129) passing audit_type=aep_websdk + discovery_mode
  - `backend/core/audit/interaction_scope.py:22, 51-65, 455-477` — GATE_INPUT_PROBE constant and interaction_probes_enabled scope gate

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during — network + sendBeacon-hook beacon capture with per-URL best Edge receipt status
  - `backend/util/aep_xdm_utils.py:21-30` — canonical /ee/…/vN/(interact|collect) URL predicate used as the capture filter (beacon_capture.py:19-25)
  - `backend/core/contract/blueprint/catalog.py:73, 265-285` — seeded AEP contract for text_input: eventType web.webinteraction.formStart, required web.webInteraction.name
  - `backend/core/contract/comparator.py:742-813` — _compare_aep — XDM pushes synthesized from /ee POST bodies (380-394) matched against the contract eventType/fields
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive path: generate_contract → capture → compare; legacy interaction_count path at 229-253
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 228-270` — legacy-path positive identification: non-page-view XDM eventType required; rejected Edge receipts (HTTP>=400) disqualify

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:235-252, 259-289, 299-316` — NO deployable recipe: 'text_input' absent from _AEP_FILTER_KEY_RECIPE and 'text_input_tracking' matches no keyword → resolve_aep_recipe returns None, row stamped heal_supported=False (324-339)
  - `backend/core/contract/blueprint/catalog.py:73, 339` — blueprint contract row exists (detection contract only, not a heal recipe)

**Gaps:**
- comparator.py:752-770 + aep_xdm_utils.py:101-102: _compare_aep's activity gate requires linkClicks evidence, which the expected web.webinteraction.formStart event is explicitly excluded from — correctly-tracked inputs FAIL as missing_tracking in the default prescriptive mode
- all six input subtypes share one identical AEP contract (formStart + web.webInteraction.name) — no subtype-specific eventType/field assertion, so subtypes are not distinguishable in the expected XDM
- MAX_PROBES_PER_SUBTYPE=2 (input_probe.py:20) — only the first 2 visible controls are exercised
- no AEP heal recipe for this key (plan.py)

### Input Interactions → Search input

**Status: 🟡 PARTIAL** · registry key `search` · verification: CONFIRMED

A genuine AEP-specific path exists and works: the probe types 'test'+Enter and counts search-shaped /ee POST payloads (eventType contains 'search', xdm.siteSearch, or search-shaped webInteraction name/URL; HTTP>=400 skipped) — internal_search_probe.py:306-312/196-256 — and the lenient classified row aep_internal_search_classified (aep.py:2606-2622, fed by the detection-phase search nudge aep.py:1623-1632 and the /ee classifier aep.py:201-217/266-267) maps to 'search' via the registry (audit_interaction_registry.json:722-727) and PASSes when any search-shaped event fires. However, in the DEFAULT prescriptive mode the probe row's verdict is overwritten by evaluate_probe_interaction → _compare_aep against the blueprint eventType 'search' + siteSearch.term (defaults.py:550-565): the linkClicks-only activity gate (comparator.py:752-770, aep_xdm_utils.py:85-110) can never see a siteSearch-shaped or web.webinteraction.internalSearch event as activity, so sites tracking search correctly (including sites healed by this codebase's own recipe, plan.py:130-139) FAIL that row; the search action also runs twice (internal_search_probe.py:312 then 339). Working classified path + defective primary probe verdict = PARTIAL.

**Detection signal (what the current code looks for):**

Probe action: fill 'test' + Enter into the first matching control (input[type=search], placeholder/name/id/aria-label/title *=search, name=q|query; internal_search_probe.py:17-32). AEP-specific count: outbound POST bodies on /ee/(segment/)*v\d+/(interact|collect) whose events[].xdm has eventType containing 'search', OR xdm.siteSearch present, OR webInteraction.name/URL containing 'search'/'q='/'query=' (internal_search_probe.py:159-181); responses with HTTP>=400 skipped when AEP_HEAL_EDGE_VALIDATION is on (239). Classified row: the same search-shape test applied by _classify_ee_event to every /ee event captured during detection, including the detection-phase search nudge. DEFAULT prescriptive verdict instead compares against blueprint eventType == 'search' + required XDM path siteSearch.term, gated on link-click XDM evidence.

**Detector / probe code:**
  - `backend/core/interaction/probes/internal_search_probe.py:259-380` — run_internal_search_probe — aep_websdk branch at 306-312; prescriptive re-run via evaluate_probe_interaction at 334-355; scenario_id internal_search_tracking
  - `backend/core/interaction/probes/internal_search_probe.py:17-32, 66-122` — search selectors + try_internal_search (fill 'test', Enter, 2s wait)
  - `backend/core/audit/engines/aep.py:2138-2160` — AEP engine wrapper for the internal_search pipeline stage (core/audit/pipeline/presets.py:130-134, gate internal_search_enabled interaction_scope.py:429-444)
  - `backend/core/audit/engines/aep.py:1623-1648` — detection-phase search nudge (try_internal_search) + page restore if the nudge navigated
  - `backend/core/audit/engines/aep.py:2606-2622` — aep_internal_search_classified row from ee_classification_counts (INFO when absent, PASS when present)

**AEP evidence path:**
  - `backend/core/interaction/probes/internal_search_probe.py:159-189` — aep_payload_looks_like_search — eventType contains 'search' / xdm.siteSearch / search-shaped webInteraction name-URL
  - `backend/core/interaction/probes/internal_search_probe.py:196-256` — count_aep_search_hits_during — response listener reading the OUTBOUND request body on is_aep_tracking_url matches, Edge-rejected (>=400) hits excluded
  - `backend/util/aep_xdm_utils.py:21-30` — strict Edge URL regex (imported at internal_search_probe.py:10 via the core.platform.aep_websdk.xdm_utils re-export)
  - `backend/core/audit/engines/aep.py:201-217, 266-267, 1296-1406` — _looks_like_internal_search + _classify_ee_event bucket 'internal_search' filled by the detection network handler into ee_classification_counts
  - `backend/core/contract/blueprint/defaults.py:550-565` — AEP 'search' blueprint (eventType 'search', root siteSearch, required term) used by the default prescriptive verdict
  - `backend/core/contract/comparator.py:742-813` — _compare_aep applied to the prescriptive probe row (activity gate at 752-770)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:130-139` — aep_internal_search_classified recipe — sendEvent eventType web.webinteraction.internalSearch riding linkClicks, trigger submit
  - `backend/core/heal/aep/plan.py:239, 279` — routes: keyword ('search',) and filter key 'search' → aep_internal_search_classified

**Gaps:**
- default prescriptive verdict on internal_search_tracking is defective: _compare_aep's linkClicks-only activity gate (comparator.py:752-770) plus exact eventType 'search' match can FAIL sites whose search fires siteSearch XDM or the codebase's own healed web.webinteraction.internalSearch shape (plan.py:124-139 admits the siteSearch.term blueprint shape is non-standard)
- in prescriptive mode the search is performed twice (internal_search_probe.py:312 and 339) — duplicate beacons and the second attempt runs on a possibly-navigated results page
- classified-row PASS is page-lifetime, not attempt-scoped: any search-shaped /ee event during detection (incl. the nudge) counts, so probe row and classified row can contradict each other
- blueprint expected shape (eventType 'search' + siteSearch.term) disagrees with the heal recipe's deployed shape (web.webinteraction.internalSearch + linkClicks) — a healed site cannot PASS the prescriptive row

### Input Interactions → Form

**Status: ✅ WORKING** · registry key `form` · verification: CONFIRMED

Form-start is actively simulated per visible form (focus/input/change/blur, form_engine.py:188-214) inside a capture window whose AEP hits are identified by URL (/collect|/interact|/ee/) and XDM eventType keyword classification (form_engine.py:99-133); the AEP engine consumes only platform=='AEP' formStart hits per form (aep.py:2790-2800) and emits an aggregate row plus per-form start/submit/field-error/view/abandon rows all pre-stamped interaction_filter_key 'form' (aep.py:2851-3100), backed by the /ee classifier's form-phase buckets (aep.py:269-282). The aep_form_submit_classified row (aep.py:2629-2637) adds a page-level submit check. The prescriptive comparator is NOT in this key's verdict path for AEP (form_scenarios from the engine are not appended for AEP audits — aep.py:834), so the defective _compare_aep gate does not affect it. No breaking defect found; phases beyond start are passive presence checks by design.

**Detection signal (what the current code looks for):**

AEP platform tag: request URL contains /collect, /interact or /ee/ (form_engine.py:101 — looser than the canonical regex). Event classification: events[].xdm.eventType keyword match — formstart/form_start/formbegin/forminteract(ion) → formStart; formsubmit/formcomplete → formSubmit; fielderror/validationerror/formvalidation → fieldError (form_engine.py:106-133). Per-form START verdict: the simulated interaction must yield >=1 platform=='AEP' formStart beacon within the 7s window (WINDOW_SECS form_engine.py:15); >1 → WARN duplicate. SUBMIT/ERROR/VIEW/ABANDON verdicts: page-level counts of _classify_ee_event buckets form_submit/form_error/form_view/form_abandon (eventType contains 'form' + phase word, aep.py:269-282) captured on strict is_aep_tracking_url requests during detection. All FAIL rows additionally require has_alloy_library to distinguish 'no SDK' from 'untracked'.

**Detector / probe code:**
  - `backend/core/interaction/form_engine.py:404-695` — run_form_tracking_analysis — request capture, visible-form enumeration, per-form formStart simulation loop (586-680)
  - `backend/core/interaction/form_engine.py:188-214, 255-302` — _simulate_start (focus/input/change/blur + synthetic formstart events) and _trigger_adobe_events fallback
  - `backend/core/audit/engines/aep.py:1924-1954, 1956-2019` — engine wrapper (form_tracking stage, core/audit/pipeline/presets.py:112-117, gate form_tracking_enabled interaction_scope.py:393-408) + per-form durable selector capture
  - `backend/core/audit/engines/aep.py:2782-2863` — aggregate aep_form_start_tracking row (INFO when per-form rows exist)
  - `backend/core/audit/engines/aep.py:2865-3100` — per-form aep_form_start_N / aep_form_submit_N / aep_form_field_error_N / aep_form_view_N / aep_form_abandon_N rows, key 'form' + element selector
  - `backend/core/audit/engines/aep.py:2629-2637` — aep_form_submit_classified row (INFO when absent), pre-stamped 'form'

**AEP evidence path:**
  - `backend/core/interaction/form_engine.py:99-104` — _platform: /collect|/interact|/ee/ URL substrings → 'AEP'
  - `backend/core/interaction/form_engine.py:106-133` — _classify_aep_event: XDM events[].xdm.eventType keyword → formStart/formSubmit/fieldError
  - `backend/core/audit/engines/aep.py:2790-2800` — per-form attribution: scenario_results filtered to phase=='formStart' AND platform=='AEP'
  - `backend/core/audit/engines/aep.py:269-282, 1296-1406` — _classify_ee_event form-phase buckets (start/error/view/abandon/submit) filled from strict is_aep_tracking_url POSTs during detection
  - `backend/core/audit/engines/aep.py:2874-2877` — ee_counts form_submit/form_error/form_view/form_abandon drive the passive per-form phase rows

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:50-123` — full form family: aep_form_submit_classified, aep_form_start_tracking, aep_form_field_error_tracking (validity-doorman condition), aep_form_load_tracking, aep_form_abandon_tracking
  - `backend/core/heal/aep/plan.py:242-249, 285` — routes: phase keywords + filter key 'form' → aep_form_submit_classified; per-form rows heal scoped via element selector (403-426, 441-516)

**Gaps:**
- submit/field-error/view/abandon evidence is page-level and passive — the audit never submits or errors a form, so those per-form FAILs assert 'not observed', not 'exercised and untracked' (documented at aep.py:2865-2873, 2977-2980, 3060-3062)
- form_engine.py:101 platform tag uses loose substrings — a GA4 /g/collect URL is tagged 'AEP' (the XDM eventType requirement usually prevents a false formStart, but the platform label is wrong)
- formStart recognition requires form* keywords in eventType (form_engine.py:115) — custom implementations with non-form eventTypes are missed
- aggregate + classified + per-form rows all map to the single 'form' key, so the wizard cannot separate phases at selection time

### Input Interactions → Checkbox selection

**Status: ❌ BROKEN** · registry key `checkbox_selection` · verification: CONFIRMED

Same shared path and same defect as Text input: the probe clicks real checkboxes (input_probe.py:38, 184-189) and captures AEP Edge beacons, but the default prescriptive verdict runs _compare_aep against the shared formStart contract (catalog.py:74 + 265-285), whose activity gate only accepts link-click XDM (comparator.py:752-770) while has_web_interaction_link_click explicitly skips web.webinteraction.formStart events (util/aep_xdm_utils.py:101-102). A checkbox tracked with the exact expected event still FAILs as missing_tracking. The working legacy interaction_count verdict only applies in non-prescriptive discovery modes (prescriptive_probe.py:229-253), not the default.

**Detection signal (what the current code looks for):**

Same as text_input except the action: click on the first 2 visible input[type='checkbox'] / [role='checkbox'] controls. Beacons filtered by /ee/(segment/)*v\d+/(interact|collect); default prescriptive verdict expects events[].xdm.eventType == 'web.webinteraction.formStart' + web.webInteraction.name, gated on link-click XDM evidence; legacy verdict = >=1 non-page-view, non-decisioning XDM eventType beacon with no all-rejected Edge receipts.

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:38, 184-189, 246-255` — checkbox selector (input[type=checkbox], [role=checkbox]) and click interaction; scenario_id checkbox_selection_tracking
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147` — shared per-control evaluate_probe_interaction path (max 2 controls)
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind GATE_INPUT_PROBE
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine interaction_probes stage wrapper

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — beacon capture (network + sendBeacon + Edge receipts) during the click
  - `backend/util/aep_xdm_utils.py:21-30` — Edge URL predicate
  - `backend/core/contract/blueprint/catalog.py:74, 265-285` — AEP formStart contract for checkbox_selection
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (defective activity gate 752-770)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 248-270` — legacy interaction_count fallback (non-default)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:235-252, 259-289` — NO recipe: no filter-key entry, no keyword match for 'checkbox_selection_tracking' → heal_supported=False (324-339)
  - `backend/core/contract/blueprint/catalog.py:74, 339` — blueprint contract row only (not a deployable heal)

**Gaps:**
- same _compare_aep linkClicks activity-gate defect as text_input (comparator.py:752-770, aep_xdm_utils.py:101-102)
- contract identical to all input subtypes — a formStart from any control passes/fails them interchangeably; nothing checkbox-specific is asserted
- clicking a checkbox that triggers navigation/filter reload is not guarded (no popup/nav restore in the input probe)
- no AEP heal recipe

### Input Interactions → Radio button selection

**Status: ❌ BROKEN** · registry key `radio_button_selection` · verification: CORRECTED

Identical shared defect: the probe clicks unchecked radios (input_probe.py:39, 191-198) and captures Edge beacons, but the default prescriptive verdict uses the shared AEP formStart contract (catalog.py:75) through _compare_aep, whose linkClicks-only activity gate (comparator.py:752-770) excludes the expected formStart eventType (util/aep_xdm_utils.py:101-102) — correctly-tracked radios FAIL as missing_tracking. Additionally this key's heal routing is accidental: scenario id 'radio_button_selection_tracking' contains 'button', so resolve_aep_recipe keyword-matches it to aep_button_click_tracking (plan.py:251) and stamps heal_supported=True with a CLICK recipe — semantically wrong for a selection interaction.

**Detection signal (what the current code looks for):**

Same shared signal as text_input, with the action: click the first 2 visible unchecked input[type='radio'] / [role='radio'] controls (already-checked radios are not clicked). Default prescriptive: expected eventType 'web.webinteraction.formStart' + web.webInteraction.name behind the link-click activity gate; legacy: non-page-view XDM eventType beacon count with Edge-receipt rejection.

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:39, 191-198, 256-265` — radio selector (input[type=radio], [role=radio]) and click-if-unchecked interaction; scenario_id radio_button_selection_tracking
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147` — shared evaluate_probe_interaction path
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind GATE_INPUT_PROBE
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine interaction_probes stage wrapper

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — beacon capture during the click
  - `backend/util/aep_xdm_utils.py:21-30` — Edge URL predicate
  - `backend/core/contract/blueprint/catalog.py:75, 265-285` — AEP formStart contract for radio_button_selection
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (defective activity gate 752-770)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 248-270` — legacy interaction_count fallback (non-default)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:251, 299-316` — ACCIDENTAL route: 'radio_button_selection_tracking' keyword-matches 'button' → aep_button_click_tracking (click rule, wrong trigger for a selection) and heal_supported=True
  - `backend/core/contract/blueprint/catalog.py:75, 339` — blueprint contract row (detection contract)

**Gaps:**
- same _compare_aep linkClicks activity-gate defect (comparator.py:752-770, aep_xdm_utils.py:101-102)
- heal misroute: keyword 'button' in the scenario id maps this selection subtype to the generic click recipe (plan.py:251) — deploying it creates a click-eventType rule, not selection tracking
- contract not radio-specific (shared formStart)
- already-checked radios are NOT skipped from probing — the interact action just declines to click (input_probe.py:194-196), so a pre-checked radio still produces a scenario row whose capture window observed a no-op, i.e. a guaranteed FAIL/missing_tracking row for an interaction that was never performed

**Verifier notes:** Corrected the last gap: the original claimed a page whose only radio is pre-checked 'yields no scenario row'. False — the skip lives inside the interact closure (_radio_interact checks is_checked and skips only the click), while _run_selector_subtype still calls _probe_control/evaluate_probe_interaction for every visible radio (input_probe.py:113-142). So the row IS emitted; because nothing was clicked, no beacon can fire and the row is a guaranteed FAIL — a worse defect (false negative) than the claimed silent absence. All other citations, the shared comparator defect, and the 'button' keyword heal misroute (plan.py:251, order-checked: no earlier keyword tuple matches the scenario id) verified as stated.

### Input Interactions → Date picker

**Status: ❌ BROKEN** · registry key `date_picker` · verification: CONFIRMED

Shared defect again: the probe fills native date/datetime-local inputs with '2026-01-01' or clicks widget-based pickers (input_probe.py:40, 200-209) and captures Edge beacons, but the default prescriptive verdict runs the shared AEP formStart contract (catalog.py:76) through _compare_aep whose linkClicks-only activity gate (comparator.py:752-770; util/aep_xdm_utils.py:101-102) excludes the expected event — correctly-tracked date pickers FAIL as missing_tracking. For non-native pickers only a bare click is issued, so date-SELECTION tracking is never exercised even on the working legacy path.

**Detection signal (what the current code looks for):**

Same shared signal as text_input, with the action: fill('2026-01-01') on input[type='date'|'datetime-local'], else a single click on .datepicker / [class*='datepicker'] elements (first 2 visible). Default prescriptive: expected eventType 'web.webinteraction.formStart' + web.webInteraction.name behind the link-click activity gate; legacy: non-page-view XDM eventType beacon count with Edge-receipt rejection.

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:40, 200-209, 266-275` — date selector (input[type=date/datetime-local], .datepicker, [class*=datepicker]) and fill-or-click interaction; scenario_id date_picker_tracking
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147` — shared evaluate_probe_interaction path
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind GATE_INPUT_PROBE
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine interaction_probes stage wrapper

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — beacon capture during the fill/click
  - `backend/util/aep_xdm_utils.py:21-30` — Edge URL predicate
  - `backend/core/contract/blueprint/catalog.py:76, 265-285` — AEP formStart contract for date_picker
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (defective activity gate 752-770)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 248-270` — legacy interaction_count fallback (non-default)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:235-252, 259-289` — NO recipe: no filter-key entry, no keyword match for 'date_picker_tracking' → heal_supported=False
  - `backend/core/contract/blueprint/catalog.py:76, 339` — blueprint contract row (detection contract)

**Gaps:**
- same _compare_aep linkClicks activity-gate defect (comparator.py:752-770, aep_xdm_utils.py:101-102)
- widget-based pickers get only a click — no date is actually selected, so selection-tracking rules never fire
- native fill() bypasses keyboard/focus sequences some datepicker libraries require to fire change events
- no AEP heal recipe

### Input Interactions → File upload

**Status: ❌ BROKEN** · registry key `file_upload` · verification: CORRECTED

Shared defect: the probe attaches a real temp file via set_input_files (input_probe.py:41, 211-225) and captures Edge beacons, but the default prescriptive verdict uses the shared AEP formStart contract (catalog.py:77) through _compare_aep, whose linkClicks-only activity gate (comparator.py:752-770; util/aep_xdm_utils.py:101-102) excludes the expected event — a correctly-tracked upload FAILs as missing_tracking. set_input_files also bypasses the user click that opens the OS picker, so click-based upload tracking is not exercised even on the legacy path.

**Detection signal (what the current code looks for):**

Same shared signal as text_input, with the action: Playwright set_input_files(temp .txt) on the first 2 visible input[type='file'] controls (fires the change event programmatically, no picker click). Default prescriptive: expected eventType 'web.webinteraction.formStart' + web.webInteraction.name behind the link-click activity gate; legacy: non-page-view XDM eventType beacon count with Edge-receipt rejection.

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:41, 211-225, 276-285` — file selector (input[type=file]) and set_input_files temp-file interaction; scenario_id file_upload_tracking
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147` — shared evaluate_probe_interaction path
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind GATE_INPUT_PROBE
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine interaction_probes stage wrapper

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — beacon capture during the upload
  - `backend/util/aep_xdm_utils.py:21-30` — Edge URL predicate
  - `backend/core/contract/blueprint/catalog.py:77, 265-285` — AEP formStart contract for file_upload
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (defective activity gate 752-770)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 248-270` — legacy interaction_count fallback (non-default)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:235-252, 259-289` — NO recipe: no filter-key entry, no keyword match for 'file_upload_tracking' → heal_supported=False
  - `backend/core/contract/blueprint/catalog.py:77, 339` — blueprint contract row (detection contract)

**Gaps:**
- same _compare_aep linkClicks activity-gate defect (comparator.py:752-770, aep_xdm_utils.py:101-102)
- set_input_files skips the picker-open click — sites tracking the upload button click (rather than the change event) show no beacon
- styled file inputs hidden via display:none or zero-size (a common custom-upload-button pattern) fail the is_visible() filter (input_probe.py:118) and are never probed; note that opacity-0 inputs (the other common pattern) DO pass Playwright's visibility check and are probed
- no AEP heal recipe

**Verifier notes:** Corrected the hidden-input gap: the original claimed opacity-0 styled file inputs fail is_visible(). Playwright's visibility check is bounding-box + visibility:hidden based — an opacity:0 element with a non-empty box IS visible to is_visible(), so that pattern is still probed; the patterns that are skipped are display:none and zero-size inputs. Everything else (set_input_files at 211-225, shared comparator defect, no heal recipe for 'file_upload_tracking'/'file_upload') verified as stated.

### Input Interactions → OTP input

**Status: ❌ BROKEN** · registry key `otp_input` · verification: CONFIRMED

Shared defect: the probe clicks and fills '1' into OTP-shaped inputs (input_probe.py:42-45, 227-233) and captures Edge beacons, but the default prescriptive verdict uses the shared AEP formStart contract (catalog.py:78) through _compare_aep, whose linkClicks-only activity gate (comparator.py:752-770; util/aep_xdm_utils.py:101-102) excludes the expected event — correctly-tracked OTP fields FAIL as missing_tracking. OTP inputs also live almost exclusively behind authentication flows, so on public audited pages this key nearly always yields no scenario row (or, in scoped audits, a 'not found on page' INFO row via interaction_scope.py:662-744).

**Detection signal (what the current code looks for):**

Same shared signal as text_input, with the action: click + fill('1') on the first 2 visible controls matching input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], or name/id/aria-label containing 'otp'. Default prescriptive: expected eventType 'web.webinteraction.formStart' + web.webInteraction.name behind the link-click activity gate; legacy: non-page-view XDM eventType beacon count with Edge-receipt rejection.

**Detector / probe code:**
  - `backend/core/interaction/probes/input_probe.py:42-45, 227-233, 286-295` — OTP selector (autocomplete=one-time-code / single-digit numeric / otp in name-id-aria) and click+fill('1') interaction; scenario_id otp_input_tracking
  - `backend/core/interaction/probes/input_probe.py:60-93, 96-147` — shared evaluate_probe_interaction path
  - `backend/core/interaction/probes/runner.py:335-358` — dispatch behind GATE_INPUT_PROBE
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine interaction_probes stage wrapper

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — beacon capture during the fill
  - `backend/util/aep_xdm_utils.py:21-30` — Edge URL predicate
  - `backend/core/contract/blueprint/catalog.py:78, 265-285` — AEP formStart contract for otp_input
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (defective activity gate 752-770)
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 248-270` — legacy interaction_count fallback (non-default)

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:235-252, 259-289` — NO recipe: no filter-key entry, no keyword match for 'otp_input_tracking' → heal_supported=False
  - `backend/core/contract/blueprint/catalog.py:78, 339` — blueprint contract row (detection contract)

**Gaps:**
- same _compare_aep linkClicks activity-gate defect (comparator.py:752-770, aep_xdm_utils.py:101-102)
- OTP fields require an auth flow to reach — public-page audits will almost never find one; in SCOPED audits the key then produces a score-neutral 'not found on page' INFO row (interaction_scope.py:662-744), and in unscoped audits simply no row at all
- filling a single '1' does not complete multi-digit OTP sequences, so completion-tracking rules never fire
- no AEP heal recipe

---

## Selection Interactions

2 WORKING · 5 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Dropdown menus | ✅ WORKING | CORRECTED | A dedicated probe (run_dropdown_probe) clicks/option-selects up to 4 visible dropdown controls and every row is verdicted through evaluate_probe_interaction with interac… |
| Multi-select dropdown | 🟡 PARTIAL | CONFIRMED | The subtype is separately exercised (own selectors, own interact builder, own scenario id multi_select_dropdown_tracking with a registry mapping at audit_interaction_reg… |
| Tabs | 🟡 PARTIAL | CONFIRMED | Tabs are separately exercised via their own selector ([role='tab'], .tab, [class*='tab-item'], [data-tab]) with an aep_websdk blueprint row (catalog.py:45 → generic clic… |
| Filters | ✅ WORKING | CONFIRMED | Filter controls are click-shaped ([aria-pressed], [data-filter], .filter, facets, filter buttons/checkboxes) and the probe genuinely clicks up to 2 of them (_click_inter… |
| Sort selection | 🟡 PARTIAL | CORRECTED | The subtype is wired end-to-end (own selectors, _sort_interact, aep_websdk blueprint via catalog.py:47, registry mapping sort_selection_tracking → sort_selection at regi… |
| Category selection | 🟡 PARTIAL | CONFIRMED | Wiring is complete (own selectors, _click_interact, aep_websdk blueprint via catalog.py:48, registry mapping category_selection_tracking → category_selection at registry… |
| Location selection | 🟡 PARTIAL | CONFIRMED | A dedicated probe exists with its own gate (GATE_LOCATION_PROBE, runner.py:253-277) and a seeded aep_websdk blueprint row (defaults.py:512), and a dedicated heal recipe… |

### Selection Interactions → Dropdown menus

**Status: ✅ WORKING** · registry key `dropdown` · verification: CORRECTED

A dedicated probe (run_dropdown_probe) clicks/option-selects up to 4 visible dropdown controls and every row is verdicted through evaluate_probe_interaction with interaction_filter_key='dropdown'. In the default prescriptive mode (DEFAULT_DISCOVERY_MODE='prescriptive', core/constants/discovery.py:4; orchestrator stamps it at core/audit/orchestrator.py:2075) a seeded aep_websdk blueprint row exists for 'dropdown' (defaults.py:511), so _compare_aep demands a captured /ee XDM payload with linkClicks evidence plus the required web.webInteraction.name field; in legacy mode the interaction_count fallback (page-view-excluded, Edge-receipt-validated) applies. Scenario id dropdown_menu_tracking maps back to the 'dropdown' key via the registry (audit_interaction_registry.json:801-808), and the row was part of the live-proven UI hand-test set. No defect identified in the chain.

**Detection signal (what the current code looks for):**

DOM heuristic: DROPDOWN_SELECTOR = "[aria-expanded], [aria-haspopup='true'], [aria-haspopup='menu'], select, [role='combobox'], [role='menu'], [role='listbox'], .nav-dropdown-toggle, [class*='nav-dropdown'], [class*='dropdown-toggle']" (max 4 visible controls); <select> gets select_option(nth 1), everything else a click. Prescriptive (default): PASS iff during the interaction window (action + 1.5s settle, request/response listeners + window.__aepSendBeaconCapture merge) a request whose URL path matches /ee/(?:[^/]+/)*v\d+/(?:interact|collect) carries an XDM event with positive link-click evidence (eventType == 'web.webinteraction.linkclicks' case-insensitive, or a web.webInteraction.linkClicks object under a custom/absent eventType; page-view spellings excluded) AND a non-empty web.webInteraction.name (blueprint required field). Legacy: PASS iff interaction_count>0 — any /ee beacon whose parsed XDM eventType is non-empty and not page-view/decisioning, and (AEP_HEAL_EDGE_VALIDATION default ON) not positively rejected by an HTTP>=400 Edge receipt.

**Detector / probe code:**
  - `backend/core/interaction/probes/dropdown_probe.py:14-18` — DROPDOWN_SELECTOR — the DOM heuristic for dropdown controls
  - `backend/core/interaction/probes/dropdown_probe.py:21-106` — run_dropdown_probe: up to 4 visible controls, select_option/click interact (58-70), evaluate_probe_interaction with key 'dropdown' + scenario_id dropdown_menu_tracking (73-100)
  - `backend/core/interaction/probes/runner.py:205-215` — dispatch behind gate_enabled(GATE_DROPDOWN_PROBE) (line 208), run in parallel with phone/WhatsApp probes
  - `backend/core/audit/interaction_scope.py:17, 501-516` — GATE_DROPDOWN_PROBE constant + gate_enabled scope check; key→gate from registry via _filter_key_to_gate (136-141)
  - `backend/data/audit_interaction_registry.json:274-282, 801-808` — key 'dropdown' engine_gate=dropdown_probe profile=light; reverse mapping dropdown_menu_tracking → dropdown
  - `backend/core/audit/engines/aep.py:2058-2077, 839-871` — AEP engine runs the probe batch with audit_type='aep_websdk', appends probe rows, applies filter keys, scope filtering, missing-INFO rows, heal stamping

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during: request+response listeners filtered by is_tracking_request (19-35 → is_aep_tracking_url), sendBeacon Blob recovery merge (297-322), per-URL best Edge receipt annotation
  - `backend/util/aep_xdm_utils.py:21-30` — canonical AEP Edge URL regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect), host-agnostic (first-party CNAMEs match)
  - `backend/core/contract/blueprint/defaults.py:497-531` — seeded aep_websdk blueprint row for 'dropdown' (line 511): eventType web.webinteraction.linkClicks, root web.webInteraction, required field 'name'
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — evaluate_probe_interaction: contract lookup generate_contract('dropdown','aep_websdk') then compare(); AEP no-blueprint fallback 126-167 (not hit — blueprint exists); legacy interaction_count path 229-253
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: synthetic XDM pushes from /ee POST bodies (aep_events_from_beacon), link-click evidence gate (752-770), eventType match, required XDM field web.webInteraction.name check (792-805)
  - `backend/util/aep_xdm_utils.py:85-110` — has_web_interaction_link_click — positive link-click identification, page-view spellings and other webinteraction subtypes excluded
  - `backend/core/interaction/probes/beacon_capture.py:50-114, 228-270` — legacy path: aep_event_type_is_interaction (page-view/decisioning excluded) + beacon_positively_rejected (HTTP>=400 Edge receipt, AEP_HEAL_EDGE_VALIDATION default ON) feed interaction_count

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:177-184` — dedicated recipe aep_dropdown_tracking (linkClicks sendEvent, trigger 'dropdown')
  - `backend/core/heal/aep/plan.py:224, 287` — alias dropdown_menu_tracking → aep_dropdown_tracking; filter key 'dropdown' → recipe in _AEP_FILTER_KEY_RECIPE
  - `backend/core/platform/aep_websdk/rules.py:226, 319-328` — deploy: Core click event scoped to the same dropdown control selectors the probe detects
  - `backend/core/heal/aep/plan.py:324-339` — stamp_heal_supported marks dropdown rows healable at serve time (note: the capability matrix still reports heal_supported=False for all aep_websdk keys, core/audit/diagnosis_capabilities.py:89-90)

**Gaps:**
- Prescriptive _compare_aep never consults Edge delivery receipts (response_status is ignored, comparator.py:742-813) — a beacon Adobe rejected with HTTP>=400 can still PASS in the default mode, unlike the legacy interaction_count path (beacon_capture.py:228-270).
- The contract accepts ANY linkClicks beacon in the 1.5s window — nothing ties web.webInteraction.name to the clicked control, so an unrelated concurrent linkClicks event can PASS the row.
- For native <select> elements the probe fires select_option (a change event, not a click), while the blueprint models the interaction as a click-shaped linkClicks event — sites tracking selects via change-driven custom eventTypes FAIL with GAP_MISSING_TRACKING (the linkClicks-evidence gate at comparator.py:752-770 rejects the capture before any eventType comparison; GAP_WRONG_EVENT is unreachable for linkClicks contracts because the 772-777 fallback adopts any linkClicks push).

**Verifier notes:** Gap 3 corrected: change-driven/custom eventTypes fail with GAP_MISSING_TRACKING, not GAP_WRONG_EVENT — in _compare_aep the linkClicks-evidence gate (comparator.py:752-770) runs before the eventType comparison, and for linkClicks-expected contracts the 772-777 fallback adopts any linkClicks push, making GAP_WRONG_EVENT unreachable. Also clarified the orchestrator citation to core/audit/orchestrator.py:2075 (engine.discovery_mode = discovery_mode) and the capability-matrix path to core/audit/diagnosis_capabilities.py. All other citations, the WORKING status, and the detection_signal verified as written (blueprint seeding via seed_default_tracking_blueprints is an idempotent per-key upsert, so the seeded row is live).

### Selection Interactions → Multi-select dropdown

**Status: 🟡 PARTIAL** · registry key `multi_select_dropdown` · verification: CONFIRMED

The subtype is separately exercised (own selectors, own interact builder, own scenario id multi_select_dropdown_tracking with a registry mapping at audit_interaction_registry.json:1177-1183) and an aep_websdk blueprint row exists via the extended catalog (catalog.py:44 → generic click template at 303-314). However the expected AEP signal is the shared click contract (web.webinteraction.linkClicks + web.webInteraction.name) with no multi-select-specific assertion, and the probe's primary interaction on select[multiple] is select_option — a change event that click-triggered linkClicks rules do not fire on — making false FAILs structural for the most common control shape. The chain is wired end-to-end but the evidence model is mismatched to the interaction.

**Detection signal (what the current code looks for):**

DOM heuristic: "[aria-multiselectable='true'], select[multiple], [class*='multiselect'], [class*='multi-select']" (max 2 visible controls); select tag → select_option(index=1), otherwise click. Prescriptive (default): PASS iff a captured request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) in the interaction window carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page views excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon parses to a non-empty non-page-view/non-decisioning XDM eventType and is not Edge-receipt-rejected (AEP_HEAL_EDGE_VALIDATION default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/selection_probe.py:30-34` — multi_select_dropdown selector in _SUBTYPE_SELECTORS
  - `backend/core/interaction/probes/selection_probe.py:187-199` — _multi_select_interact: select_option(index=1) on <select>, click otherwise
  - `backend/core/interaction/probes/selection_probe.py:96-143, 219-229, 272-292` — _run_selector_subtype (max 2 per subtype, line 18) → _probe_control → evaluate_probe_interaction with interaction_filter_key='multi_select_dropdown'; scope filtering + record_run
  - `backend/core/interaction/probes/runner.py:360-383` — dispatch behind gate_enabled(GATE_SELECTION_PROBE) (interaction_scope.py:23)
  - `backend/data/audit_interaction_registry.json:283-292, 1177-1183` — key multi_select_dropdown engine_gate=selection_probe; scenario mapping multi_select_dropdown_tracking → multi_select_dropdown

**AEP evidence path:**
  - `backend/core/contract/blueprint/catalog.py:44, 286-315` — extended blueprint: multi_select_dropdown in _CLICK_SUBTYPES → aep_websdk row (generic click template: eventType web.webinteraction.linkClicks, required web.webInteraction.name)
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive path: generate_contract('multi_select_dropdown','aep_websdk') found → capture_tracking_during + compare()
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: /ee XDM link-click evidence gate + eventType + required-field check
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 258-270, 325-398` — AEP /ee URL filter, legacy interaction_count (page-view excluded, receipt-validated), capture window with sendBeacon merge

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: 'multi_select_dropdown' is absent from _AEP_FILTER_KEY_RECIPE (plan.py:259-289) and scenario id multi_select_dropdown_tracking matches no alias/keyword in resolve_aep_recipe (plan.py:299-316, keyword table 235-252) — rows are stamped heal_supported=False.
- The blueprint is the generic click template (catalog.py:303-314): a change-shaped multi-select interaction (select_option on select[multiple]) cannot satisfy a click/linkClicks contract on typically-instrumented sites, and there is no multi-select-specific XDM assertion.
- Prescriptive compare ignores Edge delivery receipts (comparator.py:742-813); any concurrent linkClicks beacon in the 1.5s window passes the row.
- Class-substring selectors ([class*='multiselect']) are heuristic; custom multi-select widgets not using these patterns are invisible (scoped audits then emit a score-neutral INFO 'not found on page' row, interaction_scope.py:662-725).

### Selection Interactions → Tabs

**Status: 🟡 PARTIAL** · registry key `tabs` · verification: CONFIRMED

Tabs are separately exercised via their own selector ([role='tab'], .tab, [class*='tab-item'], [data-tab]) with an aep_websdk blueprint row (catalog.py:45 → generic click template) and a registry mapping (tabs_tracking → tabs, registry:1185-1191), so the AEP evidence chain is complete for a clicked tab. Identifiable defect: _tab_interact (selection_probe.py:178-185) deliberately skips the click when aria-selected='true', but the row is still emitted and graded on an empty capture window — the already-active tab (usually the first of the max-2 probed) produces a guaranteed FAIL (GAP_MISSING_TRACKING via comparator.py:763-770; legacy tracking_count=0 → FAIL, probe_common.py:159) for an interaction that was never performed. The non-active tab is still tested correctly, so the path is degraded rather than dead.

**Detection signal (what the current code looks for):**

DOM heuristic: "[role='tab'], .tab, [class*='tab-item'], [data-tab]" (max 2 visible controls); click only when aria-selected != 'true' (no-op otherwise). Prescriptive (default): PASS iff a request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) during the window carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page-view spellings excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon has a non-empty non-page-view/non-decisioning XDM eventType and no all-rejected Edge receipt.

**Detector / probe code:**
  - `backend/core/interaction/probes/selection_probe.py:35` — tabs selector in _SUBTYPE_SELECTORS
  - `backend/core/interaction/probes/selection_probe.py:178-185` — _tab_interact: clicks only when aria-selected != 'true' (already-selected tab → no-op but still graded)
  - `backend/core/interaction/probes/selection_probe.py:96-143, 230-239` — _run_selector_subtype (max 2) → evaluate_probe_interaction with key 'tabs', scenario_id tabs_tracking
  - `backend/core/interaction/probes/runner.py:360-383` — dispatch behind GATE_SELECTION_PROBE
  - `backend/data/audit_interaction_registry.json:293-302, 1185-1191` — key tabs engine_gate=selection_probe; scenario mapping tabs_tracking → tabs

**AEP evidence path:**
  - `backend/core/contract/blueprint/catalog.py:45, 286-315` — tabs in _CLICK_SUBTYPES → aep_websdk generic click blueprint row (linkClicks + web.webInteraction.name)
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract found → capture_tracking_during + compare() against the click contract
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict on /ee XDM payloads
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 50-114, 258-270` — AEP /ee URL filter + XDM eventType interaction classification for the legacy fallback

**Heal recipe:**
  - (none)

**Gaps:**
- Already-selected tab is graded FAIL without any interaction being performed (selection_probe.py:178-185 no-op → empty capture → GAP_MISSING_TRACKING): a built-in false FAIL on typical tab widgets where the first visible tab is active.
- No AEP heal recipe: 'tabs'/'tabs_tracking' resolve to None in resolve_aep_recipe (plan.py:299-316); rows stamped heal_supported=False.
- Generic click contract shared with all click-family keys — no tab-specific XDM assertion; any linkClicks beacon in the window passes.
- Prescriptive compare ignores Edge delivery receipts (comparator.py:742-813).

### Selection Interactions → Filters

**Status: ✅ WORKING** · registry key `filters` · verification: CONFIRMED

Filter controls are click-shaped ([aria-pressed], [data-filter], .filter, facets, filter buttons/checkboxes) and the probe genuinely clicks up to 2 of them (_click_interact, selection_probe.py:171-176), so the seeded aep_websdk click blueprint (catalog.py:46 → linkClicks + web.webInteraction.name) is a coherent expected signal, evaluated by _compare_aep on captured /ee XDM payloads in the default prescriptive mode with the legacy interaction_count fallback otherwise. The scenario id filters_tracking maps back to the 'filters' key (registry:1193-1199) and scoped audits emit a neutral INFO row when no filter control exists. No defect specific to this subtype's chain was identified — remaining weaknesses are the cross-cutting ones shared with the whole click family.

**Detection signal (what the current code looks for):**

DOM heuristic: "[aria-pressed], [data-filter], .filter, [class*='facet'], button[class*='filter'], input[type='checkbox'][name*='filter' i]" (max 2 visible controls, plain click). Prescriptive (default): PASS iff a request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) during the click window (1.5s settle + sendBeacon merge) carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page views excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon has a non-empty non-page-view/non-decisioning XDM eventType and is not positively rejected by HTTP>=400 Edge receipts (flag default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/selection_probe.py:36-39` — filters selector in _SUBTYPE_SELECTORS
  - `backend/core/interaction/probes/selection_probe.py:171-176, 240-249` — _click_interact (scroll into view + click) wired as the filters subtype runner
  - `backend/core/interaction/probes/selection_probe.py:96-143` — _run_selector_subtype: max 2 visible controls → evaluate_probe_interaction with key 'filters', scenario_id filters_tracking
  - `backend/core/interaction/probes/runner.py:360-383` — dispatch behind GATE_SELECTION_PROBE
  - `backend/data/audit_interaction_registry.json:303-312, 1193-1199` — key filters engine_gate=selection_probe; scenario mapping filters_tracking → filters

**AEP evidence path:**
  - `backend/core/contract/blueprint/catalog.py:46, 286-315` — filters in _CLICK_SUBTYPES → aep_websdk generic click blueprint row (linkClicks + web.webInteraction.name)
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive contract compare path (default mode); legacy interaction_count fallback 229-253
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: /ee XDM link-click evidence + eventType + required field check
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 325-398` — AEP /ee capture filter + interaction window with sendBeacon Blob recovery
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex + positive link-click XDM identification

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: 'filters'/'filters_tracking' resolve to None in resolve_aep_recipe (plan.py:299-316); rows stamped heal_supported=False.
- Generic click contract — no filter-specific XDM assertion (e.g. filter name/value); any linkClicks beacon in the 1.5s window passes the row.
- Prescriptive compare ignores Edge delivery receipts (comparator.py:742-813).
- Heuristic selectors: filter UIs not using aria-pressed/data-filter/filter-class patterns are invisible (scoped audits emit the INFO 'not found on page' row instead, interaction_scope.py:662-725).

### Selection Interactions → Sort selection

**Status: 🟡 PARTIAL** · registry key `sort_selection` · verification: CORRECTED

The subtype is wired end-to-end (own selectors, _sort_interact, aep_websdk blueprint via catalog.py:47, registry mapping sort_selection_tracking → sort_selection at registry:1201-1207), but two of its four selector shapes fight the click/linkClicks contract: select-driven sorts get select_option (a change event click rules don't fire on), and a[href*='sort'] clicks typically navigate — on navigation alloy flushes the link click as a Blob sendBeacon whose readable body lives in the per-document window.__aepSendBeaconCapture array (sendbeacon_hook.py:30-34) and is lost when the document unloads before the probe's read (beacon_capture.py:297-322), leaving only the empty-body network copy that classifies as a non-interaction. There is also no page restore after a navigating probe click (runner.py has none), so subsequent probes run on the destination page. The chain works cleanly only for the button-shaped sort controls.

**Detection signal (what the current code looks for):**

DOM heuristic: "select[aria-label*='sort' i], [class*='sort'] select, a[href*='sort'], button[aria-label*='sort' i]" (max 2 visible controls); <select> → select_option(nth(1) value), otherwise click. Prescriptive (default): PASS iff a request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) during the window carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page views excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon has a non-empty non-page-view/non-decisioning XDM eventType and no all-rejected Edge receipt.

**Detector / probe code:**
  - `backend/core/interaction/probes/selection_probe.py:40-43` — sort_selection selector in _SUBTYPE_SELECTORS
  - `backend/core/interaction/probes/selection_probe.py:201-217, 250-259` — _sort_interact: select_option on <select> (change, not click), click otherwise
  - `backend/core/interaction/probes/selection_probe.py:96-143` — _run_selector_subtype (max 2) → evaluate_probe_interaction with key 'sort_selection', scenario_id sort_selection_tracking
  - `backend/core/interaction/probes/runner.py:360-383` — dispatch behind GATE_SELECTION_PROBE
  - `backend/data/audit_interaction_registry.json:313-322, 1201-1207` — key sort_selection engine_gate=selection_probe; scenario mapping sort_selection_tracking → sort_selection

**AEP evidence path:**
  - `backend/core/contract/blueprint/catalog.py:47, 286-315` — sort_selection in _CLICK_SUBTYPES → aep_websdk generic click blueprint row (linkClicks + web.webInteraction.name)
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive contract compare (default); legacy interaction_count fallback 229-253
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict on /ee XDM payloads
  - `backend/core/interaction/probes/beacon_capture.py:297-322, 325-398` — sendBeacon Blob recovery (readable body only while the same document is alive) + capture window
  - `backend/core/audit/sendbeacon_hook.py:30-59` — per-document window.__aepSendBeaconCapture hook — array resets on navigation, so a navigating sort-link click's /collect body is lost

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: 'sort_selection'/'sort_selection_tracking' resolve to None in resolve_aep_recipe (plan.py:299-316); rows stamped heal_supported=False.
- select_option interaction is change-shaped while the blueprint asserts a click-shaped linkClicks event — sort <select> controls tracked via change-driven eventTypes FAIL with GAP_MISSING_TRACKING (not GAP_WRONG_EVENT: the linkClicks-evidence gate at comparator.py:752-770 rejects the capture before the eventType comparison, and the 772-777 fallback makes GAP_WRONG_EVENT unreachable for linkClicks contracts).
- Navigating a[href*='sort'] clicks lose the alloy Blob sendBeacon body after document unload (empty-body network copy → non-interaction) → structural false-FAIL risk; no page restore afterward, so later probes run on the wrong page.
- Generic click contract, no sort-specific XDM assertion; prescriptive compare ignores Edge receipts.

**Verifier notes:** Gap 2 corrected: the failure gap code for change-driven tracking is GAP_MISSING_TRACKING, not GAP_WRONG_EVENT — in _compare_aep the link-click evidence gate (comparator.py:752-770) runs first, and for contracts expecting web.webinteraction.linkClicks the 772-777 fallback adopts any linkClicks push, so GAP_WRONG_EVENT can never fire for this contract family. Navigation Blob-loss mechanics verified end-to-end: hook installed via context.add_init_script (core/browser/audit_browser.py:152) so the capture array is per-document; post-navigation page.evaluate reads the new document's empty array; empty-body network copy yields no synthetic XDM pushes → FAIL in both modes. No goto/go_back/restore exists anywhere in backend/core/interaction/probes. Status PARTIAL stands.

### Selection Interactions → Category selection

**Status: 🟡 PARTIAL** · registry key `category_selection` · verification: CONFIRMED

Wiring is complete (own selectors, _click_interact, aep_websdk blueprint via catalog.py:48, registry mapping category_selection_tracking → category_selection at registry:1209-1215), but the leading selectors target navigating anchor links ('[class*="category"] a', category pills): clicking them unloads the document, and alloy's link-click /collect goes out as a Blob sendBeacon whose readable body is lost with the per-document __aepSendBeaconCapture array (sendbeacon_hook.py:30-34; beacon_capture.py:297-322) — the remaining empty-body network request classifies as a non-interaction, so a correctly-tracked category click can still FAIL. No page restore follows a navigating probe click. For non-navigating category buttons/options the chain works as designed.

**Detection signal (what the current code looks for):**

DOM heuristic: "[class*='category'] a, [class*='category'] button, .category-pill, [data-category], [role='listbox'] [role='option']" (max 2 visible controls, plain click). Prescriptive (default): PASS iff a request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) during the click window carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page views excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon has a non-empty non-page-view/non-decisioning XDM eventType and no all-rejected (HTTP>=400) Edge receipt.

**Detector / probe code:**
  - `backend/core/interaction/probes/selection_probe.py:44-48` — category_selection selector in _SUBTYPE_SELECTORS
  - `backend/core/interaction/probes/selection_probe.py:171-176, 260-269` — _click_interact wired as the category_selection subtype runner
  - `backend/core/interaction/probes/selection_probe.py:96-143` — _run_selector_subtype (max 2) → evaluate_probe_interaction with key 'category_selection', scenario_id category_selection_tracking
  - `backend/core/interaction/probes/runner.py:360-383` — dispatch behind GATE_SELECTION_PROBE
  - `backend/data/audit_interaction_registry.json:323-332, 1209-1215` — key category_selection engine_gate=selection_probe; scenario mapping category_selection_tracking → category_selection

**AEP evidence path:**
  - `backend/core/contract/blueprint/catalog.py:48, 286-315` — category_selection in _CLICK_SUBTYPES → aep_websdk generic click blueprint row (linkClicks + web.webInteraction.name)
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive contract compare (default); legacy interaction_count fallback 229-253
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict on /ee XDM payloads
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP /ee capture filter, sendBeacon Blob recovery (lost on navigation), capture window
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex + positive link-click XDM identification

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: 'category_selection'/'category_selection_tracking' resolve to None in resolve_aep_recipe (plan.py:299-316); rows stamped heal_supported=False.
- Navigating category links lose the alloy Blob sendBeacon body on document unload → false-FAIL risk even when tracking works; no page restore afterward, so later probes run on the destination page.
- Generic click contract, no category-specific XDM assertion (e.g. category name); any linkClicks beacon in the window passes.
- Prescriptive compare ignores Edge delivery receipts (comparator.py:742-813).

### Selection Interactions → Location selection

**Status: 🟡 PARTIAL** · registry key `location` · verification: CONFIRMED

A dedicated probe exists with its own gate (GATE_LOCATION_PROBE, runner.py:253-277) and a seeded aep_websdk blueprint row (defaults.py:512), and a dedicated heal recipe exists (plan.py:185-192) — but detection coverage rests on only 3 config-driven default selector patterns (probe_config.py:7-11: data-locator attrs, '/locations|/branches|/find-a-branch' hrefs, data-analytics-role), so most pages produce zero rows (scoped audits then emit a score-neutral INFO row, interaction_scope.py:662-725). The controls that DO match are typically navigating links: the click unloads the document and alloy's Blob sendBeacon /collect body is lost with the per-document capture array (sendbeacon_hook.py:30-34; beacon_capture.py:297-322), leaving an empty-body network copy that classifies as a non-interaction — a structural false-FAIL risk, with no page restore afterward. Non-navigating location controls flow through the complete linkClicks contract chain correctly.

**Detection signal (what the current code looks for):**

DOM heuristic (config-driven, project_config['location_controls'] overrides): "[data-locator*=branch i], [data-locator*=location i]"; "a[href*='/locations' i], a[href*='/branches' i], a[href*='/find-a-branch' i]"; "[data-analytics-role=location], [data-analytics-role=branch-finder]" (max 3 controls, plain click). Prescriptive (default): PASS iff a request matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) during the click window (1.5s settle + sendBeacon merge) carries positive link-click XDM (eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object; page views excluded) with non-empty web.webInteraction.name. Legacy: PASS iff any /ee beacon has a non-empty non-page-view/non-decisioning XDM eventType and no all-rejected (HTTP>=400) Edge receipt (AEP_HEAL_EDGE_VALIDATION default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/location_probe.py:16-75` — run_location_probe: iterates cfg['location_controls'] selectors, clicks up to 3 visible controls (MAX_LOCATION_PROBES line 13), evaluate_probe_interaction with key 'location', scenario_id location_interaction_tracking
  - `backend/core/interaction/probes/probe_config.py:7-11, 23-30` — DEFAULT_LOCATION_CONTROLS (3 selector entries) + project_config override hook
  - `backend/core/interaction/probes/runner.py:253-277` — dispatch behind gate_enabled(GATE_LOCATION_PROBE) (interaction_scope.py:18)
  - `backend/data/audit_interaction_registry.json:333-342, 809-816` — key location (label 'Location selection') engine_gate=location_probe; scenario mapping location_interaction_tracking → location

**AEP evidence path:**
  - `backend/core/contract/blueprint/defaults.py:497-531` — seeded aep_websdk blueprint row for 'location' (line 512): eventType web.webinteraction.linkClicks, root web.webInteraction, required field 'name'
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — prescriptive contract compare (default mode); legacy interaction_count fallback 229-253
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: /ee XDM link-click evidence gate + eventType match + web.webInteraction.name required-field check
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP /ee capture filter, sendBeacon Blob recovery (lost when the click navigates), capture window with Edge receipt annotation
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex + positive link-click XDM identification

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:185-192` — dedicated recipe aep_location_tracking (linkClicks sendEvent, trigger 'location')
  - `backend/core/heal/aep/plan.py:225, 288` — alias location_interaction_tracking → aep_location_tracking; filter key 'location' → recipe in _AEP_FILTER_KEY_RECIPE
  - `backend/core/platform/aep_websdk/rules.py:227, 329-337` — deploy: Core click event scoped to branch/location control selectors mirroring the probe's defaults
  - `backend/core/heal/aep/plan.py:324-339` — stamp_heal_supported marks location rows healable at serve time (capability matrix still reports heal_supported=False for aep_websdk, core/audit/diagnosis_capabilities.py:89-90)

**Gaps:**
- Narrow selector coverage: only 3 default patterns (branch/location data attributes, 3 href fragments, 2 data-analytics-role values); store-locator UIs using other markup are undetectable unless project_config supplies custom location_controls.
- Navigating location links (a[href*='/locations'] etc.) lose the alloy Blob sendBeacon body on unload → false-FAIL risk even when the click is tracked; no page restore afterward, so subsequent probes run on the destination page.
- Prescriptive compare ignores Edge delivery receipts (comparator.py:742-813); any linkClicks beacon in the 1.5s window passes — no assertion ties web.webInteraction.name to the location control.
- The deployed heal rule uses a hardcoded selector variant (rules.py:334) rather than the project's configured location_controls, so a healed control the probe found via custom config may not match the rule's selector.

---

## Popup & Overlay Interactions

0 WORKING · 6 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Pop up interaction | 🟡 PARTIAL | CORRECTED | The AEP evidence path itself is complete and strict: the CTA engine clicks the element, windows /ee\|/interact hits for 3s, recovers sendBeacon Blob bodies, drops Edge-r… |
| Modal interaction | 🟡 PARTIAL | CONFIRMED | A dedicated, subtype-keyed probe exists and the AEP capture/verdict chain is wired end-to-end: clicks a button inside a visible dialog, captures /ee\|/interact beacons (… |
| Alert popup | 🟡 PARTIAL | CONFIRMED | Same wired-end-to-end chain as modal_interaction (own selector, own subtype key and alert_popup_tracking scenario id, shared _modal_interact action, evaluate_probe_inter… |
| Tooltip | 🟡 PARTIAL | CONFIRMED | The only popup-family subtype whose selector matches persistent TRIGGER elements ([data-tooltip], [data-bs-toggle='tooltip'], [role='tooltip'], .tooltip), so it can actu… |
| Side drawer | 🟡 PARTIAL | CONFIRMED | Dedicated selector + dedicated open/close action (_drawer_interact clicks to open when aria-expanded='false' or tag is button/a, else clicks a close control) feeding the… |
| Full-screen overlay | 🟡 PARTIAL | CONFIRMED | Dedicated selector + dismissal action (click close/dismiss control, else press Escape, else click the element) feeding the same AEP capture and seeded linkClicks contrac… |

### Popup & Overlay Interactions → Pop up interaction

**Status: 🟡 PARTIAL** · registry key `popup` · verification: CORRECTED

The AEP evidence path itself is complete and strict: the CTA engine clicks the element, windows /ee|/interact hits for 3s, recovers sendBeacon Blob bodies, drops Edge-rejected beacons, and PASSes only on eventType=web.webinteraction.linkClicks with linkClicks.value=1 (cta_engine.py:3084-3209). But the 'popup' subtype is nearly unreachable: no discovery collector or classifier ever emits a 'popup' key (discovery/collectors/button_collector.py:120-125 sets interaction_kind only for click_to_top/hover_dropdown/search; gtm_click_segregation.py's rules emit only click_phone/click_whatsapp/click_to_top/image_click/logo_home/card_click/button_click/text_link), so a row is keyed popup only when the button's label/section literally contains 'popup' or 'modal' (cta_engine.py:285-286). The verdict also never checks that a popup actually opened: the AEP page path calls check_popup_exists (cta_engine.py:934-957) only to DISMISS an overlay that would swallow later clicks (_dismiss_open_overlay, cta_engine.py:2930-2943; also aep.py:1608-1620 after the nudge phase) — popup-open state never feeds the verdict, so a popup-open click is judged as a generic link click.

**Detection signal (what the current code looks for):**

Click window of 3s (BUTTON_CLICK_WINDOW_SECS, cta_engine.py:2602) over requests whose path matches the host-agnostic regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect) (util/aep_xdm_utils.py:21-30). PASS requires an XDM event in the window with eventType == 'web.webinteraction.linkClicks' (case-insensitive) AND web.webInteraction.linkClicks.value == 1 (cta_engine.py:3108-3172); partial matches WARN (3173-3184); page-view spellings (pageView/pageViews/page-view/page_view) never count; a page-view during a NON-navigating click is WARN 'wrongly tracked' (3154-3164); beacons whose every observed Edge receipt is HTTP>=400 are dropped (AEP_HEAL_EDGE_VALIDATION default ON, cta_engine.py:2522-2554/3104); sendBeacon Blob bodies recovered from window.__aepSendBeaconCapture (2481-2519/3083). The row is keyed 'popup' only via the discovery item's classified key/interaction_kind or the label/section keyword fallback 'popup'/'modal' (cta_engine.py:251-286); the registry-resolver rung (261-277) merges only link_kind/placement_id/nav_role, none of which map to popup.

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-2610` — run_cta_tracking_analysis_with_page — AEP CTA click engine with strict Edge URL gate (_is_aep_url) and 3s click window
  - `backend/core/interaction/cta_engine.py:226-300` — _aep_cta_subtype_key resolution ladder; 'popup'/'modal' label-keyword fallback at 285-286; scoped remap 292-299
  - `backend/core/interaction/cta_engine.py:3225-3231` — per-row subtype key stamped onto aep_cta_N scenario rows
  - `backend/core/audit/pipeline/presets.py:105-111` — cta_tracking stage spec (hard timeout wrapper 57-74), enabled by full_cta_tracking_enabled
  - `backend/core/audit/interaction_scope.py:373-390` — full CTA engine runs only when a heavy-profile key (popup is heavy per registry) is in interaction_scope
  - `backend/data/audit_interaction_registry.json:343-352` — registry row: key=popup, engine_gate=cta_tracking, execution_profile=heavy

**AEP evidence path:**
  - `backend/util/aep_xdm_utils.py:21-30` — canonical Edge URL regex /ee/(segment/)*vN/(interact|collect), host-agnostic; re-exported as core/platform/aep_websdk/xdm_utils.py
  - `backend/core/interaction/cta_engine.py:3083-3113` — click-window hits filtered to positive link-click XDM, sendBeacon merge, payload dedupe, Edge-rejection drop, eventType/linkClicks.value extraction
  - `backend/core/interaction/cta_engine.py:3149-3209` — verdict: PASS iff eventType=web.webinteraction.linkClicks AND linkClicks.value=1; WARN for partial evidence or page-view-on-non-navigating-click
  - `backend/util/aep_xdm_utils.py:85-161` — has_web_interaction_link_click + extract_link_click_fields_from_post_data (not-first-event bias for batched payloads)
  - `backend/core/interaction/probes/prescriptive_probe.py:549-640` — prescriptive enrich preserves the row's popup key, compares to the AEP blueprint, and hard-FAILs any CTA row without captured link-click XDM (512-546)
  - `backend/core/contract/blueprint/defaults.py:497-531` — AEP blueprint row for 'popup' (line 510): eventType web.webinteraction.linkClicks, root web.webInteraction, required field name

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:259-289` — _AEP_FILTER_KEY_RECIPE maps 'popup' -> aep_button_click_tracking (line 267)
  - `backend/core/heal/aep/plan.py:33-41` — aep_button_click_tracking recipe: alloy sendEvent rule, eventType web.webinteraction.linkClicks, click trigger
  - `backend/core/heal/aep/plan.py:235-252` — keyword fallback: aep_cta_N scenario ids also resolve via the 'cta' keyword (line 251) to the same recipe

**Gaps:**
- Discovery never classifies anything as 'popup': backend/core/interaction/discovery/collectors/button_collector.py:120-125 emits interaction_kind only for click_to_top/hover_dropdown/search, and gtm_click_segregation.py has no popup rule (its returns are click_phone/click_whatsapp/click_to_top/image_click/logo_home/card_click/button_click/text_link only), so the registry's interaction_kind popup->popup mapping (data/audit_interaction_registry.json:1577-1583) is unreachable — collector_registry.py:103-112 even declares 'popup' as a possible button-collector output, but no code path ever assigns it; keying depends entirely on the literal words 'popup'/'modal' appearing in the clicked element's label/section (cta_engine.py:285-286).
- In a popup-scoped audit, out-of-scope resolved keys are remapped only to a tag-derived key or 'cta' (cta_engine.py:292-299), never to 'popup', so scoping to this key on a real site almost always yields the score-neutral INFO 'Pop up interaction — not found on page' row (interaction_scope.py:697-724).
- No popup-open verification in the AEP path: the AEP page path calls check_popup_exists (cta_engine.py:934-957) only inside _dismiss_open_overlay (2930-2943) to close an overlay between candidates — and the AEP engine dismisses leftover overlays after the nudge phase too (aep.py:1608-1620); only the legacy multi-worker path (line 1526) records popup_detected as a result signal. The AEP verdict treats a popup-trigger click as a generic link click, so a popup that opens with a non-linkClicks tracking event fails as missing tracking.

**Verifier notes:** Material correction: the original claim that check_popup_exists is 'used only by the legacy worker path (line 1526), not the AEP page path' is wrong — the AEP page path calls it at cta_engine.py:2935 (inside _dismiss_open_overlay, 2930-2943) and the AEP engine calls it at aep.py:1611 (nudge-phase overlay cleanup, 1608-1620). Both uses only dismiss overlays; neither feeds the verdict, so the substantive conclusion (no popup-open verification in the AEP verdict) and the PARTIAL status stand. Also clarified the button_collector path (it lives at core/interaction/discovery/collectors/) and added the collector_registry.py:103-112 declared-but-never-assigned 'popup' output. All other citations verified as written, including the popup blueprint at defaults.py:510, the heavy execution_profile in the registry (line 351), and the popup->aep_button_click_tracking heal mapping at plan.py:267.

### Popup & Overlay Interactions → Modal interaction

**Status: 🟡 PARTIAL** · registry key `modal_interaction` · verification: CONFIRMED

A dedicated, subtype-keyed probe exists and the AEP capture/verdict chain is wired end-to-end: clicks a button inside a visible dialog, captures /ee|/interact beacons (incl. sendBeacon recovery and Edge-receipt rejection), and — in the default prescriptive mode (DEFAULT_DISCOVERY_MODE='prescriptive', core/constants/discovery.py:4, stamped onto the engine at orchestrator.py:2075) — compares against the seeded AEP blueprint for modal_interaction. It is PARTIAL because the probe only matches ALREADY-OPEN modals ([role='dialog'] visible, .modal.show) and never opens one via a trigger, so on typical pages nothing is exercised, and the expected contract is the generic click shape (eventType web.webinteraction.linkClicks) rather than any modal-specific event, so modal tracking fired under a custom eventType fails as missing_tracking (comparator.py:752-770).

**Detection signal (what the current code looks for):**

DOM: visible "[role='dialog']:not([aria-hidden='true']), [aria-modal='true']:not([aria-hidden='true']), .modal.show, .modal-open [role='dialog']" (popup_overlay_probe.py:31-34), max 2 elements. Action: click the first button/[role=button]/a/input[type=button|submit] inside the matched modal, else click the modal itself (175-189). Evidence: tracking requests captured during the action + 1.5s settle (beacon_capture.py:325-398; AEP requests recognized via the /ee/(segment/)*vN/(interact|collect) path match inside is_tracking_request, 19-25 — only /ee bodies feed the AEP verdict). Default prescriptive verdict (_compare_aep): at least one XDM push with positive link-click evidence (eventType 'web.webinteraction.linkclicks' or a webInteraction.linkClicks object), expected eventType 'web.webinteraction.linkClicks', required XDM field web.webInteraction.name non-empty. Legacy verdict (discovery_mode=off): interaction_count>0 — any AEP beacon with a non-empty XDM eventType that is not a page-view spelling or decisioning.proposition*, and not all-Edge-rejected (HTTP>=400, flag AEP_HEAL_EDGE_VALIDATION default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/popup_overlay_probe.py:30-34, 175-189, 241-251` — modal selector, _modal_interact click action, and the modal_interaction subtype runner
  - `backend/core/interaction/probes/popup_overlay_probe.py:93-146` — _run_selector_subtype: visible-element scan (max 2, line 18), per-element evaluate_probe_interaction keyed interaction_filter_key='modal_interaction', scenario_id modal_interaction_tracking (47-53)
  - `backend/core/interaction/probes/runner.py:385-408` — dispatch behind GATE_POPUP_OVERLAY_PROBE with failure-row fallback
  - `backend/core/audit/interaction_scope.py:24, 51-65, 455-477` — popup_overlay_probe gate constant, probe-gate set, and interaction_probes_enabled scope check
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine's interaction_probes stage passes audit_type='aep_websdk' and the engine's discovery_mode
  - `backend/data/audit_interaction_registry.json:353-362, 1218-1223` — registry row (engine_gate=popup_overlay_probe, light) + scenario_filter_key modal_interaction_tracking->modal_interaction

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — shared verdict layer: prescriptive contract compare (184-227), AEP no-blueprint legacy fallback (126-167), legacy interaction_count path (229-253)
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during: request+response listeners, sendBeacon Blob recovery (297-322/387), per-URL best Edge status annotation
  - `backend/core/interaction/probes/beacon_capture.py:19-25, 50-114, 173-194, 228-270` — AEP URL filter, page-view/decisioning eventType exclusion, beacon_is_interaction, Edge-receipt rejection, interaction_count
  - `backend/core/contract/blueprint/catalog.py:49, 286-315` — seeded AEP blueprint row for modal_interaction: eventType web.webinteraction.linkClicks, root web.webInteraction, required name (seeded via defaults.py:243-248)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: XDM pushes parsed from /ee bodies via aep_events_from_beacon; requires link-click XDM (752-770), eventType match (772-790), required web.webInteraction.name (792-805)
  - `backend/util/aep_xdm_utils.py:85-116` — has_web_interaction_link_click evidence rule + aep_events_from_beacon parser

**Heal recipe:**
  - (none)

**Gaps:**
- Only already-open modals are probed: the selector matches the visible dialog itself and the probe never clicks a page trigger to open one (popup_overlay_probe.py:31-34, 105-119), so most real pages yield zero rows and scoped runs emit the INFO 'not found on page' row (interaction_scope.py:697-724). The engine actively works against the probe here: the AEP engine dismisses any overlay left open after the nudge phase (aep.py:1608-1620) and the CTA stage (which runs before interaction_probes, presets.py:105-129) dismisses modals its clicks opened (cta_engine.py:2930-2943), so a modal is rarely still open by probe time.
- No modal-specific assertion: the expected AEP contract is the generic click shape (eventType web.webinteraction.linkClicks + web.webInteraction.name, catalog.py:49/303-314); a site tracking modal opens/closes with a custom non-linkClicks eventType FAILs as missing_tracking in _compare_aep (comparator.py:752-770) even though an interaction beacon was captured.
- In legacy (discovery_mode=off) mode any non-page-view AEP beacon in the window passes — e.g. a scroll sendEvent triggered by the probe's own scroll_control_into_view_if_needed could false-pass (beacon_capture.py:258-270); the prescriptive path is immune (aep_xdm_utils.py:101-102).
- No AEP heal recipe: scenario id modal_interaction_tracking resolves to None (plan.py:299-316; not in _AEP_FILTER_KEY_RECIPE 259-289, no alias 216-226, no keyword match 235-252) so rows are stamped heal_supported=False (plan.py:324-339); the aep_fix_action_payload fallback by interaction_filter_key (plan.py:342-368) also finds nothing.
- Max 2 elements probed per subtype (popup_overlay_probe.py:18, 110).

### Popup & Overlay Interactions → Alert popup

**Status: 🟡 PARTIAL** · registry key `alert_popup` · verification: CONFIRMED

Same wired-end-to-end chain as modal_interaction (own selector, own subtype key and alert_popup_tracking scenario id, shared _modal_interact action, evaluate_probe_interaction -> capture_tracking_during -> _compare_aep against the seeded linkClicks blueprint). PARTIAL for the same structural reasons plus a coverage hole specific to alerts: only DOM alert patterns ([role='alertdialog'], .alert-dialog, [class*='alert-modal']) already visible at probe time are matched — native window.alert()/confirm() dialogs, the most common 'alert popup', are not covered at all (the probe installs no dialog handler), and no alert-specific tracking event is asserted.

**Detection signal (what the current code looks for):**

DOM: visible "[role='alertdialog'], .alert-dialog, [class*='alert-modal']" (popup_overlay_probe.py:35), max 2 elements. Action: click the first button/link inside the alert, else the alert element (shared _modal_interact, 175-189, wired at 252-261). Evidence window: /ee/(segment/)*vN/(interact|collect) requests during action + 1.5s settle. Default prescriptive verdict: link-click XDM required (eventType 'web.webinteraction.linkclicks' or webInteraction.linkClicks object), expected eventType 'web.webinteraction.linkClicks', required field web.webInteraction.name (catalog.py:50 + comparator.py:742-813). Legacy verdict: interaction_count>0 (non-page-view, non-decisioning XDM eventType; all-rejected Edge receipts excluded).

**Detector / probe code:**
  - `backend/core/interaction/probes/popup_overlay_probe.py:35, 252-261` — alert_popup selector and subtype runner (uses _modal_interact 175-189); scenario_id alert_popup_tracking (49)
  - `backend/core/interaction/probes/popup_overlay_probe.py:93-146` — _run_selector_subtype visible-scan + per-element probe keyed interaction_filter_key='alert_popup'
  - `backend/core/interaction/probes/runner.py:385-408` — dispatch behind GATE_POPUP_OVERLAY_PROBE
  - `backend/data/audit_interaction_registry.json:363-372, 1226-1231` — registry row + scenario_filter_key alert_popup_tracking->alert_popup

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — shared probe verdict layer (prescriptive compare / AEP legacy fallback / interaction_count)
  - `backend/core/interaction/probes/beacon_capture.py:19-25, 325-398, 228-270` — AEP Edge URL capture during the click, sendBeacon recovery, Edge-receipt rejection, interaction_count
  - `backend/core/contract/blueprint/catalog.py:50, 286-315` — seeded AEP blueprint row for alert_popup (eventType web.webinteraction.linkClicks, required web.webInteraction.name)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep XDM verdict consumed by this key's row
  - `backend/util/aep_xdm_utils.py:21-30, 85-116` — Edge URL regex + link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- Native JS alert()/confirm()/prompt() dialogs are not covered — only DOM elements matching alertdialog/alert-modal patterns that are already visible at probe time (popup_overlay_probe.py:35, 105-119); such elements are rarely present during an audit (the engine's own overlay-dismissal passes run before the probe stage), so the row usually never materializes.
- No alert-specific event assertion: expected contract is the generic click linkClicks shape (catalog.py:50); custom alert-tracking eventTypes fail as missing_tracking (comparator.py:752-770).
- No AEP heal recipe: 'alert_popup_tracking' resolves to no recipe (plan.py:299-316, 259-289) — rows stamped heal_supported=False (plan.py:324-339).
- Legacy-mode false-pass exposure from any non-page-view beacon in the capture window (beacon_capture.py:258-270).

### Popup & Overlay Interactions → Tooltip

**Status: 🟡 PARTIAL** · registry key `tooltip` · verification: CONFIRMED

The only popup-family subtype whose selector matches persistent TRIGGER elements ([data-tooltip], [data-bs-toggle='tooltip'], [role='tooltip'], .tooltip), so it can actually be exercised on typical pages: hover + 300ms wait, then the standard AEP capture/verdict chain. PARTIAL because the expected AEP contract is the CLICK shape — the catalog's click template gives tooltip eventType web.webinteraction.linkClicks with default trigger 'click' (catalog.py:51, 286-315; _aep_interaction_row default event_trigger_type='click', defaults.py:459) — so hover-fired tooltip tracking using e.g. web.webinteraction.hover is positively skipped by has_web_interaction_link_click (aep_xdm_utils.py:101-102) and FAILs as missing_tracking; also title-attribute-only tooltips are not selected, and the key overlaps the separate hover_tooltip key in the hover family.

**Detection signal (what the current code looks for):**

DOM: visible "[role='tooltip'], [data-tooltip], [data-bs-toggle='tooltip'], .tooltip" (popup_overlay_probe.py:36), max 2 elements. Action: scroll into view if needed, hover the element, wait 300ms (_tooltip_interact, 191-200). Evidence window: /ee/(segment/)*vN/(interact|collect) requests during hover + 1.5s settle (beacon_capture.py:325-398). Default prescriptive verdict: requires a link-click XDM push (eventType 'web.webinteraction.linkclicks' or a webInteraction.linkClicks object) and the field web.webInteraction.name — a declared different subtype eventType (web.webinteraction.hover / .scroll / ...) never counts (aep_xdm_utils.py:101-102). Legacy verdict: any non-page-view, non-decisioning XDM eventType beacon not all-Edge-rejected (interaction_count, beacon_capture.py:258-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/popup_overlay_probe.py:36, 191-200, 262-271` — tooltip selector, hover+300ms action, and subtype runner; scenario_id tooltip_tracking (50)
  - `backend/core/interaction/probes/popup_overlay_probe.py:93-146` — _run_selector_subtype visible-scan keyed interaction_filter_key='tooltip'
  - `backend/core/interaction/probes/runner.py:385-408` — dispatch behind GATE_POPUP_OVERLAY_PROBE
  - `backend/data/audit_interaction_registry.json:373-382, 1234-1239` — registry row + scenario_filter_key tooltip_tracking->tooltip

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — shared verdict layer consuming the hover-window capture
  - `backend/core/interaction/probes/beacon_capture.py:19-25, 50-114, 325-398, 228-270` — AEP Edge URL filter, eventType interaction classification, capture with sendBeacon recovery, receipt rejection + interaction_count
  - `backend/core/contract/blueprint/catalog.py:51, 286-315` — seeded AEP blueprint row for tooltip via the click template (eventType web.webinteraction.linkClicks, required web.webInteraction.name)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict (link-click XDM requirement + eventType + required field)
  - `backend/util/aep_xdm_utils.py:21-30, 85-116` — Edge URL regex + link-click evidence rule that excludes declared hover/scroll subtypes

**Heal recipe:**
  - (none)

**Gaps:**
- Contract mismatch for a hover interaction: the blueprint expects the click linkClicks shape, so tooltip tracking fired as web.webinteraction.hover (the shape the app's own hover heal recipe deploys, plan.py:163-172) is skipped by the link-click evidence rule (aep_xdm_utils.py:101-102) and FAILs as missing_tracking.
- Title-attribute-only tooltips are not selected ([title] is used by the hover discovery collector, hover_subtype_collector.py:38, but not by this probe's selector at popup_overlay_probe.py:36).
- 300ms post-hover wait plus the 1.5s settle may miss tooltips with longer show delays; and the key duplicates coverage with the hover-family 'hover_tooltip' key, which probes the same behavior under a different gate and scenario id.
- No AEP heal recipe: 'tooltip_tracking' resolves to no recipe (plan.py:299-316); the keyword ladder's ('hover',) entry does NOT match it, and 'tooltip' is absent from _AEP_FILTER_KEY_RECIPE (only 'hover_tooltip' is mapped, plan.py:282) — rows stamped heal_supported=False (plan.py:324-339).
- Max 2 elements probed per subtype (popup_overlay_probe.py:18, 110).

### Popup & Overlay Interactions → Side drawer

**Status: 🟡 PARTIAL** · registry key `side_drawer` · verification: CONFIRMED

Dedicated selector + dedicated open/close action (_drawer_interact clicks to open when aria-expanded='false' or tag is button/a, else clicks a close control) feeding the standard AEP capture and the seeded linkClicks contract, with a subtype-keyed row. PARTIAL because the selector's ARIA trigger form requires aria-expanded='true' (an already-open drawer) — closed-drawer triggers are reachable only via class-name heuristics ([class*='drawer'], [class*='offcanvas'], [class*='side-panel'], aside[class*='slide']) that must also be visible — and the verdict asserts only the generic click contract, never that a drawer actually slid open or closed.

**Detection signal (what the current code looks for):**

DOM: visible "[class*='drawer'], [class*='offcanvas'], aside[class*='slide'], [aria-expanded='true'][aria-controls*='drawer' i], [class*='side-panel']" (popup_overlay_probe.py:37-40), max 2 elements. Action: if aria-expanded=='false' or tag in {button,a} click the element (open), else click a close control (button[aria-label*='close' i], .close, [class*='close']) or fall back to clicking the element (_drawer_interact, 202-220). Evidence window: /ee/(segment/)*vN/(interact|collect) requests during action + 1.5s settle. Default prescriptive verdict: link-click XDM push required, expected eventType 'web.webinteraction.linkClicks', required field web.webInteraction.name (catalog.py:52 + comparator.py:742-813). Legacy verdict: interaction_count>0 (non-page-view XDM eventType, Edge-rejection excluded).

**Detector / probe code:**
  - `backend/core/interaction/probes/popup_overlay_probe.py:37-40, 202-220, 272-281` — side_drawer selector, open/close interact action, and subtype runner; scenario_id side_drawer_tracking (51)
  - `backend/core/interaction/probes/popup_overlay_probe.py:93-146` — _run_selector_subtype visible-scan keyed interaction_filter_key='side_drawer'
  - `backend/core/interaction/probes/runner.py:385-408` — dispatch behind GATE_POPUP_OVERLAY_PROBE
  - `backend/data/audit_interaction_registry.json:383-392, 1242-1247` — registry row + scenario_filter_key side_drawer_tracking->side_drawer

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — shared verdict layer consuming the click-window capture
  - `backend/core/interaction/probes/beacon_capture.py:19-25, 325-398, 228-270` — AEP Edge URL capture, sendBeacon recovery, Edge-receipt rejection, interaction_count
  - `backend/core/contract/blueprint/catalog.py:52, 286-315` — seeded AEP blueprint row for side_drawer (click template: eventType web.webinteraction.linkClicks, required web.webInteraction.name)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict
  - `backend/util/aep_xdm_utils.py:21-30, 85-116` — Edge URL regex + link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- Selector/action mismatch: the ARIA trigger selector only matches aria-expanded='true' (already open), so the _drawer_interact open branch for aria-expanded=='false' (205-207) is reachable only through the class-name selectors (e.g. a visible button whose class contains 'drawer'); closed drawer panels themselves are typically display:none and filtered by is_visible() (105-114), so the probe rarely fires on real pages.
- No drawer-specific assertion (open/close state change unchecked); verdict is the generic click linkClicks contract — custom drawer-tracking eventTypes fail as missing_tracking (comparator.py:752-770).
- No AEP heal recipe: 'side_drawer_tracking' resolves to no recipe (plan.py:299-316, 259-289) — rows stamped heal_supported=False (plan.py:324-339).
- Legacy-mode false-pass exposure from any non-page-view beacon (e.g. scroll fired by the probe's own scroll-into-view) in the capture window (beacon_capture.py:258-270).

### Popup & Overlay Interactions → Full-screen overlay

**Status: 🟡 PARTIAL** · registry key `fullscreen_overlay` · verification: CONFIRMED

Dedicated selector + dismissal action (click close/dismiss control, else press Escape, else click the element) feeding the same AEP capture and seeded linkClicks contract with a subtype-keyed row. PARTIAL because it can only run against an overlay that is already displayed at probe time (selectors match the overlay/backdrop itself, with an inline-style heuristic [style*='position: fixed'][style*='inset: 0'] that misses CSS-class-styled overlays), the Escape-key dismissal path produces no click for click-handler-based tracking to fire on, and the verdict is the generic click contract with no overlay-specific event assertion.

**Detection signal (what the current code looks for):**

DOM: visible ".overlay:not([style*='display: none']), [class*='fullscreen-overlay'], [class*='modal-backdrop'], [style*='position: fixed'][style*='inset: 0']" (popup_overlay_probe.py:41-44), max 2 elements. Action: click a close control (button[aria-label*='close' i], .close, [class*='close'], [class*='dismiss']) if visible, else page.keyboard.press('Escape'), else click the element (_overlay_dismiss_interact, 222-239). Evidence window: /ee/(segment/)*vN/(interact|collect) requests during action + 1.5s settle. Default prescriptive verdict: link-click XDM push required, expected eventType 'web.webinteraction.linkClicks', required field web.webInteraction.name (catalog.py:53 + comparator.py:742-813). Legacy verdict: interaction_count>0 (non-page-view, non-decisioning XDM eventType; all-rejected Edge receipts excluded).

**Detector / probe code:**
  - `backend/core/interaction/probes/popup_overlay_probe.py:41-44, 222-239, 282-291` — fullscreen_overlay selector, dismiss action (close click / Escape / element click), and subtype runner; scenario_id fullscreen_overlay_tracking (52)
  - `backend/core/interaction/probes/popup_overlay_probe.py:93-146` — _run_selector_subtype visible-scan keyed interaction_filter_key='fullscreen_overlay'
  - `backend/core/interaction/probes/runner.py:385-408` — dispatch behind GATE_POPUP_OVERLAY_PROBE
  - `backend/data/audit_interaction_registry.json:393-402, 1250-1255` — registry row + scenario_filter_key fullscreen_overlay_tracking->fullscreen_overlay

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — shared verdict layer consuming the dismissal-window capture
  - `backend/core/interaction/probes/beacon_capture.py:19-25, 325-398, 228-270` — AEP Edge URL capture, sendBeacon recovery, Edge-receipt rejection, interaction_count
  - `backend/core/contract/blueprint/catalog.py:53, 286-315` — seeded AEP blueprint row for fullscreen_overlay (click template: eventType web.webinteraction.linkClicks, required web.webInteraction.name)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict
  - `backend/util/aep_xdm_utils.py:21-30, 85-116` — Edge URL regex + link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- Only overlays already displayed at audit time are probed; the probe never triggers one open, so most pages produce zero rows and scoped runs emit the INFO 'not found on page' row (popup_overlay_probe.py:105-119; interaction_scope.py:697-724) — and the AEP engine's own overlay-dismissal passes (aep.py:1608-1620 after the nudge phase; cta_engine.py:2930-2943 during the CTA stage, which runs before interaction_probes) tend to close any overlay before this probe runs.
- Inline-style heuristic [style*='position: fixed'][style*='inset: 0'] misses overlays styled via CSS classes/stylesheets; conversely '.overlay'/'[class*=modal-backdrop]' can match decorative backdrop divs whose click is untracked by design.
- The Escape-key dismissal branch (234-236) fires no click event, so click-handler-based overlay-close tracking cannot produce a beacon in that path — the row FAILs even on a correctly instrumented site (the element-click fallback at 237 runs only if the Escape keypress itself throws).
- No overlay-specific event assertion (generic click linkClicks contract; comparator.py:752-770) and no AEP heal recipe: 'fullscreen_overlay_tracking' resolves to no recipe (plan.py:299-316) — rows stamped heal_supported=False (plan.py:324-339).

---

## Navigation Interactions

2 WORKING · 4 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Menu navigation | 🟡 PARTIAL | CONFIRMED | A complete per-subtype path exists: dedicated selector, real click, AEP beacon capture, and a subtype-specific XDM linkClicks contract verdict (blueprint row exists for… |
| Hamburger menu | ✅ WORKING | CONFIRMED | Dedicated same-document probe: _run_hamburger_subtype clicks the toggle (aria-label/menu-class/aria-expanded selectors), the click does not reload the document, so the c… |
| Breadcrumb navigation | 🟡 PARTIAL | CONFIRMED | The subtype is fully wired (own selector, own scenario id breadcrumb_navigation_tracking, own aep_websdk blueprint row, per-click AEP capture + XDM linkClicks contract v… |
| Pagination | 🟡 PARTIAL | CONFIRMED | Link-based pagination is wired end-to-end (own selector, scenario id pagination_tracking, aep_websdk linkClicks blueprint, per-click AEP capture + contract verdict), but… |
| Sidebar navigation | 🟡 PARTIAL | CONFIRMED | Fully wired per-subtype path (own selector aside/[role='complementary']/.sidebar-nav/.sidebar links, scenario id sidebar_navigation_tracking, aep_websdk linkClicks bluep… |
| Anchor link navigation | ✅ WORKING | CONFIRMED | Dedicated same-document probe with the cleanest evidence path in the category: a[href^='#'] clicks are fragment navigations that do NOT reload the document, so the netwo… |

### Navigation Interactions → Menu navigation

**Status: 🟡 PARTIAL** · registry key `menu_navigation` · verification: CONFIRMED

A complete per-subtype path exists: dedicated selector, real click, AEP beacon capture, and a subtype-specific XDM linkClicks contract verdict (blueprint row exists for aep_websdk). But menu links typically hard-navigate, and on navigation the readable copy of alloy's sendBeacon linkClicks payload is lost: the network copy of a Blob sendBeacon has no readable body (beacon_capture.py:300-304) and _read_sendbeacon_beacons then reads the NEW document's freshly re-initialized __aepSendBeaconCapture array (beacon_capture.py:297-322; hook installed per-document via context.add_init_script, audit_browser.py:146-156), so linkClicks evidence can vanish and produce a false FAIL in the canonical navigating case. There is also no page restore after a navigating click (_run_link_subtype has no go_back, navigation_probe.py:147-212), so the 2nd probe and every later subtype/probe runs on the destination page.

**Detection signal (what the current code looks for):**

Capture window = click + 1.5s settle (beacon_capture.py:325-398), requests filtered by URL-path regex /ee/(seg/)*v\d+/(interact|collect), host-agnostic (util/aep_xdm_utils.py:16-30). Default verdict (discovery_mode default 'prescriptive', core/constants/discovery.py:4): _compare_aep requires a captured POST body with events[].xdm carrying eventType 'web.webinteraction.linkclicks' (case-insensitive) or a web.webInteraction.linkClicks object (page-view spellings and other web.webinteraction.* subtypes excluded) AND non-empty XDM field web.webInteraction.name; else FAIL with gap missing_tracking/missing_field (wrong_event is effectively unreachable for linkClicks contracts: the recovery at comparator.py:772-777 adopts the link-click pushes that has_xdm_activity already requires). Legacy fallback (discovery off): PASS iff >=1 AEP beacon whose any XDM eventType is non-page-view/non-decisioning, excluding beacons whose every Edge receipt was HTTP>=400 (AEP_HEAL_EDGE_VALIDATION default ON). DOM targeting: "nav:not([role='banner']) a[href], [role='navigation']:not([aria-label*='breadcrumb' i]) a[href]", max 2 visible links with truthy non-tel/mailto/javascript href.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:360-372` — menu_navigation dispatch inside run_navigation_probe (340-465)
  - `backend/core/interaction/probes/navigation_probe.py:27-31, 147-212` — subtype selector + _run_link_subtype: visible-link loop, href filter, click via _probe_control -> evaluate_probe_interaction
  - `backend/core/interaction/probes/runner.py:310-333` — probe batch runs run_navigation_probe behind gate_enabled(GATE_NAVIGATION_PROBE)
  - `backend/core/audit/interaction_scope.py:21, 51-65, 122-133, 501-516` — navigation_probe gate constant; in _PROBE_ENGINE_GATES so the key activates the interaction_probes stage; gate_enabled default-on when unscoped
  - `backend/data/audit_interaction_registry.json:403-412, 1081-1088` — registry row (engine_gate navigation_probe, profile light) + scenario_filter_key mapping menu_navigation_tracking -> menu_navigation

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — default prescriptive path: generate_contract('menu_navigation','aep_websdk') -> capture_tracking_during -> compare(expected, observed)
  - `backend/core/contract/blueprint/catalog.py:38, 286-315` — AEP blueprint row: eventType web.webinteraction.linkClicks, root web.webInteraction, required field 'name'
  - `backend/core/contract/comparator.py:742-813, 380-394` — _compare_aep: synthetic XDM pushes parsed from /ee POST bodies; PASS needs linkClicks evidence + eventType + web.webInteraction.name
  - `backend/util/aep_xdm_utils.py:24-30, 59-82, 85-110` — Edge URL regex, XDM POST-body parse, has_web_interaction_link_click positive-evidence rule
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 325-398` — AEP request filter + capture window with sendBeacon merge and per-URL Edge receipt statuses
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy fallback verdict: CaptureResult.interaction_count (beacon_capture.py:258-270, page-view spellings excluded 72-85)

**Heal recipe:**
  - (none)

**Gaps:**
- Navigating clicks lose alloy sendBeacon Blob payloads: hook array is per-document (audit_browser.py:146-156), read post-navigation on the new document (beacon_capture.py:297-322) -> false FAIL risk on properly instrumented menus
- No page restore after a navigating click (navigation_probe.py:147-212): later subtypes and probe stages run on the destination page
- Prescriptive verdict ignores Edge delivery receipts: response_status dropped when building ObservedTracking (prescriptive_probe.py:186), so an HTTP-400-rejected beacon can still PASS; rejection only applies in the legacy path
- 'URL after' evidence line computed BEFORE the click executes (navigation_probe.py:186-190) - always equals URL before
- target='_blank' menu links unfiltered: beacons fire in the popup page, invisible to page-scoped listeners
- Selector overlaps breadcrumbs: nav:not([role='banner']) a[href] also matches nav[aria-label='breadcrumb'] links (only the [role='navigation'] alternative excludes them)
- Max 2 controls probed per subtype (MAX_PROBES_PER_SUBTYPE, navigation_probe.py:14)
- No AEP heal recipe: menu_navigation absent from _AEP_FILTER_KEY_RECIPE and 'menu_navigation_tracking' matches no recipe keyword (core/heal/aep/plan.py:235-289) -> heal_supported False

### Navigation Interactions → Hamburger menu

**Status: ✅ WORKING** · registry key `hamburger_menu` · verification: CONFIRMED

Dedicated same-document probe: _run_hamburger_subtype clicks the toggle (aria-label/menu-class/aria-expanded selectors), the click does not reload the document, so the capture window, sendBeacon hook array, and data-layer hook all stay intact and the subtype-specific contract verdict (web.webinteraction.linkClicks + web.webInteraction.name from the aep_websdk blueprint row) consumes real captured /ee XDM evidence. The row keys as hamburger_menu with its own scenario id hamburger_menu_tracking, so it is fully distinguishable from siblings. No verdict-affecting defect identified in the primary (non-navigating toggle) case.

**Detection signal (what the current code looks for):**

Capture window = toggle click + 1.5s settle; requests filtered by /ee/(seg/)*v\d+/(interact|collect) path regex. Default prescriptive verdict: POST body events[].xdm must show eventType 'web.webinteraction.linkclicks' (case-insensitive) or a web.webInteraction.linkClicks object plus non-empty web.webInteraction.name; page-view spellings and other web.webinteraction.* subtypes never count. Legacy fallback: >=1 non-page-view AEP XDM interaction beacon, HTTP>=400-receipted beacons excluded (flag default ON). DOM targeting: "[aria-label*='menu' i], .hamburger, .hamburger-menu, button[aria-expanded][aria-controls], [class*='hamburger']", max 2 visible controls; aria-expanded state recorded as evidence.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:374-383` — hamburger_menu dispatch in run_navigation_probe
  - `backend/core/interaction/probes/navigation_probe.py:32-35, 215-269` — selector + _run_hamburger_subtype: visible-toggle loop, click, aria-expanded evidence, per-control evaluate_probe_interaction
  - `backend/core/interaction/probes/runner.py:310-333` — dispatched behind GATE_NAVIGATION_PROBE
  - `backend/data/audit_interaction_registry.json:413-422, 1089-1096` — registry row + hamburger_menu_tracking scenario mapping

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path (default): capture_tracking_during + compare against the hamburger_menu aep_websdk blueprint
  - `backend/core/contract/blueprint/catalog.py:39, 286-315` — AEP blueprint row: web.webinteraction.linkClicks, required web.webInteraction.name
  - `backend/core/contract/comparator.py:742-813` — _compare_aep XDM verdict over parsed /ee POST bodies
  - `backend/util/aep_xdm_utils.py:24-30, 85-110` — Edge URL predicate + positive linkClicks evidence rule
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — network + sendBeacon capture during the toggle (same document, so hook array persists)
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy interaction_count fallback when discovery is off

**Heal recipe:**
  - (none)

**Gaps:**
- Broad selector: [aria-label*='menu' i] can match nav containers or 'Menu' links, so a matched element may navigate and then hits the same sendBeacon-loss/no-restore edge case as the link subtypes
- Contract expects linkClicks + web.webInteraction.name for a menu TOGGLE; sites tracking menu-open with a custom eventType FAIL as wrong_event by blueprint design
- Prescriptive verdict ignores Edge delivery receipts (prescriptive_probe.py:186) - rejection only applied on the legacy path
- Max 2 controls probed per subtype
- No AEP heal recipe: key absent from _AEP_FILTER_KEY_RECIPE and 'hamburger_menu_tracking' matches no recipe keyword (core/heal/aep/plan.py:235-289)

### Navigation Interactions → Breadcrumb navigation

**Status: 🟡 PARTIAL** · registry key `breadcrumb_navigation` · verification: CONFIRMED

The subtype is fully wired (own selector, own scenario id breadcrumb_navigation_tracking, own aep_websdk blueprint row, per-click AEP capture + XDM linkClicks contract verdict), but breadcrumb links are navigating links: on document reload the readable in-page copy of alloy's sendBeacon linkClicks payload is destroyed (per-document hook array read on the NEW document, beacon_capture.py:297-322 / audit_browser.py:146-156) while the network copy is body-less for Blob bodies - a false-FAIL path in the canonical case. There is also no restore after navigation, and menu_navigation runs FIRST in the same batch and can have already navigated away, so breadcrumb probing may execute on a different page than the audited URL (and the menu selector itself also matches breadcrumb links, cross-attributing them).

**Detection signal (what the current code looks for):**

Same AEP signal as the category: capture window = click + 1.5s settle; /ee/(seg/)*v\d+/(interact|collect) URL-path regex; default prescriptive verdict requires events[].xdm eventType 'web.webinteraction.linkclicks' or a web.webInteraction.linkClicks object plus non-empty web.webInteraction.name (page views and other webinteraction subtypes excluded); legacy fallback counts non-page-view XDM interaction beacons minus HTTP>=400-receipted ones. DOM targeting: "[aria-label='breadcrumb'] a[href], .breadcrumb a[href], ol.breadcrumb a[href], nav[aria-label*='breadcrumb' i] a[href]", max 2 visible navigable-href links.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:385-397` — breadcrumb_navigation dispatch in run_navigation_probe
  - `backend/core/interaction/probes/navigation_probe.py:36-39, 147-212` — breadcrumb selector + shared _run_link_subtype click loop (href filter is_navigable_href:84-92)
  - `backend/core/interaction/probes/runner.py:310-333` — dispatched behind GATE_NAVIGATION_PROBE
  - `backend/data/audit_interaction_registry.json:423-432, 1097-1104` — registry row + breadcrumb_navigation_tracking scenario mapping

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path: capture + compare against breadcrumb_navigation aep_websdk blueprint
  - `backend/core/contract/blueprint/catalog.py:40, 286-315` — AEP blueprint row (linkClicks contract)
  - `backend/core/contract/comparator.py:742-813, 380-394` — _compare_aep verdict over XDM events parsed from captured /ee POST bodies
  - `backend/util/aep_xdm_utils.py:24-30, 59-82, 85-110` — Edge URL regex, XDM parse, linkClicks evidence rule
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture window incl. sendBeacon merge + Edge receipts
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy interaction_count fallback

**Heal recipe:**
  - (none)

**Gaps:**
- Navigating-click sendBeacon Blob loss (beacon_capture.py:297-322 + per-document init script audit_browser.py:146-156) -> false FAIL risk
- No page restore after navigation; and menu_navigation runs earlier in the same probe pass, so breadcrumbs may be probed on the wrong (destination) page
- menu_navigation's selector (nav:not([role='banner']) a[href]) also matches breadcrumb links -> subtype cross-attribution
- Prescriptive verdict ignores Edge delivery receipts (prescriptive_probe.py:186)
- 'URL after' evidence computed before the click (navigation_probe.py:186-190)
- No AEP heal recipe: key absent from _AEP_FILTER_KEY_RECIPE; 'breadcrumb_navigation_tracking' matches no recipe keyword (core/heal/aep/plan.py:235-289)

### Navigation Interactions → Pagination

**Status: 🟡 PARTIAL** · registry key `pagination` · verification: CONFIRMED

Link-based pagination is wired end-to-end (own selector, scenario id pagination_tracking, aep_websdk linkClicks blueprint, per-click AEP capture + contract verdict), but two defects narrow it: (1) the selector deliberately includes button paginators (button[aria-label='Next'/'Previous'], .page-link) yet _run_link_subtype drops every element without a truthy href (navigation_probe.py:170-171 via is_navigable_href:84-92), so button/SPA pagination is never exercised - in a scoped audit that surfaces as a misleading 'not found on page' INFO; (2) link paginators hard-navigate, hitting the shared sendBeacon-Blob-loss and no-restore edge cases, and pagination runs after menu/breadcrumb clicks that may already have left the audited page.

**Detection signal (what the current code looks for):**

Same AEP signal as the category: capture window = click + 1.5s settle; /ee/(seg/)*v\d+/(interact|collect) URL-path regex; default prescriptive verdict = events[].xdm eventType 'web.webinteraction.linkclicks' or web.webInteraction.linkClicks object + non-empty web.webInteraction.name; legacy fallback = >=1 non-page-view XDM interaction beacon minus HTTP>=400-receipted. DOM targeting: "a[aria-label*='next' i], a[aria-label*='previous' i], [role='navigation'][aria-label*='pagin' i] a[href], .pagination a[href], .page-link, button[aria-label='Next'], button[aria-label='Previous']" - but only elements with truthy href survive the filter; max 2 probed.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:399-411` — pagination dispatch in run_navigation_probe
  - `backend/core/interaction/probes/navigation_probe.py:40-45, 147-212` — pagination selector + shared _run_link_subtype; lines 170-171 skip all button-based matches (no href)
  - `backend/core/interaction/probes/runner.py:310-333` — dispatched behind GATE_NAVIGATION_PROBE
  - `backend/data/audit_interaction_registry.json:433-442, 1105-1112` — registry row + pagination_tracking scenario mapping

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path: capture + compare against pagination aep_websdk blueprint
  - `backend/core/contract/blueprint/catalog.py:41, 286-315` — AEP blueprint row (linkClicks contract, required web.webInteraction.name)
  - `backend/core/contract/comparator.py:742-813, 380-394` — _compare_aep XDM verdict
  - `backend/util/aep_xdm_utils.py:24-30, 59-82, 85-110` — Edge URL regex, XDM parse, linkClicks evidence
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture window incl. sendBeacon merge + Edge receipts
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy interaction_count fallback

**Heal recipe:**
  - (none)

**Gaps:**
- Button-based pagination never probed: selector matches buttons but the href filter drops all non-anchor elements (navigation_probe.py:40-45 vs 170-171); yields a false 'not found on page' INFO in scoped audits
- Navigating-click sendBeacon Blob loss (beacon_capture.py:297-322) -> false FAIL risk on link paginators
- No page restore after navigation; runs after menu/breadcrumb clicks so may probe the wrong page; clicking 'Next' twice compounds the drift
- Prescriptive verdict ignores Edge delivery receipts (prescriptive_probe.py:186)
- No AEP heal recipe: key absent from _AEP_FILTER_KEY_RECIPE; 'pagination_tracking' matches no recipe keyword (core/heal/aep/plan.py:235-289)

### Navigation Interactions → Sidebar navigation

**Status: 🟡 PARTIAL** · registry key `sidebar_navigation` · verification: CONFIRMED

Fully wired per-subtype path (own selector aside/[role='complementary']/.sidebar-nav/.sidebar links, scenario id sidebar_navigation_tracking, aep_websdk linkClicks blueprint row, per-click AEP capture + contract verdict), but sidebar links are navigating links and share the category's core edge cases: the readable sendBeacon linkClicks payload is lost on document reload (beacon_capture.py:297-322 reads the new document's re-initialized hook array) creating a false-FAIL path, there is no page restore after a navigating click, and this subtype runs LAST of the four link subtypes - after up to 6 prior navigating clicks - so it frequently probes a page other than the audited URL.

**Detection signal (what the current code looks for):**

Same AEP signal as the category: capture window = click + 1.5s settle; /ee/(seg/)*v\d+/(interact|collect) URL-path regex; default prescriptive verdict = events[].xdm eventType 'web.webinteraction.linkclicks' or web.webInteraction.linkClicks object + non-empty web.webInteraction.name (page views/other webinteraction subtypes excluded); legacy fallback = >=1 non-page-view XDM interaction beacon minus HTTP>=400-receipted. DOM targeting: "aside a[href], [role='complementary'] a[href], .sidebar-nav a[href], .sidebar a[href]", max 2 visible navigable-href links.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:413-425` — sidebar_navigation dispatch in run_navigation_probe
  - `backend/core/interaction/probes/navigation_probe.py:46-49, 147-212` — sidebar selector + shared _run_link_subtype click loop
  - `backend/core/interaction/probes/runner.py:310-333` — dispatched behind GATE_NAVIGATION_PROBE
  - `backend/data/audit_interaction_registry.json:443-452, 1113-1120` — registry row + sidebar_navigation_tracking scenario mapping

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path: capture + compare against sidebar_navigation aep_websdk blueprint
  - `backend/core/contract/blueprint/catalog.py:42, 286-315` — AEP blueprint row (linkClicks contract)
  - `backend/core/contract/comparator.py:742-813, 380-394` — _compare_aep XDM verdict over parsed /ee POST bodies
  - `backend/util/aep_xdm_utils.py:24-30, 59-82, 85-110` — Edge URL regex, XDM parse, linkClicks evidence
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture window incl. sendBeacon merge + Edge receipts
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy interaction_count fallback

**Heal recipe:**
  - (none)

**Gaps:**
- Navigating-click sendBeacon Blob loss (beacon_capture.py:297-322 + per-document hook, audit_browser.py:146-156) -> false FAIL risk
- Runs last of the link subtypes with no page restore anywhere in the batch - highest chance of probing the wrong page after earlier menu/breadcrumb/pagination navigations
- Prescriptive verdict ignores Edge delivery receipts (prescriptive_probe.py:186)
- 'URL after' evidence computed before the click (navigation_probe.py:186-190)
- No AEP heal recipe: key absent from _AEP_FILTER_KEY_RECIPE; 'sidebar_navigation_tracking' matches no recipe keyword (core/heal/aep/plan.py:235-289)

### Navigation Interactions → Anchor link navigation

**Status: ✅ WORKING** · registry key `anchor_link_navigation` · verification: CONFIRMED

Dedicated same-document probe with the cleanest evidence path in the category: a[href^='#'] clicks are fragment navigations that do NOT reload the document, so the network listeners, the sendBeacon hook array, and the data-layer hook all survive the interaction and the subtype-specific linkClicks contract verdict consumes real captured /ee XDM evidence. Subtype hygiene is genuinely distinct: is_valid_anchor_href (navigation_probe.py:95-108) excludes '#', '#!', SPA '#/' hash routes, and back-to-top tokens (so it cannot double-count click_to_top). Rows key as anchor_link_navigation via scenario id anchor_link_navigation_tracking. No verdict-affecting defect identified.

**Detection signal (what the current code looks for):**

Capture window = anchor click + 1.5s settle; requests filtered by /ee/(seg/)*v\d+/(interact|collect) URL-path regex (host-agnostic). Default prescriptive verdict (_compare_aep): POST body events[].xdm must show eventType 'web.webinteraction.linkclicks' (case-insensitive) or a web.webInteraction.linkClicks object plus non-empty web.webInteraction.name; page-view spellings (pageView/pageViews/page-view/page_view) and other web.webinteraction.* subtypes never count. Legacy fallback: >=1 non-page-view XDM interaction beacon, HTTP>=400-receipted beacons excluded (AEP_HEAL_EDGE_VALIDATION default ON). DOM targeting: "a[href^='#']" filtered by is_valid_anchor_href (excludes #, #!, #/ SPA routes, back-to-top tokens), max 2 visible anchors; scrollY-before recorded as evidence.

**Detector / probe code:**
  - `backend/core/interaction/probes/navigation_probe.py:427-436` — anchor_link_navigation dispatch in run_navigation_probe
  - `backend/core/interaction/probes/navigation_probe.py:50, 95-108, 272-337` — selector + is_valid_anchor_href hygiene + _run_anchor_subtype click loop
  - `backend/core/interaction/probes/runner.py:310-333` — dispatched behind GATE_NAVIGATION_PROBE
  - `backend/data/audit_interaction_registry.json:453-462, 1121-1128` — registry row + anchor_link_navigation_tracking scenario mapping

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:118-227` — contract path (default): capture + compare against anchor_link_navigation aep_websdk blueprint
  - `backend/core/contract/blueprint/catalog.py:43, 286-315` — AEP blueprint row: web.webinteraction.linkClicks, required web.webInteraction.name
  - `backend/core/contract/comparator.py:742-813, 380-394` — _compare_aep XDM verdict over /ee POST bodies
  - `backend/util/aep_xdm_utils.py:24-30, 59-82, 85-110` — Edge URL regex, XDM parse, linkClicks evidence rule
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture window; sendBeacon merge fully effective (same-document fragment navigation preserves the hook array)
  - `backend/core/interaction/probes/prescriptive_probe.py:229-253` — legacy interaction_count fallback

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:299-316, 251, 34-41` — no dedicated recipe, but scenario id 'anchor_link_navigation_tracking' keyword-matches 'link' -> falls back to the GENERIC aep_button_click_tracking recipe (not navigation-specific); the filter-key route (_AEP_FILTER_KEY_RECIPE:259-289) has no anchor_link_navigation entry

**Gaps:**
- Heal fallback is the generic button-click recipe via the 'link' keyword, not an anchor-specific rule; capability matrix additionally reports heal_supported=False for all aep_websdk keys (diagnosis_capabilities.py:89-90)
- Prescriptive verdict ignores Edge delivery receipts (prescriptive_probe.py:186) - a rejected beacon can still PASS the contract
- Contract demands linkClicks + web.webInteraction.name; alloy configs that exclude same-page hash clicks from click collection would FAIL as missing_tracking
- If earlier link subtypes navigated away, anchors are enumerated on the destination page (no restore in the batch)
- Max 2 anchors probed per page; scrollY-before evidence read once before the loop, not per anchor

---

## Gesture Interactions

> ℹ️ **Spot-verified category** — the adversarial verifier agent died on a session usage limit; the decisive
> citations for every row below were then re-read and confirmed manually in the main session (see per-row notes).

0 WORKING · 5 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Swipe | 🟡 PARTIAL | SPOT-VERIFIED | A complete per-subtype path exists: run_gesture_probe finds swipe-shaped elements, dispatches synthetic touchstart/touchmove(-120px)/touchend, and verdicts through evalu… |
| Drag and drop | 🟡 PARTIAL | SPOT-VERIFIED | This subtype has the highest simulation fidelity of the category: it uses real CDP mouse input (page.mouse.down/move(+80,+40 in 8 steps)/up at gesture_probe.py:254-272),… |
| Pinch zoom | 🟡 PARTIAL | SPOT-VERIFIED | The subtype is individually exercised (own selector, two-finger synthetic TouchEvent spread 40px->80px, own scenario id pinch_zoom_tracking) and verdicts through the ful… |
| Pull to refresh | 🟡 PARTIAL | SPOT-VERIFIED | The subtype has its own selector, synthetic downward touch-drag (+140px from the element's top region), scenario id pull_to_refresh_tracking, and the full AEP capture+co… |
| Long press | 🟡 PARTIAL | SPOT-VERIFIED | The subtype is individually exercised — touchstart, 850ms hold, touchend on elements matching long-press-shaped selectors — and verdicts through the shared AEP capture+c… |

### Gesture Interactions → Swipe

**Status: 🟡 PARTIAL** · registry key `swipe` · verification: SPOT-VERIFIED

A complete per-subtype path exists: run_gesture_probe finds swipe-shaped elements, dispatches synthetic touchstart/touchmove(-120px)/touchend, and verdicts through evaluate_probe_interaction with a real AEP blueprint (catalog.py:59 gives swipe an aep_websdk contract), so AEP /ee evidence is captured and consumed for this key. Empirically verified the TouchEvent/Touch constructors work in the exact audit context (no has_touch), so the dispatch does not throw. It is PARTIAL because the dispatched events are isTrusted=false plain TouchEvents (no PointerEvents), which pointer-event-based carousel libraries (modern Swiper/slick) ignore, and because the contract asserts the CLICK shape (eventType web.webinteraction.linkClicks + web.webInteraction.name) — a site that genuinely tracks swipes with a gesture-specific eventType fails _compare_aep's link-click gate (comparator.py:757-770) as missing_tracking.

**Detection signal (what the current code looks for):**

DOM: up to 2 visible elements matching '.swiper, .slick-slider, [class*=carousel], [class*=gallery][class*=swipe], [data-swipe]' (gesture_probe.py:31-34, cap gesture_probe.py:18). Action: synthetic isTrusted=false TouchEvent sequence touchstart -> touchmove(clientX-120) -> touchend dispatched on the element (gesture_probe.py:61-75), then 400ms wait + 1.5s capture settle. AEP evidence: requests (network + sendBeacon-hook recovery) whose URL path matches regex /ee/([^/]+/)*v\d+/(interact|collect) (util/aep_xdm_utils.py:21-30). Verdict in default prescriptive mode: PASS only if a captured XDM push has eventType 'web.webinteraction.linkClicks' (or a web.webInteraction.linkClicks object under custom/absent eventType) AND non-empty web.webInteraction.name (comparator.py:742-813; contract catalog.py:59+303-314). Legacy mode (discovery_mode!=prescriptive): PASS iff any captured beacon carries an XDM eventType that is not a page-view spelling or decisioning.proposition* and is not positively rejected by an HTTP>=400 Edge receipt (beacon_capture.py:50-85, 228-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/gesture_probe.py:31-34, 61-75, 243-252, 308-317` — Swipe selector list, synthetic touch-swipe JS, interact builder, and the swipe entry in the subtype runner map (scenario_id swipe_tracking, interaction_filter_key swipe)
  - `backend/core/interaction/probes/gesture_probe.py:167-214, 132-164, 223-375` — Shared per-subtype loop (visibility check, max 2 controls) -> _probe_control -> evaluate_probe_interaction; run_gesture_probe scope-filters subtypes via subtype_keys_for_scope
  - `backend/core/interaction/probes/runner.py:485-508` — Dispatch: gate_enabled(scope_runner, GATE_GESTURE_PROBE) guards run_gesture_probe inside the interaction_probes stage; failure emits gesture_probe_batch row
  - `backend/core/audit/interaction_scope.py:28, 51-65, 92-97, 455-477` — GATE_GESTURE_PROBE constant; gesture gate included in _PROBE_ENGINE_GATES so any gesture key in scope enables the interaction_probes stage
  - `backend/data/audit_interaction_registry.json:463-472` — Registry row: key swipe, label 'Swipe', engine_gate gesture_probe, execution_profile light, taxonomy 'Gesture Interactions'

**AEP evidence path:**
  - `backend/core/audit/engines/aep.py:2058-2077` — AEP engine runs the probe stage with audit_type='aep_websdk'; prescriptive_probe_context maps it to platform aep_websdk with prescriptive_mode ON by default (core/constants/discovery.py:4, platform_utils.py:35-46)
  - `backend/core/contract/blueprint/catalog.py:59, 288-315` — swipe has an aep_websdk blueprint row (default click template): eventType web.webinteraction.linkClicks, root web.webInteraction, required field name (element.text binding)
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — evaluate_probe_interaction generates the contract, runs capture_tracking_during around the swipe action, and applies compare(); no-blueprint AEP fallback (126-167) is NOT taken because the contract exists
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — Capture window: is_tracking_request gates on is_aep_tracking_url; request+response listeners plus window.__aepSendBeaconCapture Blob recovery; 1.5s settle
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Canonical Edge URL regex and has_web_interaction_link_click — the positive link-click XDM test the AEP comparator requires
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: FAIL missing_tracking unless a link-click XDM push exists; eventType match with linkClicks fallback; required web.webInteraction.name check
  - `backend/core/interaction/probes/beacon_capture.py:50-85, 228-270` — Legacy-mode verdict path: interaction_count counts only non-page-view/non-decisioning XDM eventTypes not rejected by an HTTP>=400 Edge receipt (AEP_HEAL_EDGE_VALIDATION default ON, env_defaults.py:136-148)

**Heal recipe:**
  - (none)

**Gaps:**
- Contract shape is borrowed from the click family: prescriptive PASS requires web.webinteraction.linkClicks XDM, so a site tracking swipes with a gesture-specific/custom eventType FAILs at comparator.py:763-770 (missing_tracking) — no gesture-shaped XDM blueprint exists
- Synthetic TouchEvents are isTrusted=false and no PointerEvents are dispatched; pointer-event-based carousel libraries (Swiper 8+, slick with pointer input) never see the gesture, so real tracking cannot fire (false FAIL risk)
- Audit context is created without has_touch (audit_browser.py:60-73, viewport 1920x1080): pages that feature-detect touch (navigator.maxTouchPoints=0) may keep swipe handlers disabled entirely
- Prescriptive path ignores Edge delivery receipts — beacon_positively_rejected is only applied in the legacy interaction_count path (beacon_capture.py:266-270), so an HTTP-400-rejected beacon can PASS the contract
- No AEP heal recipe: no gesture entry in AEP_HEAL_RECIPES, _AEP_FILTER_KEY_RECIPE, or the keyword fallback (backend/core/heal/aep/plan.py:33-210, 235-252, 259-289); resolve_aep_recipe('swipe_tracking') returns None, and heal_supported is False for all aep_websdk keys (diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: synthetic TouchEvent dispatch for swipe/pinch/pull/long-press vs real CDP mouse for drag (gesture_probe.py:243-305), click-template linkClicks contracts (catalog.py:59-63).

### Gesture Interactions → Drag and drop

**Status: 🟡 PARTIAL** · registry key `drag_and_drop` · verification: SPOT-VERIFIED

This subtype has the highest simulation fidelity of the category: it uses real CDP mouse input (page.mouse.down/move(+80,+40 in 8 steps)/up at gesture_probe.py:254-272), producing trusted events that native draggable/sortable handlers can receive, and it verdicts through the shared AEP capture+contract path with its own blueprint row (catalog.py:60). PARTIAL because the AEP assertion is still the click contract — PASS requires web.webinteraction.linkClicks XDM with web.webInteraction.name (comparator.py:742-813) — so drag tracking emitted under a drag-specific eventType FAILs as missing_tracking, and touch-based sortable widgets are not exercised at all (mouse-only simulation).

**Detection signal (what the current code looks for):**

DOM: up to 2 visible elements matching "[draggable='true'], [class*=sortable] [class*=handle], [class*=drag-handle], [data-draggable]" (gesture_probe.py:35-38). Action: trusted mouse drag via page.mouse — move to element center, mouse.down, move(+80px,+40px, 8 steps), mouse.up; click fallback if no bounding box (gesture_probe.py:254-272), then 400ms wait + 1.5s capture settle. AEP evidence: URL path regex /ee/([^/]+/)*v\d+/(interact|collect) on network + sendBeacon-recovered requests (util/aep_xdm_utils.py:21-30, beacon_capture.py:19-35). Prescriptive verdict (default ON): PASS only with XDM eventType 'web.webinteraction.linkClicks' (or webInteraction.linkClicks object) plus non-empty web.webInteraction.name (comparator.py:742-813). Legacy verdict: any non-page-view/non-decisioning XDM eventType not all-rejected by HTTP>=400 receipts (beacon_capture.py:50-85, 228-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/gesture_probe.py:35-38, 254-272, 318-327` — Drag-and-drop selector list, real page.mouse drag interact builder (down -> 8-step move -> up), and the drag_and_drop entry in the subtype runner map (scenario_id drag_and_drop_tracking)
  - `backend/core/interaction/probes/gesture_probe.py:167-214, 132-164, 223-375` — Shared per-subtype loop (visible-only, MAX_PROBES_PER_SUBTYPE=2) -> _probe_control -> evaluate_probe_interaction with interaction_filter_key=drag_and_drop
  - `backend/core/interaction/probes/runner.py:485-508` — Dispatch behind gate_enabled(scope_runner, GATE_GESTURE_PROBE) in the interaction_probes stage
  - `backend/core/audit/interaction_scope.py:28, 51-65, 455-477` — gesture_probe gate constant and inclusion in _PROBE_ENGINE_GATES for stage enablement
  - `backend/data/audit_interaction_registry.json:473-482` — Registry row: key drag_and_drop, label 'Drag and drop', engine_gate gesture_probe, execution_profile light

**AEP evidence path:**
  - `backend/core/audit/engines/aep.py:2058-2077` — Probe stage invoked with audit_type='aep_websdk' -> platform aep_websdk, prescriptive_mode ON by default (DEFAULT_DISCOVERY_MODE='prescriptive', core/constants/discovery.py:4)
  - `backend/core/contract/blueprint/catalog.py:60, 288-315` — drag_and_drop aep_websdk blueprint: eventType web.webinteraction.linkClicks, required web.webInteraction.name (generator.py:102-110 builds the required path)
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — Contract generation + capture_tracking_during around the mouse drag + compare(); blueprint exists so the AEP no-blueprint fallback (126-167) is bypassed
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP-filtered request/response capture with sendBeacon Blob recovery during the drag window
  - `backend/core/contract/comparator.py:742-813` — _compare_aep link-click XDM gate, eventType match, required-field check producing PASS/FAIL + gap_code
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex and positive link-click XDM evidence rule consumed by the comparator

**Heal recipe:**
  - (none)

**Gaps:**
- AEP assertion is the borrowed click contract (web.webinteraction.linkClicks + name): drag tracking emitted under a drag-specific/custom eventType FAILs missing_tracking at comparator.py:763-770; no drag-shaped XDM blueprint
- Mouse-only simulation: touch-driven sortable/drag widgets (mobile-style lists) are never exercised; no HTML5 DataTransfer assertion either — the probe only measures beacons, not whether a drop actually completed
- No drop-target awareness: the fixed +80/+40px move may not land on a valid drop zone, so drop-completion tracking (fired on 'drop') may never trigger even where implemented
- Prescriptive path ignores Edge delivery receipts (rejection check only in legacy interaction_count, beacon_capture.py:266-270)
- No AEP heal recipe for this key (backend/core/heal/aep/plan.py:33-210, 259-289 contain no gesture entries; heal_supported always False for aep_websdk, diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: synthetic TouchEvent dispatch for swipe/pinch/pull/long-press vs real CDP mouse for drag (gesture_probe.py:243-305), click-template linkClicks contracts (catalog.py:59-63).

### Gesture Interactions → Pinch zoom

**Status: 🟡 PARTIAL** · registry key `pinch_zoom` · verification: SPOT-VERIFIED

The subtype is individually exercised (own selector, two-finger synthetic TouchEvent spread 40px->80px, own scenario id pinch_zoom_tracking) and verdicts through the full AEP capture+contract path with its own blueprint (catalog.py:61); constructor availability in the audit context was verified empirically. PARTIAL because two-finger pinch recognition in real widgets (Leaflet, image viewers) runs on trusted touch/pointer streams with gesture math that isTrusted=false dispatched events rarely satisfy, the desktop no-touch context (maxTouchPoints=0) often disables pinch handlers outright, and the PASS contract demands click-shaped linkClicks XDM rather than any zoom/gesture eventType (comparator.py:742-813).

**Detection signal (what the current code looks for):**

DOM: up to 2 visible elements matching "[class*=pinch], [class*=map] canvas, .leaflet-container, [class*=image-viewer], [data-pinch-zoom]" (gesture_probe.py:39-42). Action: synthetic two-touch TouchEvents — touchstart with fingers ±40px from center, touchmove spreading to ±80px, touchend (gesture_probe.py:77-95), then 400ms wait + 1.5s capture settle. AEP evidence: URL path regex /ee/([^/]+/)*v\d+/(interact|collect) (util/aep_xdm_utils.py:21-30) over network + sendBeacon-recovered requests. Prescriptive verdict (default): PASS only with XDM eventType 'web.webinteraction.linkClicks' (or webInteraction.linkClicks object) and non-empty web.webInteraction.name. Legacy verdict: any non-page-view/non-decisioning XDM eventType not positively rejected by HTTP>=400 Edge receipts (beacon_capture.py:50-85, 228-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/gesture_probe.py:39-42, 77-95, 274-283, 328-337` — Pinch selector list, two-finger synthetic pinch-out JS, interact builder, and the pinch_zoom entry in the subtype runner map (scenario_id pinch_zoom_tracking)
  - `backend/core/interaction/probes/gesture_probe.py:167-214, 132-164, 223-375` — Shared per-subtype loop and _probe_control -> evaluate_probe_interaction with interaction_filter_key=pinch_zoom
  - `backend/core/interaction/probes/runner.py:485-508` — Dispatch behind GATE_GESTURE_PROBE in the interaction_probes stage
  - `backend/core/audit/interaction_scope.py:28, 51-65, 455-477` — Gate constant + probe-gate scope wiring
  - `backend/data/audit_interaction_registry.json:483-492` — Registry row: key pinch_zoom, label 'Pinch zoom', engine_gate gesture_probe, execution_profile light

**AEP evidence path:**
  - `backend/core/audit/engines/aep.py:2058-2077` — Probe stage runs with audit_type='aep_websdk' (platform aep_websdk, prescriptive default ON)
  - `backend/core/contract/blueprint/catalog.py:61, 288-315` — pinch_zoom aep_websdk blueprint row: eventType web.webinteraction.linkClicks, required web.webInteraction.name
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — Contract + capture_tracking_during around the pinch action + compare()
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP Edge-filtered capture window incl. sendBeacon Blob recovery
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict: link-click XDM gate + eventType + required-field checks
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex and link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- Click-shaped contract: pinch/zoom tracking with a zoom-specific eventType FAILs missing_tracking (comparator.py:763-770); no gesture-shaped XDM blueprint
- Synthetic isTrusted=false TouchEvents with a single 40px->80px move step rarely satisfy real pinch recognizers (Leaflet/photo viewers compute scale across continuous trusted touch/pointer streams); analytics wired to real zoom events is likely unreachable (false FAIL)
- No has_touch in the audit context (audit_browser.py:60-73): touch-feature-detected pinch handlers may be disabled on the desktop 1920x1080 profile
- Selector heuristics ([class*=pinch], [class*=map] canvas) are substring guesses; canvas-based maps that track zoom via their own API events are matched by DOM but the gesture never reaches the library
- No AEP heal recipe (backend/core/heal/aep/plan.py: no gesture entries; heal_supported False for aep_websdk, diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: synthetic TouchEvent dispatch for swipe/pinch/pull/long-press vs real CDP mouse for drag (gesture_probe.py:243-305), click-template linkClicks contracts (catalog.py:59-63).

### Gesture Interactions → Pull to refresh

**Status: 🟡 PARTIAL** · registry key `pull_to_refresh` · verification: SPOT-VERIFIED

The subtype has its own selector, synthetic downward touch-drag (+140px from the element's top region), scenario id pull_to_refresh_tracking, and the full AEP capture+contract verdict with a dedicated blueprint row (catalog.py:62). PARTIAL because pull-to-refresh is effectively a mobile-app/mobile-web pattern that is almost never active on the desktop 1920x1080 no-touch audit context, the fallback selector 'main[class*=scroll]' matches generic containers with no PTR behavior (probing dispatches touches that nothing consumes), and the PASS contract is click-shaped linkClicks XDM rather than a refresh/gesture eventType.

**Detection signal (what the current code looks for):**

DOM: up to 2 visible elements matching "[class*=pull-to-refresh], [data-pull-refresh], [class*=ptr], main[class*=scroll]" (gesture_probe.py:43-46). Action: synthetic single-touch TouchEvents from a point near the element top (min(height*0.2, 80px)) — touchstart -> touchmove(+140px down) -> touchend (gesture_probe.py:97-111), then 500ms wait + 1.5s capture settle. AEP evidence: URL path regex /ee/([^/]+/)*v\d+/(interact|collect) over network + sendBeacon-recovered requests (util/aep_xdm_utils.py:21-30, beacon_capture.py:19-35). Prescriptive verdict (default): PASS only with XDM eventType 'web.webinteraction.linkClicks' (or webInteraction.linkClicks object) and non-empty web.webInteraction.name (comparator.py:742-813). Legacy verdict: any non-page-view/non-decisioning XDM eventType not all-rejected by HTTP>=400 receipts (beacon_capture.py:50-85, 228-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/gesture_probe.py:43-46, 97-111, 285-294, 338-347` — Pull-to-refresh selector list, synthetic downward touch-drag JS, interact builder, and the pull_to_refresh entry in the subtype runner map (scenario_id pull_to_refresh_tracking)
  - `backend/core/interaction/probes/gesture_probe.py:167-214, 132-164, 223-375` — Shared subtype loop (visible-only, max 2) -> _probe_control -> evaluate_probe_interaction with interaction_filter_key=pull_to_refresh
  - `backend/core/interaction/probes/runner.py:485-508` — Dispatch behind GATE_GESTURE_PROBE in the interaction_probes stage
  - `backend/core/audit/interaction_scope.py:28, 51-65, 455-477` — Gate constant + probe-gate scope wiring enabling the stage when this key is in scope
  - `backend/data/audit_interaction_registry.json:493-502` — Registry row: key pull_to_refresh, label 'Pull to refresh', engine_gate gesture_probe, execution_profile light

**AEP evidence path:**
  - `backend/core/audit/engines/aep.py:2058-2077` — Probe stage invoked with audit_type='aep_websdk' (platform aep_websdk, prescriptive_mode default ON)
  - `backend/core/contract/blueprint/catalog.py:62, 288-315` — pull_to_refresh aep_websdk blueprint row: eventType web.webinteraction.linkClicks, required web.webInteraction.name
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — Contract + capture_tracking_during around the pull gesture + compare()
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP Edge-filtered capture window incl. sendBeacon Blob recovery
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict: link-click XDM gate + eventType + required-field checks
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex and link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- Pattern/context mismatch: PTR needs an overscrolled-at-top touch scroll container; on the desktop 1920x1080 no-touch context (audit_browser.py:60-73) PTR libraries are typically inactive, so the gesture has nothing to trigger
- 'main[class*=scroll]' fallback selector matches generic scroll containers with no PTR behavior — the probe reports FAIL rows for elements that were never PTR widgets (and suppresses the scoped 'not found on page' INFO row that would otherwise be emitted, interaction_scope.py:662-725)
- Click-shaped contract: refresh tracking under a custom eventType FAILs missing_tracking (comparator.py:763-770)
- Synthetic isTrusted=false TouchEvents without real overscroll physics rarely satisfy PTR recognizers
- No AEP heal recipe (backend/core/heal/aep/plan.py: no gesture entries; heal_supported False for aep_websdk, diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: synthetic TouchEvent dispatch for swipe/pinch/pull/long-press vs real CDP mouse for drag (gesture_probe.py:243-305), click-template linkClicks contracts (catalog.py:59-63).

### Gesture Interactions → Long press

**Status: 🟡 PARTIAL** · registry key `long_press` · verification: SPOT-VERIFIED

The subtype is individually exercised — touchstart, 850ms hold, touchend on elements matching long-press-shaped selectors — and verdicts through the shared AEP capture+contract path with its own blueprint (catalog.py:63) and scenario id long_press_tracking. PARTIAL because two of its four selector heuristics ([oncontextmenu], [class*=context-menu]) depend on a contextmenu event that browsers synthesize only from REAL long-press/right-click input — dispatched touch events never produce it, so those handlers can't fire; timer-based JS long-press implementations may also require trusted/pointer events. The PASS contract is again click-shaped linkClicks XDM, failing sites that track long-press under its own eventType (comparator.py:742-813).

**Detection signal (what the current code looks for):**

DOM: up to 2 visible elements matching "[data-long-press], [class*=long-press], [class*=context-menu], [oncontextmenu]" (gesture_probe.py:47-50). Action: synthetic TouchEvent touchstart, await 850ms, touchend (gesture_probe.py:113-127), then 200ms wait + 1.5s capture settle. NOTE: no contextmenu or PointerEvent is dispatched. AEP evidence: URL path regex /ee/([^/]+/)*v\d+/(interact|collect) over network + sendBeacon-recovered requests (util/aep_xdm_utils.py:21-30, beacon_capture.py:19-35). Prescriptive verdict (default): PASS only with XDM eventType 'web.webinteraction.linkClicks' (or webInteraction.linkClicks object) and non-empty web.webInteraction.name (comparator.py:742-813). Legacy verdict: any non-page-view/non-decisioning XDM eventType not all-rejected by HTTP>=400 Edge receipts (beacon_capture.py:50-85, 228-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/gesture_probe.py:47-50, 113-127, 296-305, 348-357` — Long-press selector list, synthetic touchstart/850ms-hold/touchend JS, interact builder, and the long_press entry in the subtype runner map (scenario_id long_press_tracking)
  - `backend/core/interaction/probes/gesture_probe.py:167-214, 132-164, 223-375` — Shared subtype loop -> _probe_control -> evaluate_probe_interaction with interaction_filter_key=long_press
  - `backend/core/interaction/probes/runner.py:485-508` — Dispatch behind GATE_GESTURE_PROBE in the interaction_probes stage
  - `backend/core/audit/interaction_scope.py:28, 51-65, 455-477` — Gate constant + probe-gate scope wiring
  - `backend/data/audit_interaction_registry.json:503-512` — Registry row: key long_press, label 'Long press', engine_gate gesture_probe, execution_profile light

**AEP evidence path:**
  - `backend/core/audit/engines/aep.py:2058-2077` — Probe stage invoked with audit_type='aep_websdk' (platform aep_websdk, prescriptive_mode default ON via DEFAULT_DISCOVERY_MODE='prescriptive')
  - `backend/core/contract/blueprint/catalog.py:63, 288-315` — long_press aep_websdk blueprint row: eventType web.webinteraction.linkClicks, required web.webInteraction.name
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — Contract + capture_tracking_during around the long-press action + compare(); AEP no-blueprint fallback (126-167) bypassed because the contract exists
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 297-322, 325-398` — AEP Edge-filtered capture window incl. sendBeacon Blob recovery and per-URL Edge receipt statuses
  - `backend/core/contract/comparator.py:742-813` — _compare_aep verdict: link-click XDM gate + eventType + required-field checks
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL regex and link-click XDM evidence rule

**Heal recipe:**
  - (none)

**Gaps:**
- contextmenu-based targets ([oncontextmenu], [class*=context-menu]) are unreachable: dispatched TouchEvents never make the browser synthesize a contextmenu event, so those handlers (and their tracking) cannot fire — a real-input simulation (mouse right-click or CDP touch with gesture recognition) is missing
- Click-shaped contract: long-press tracking under a custom eventType FAILs missing_tracking (comparator.py:763-770); no gesture-shaped XDM blueprint
- isTrusted=false touch dispatch and no PointerEvents: pointer-based long-press recognizers never trigger
- Prescriptive path ignores Edge delivery receipts (rejection only applied in legacy interaction_count, beacon_capture.py:266-270)
- No AEP heal recipe (backend/core/heal/aep/plan.py:33-210, 259-289 have no gesture entries; heal_supported False for aep_websdk, diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: synthetic TouchEvent dispatch for swipe/pinch/pull/long-press vs real CDP mouse for drag (gesture_probe.py:243-305), click-template linkClicks contracts (catalog.py:59-63).

---

## Media Interactions

> ℹ️ **Spot-verified category** — the adversarial verifier agent died on a session usage limit; the decisive
> citations for every row below were then re-read and confirmed manually in the main session (see per-row notes).

1 WORKING · 5 PARTIAL · 0 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Hero banner interaction | ✅ WORKING | SPOT-VERIFIED | hero_banner is a heavy-profile cta_tracking key: any hero-classified CTA is physically clicked by the full AEP CTA engine, which windows /ee beacons per click, recovers… |
| Carousel/slider | 🟡 PARTIAL | SPOT-VERIFIED | A dedicated probe exists: it clicks up to 2 visible carousel next-controls and runs the shared AEP beacon-capture verdict keyed to carousel_slider (own selectors, scenar… |
| Video play/pause | 🟡 PARTIAL | SPOT-VERIFIED | The probe genuinely toggles playback on native <video> elements via JS el.play()/el.pause() (hero_media_probe.py:186-203) and runs the shared AEP capture verdict keyed v… |
| Image zoom | 🟡 PARTIAL | SPOT-VERIFIED | Dedicated selector set and click action exist, wired end-to-end through the shared AEP beacon-capture verdict and keyed image_zoom (scenario_id image_zoom_tracking, blue… |
| Lightbox interaction | 🟡 PARTIAL | SPOT-VERIFIED | Dedicated open-then-close action exists (_lightbox_interact clicks the trigger, waits 500ms, closes via close-button else Escape) wired through the shared AEP capture ve… |
| Gallery interaction | 🟡 PARTIAL | SPOT-VERIFIED | The probe exists and is subtype-keyed (scenario_id gallery_interaction_tracking) but reuses _lightbox_interact on the broadest selector set of the family ('.gallery a, .… |

### Media Interactions → Hero banner interaction

**Status: ✅ WORKING** · registry key `hero_banner` · verification: SPOT-VERIFIED

hero_banner is a heavy-profile cta_tracking key: any hero-classified CTA is physically clicked by the full AEP CTA engine, which windows /ee beacons per click, recovers sendBeacon Blob bodies, discards Edge-rejected receipts, and issues a strict per-row verdict (PASS only for eventType web.webinteraction.linkClicks with linkClicks.value=1; destination page-views can never pass). The row is attributed to hero_banner via the discovery/placement/label ladder (_aep_cta_subtype_key), joins scenario_results at aep.py:824-832, and survives scope filtering. No defect found in the chain; prescriptive mode additionally force-FAILs any row lacking link-click XDM (prescriptive_probe.py:512-546, 636-639).

**Detection signal (what the current code looks for):**

Click-window beacons (3s BUTTON_CLICK_WINDOW_SECS + sendBeacon merge) whose URL path matches the host-agnostic regex /ee/(?:[^/]+/)*v\d+/(?:interact|collect) (util/aep_xdm_utils.py:21). PASS requires an XDM event with eventType == 'web.webinteraction.linkClicks' AND web.webInteraction.linkClicks.value == 1 carried in positively link-click-shaped XDM (page-view spellings pageView/pageViews/page-view/page_view excluded; payloads declaring a different web.webinteraction.* subtype such as scroll rejected). One-of-two matches = WARN; a page-view Edge call on a NON-navigating click = WARN 'wrongly tracked'; nothing = FAIL. Beacons whose every observed Edge receipt is HTTP>=400 are dropped (flag AEP_HEAL_EDGE_VALIDATION, default ON, env_defaults.py:136). Hero attribution signal: discovery placement blob regex (hero|banner|jumbotron|masthead|promo|cta-section|call-to-action|above-fold|splash) or upper-viewport heuristic, else 'hero'/'banner' in the label.

**Detector / probe code:**
  - `backend/core/interaction/cta_engine.py:2569-2610` — AEP CTA engine entry run_cta_tracking_analysis_with_page: clicks CTAs on the live page and windows /ee hits per click
  - `backend/core/interaction/cta_engine.py:2840-2850` — Candidate collection via collect_merged_cta_button_entries (494-523) with cta_filter_keys; scoped hero_banner audits filter the discovery inventory per key (util/inventory_utils.py:450-513, 265-285)
  - `backend/core/interaction/cta_engine.py:226-300` — _aep_cta_subtype_key resolution ladder stamping the row hero_banner: inventory key -> interaction_kind -> registry resolver over placement_id/link_kind/nav_role -> 'hero'/'banner' label keyword (279-286) -> tag fallback; applied per row at 3225-3231
  - `backend/core/interaction/cta_placement.py:28-88` — DOM placement classifier returning 'hero_banner' (class-blob regex 52-54, upper-viewport heuristic 66-85); stamped into discovery by link_collector.py:190-191 and button_collector.py:128-129
  - `backend/core/audit/interaction_scope.py:373-390` — full_cta_tracking_enabled: hero_banner's heavy execution_profile turns on the CTA pipeline stage (presets.py:105-111, time-bounded 57-74)
  - `backend/core/constants/audit_interaction_registry.json:514-522, 1474-1480` — Registry row (engine_gate cta_tracking, profile heavy) + placement_filter_key mapping hero_banner->hero_banner consumed by resolve_filter_key (interaction_filter_mappings.py:311-319)

**AEP evidence path:**
  - `backend/util/aep_xdm_utils.py:21-30` — Canonical Edge URL predicate _AEP_EDGE_PATH_RE used as the engine's _is_aep_url gate (cta_engine.py:2606-2609)
  - `backend/core/interaction/cta_engine.py:2750-2772` — POST /ee request listener parsing XDM eventType, webInteraction name/URL, linkClicks.value per beacon into the capture buffer
  - `backend/core/interaction/cta_engine.py:3083-3113` — Click-window [t0,t1] filtering; only payloads with positive link-click XDM kept (aep_post_data_is_link_click_evidence, util/aep_xdm_utils.py:85-136); dedupe; Edge-rejected hits dropped (3104)
  - `backend/core/interaction/cta_engine.py:2481-2519` — _read_sendbeacon_aep_hits: recovers alloy /collect sendBeacon Blob bodies from window.__aepSendBeaconCapture (hook: core/audit/sendbeacon_hook.py) and merges them into the click window (3083)
  - `backend/core/interaction/cta_engine.py:2522-2554, 2776-2790` — Edge delivery-receipt validation: best (lowest) HTTP status per URL; every-receipt>=400 disqualifies the beacon, gated by AEP_HEAL_EDGE_VALIDATION
  - `backend/core/interaction/cta_engine.py:3154-3192` — Verdict ladder: PASS = matched eventType + linkClicks.value=1; single match = WARN; page-view on non-navigating click = WARN wrongly-tracked; none = FAIL; URL-mismatch downgrade 3185-3192
  - `backend/core/interaction/probes/prescriptive_probe.py:512-546, 566-640` — Prescriptive enrichment preserves the hero_banner key (571-573) and always downgrades to FAIL when no link-click XDM was captured

**Heal recipe:**
  - `backend/core/heal/aep/plan.py:268` — _AEP_FILTER_KEY_RECIPE maps hero_banner -> aep_button_click_tracking
  - `backend/core/heal/aep/plan.py:34-41` — aep_button_click_tracking recipe: alloy sendEvent rule, eventType web.webinteraction.linkClicks, click trigger, XDM data element
  - `backend/core/heal/aep/plan.py:251, 299-316` — Emitted scenario ids aep_cta_N resolve via the 'cta' keyword fallback, so rows stamp heal_supported=True (319-339, applied aep.py:869-871)
  - `backend/core/contract/blueprint/defaults.py:509, 516-531` — aep_websdk blueprint row for hero_banner (linkClicks contract) feeding prescriptive contracts and Define-Goals labels (core/contract/goal_generator.py:22)

**Gaps:**
- hero_banner attribution is a DOM/label heuristic (cta_placement.py:52-54 class-blob regex, 66-85 upper-viewport fallback; cta_engine.py:279-286 label keywords) — a hero CTA with plain class names outside the upper viewport is classified button_click/text_link, so its verdict lands on a sibling key instead of this row
- Non-prescriptive verdict never compares the captured webInteraction.name/URL against the clicked hero CTA's label/href — the fields are extracted (cta_engine.py:2759-2769) but only surfaced as evidence text, so a linkClicks beacon from any concurrent rule satisfies the row
- Registry maps hero_banner's issue type to generic 'Button / CTA' (core/constants/audit_interaction_registry.json:1858-1863); heal deploys the generic button-click rule, not a hero-scoped selector

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

### Media Interactions → Carousel/slider

**Status: 🟡 PARTIAL** · registry key `carousel_slider` · verification: SPOT-VERIFIED

A dedicated probe exists: it clicks up to 2 visible carousel next-controls and runs the shared AEP beacon-capture verdict keyed to carousel_slider (own selectors, scenario_id carousel_slider_tracking, interaction_filter_key). But in the default (non-prescriptive) mode the PASS rule is generic — ANY non-page-view /ee XDM eventType in the click+1.5s window counts (beacon_capture.py:257-270) — with no carousel-specific assertion; the probe's own scroll_control_into_view_if_needed runs INSIDE the capture window (hero_media_probe.py:177), so a site scroll-depth beacon (web.webinteraction.scroll) fired by that scroll false-passes the row — the exact false-pass documented and fixed for the CTA path (util/aep_xdm_utils.py:91-93) but not for probes. Prescriptive mode instead compares to a web.webinteraction.linkClicks click contract (catalog.py:54, 286-315).

**Detection signal (what the current code looks for):**

DOM targeting: '.swiper-button-next, .slick-next, [aria-label=\'Next\'], [data-slide=\'next\'], [class*=\'carousel\'] button[class*=\'next\' i]' (max 2 visible controls). Action: scroll-into-view + click + 400ms. AEP evidence: beacons captured during the action + 1.5s settle whose URL path matches /ee/(?:[^/]+/)*v\d+/(?:interact|collect); legacy PASS iff >=1 beacon parses events[].xdm.eventType that is NOT a page view (pageView/pageViews/page-view/page_view, separator-stripped) or decisioning.propositionDisplay/Fetch, and is not positively rejected by an all-HTTP>=400 Edge receipt (AEP_HEAL_EDGE_VALIDATION default ON). No carousel-specific eventType/name is asserted. In prescriptive discovery_mode the expected contract is eventType=web.webinteraction.linkClicks with web.webInteraction name/URL bindings.

**Detector / probe code:**
  - `backend/core/interaction/probes/hero_media_probe.py:30-34, 53-54` — carousel_slider selector set and scenario id carousel_slider_tracking
  - `backend/core/interaction/probes/hero_media_probe.py:99-146` — _run_selector_subtype: iterates visible matches (MAX_PROBES_PER_SUBTYPE=2, line 18), labels the control, runs the probe per control
  - `backend/core/interaction/probes/hero_media_probe.py:175-184, 228-238` — _click_interact action (scroll into view + click + 400ms wait) wired to carousel_slider
  - `backend/core/interaction/probes/runner.py:410-433` — Dispatch behind gate_enabled(GATE_HERO_MEDIA_PROBE) (interaction_scope.py:25, 68-73, 501-516); AEP pipeline stage aep.py:2058-2073 via presets.py:124-129
  - `backend/core/interaction/probes/hero_media_probe.py:149-152, 168-171` — Scope filter: subtype runs only when carousel_slider is in interaction_scope (probe_common.py:175-183); unscoped audits run all 5 subtypes

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — evaluate_probe_interaction: legacy verdict PASS iff CaptureResult.interaction_count>0 (229-242, status default probe_common.py:159); prescriptive path compares generate_contract vs observed beacons (118-227) with AEP no-blueprint legacy fallback (126-167)
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 325-398` — is_tracking_request /ee URL filter + capture_tracking_during: request/response listeners, Edge receipt statuses, sendBeacon Blob recovery merge (384-394)
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 173-194, 228-245, 257-270` — interaction_count: counts only beacons whose XDM eventType is a real interaction (page-view spellings and decisioning.proposition* excluded) and not positively rejected by HTTP>=400 Edge receipts
  - `backend/core/contract/blueprint/catalog.py:54, 286-315` — aep_websdk blueprint row for carousel_slider (event_type web.webinteraction.linkClicks) enabling the prescriptive contract compare
  - `backend/core/constants/audit_interaction_registry.json:524-532, 1258-1264` — Registry row (hero_media_probe gate, light profile) + scenario_filter_key carousel_slider_tracking -> carousel_slider consumed at emit time (aep.py:860, interaction_filter_mappings.py:293-338)

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: carousel_slider absent from _AEP_FILTER_KEY_RECIPE (backend/core/heal/aep/plan.py:259-289) and scenario id carousel_slider_tracking matches no exact/alias/keyword recipe (plan.py:299-316), so rows stamp heal_supported=False (aep.py:869-871)
- Legacy verdict has no carousel-specific payload assertion — any non-page-view /ee event in the window passes; the probe's own scroll-into-view can fire the site's scroll beacon inside the capture window and false-pass (scroll happens inside the captured action, hero_media_probe.py:177)
- Only 2 controls tested per page (MAX_PROBES_PER_SUBTYPE, hero_media_probe.py:18); swipe/drag carousels without next-buttons are never exercised (selector targets arrow buttons only)
- Prescriptive contract models a carousel advance as a linkClicks click (catalog.py:54), so a site tracking carousel interaction under a custom eventType gets a wrong_event gap despite tracking

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

### Media Interactions → Video play/pause

**Status: 🟡 PARTIAL** · registry key `video_play_pause` · verification: SPOT-VERIFIED

The probe genuinely toggles playback on native <video> elements via JS el.play()/el.pause() (hero_media_probe.py:186-203) and runs the shared AEP capture verdict keyed video_play_pause. Two weaknesses: (1) for iframe[src*='youtube'/'vimeo'] targets it merely clicks the cross-origin iframe — the host page's alloy cannot observe that click, so only sites instrumented via the YT/Vimeo player APIs can ever emit a beacon; (2) the verdict is the generic any-non-page-view-eventType counter with no media.* XDM recognition — Adobe's standard Media Analytics eventTypes are neither required for PASS (any event counts) nor accepted by the prescriptive contract, which models play/pause as a web.webinteraction.linkClicks click (catalog.py:55), flagging correctly instrumented media sites wrong_event.

**Detection signal (what the current code looks for):**

DOM targeting: 'video, .video-player, [class*=\'video-player\'], iframe[src*=\'youtube\'], iframe[src*=\'vimeo\'] ' (max 2 visible). Action: for tag=='video' JS 'el.paused ? el.play() : el.pause()' + 500ms; otherwise element click. AEP evidence: same shared window — beacons with URL path /ee/(?:[^/]+/)*v\d+/(?:interact|collect) whose events[].xdm.eventType is not a page view or decisioning.proposition*, not Edge-rejected (HTTP>=400 receipts). No media.play/pause/media.* eventType assertion; play vs pause is not distinguished (one toggle per control). Prescriptive contract expects eventType=web.webinteraction.linkClicks.

**Detector / probe code:**
  - `backend/core/interaction/probes/hero_media_probe.py:35-38, 56` — video_play_pause selector set and scenario id video_play_pause_tracking
  - `backend/core/interaction/probes/hero_media_probe.py:186-203, 239-248` — _video_interact: JS play/pause toggle for <video>, plain click for player containers/iframes; 500ms settle
  - `backend/core/interaction/probes/hero_media_probe.py:99-146` — _run_selector_subtype control loop (visibility check, tag/label read, per-control probe)
  - `backend/core/interaction/probes/runner.py:410-433` — hero_media batch dispatch behind GATE_HERO_MEDIA_PROBE; platform/prescriptive context from runner.py:110-118 (audit_type aep_websdk set by aep.py:2064-2072)

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — Shared verdict layer: legacy interaction_count PASS/FAIL or blueprint-contract compare
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 50-85, 257-270, 325-398` — /ee URL filter, XDM eventType interaction classification (page-view/decisioning excluded), Edge-receipt rejection, sendBeacon merge, interaction_count
  - `backend/core/contract/blueprint/catalog.py:55, 286-315` — aep_websdk blueprint row for video_play_pause (web.webinteraction.linkClicks click contract)
  - `backend/core/constants/audit_interaction_registry.json:533-541, 1266-1272` — Registry row + scenario_filter_key video_play_pause_tracking -> video_play_pause reverse mapping

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: video_play_pause absent from _AEP_FILTER_KEY_RECIPE (backend/core/heal/aep/plan.py:259-289); scenario id matches no recipe/alias/keyword (plan.py:299-316) -> heal_supported=False
- No recognition of Adobe media.* XDM eventTypes (media.play, media.pauseStart, media.sessionStart) anywhere in the verdict — legacy mode accepts any interaction eventType, prescriptive mode demands linkClicks, so real Media Analytics instrumentation is either unasserted or flagged wrong_event
- Cross-origin iframe branch (YouTube/Vimeo) clicks an element the host page cannot observe; host-side tracking rarely fires, producing structural FAILs on embed-only pages
- Play and pause are a single toggle per control (max 2 controls); the two directions are not separately verified

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

### Media Interactions → Image zoom

**Status: 🟡 PARTIAL** · registry key `image_zoom` · verification: SPOT-VERIFIED

Dedicated selector set and click action exist, wired end-to-end through the shared AEP beacon-capture verdict and keyed image_zoom (scenario_id image_zoom_tracking, blueprint row catalog.py:56). Same structural weakness as its siblings: the default legacy verdict counts ANY non-page-view /ee eventType inside the click+1.5s window (beacon_capture.py:257-270) with no zoom-specific assertion, and the in-window scroll-into-view can pull the site's scroll beacon into the capture and false-pass. The path is complete and subtype-distinguished, but the assertion is generic.

**Detection signal (what the current code looks for):**

DOM targeting: '[class*=\'zoom\']:not([class*=\'zoom-on-hover\']), [data-zoom], button[aria-label*=\'zoom\' i], .zoom-trigger' (max 2 visible). Action: scroll-into-view + click + 400ms. AEP evidence: beacons in the action+1.5s window with URL path /ee/(?:[^/]+/)*v\d+/(?:interact|collect); legacy PASS iff any events[].xdm.eventType that is not a page-view spelling or decisioning.proposition* and not Edge-rejected (HTTP>=400). Prescriptive contract: eventType=web.webinteraction.linkClicks with element-text name binding.

**Detector / probe code:**
  - `backend/core/interaction/probes/hero_media_probe.py:39-42, 57` — image_zoom selector set and scenario id image_zoom_tracking
  - `backend/core/interaction/probes/hero_media_probe.py:175-184, 249-258` — _click_interact wiring for image_zoom (click-based zoom trigger)
  - `backend/core/interaction/probes/hero_media_probe.py:99-146` — _run_selector_subtype control loop with per-control evaluate_probe_interaction
  - `backend/core/interaction/probes/runner.py:410-433` — Batch dispatch behind GATE_HERO_MEDIA_PROBE

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — Shared verdict layer consuming the AEP capture (legacy interaction_count or contract compare)
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 72-85, 228-270, 325-398` — /ee URL predicate, non-page-view eventType rule, Edge-receipt disqualification, sendBeacon recovery, interaction_count
  - `backend/core/contract/blueprint/catalog.py:56, 286-315` — aep_websdk blueprint row for image_zoom (linkClicks contract)
  - `backend/core/constants/audit_interaction_registry.json:543-551, 1274-1280` — Registry row + scenario_filter_key image_zoom_tracking -> image_zoom

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: image_zoom absent from _AEP_FILTER_KEY_RECIPE (backend/core/heal/aep/plan.py:259-289); scenario id resolves to no recipe (plan.py:299-316) -> heal_supported=False
- No zoom-specific payload assertion in legacy mode; in-window scroll-into-view can false-pass via the site's scroll beacon
- Hover-driven zooms are excluded by design (:not([class*='zoom-on-hover'])) and are not covered by the separate hover_zoom key's probe when only image_zoom is scoped — pages whose zoom is hover-only yield 'not found on page' INFO rows (interaction_scope.py:662-725)
- Max 2 controls per page (hero_media_probe.py:18)

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

### Media Interactions → Lightbox interaction

**Status: 🟡 PARTIAL** · registry key `lightbox_interaction` · verification: SPOT-VERIFIED

Dedicated open-then-close action exists (_lightbox_interact clicks the trigger, waits 500ms, closes via close-button else Escape) wired through the shared AEP capture verdict keyed lightbox_interaction. Beyond the family-wide generic-assertion weakness, its trigger selectors include real anchors ([data-lightbox], a[rel='lightbox']) that navigate when no lightbox script intercepts: the probe has no navigation guard or page restore (runner.py contains no goto/restore, unlike the CTA engine's _restore_page_after_cta_click cta_engine.py:2728-2748), navigation resets window.__aepSendBeaconCapture so sendBeacon-only click evidence is lost (beacon_capture.py:297-322 reads the hook on the post-navigation document; the network copy has an unreadable Blob body and counts as non-interaction), and every later probe in the batch then runs on the wrong page.

**Detection signal (what the current code looks for):**

DOM targeting: '[data-lightbox], .lightbox, [class*=\'photoswipe\'], [class*=\'featherlight\'], a[rel=\'lightbox\']' (max 2 visible). Action: scroll-into-view + click + 500ms, then close via '[aria-label*=\'close\' i], .lightbox-close, .pswp__button--close, [class*=\'lightbox\'] [class*=\'close\']' else Escape key. AEP evidence: beacons in the window with URL path /ee/(?:[^/]+/)*v\d+/(?:interact|collect); legacy PASS iff any non-page-view, non-decisioning events[].xdm.eventType not Edge-rejected (HTTP>=400). Close-clicks fire inside the same capture window and also count. Prescriptive contract: eventType=web.webinteraction.linkClicks.

**Detector / probe code:**
  - `backend/core/interaction/probes/hero_media_probe.py:43-46, 58` — lightbox_interaction selector set and scenario id lightbox_interaction_tracking
  - `backend/core/interaction/probes/hero_media_probe.py:205-226, 259-268` — _lightbox_interact: open click + 500ms + close-button/Escape cleanup
  - `backend/core/interaction/probes/hero_media_probe.py:99-146` — _run_selector_subtype control loop
  - `backend/core/interaction/probes/runner.py:410-433` — Batch dispatch behind GATE_HERO_MEDIA_PROBE

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — Shared verdict layer (legacy interaction_count or contract compare) consuming the AEP capture
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 72-85, 228-270, 325-398` — /ee URL predicate, non-page-view eventType rule, Edge-receipt disqualification, sendBeacon recovery, interaction_count
  - `backend/core/contract/blueprint/catalog.py:57, 286-315` — aep_websdk blueprint row for lightbox_interaction (linkClicks contract)
  - `backend/core/constants/audit_interaction_registry.json:553-561, 1282-1288` — Registry row + scenario_filter_key lightbox_interaction_tracking -> lightbox_interaction

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: lightbox_interaction absent from _AEP_FILTER_KEY_RECIPE (backend/core/heal/aep/plan.py:259-289); scenario id resolves to no recipe (plan.py:299-316) -> heal_supported=False
- No navigation guard/restore: an anchor trigger without a lightbox script navigates away, sendBeacon-only click evidence is lost with the reset in-page hook (false FAIL), and subsequent probes run on the destination page
- Legacy verdict is generic (any non-page-view /ee eventType in the window); open vs close events are not distinguished — a beacon fired by the probe's cleanup close-click also passes the 'open' row
- Max 2 controls per page

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

### Media Interactions → Gallery interaction

**Status: 🟡 PARTIAL** · registry key `gallery_interaction` · verification: SPOT-VERIFIED

The probe exists and is subtype-keyed (scenario_id gallery_interaction_tracking) but reuses _lightbox_interact on the broadest selector set of the family ('.gallery a, .gallery img, [data-gallery] a/img, [class*=\'masonry\'] a'): plain gallery anchors routinely NAVIGATE to detail pages, and the probe has no navigation guard or restore (no goto/restore anywhere in runner.py; contrast cta_engine.py:2728-2748) — pre-navigation sendBeacon Blob evidence is unrecoverable after the in-page hook resets (beacon_capture.py:297-322), yielding false FAILs on sites that track gallery clicks via alloy sendBeacon, and leaving later probes on the wrong page. The AEP evidence path itself (windowed /ee capture, eventType classification, Edge receipts) is fully wired, and the legacy assertion is generic like its siblings.

**Detection signal (what the current code looks for):**

DOM targeting: '.gallery a, .gallery img, [data-gallery] a, [data-gallery] img, [class*=\'masonry\'] a' (max 2 visible). Action: scroll-into-view + click + 500ms, then lightbox-style close attempt (close-button selectors else Escape). AEP evidence: beacons during the window with URL path /ee/(?:[^/]+/)*v\d+/(?:interact|collect); legacy PASS iff any events[].xdm.eventType that is not a page-view spelling or decisioning.proposition* and not Edge-rejected (HTTP>=400, AEP_HEAL_EDGE_VALIDATION default ON) — destination page-views from a navigating gallery anchor are correctly excluded. Prescriptive contract: eventType=web.webinteraction.linkClicks.

**Detector / probe code:**
  - `backend/core/interaction/probes/hero_media_probe.py:47-50, 59` — gallery_interaction selector set and scenario id gallery_interaction_tracking
  - `backend/core/interaction/probes/hero_media_probe.py:205-226, 269-278` — Reuses _lightbox_interact (click + close attempt) as the gallery action
  - `backend/core/interaction/probes/hero_media_probe.py:99-146` — _run_selector_subtype control loop
  - `backend/core/interaction/probes/runner.py:410-433` — Batch dispatch behind GATE_HERO_MEDIA_PROBE

**AEP evidence path:**
  - `backend/core/interaction/probes/prescriptive_probe.py:96-253` — Shared verdict layer (legacy interaction_count or contract compare) consuming the AEP capture
  - `backend/core/interaction/probes/beacon_capture.py:19-35, 72-85, 228-270, 325-398` — /ee URL predicate, non-page-view eventType rule, Edge-receipt disqualification, sendBeacon recovery, interaction_count
  - `backend/core/contract/blueprint/catalog.py:58, 286-315` — aep_websdk blueprint row for gallery_interaction (linkClicks contract)
  - `backend/core/constants/audit_interaction_registry.json:563-571, 1290-1296` — Registry row + scenario_filter_key gallery_interaction_tracking -> gallery_interaction

**Heal recipe:**
  - (none)

**Gaps:**
- No AEP heal recipe: gallery_interaction absent from _AEP_FILTER_KEY_RECIPE (backend/core/heal/aep/plan.py:259-289); scenario id resolves to no recipe (plan.py:299-316) -> heal_supported=False
- Navigating gallery anchors: no navigation guard/restore in the probe or runner; sendBeacon-only click evidence lost after navigation (in-page hook resets) -> false FAIL; subsequent probes run on the destination page
- Legacy verdict is generic — any non-page-view /ee eventType in the window passes, including beacons from the probe's own scroll-into-view or its cleanup close-click
- Selector overlap with lightbox_interaction (gallery items that open lightboxes match both) means the same physical control can be double-probed under two keys with identical evidence semantics
- Max 2 controls per page

**Verifier notes:** Decisive citations re-verified manually in the main session: probe actions incl. iframe click branch and lightbox reuse for gallery (hero_media_probe.py:175-278), click-template contracts (catalog.py:54-58), CTA-engine path for hero_banner.

---

## Feedback Interactions

> ℹ️ **Spot-verified category** — the adversarial verifier agent died on a session usage limit; the decisive
> citations for every row below were then re-read and confirmed manually in the main session (see per-row notes).

0 WORKING · 2 PARTIAL · 4 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Loading indicators | ❌ BROKEN | SPOT-VERIFIED | The probe runs for AEP audits and captures real /ee evidence, but its action for this key is passive — scroll the spinner into view and wait 800ms, no click (backend/cor… |
| Progress bars | ❌ BROKEN | SPOT-VERIFIED | Identical defect to Loading indicators: the probe only scrolls the progress element into view and waits 800ms (backend/core/interaction/probes/feedback_probe.py:178-186,… |
| Success messages | ❌ BROKEN | SPOT-VERIFIED | Same defect class: the probe passively observes an already-visible success alert (scroll + 800ms wait, backend/core/interaction/probes/feedback_probe.py:178-186, 246-255… |
| Error messages | ❌ BROKEN | SPOT-VERIFIED | Same defect as the other observe-based feedback keys: passive scroll+wait action (backend/core/interaction/probes/feedback_probe.py:178-186, 256-265) against a click-tem… |
| Toast notifications | 🟡 PARTIAL | SPOT-VERIFIED | This subtype has a coherent end-to-end AEP path: the probe actually CLICKS a visible toast (backend/core/interaction/probes/feedback_probe.py:188-197, 266-275), captures… |
| Confirmation dialogs | 🟡 PARTIAL | SPOT-VERIFIED | End-to-end AEP path exists and is action-consistent: the probe finds an already-open dialog ([role='alertdialog'], dialog[open], confirm-modal classes), clicks its Confi… |

### Feedback Interactions → Loading indicators

**Status: ❌ BROKEN** · registry key `loading_indicators` · verification: SPOT-VERIFIED

The probe runs for AEP audits and captures real /ee evidence, but its action for this key is passive — scroll the spinner into view and wait 800ms, no click (backend/core/interaction/probes/feedback_probe.py:178-186, 226-235) — while the seeded AEP blueprint is the generic click template expecting eventType web.webinteraction.linkClicks with web.webInteraction.name (backend/core/contract/blueprint/catalog.py:64, 303-314). _compare_aep counts ONLY linkClicks pushes as XDM activity (backend/core/contract/comparator.py:752-770), so a site that tracks loading states with a custom XDM eventType still returns FAIL missing_tracking, and the only route to PASS is an unrelated linkClicks beacon straying into the capture window (false positive). Under the default discovery_mode='prescriptive' (backend/core/constants/discovery.py:4) this verdict is therefore signal-free for the subtype: FAIL regardless of whether the site tracks it.

**Detection signal (what the current code looks for):**

Trigger: elements matching ".spinner, .loader, [aria-busy='true'], [class*='skeleton'], [class*='loading'], [role='progressbar'][aria-valuenow='0']" (first 2 visible) are scrolled into view + 800ms wait — no click. Capture: network requests whose URL path matches /ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$) (host-agnostic) plus recovered sendBeacon bodies, during action + 1.5s settle. Verdict (default prescriptive mode): PASS requires >=1 XDM push from the POST body events[].xdm with eventType == 'web.webinteraction.linkclicks' (or a web.webInteraction.linkClicks object under a custom/absent eventType) AND non-empty web.webInteraction.name; no linkClicks push => FAIL missing_tracking even if other XDM events were captured. Legacy mode (discovery off): PASS iff >=1 /ee beacon carrying any non-page-view, non-decisioning eventType whose observed Edge receipts are not all HTTP>=400.

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:31-35, 226-235` — loading_indicators selector heuristic and its subtype runner using the passive _observe_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 178-186` — _run_selector_subtype: probes up to 2 visible matches (MAX_PROBES_PER_SUBTYPE=2 at line 18); _observe_interact = scroll into view + 800ms wait
  - `backend/core/interaction/probes/runner.py:435-458` — run_feedback_probe dispatched behind gate_enabled(GATE_FEEDBACK_PROBE)
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry (audit_type='aep_websdk', discovery_mode forwarded)
  - `backend/core/audit/interaction_scope.py:26, 51-65, 455-477, 501-516` — GATE_FEEDBACK_PROBE constant, probe-gate set, interaction_probes stage gate and per-gate scope check
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — evaluate_probe_interaction: contract exists for this key so the prescriptive comparator path (not the AEP no-blueprint fallback) decides the verdict; legacy interaction_count path at 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during: request/response listeners + sendBeacon Blob recovery (297-322, 387) around the observe action
  - `backend/util/aep_xdm_utils.py:21-30` — canonical AEP Edge URL predicate used by the capture filter (beacon_capture.py:19-35)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: PASS requires a linkClicks XDM push (752-757, 772-777) + required field web.webInteraction.name (792-805); non-linkClicks XDM ignored for activity (763-770)
  - `backend/core/contract/blueprint/catalog.py:64, 286-315` — loading_indicators in _CLICK_SUBTYPES routed through the click template: AEP blueprint row event_type web.webinteraction.linkClicks, trigger 'click' — mismatched with the no-click probe action
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 228-270` — legacy-mode signals: aep_event_type_is_interaction (page-view/decisioning excluded) and interaction_count with Edge-receipt rejection (AEP_HEAL_EDGE_VALIDATION default ON, backend/env_defaults.py:136-148)

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:64, 303-314` — expected-contract blueprint row exists (generic AEP linkClicks click template) — audit contract only, not a fix recipe
  - `backend/core/heal/aep/plan.py:33-215, 259-289, 361-368` — NO AEP heal recipe: AEP_HEAL_RECIPES and _AEP_FILTER_KEY_RECIPE have no loading_indicators entry; aep_fix_action_payload returns None; heal_supported stamped False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported is always False for aep_websdk ('AEP heal not implemented')

**Gaps:**
- Contract/action mismatch: passive observe action can never produce the expected web.webinteraction.linkClicks event, so prescriptive verdicts are systematically FAIL (or false-PASS from stray linkClicks in the window)
- No feedback-specific XDM eventType assertion — all 6 feedback keys share the generic click blueprint; custom feedback eventTypes captured during the window are discarded by _compare_aep (comparator.py:752-770)
- Tracking that fires when the indicator APPEARS (page load) is outside the probe capture window, so tracked-on-display implementations cannot PASS
- Only elements already visible at probe time are tested (max 2); no flow exists to elicit a loading state
- Selector overlap with progress_bars: [role='progressbar'][aria-valuenow='0'] and [class*='loading'] vs [role='progressbar'] — the same element can be probed under both keys
- No AEP heal recipe (plan.py) — rows are diagnosis-only

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

### Feedback Interactions → Progress bars

**Status: ❌ BROKEN** · registry key `progress_bars` · verification: SPOT-VERIFIED

Identical defect to Loading indicators: the probe only scrolls the progress element into view and waits 800ms (backend/core/interaction/probes/feedback_probe.py:178-186, 236-245), yet the seeded AEP blueprint is the generic click template expecting eventType web.webinteraction.linkClicks (backend/core/contract/blueprint/catalog.py:65, 303-314). _compare_aep treats only linkClicks XDM pushes as activity (backend/core/contract/comparator.py:752-770), so under the default prescriptive mode a correctly-instrumented progress event (custom eventType, or fired at render time before the window) still yields FAIL missing_tracking. The mechanics run end-to-end but the verdict cannot reflect this subtype's actual AEP tracking.

**Detection signal (what the current code looks for):**

Trigger: elements matching "progress, [role='progressbar'], .progress-bar, [class*='progress-bar']" (first 2 visible) scrolled into view + 800ms wait — no click. Capture: /ee/(?:[^/]+/)*v\d+/(?:interact|collect) URL-path regex over network requests + recovered sendBeacon bodies, action + 1.5s settle. Verdict (default prescriptive): PASS requires >=1 events[].xdm push with eventType 'web.webinteraction.linkclicks' (or a webInteraction.linkClicks object) AND non-empty web.webInteraction.name; else FAIL. Legacy mode: >=1 non-page-view/non-decisioning eventType beacon not fully Edge-rejected (HTTP>=400).

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:36, 236-245` — progress_bars selector and subtype runner using the passive _observe_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 178-186` — visible-only element loop (max 2/subtype) and the scroll-into-view + 800ms observe action
  - `backend/core/interaction/probes/runner.py:435-458` — feedback probe dispatch behind GATE_FEEDBACK_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine wrapper feeding the interaction_probes pipeline stage (presets.py:124-129, 150-159)
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — prescriptive contract verdict path (blueprint exists, so no AEP no-blueprint fallback); legacy path 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — AEP beacon capture (network + sendBeacon merge) during the observe window
  - `backend/util/aep_xdm_utils.py:21-30, 59-82` — Edge URL predicate and XDM events[] POST-body parser feeding synthetic pushes (comparator.py:380-394)
  - `backend/core/contract/comparator.py:742-813` — _compare_aep linkClicks-only verdict with required web.webInteraction.name field
  - `backend/core/contract/blueprint/catalog.py:65, 286-315` — progress_bars routed through the AEP click template (linkClicks contract) — mismatched with the no-click action
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 228-270` — legacy-mode interaction_count rule (page-view spellings + decisioning excluded, Edge receipts >=400 disqualify)

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:65, 303-314` — expected-contract blueprint row exists (generic linkClicks) — not a fix recipe
  - `backend/core/heal/aep/plan.py:33-215, 259-289` — no progress_bars entry in AEP_HEAL_RECIPES or _AEP_FILTER_KEY_RECIPE; heal_supported stamped False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported always False for aep_websdk

**Gaps:**
- Contract/action mismatch: observe-only action vs click-template linkClicks contract — prescriptive verdict cannot legitimately PASS
- No progress-specific XDM assertion (e.g. milestone/percent field); custom feedback eventTypes are ignored by _compare_aep
- Progress events fired while the bar advances (before/after the 800ms+1.5s window) are not captured; the probe never causes progress
- Only pre-visible elements tested (max 2); selector overlaps loading_indicators on [role='progressbar']
- No AEP heal recipe (plan.py) — diagnosis-only

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

### Feedback Interactions → Success messages

**Status: ❌ BROKEN** · registry key `success_messages` · verification: SPOT-VERIFIED

Same defect class: the probe passively observes an already-visible success alert (scroll + 800ms wait, backend/core/interaction/probes/feedback_probe.py:178-186, 246-255) while the AEP blueprint expects a click linkClicks event (backend/core/contract/blueprint/catalog.py:66, 303-314), and _compare_aep discards all non-linkClicks XDM as 'no activity' (backend/core/contract/comparator.py:752-770). Success messages are, additionally, transient UI produced by a completed flow the probe never performs, so on most pages the subtype emits no scenario at all (scoped runs get a score-neutral INFO row via interaction_scope.py:662-725). When a row IS emitted, the default-prescriptive verdict is FAIL regardless of the site's actual feedback instrumentation.

**Detection signal (what the current code looks for):**

Trigger: elements matching ".alert-success, [role='status'].success, .toast-success, [class*='success-message'], [class*='alert'][class*='success']" (first 2 visible) scrolled into view + 800ms wait — no click. Capture: /ee Edge URL-path regex (interact|collect) + sendBeacon recovery, action + 1.5s settle. Verdict (default prescriptive): PASS requires an XDM push with eventType 'web.webinteraction.linkclicks' (or webInteraction.linkClicks object) + non-empty web.webInteraction.name; else FAIL missing_tracking/wrong_event/missing_field. Legacy: any non-page-view/non-decisioning eventType beacon not fully Edge-rejected.

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:37-40, 246-255` — success_messages selector and subtype runner using the passive _observe_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 178-186` — visible-only loop (max 2) + scroll/wait action; per-element verdict via _probe_control (67-99) with scenario_id success_messages_tracking (55-62)
  - `backend/core/interaction/probes/runner.py:435-458` — feedback probe dispatch behind GATE_FEEDBACK_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — prescriptive contract verdict (blueprint exists); legacy interaction_count path 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — AEP /ee beacon capture during the observe window (network + sendBeacon)
  - `backend/util/aep_xdm_utils.py:21-30, 59-82, 85-110` — Edge URL predicate, XDM POST parser, and the linkClicks-evidence rule the comparator applies
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: linkClicks-only activity gate + required web.webInteraction.name
  - `backend/core/contract/blueprint/catalog.py:66, 286-315` — success_messages seeded with the generic AEP click template (linkClicks) despite the no-click probe

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:66, 303-314` — expected-contract blueprint row only
  - `backend/core/heal/aep/plan.py:33-215, 259-289` — no success_messages recipe or filter-key mapping; heal_supported False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported always False for aep_websdk

**Gaps:**
- Contract/action mismatch: observe-only probe vs click linkClicks contract — cannot legitimately PASS in default prescriptive mode
- No flow simulation to elicit a success message (e.g. completing a form), so the transient element is almost never present to probe; site-absent pages emit only a score-neutral INFO row
- Display-time tracking (event fired when the message appeared) is outside the capture window
- Custom success-event XDM (non-linkClicks eventTypes) is discarded by _compare_aep as no activity
- No AEP heal recipe — diagnosis-only

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

### Feedback Interactions → Error messages

**Status: ❌ BROKEN** · registry key `error_messages` · verification: SPOT-VERIFIED

Same defect as the other observe-based feedback keys: passive scroll+wait action (backend/core/interaction/probes/feedback_probe.py:178-186, 256-265) against a click-template linkClicks contract (backend/core/contract/blueprint/catalog.py:67, 303-314), with _compare_aep only counting linkClicks XDM as activity (backend/core/contract/comparator.py:752-770) — so a site firing a custom error-message XDM event still FAILs missing_tracking under the default prescriptive mode. Note this key is DISTINCT from the form-engine's field_error phase detection (form_engine classifies web.webinteraction.formError-style eventTypes under the 'form' key, backend/core/interaction/form_engine.py:106-133) — that path does not feed error_messages rows. The error_messages verdict itself carries no AEP tracking signal.

**Detection signal (what the current code looks for):**

Trigger: elements matching ".alert-error, .alert-danger, [role='alert'], .error-message, [class*='error-message'], [class*='alert'][class*='error']" (first 2 visible) scrolled into view + 800ms wait — no click. Capture: /ee/(?:[^/]+/)*v\d+/(?:interact|collect) URL-path regex + sendBeacon recovery, action + 1.5s settle. Verdict (default prescriptive): PASS requires eventType 'web.webinteraction.linkclicks' (or a webInteraction.linkClicks object) + non-empty web.webInteraction.name in a captured XDM push; else FAIL. Legacy: any non-page-view/non-decisioning eventType beacon not fully Edge-rejected (HTTP>=400).

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:41-44, 256-265` — error_messages selector and subtype runner using the passive _observe_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 178-186` — visible-only element loop (max 2) + scroll/wait action; scenario_id error_messages_tracking (55-62) maps to the key via the registry (backend/data/audit_interaction_registry.json:1322-1328)
  - `backend/core/interaction/probes/runner.py:435-458` — feedback probe dispatch behind GATE_FEEDBACK_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — prescriptive contract verdict (blueprint exists); legacy interaction_count path 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — AEP beacon capture during the observe window
  - `backend/util/aep_xdm_utils.py:21-30, 59-82, 85-110` — Edge URL predicate, XDM parser, linkClicks-evidence rule
  - `backend/core/contract/comparator.py:742-813` — _compare_aep linkClicks-only verdict
  - `backend/core/contract/blueprint/catalog.py:67, 286-315` — error_messages seeded with the generic AEP click template — mismatched with the no-click action

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:67, 303-314` — expected-contract blueprint row only
  - `backend/core/heal/aep/plan.py:33-215, 259-289` — no error_messages recipe (the aep_form_field_error_tracking recipe at 81-98 is keyed to form field_error scenarios/keys, not this key); heal_supported False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported always False for aep_websdk

**Gaps:**
- Contract/action mismatch: observe-only probe vs click linkClicks contract — systematic FAIL in default prescriptive mode
- No flow to trigger an error (e.g. submitting an invalid form); only errors already rendered at probe time are found, and display-time tracking fired before the window is invisible to the capture
- Custom error-event XDM eventTypes are discarded by _compare_aep; the form engine's formError classification exists but feeds the 'form' key, not error_messages
- No AEP heal recipe for this key (form field_error recipe is a different key)
- Max 2 elements per page

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

### Feedback Interactions → Toast notifications

**Status: 🟡 PARTIAL** · registry key `toast_notifications` · verification: SPOT-VERIFIED

This subtype has a coherent end-to-end AEP path: the probe actually CLICKS a visible toast (backend/core/interaction/probes/feedback_probe.py:188-197, 266-275), captures /ee beacons incl. sendBeacon bodies (beacon_capture.py:325-398), and the default-prescriptive verdict consumes the XDM — a click-tracked toast firing web.webinteraction.linkClicks with a name genuinely PASSes (comparator.py:742-813). It is PARTIAL because the assertion is the generic click contract shared with every click-family key (no toast-specific eventType or payload field, catalog.py:68, 303-314), toasts are transient so only ones already visible at page settle can be tested (max 2, feedback_probe.py:18, 118-128), and non-clickable toasts or toasts tracked on display (before the click window) read as FAIL missing_tracking, indistinguishable from untracked.

**Detection signal (what the current code looks for):**

Trigger: first 2 visible elements matching ".toast, .notification, [role='status'][aria-live], [class*='toast'], [class*='snackbar']" are scrolled into view and CLICKED (3s timeout) + 400ms wait. Capture: network requests with URL path matching /ee/(?:[^/]+/)*v\d+/(?:interact|collect) (host-agnostic) + recovered navigator.sendBeacon Blob bodies, during click + 1.5s settle. Verdict (default discovery_mode='prescriptive'): PASS requires >=1 POST-body events[].xdm push with eventType == 'web.webinteraction.linkclicks' (or a web.webInteraction.linkClicks object under custom/absent eventType) AND non-empty web.webInteraction.name; no linkClicks push => FAIL missing_tracking; wrong eventType => wrong_event. Legacy mode: PASS iff >=1 /ee beacon with any non-page-view/non-decisioning eventType whose Edge receipts are not all HTTP>=400 (AEP_HEAL_EDGE_VALIDATION default ON).

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:45-48, 266-275` — toast_notifications selector and subtype runner using the _click_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 188-197` — visible-only element loop (max 2/subtype, line 18) and the click + 400ms action; per-element verdict via _probe_control (67-99), scenario_id toast_notifications_tracking (55-62)
  - `backend/core/interaction/probes/runner.py:435-458` — run_feedback_probe dispatched behind gate_enabled(GATE_FEEDBACK_PROBE) with prescriptive_mode/platform kwargs (48-52, 112-118)
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry (audit_type='aep_websdk')
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — prescriptive contract verdict (blueprint exists for this key); legacy interaction_count path 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during around the toast click: request/response listeners, sendBeacon merge (297-322, 387), Edge receipt statuses (352-364, 391-394)
  - `backend/util/aep_xdm_utils.py:21-30, 59-82, 85-110` — Edge URL predicate, events[].xdm POST parser (synthetic pushes via comparator.py:380-394), and the positive linkClicks-evidence rule
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: PASS on linkClicks XDM push + required web.webInteraction.name; genuine PASS achievable for a click-tracked toast
  - `backend/core/contract/blueprint/catalog.py:68, 286-315` — toast_notifications seeded with the AEP click template contract (linkClicks, trigger 'click') — action-consistent for this key
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 228-270` — legacy-mode interaction rule + Edge rejection (env_defaults.py:136-148, default ON)

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:68, 303-314` — expected-contract blueprint row exists (generic linkClicks click template) — audit contract, not a fix recipe
  - `backend/core/heal/aep/plan.py:33-215, 259-289, 361-368` — NO AEP heal recipe: no toast_notifications entry anywhere in AEP_HEAL_RECIPES/_AEP_FILTER_KEY_RECIPE/keyword table; heal_supported stamped False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported always False for aep_websdk

**Gaps:**
- Assertion is the generic click linkClicks contract — nothing toast-specific (no expected eventType/field distinguishing a toast interaction from any button click)
- Only toasts already visible when the probe runs are testable (transient UI; no action performed to elicit one); max 2 per page
- Toasts tracked on DISPLAY (impression event fired before the click window) or non-clickable toasts read as FAIL missing_tracking
- Selector overlap with success_messages (.toast-success matches both key selectors)
- No AEP heal recipe — Auto Heal hidden for these rows

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

### Feedback Interactions → Confirmation dialogs

**Status: 🟡 PARTIAL** · registry key `confirmation_dialogs` · verification: SPOT-VERIFIED

End-to-end AEP path exists and is action-consistent: the probe finds an already-open dialog ([role='alertdialog'], dialog[open], confirm-modal classes), clicks its Confirm/OK/Yes button (falling back to Cancel/No, then the dialog itself) (backend/core/interaction/probes/feedback_probe.py:199-223, 276-285), captures /ee XDM during the click, and the default-prescriptive verdict PASSes when a web.webinteraction.linkClicks push with web.webInteraction.name is observed (comparator.py:742-813). PARTIAL because the contract is the same generic click template as every click-family key (catalog.py:69, 303-314) with no dialog-specific assertion (e.g. confirm-vs-cancel distinction — clicking Cancel PASSes identically), and dialogs are rarely open at initial page settle, so most pages yield no row (scoped audits emit the score-neutral 'not found on page' INFO row, interaction_scope.py:662-725).

**Detection signal (what the current code looks for):**

Trigger: first 2 visible elements matching "[role='alertdialog'], .confirm-dialog, [class*='confirm-modal'], dialog[open], [class*='confirmation']"; inside each, click button:has-text('Confirm'|'OK'|'Yes') or [class*='confirm'], else Cancel/No/[class*='cancel'], else click the dialog element (3s timeouts). Capture: /ee/(?:[^/]+/)*v\d+/(?:interact|collect) URL-path regex + sendBeacon recovery, click + 1.5s settle. Verdict (default prescriptive): PASS requires >=1 events[].xdm push with eventType 'web.webinteraction.linkclicks' (or a webInteraction.linkClicks object) AND non-empty web.webInteraction.name; else FAIL missing_tracking/wrong_event/missing_field. Legacy mode: >=1 non-page-view/non-decisioning eventType /ee beacon not fully Edge-rejected (HTTP>=400).

**Detector / probe code:**
  - `backend/core/interaction/probes/feedback_probe.py:49-52, 276-285` — confirmation_dialogs selector and subtype runner using the _dialog_interact builder
  - `backend/core/interaction/probes/feedback_probe.py:102-149, 199-223` — visible-only loop (max 2) and the Confirm→Cancel→dialog click ladder; scenario_id confirmation_dialogs_tracking (55-62) maps to the key via backend/data/audit_interaction_registry.json:1338-1344
  - `backend/core/interaction/probes/runner.py:435-458` — feedback probe dispatch behind GATE_FEEDBACK_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry (presets.py:124-129, 150-159 wire the stage; interaction_scope.py:455-477 gates it)
  - `backend/core/interaction/probes/prescriptive_probe.py:96-227` — prescriptive contract verdict (blueprint exists); legacy interaction_count path 229-253

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — AEP beacon capture around the confirm-button click (network + sendBeacon merge + Edge receipts)
  - `backend/util/aep_xdm_utils.py:21-30, 59-82, 85-110` — Edge URL predicate, XDM POST parser, positive linkClicks-evidence rule
  - `backend/core/contract/comparator.py:742-813` — _compare_aep: linkClicks push + web.webInteraction.name required for PASS; genuine PASS achievable for a click-tracked confirm button
  - `backend/core/contract/blueprint/catalog.py:69, 286-315` — confirmation_dialogs seeded with the AEP click template contract — action-consistent for this key
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 228-270` — legacy-mode interaction rule + Edge-receipt rejection (env_defaults.py:136-148)

**Heal recipe:**
  - `backend/core/contract/blueprint/catalog.py:69, 303-314` — expected-contract blueprint row exists (generic linkClicks click template) — not a fix recipe
  - `backend/core/heal/aep/plan.py:33-215, 259-289, 361-368` — NO AEP heal recipe: no confirmation_dialogs entry in AEP_HEAL_RECIPES/_AEP_FILTER_KEY_RECIPE/keyword table; heal_supported stamped False (319-339)
  - `backend/core/audit/diagnosis_capabilities.py:89-90` — heal_supported always False for aep_websdk

**Gaps:**
- No dialog-specific assertion: generic click linkClicks contract — a Cancel click PASSes the same as Confirm, and no expected payload distinguishes a confirmation from any button click
- Only dialogs already open at probe time are testable; the probe never triggers a flow that opens one (native window.confirm() dialogs are entirely invisible to a DOM selector probe)
- Clicking Confirm may navigate/submit — a resulting page-view is correctly excluded, but confirm actions tracked only as the follow-on page load read as FAIL
- Max 2 elements per page; class-substring selectors ([class*='confirmation']) can match non-dialog content blocks
- No AEP heal recipe — diagnosis-only

**Verifier notes:** Decisive citations re-verified manually in the main session: passive scroll+wait action for 4 keys vs click/dialog actions for 2 (feedback_probe.py:178-285), click-template linkClicks contracts (catalog.py:64-69), comparator linkClicks-only activity gate (comparator.py:752-770).

---

## Authentication Interactions

> ℹ️ **Spot-verified category** — the adversarial verifier agent died on a session usage limit; the decisive
> citations for every row below were then re-read and confirmed manually in the main session (see per-row notes).

0 WORKING · 0 PARTIAL · 6 BROKEN · 0 NOT IMPLEMENTED

| Sub-interaction | Status | Verification | Key finding |
|---|---|---|---|
| Login | ❌ BROKEN | SPOT-VERIFIED | A real per-subtype probe exists: it focuses a field inside a visible password-bearing form (skipping signup-looking forms) and captures AEP Edge beacons during the actio… |
| Signup | ❌ BROKEN | SPOT-VERIFIED | The probe targets password forms that also carry a name/register/autocomplete=name input, confirmed by a signup text hint, and focuses a field while capturing AEP beacon… |
| Password toggle | ❌ BROKEN | SPOT-VERIFIED | The probe clicks show/hide-password controls and even verifies the input type flipped (re-clicking if not), capturing AEP beacons during the click (auth_probe.py:38-41,… |
| OTP verification | ❌ BROKEN | SPOT-VERIFIED | The probe focuses an OTP-shaped input and types '1' while capturing AEP beacons (auth_probe.py:42-45, 276-286, 321-330), and rows are keyed 'otp_verification' end-to-end. |
| Forgot password | ❌ BROKEN | SPOT-VERIFIED | The probe clicks 'Forgot password' links/buttons and captures AEP beacons during the click, with navigating clicks' linkClicks payloads recoverable via the sendBeacon ho… |
| Social login | ❌ BROKEN | SPOT-VERIFIED | The probe clicks social/OAuth controls (Google/Facebook/Apple aria-labels, [class*='social-login'], a[href*='oauth'], 'Continue with' buttons) and captures AEP beacons d… |

### Authentication Interactions → Login

**Status: ❌ BROKEN** · registry key `login` · verification: SPOT-VERIFIED

A real per-subtype probe exists: it focuses a field inside a visible password-bearing form (skipping signup-looking forms) and captures AEP Edge beacons during the action (auth_probe.py:33, 199-209, 224-238, 289-299). But in the DEFAULT discovery mode ('prescriptive', core/constants/discovery.py:4; request default models/analytics_presence_schemas.py:137-139) the verdict runs _compare_aep against the seeded blueprint expecting eventType web.webinteraction.formStart (catalog.py:79 + 265-285), and the comparator's activity gate counts only LINK-CLICK pushes (comparator.py:752-757, 763-770; has_web_interaction_link_click skips other web.webinteraction.* subtypes at util/aep_xdm_utils.py:101-102) — so a login tracked exactly per the contract still FAILs GAP_MISSING_TRACKING, and one tracked with standard linkClicks XDM FAILs GAP_WRONG_EVENT (comparator.py:772-790). PASS is only reachable if BOTH a linkClicks push and a separate formStart push with web.webInteraction.name land in the same 1.5s window. The legacy path (discovery_mode=off) verdicts correctly but generically via interaction_count (prescriptive_probe.py:229-242; beacon_capture.py:257-270).

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible forms matching form:has(input[type='password']) whose form text does NOT match /\b(sign\s*up|register|create\s*account|join)\b/i (auth_probe.py:33, 66, 199-209); action = focus the first input[type='email'|'text'|'password'], else click the form (224-238). AEP capture (1.5s settle): request URL path matches /ee/(?:[^/]+/)*v\d+/(?:interact|collect) host-agnostic (util/aep_xdm_utils.py:21-30); XDM eventType parsed from POST body events[].xdm.eventType; sendBeacon Blob bodies recovered from window.__aepSendBeaconCapture; every-receipt-HTTP>=400 disqualifies when AEP_HEAL_EDGE_VALIDATION is on (default). Default prescriptive verdict: requires a push with webInteraction.linkClicks evidence (activity gate) AND a push with eventType == 'web.webinteraction.formstart' carrying web.webInteraction.name. Legacy verdict (discovery_mode=off): PASS iff >=1 beacon with a non-empty XDM eventType that is not a page-view spelling (pageView/pageViews/page-view/page_view) or decisioning.proposition*.

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:33, 199-209, 224-238, 289-299` — Login selector (password-bearing form), signup-text exclusion resolver, form-focus action, dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64, 19` — _probe_control funnels into evaluate_probe_interaction with interaction_filter_key='login', scenario_id 'login_tracking', max 2 controls
  - `backend/core/interaction/probes/runner.py:460-483, 110-118` — auth probe dispatched behind GATE_AUTH_PROBE (interaction_scope.py:27) with prescriptive_mode/platform from discovery_mode + audit_type
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine interaction_probes stage entry passing audit_type='aep_websdk' and the audit's discovery_mode

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — capture_tracking_during wraps the focus action: request+response listeners, Edge receipt statuses (352-364, 389-394), sendBeacon Blob recovery (297-322, 384-387)
  - `backend/util/aep_xdm_utils.py:21-30` — Canonical AEP Edge URL predicate /ee/(seg/)*vN/(interact|collect), applied via beacon_capture.is_tracking_request (19-25)
  - `backend/core/interaction/probes/beacon_capture.py:72-85, 173-194, 228-245, 257-270` — Legacy verdict inputs: XDM eventType interaction classification, Edge-rejection disqualifier, interaction_count PASS/FAIL counter
  - `backend/core/contract/blueprint/catalog.py:79, 265-285` — Seeded AEP blueprint for 'login': eventType web.webinteraction.formStart, root web.webInteraction, required field 'name', trigger focus
  - `backend/core/contract/comparator.py:742-813` — _compare_aep parses XDM pushes from captured /ee bodies (750, 380-394) and issues the default verdict — activity gate at 752-757/763 is link-click-only (the defect)

**Heal recipe:**
  - (none)

**Gaps:**
- DEFECT: _compare_aep activity gate (comparator.py:757, 763-770) requires link-click XDM even when the contract expects formStart — a correctly tracked login FAILs GAP_MISSING_TRACKING; needs a contract-aware (or any-interaction-XDM) activity gate for non-linkClicks contracts
- Blueprint expects non-standard eventType 'web.webinteraction.formStart' (catalog.py:274); real-world login tracking (linkClicks or custom eventTypes like 'login') always mismatches -> GAP_WRONG_EVENT (comparator.py:772-790)
- Selector form:has(input[type='password']) (auth_probe.py:33) misses 2-step logins (email-only first screen) and logins behind modal triggers
- Legacy mode has no login-specific XDM assertion — any non-page-view eventType in the window passes; subtype distinction is DOM-selector-only
- No AEP heal recipe: 'login' absent from _AEP_FILTER_KEY_RECIPE (core/heal/aep/plan.py:259-289) and 'login_tracking' matches no keyword (235-252) -> heal_supported stamped False (324-339); capability matrix always False for aep_websdk (diagnosis_capabilities.py:89-90)

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

### Authentication Interactions → Signup

**Status: ❌ BROKEN** · registry key `signup` · verification: SPOT-VERIFIED

The probe targets password forms that also carry a name/register/autocomplete=name input, confirmed by a signup text hint, and focuses a field while capturing AEP beacons (auth_probe.py:34-37, 211-222, 224-238, 300-310). In the default 'prescriptive' mode the verdict uses the seeded formStart blueprint (catalog.py:80 + 265-285) through _compare_aep, whose activity gate only accepts link-click pushes (comparator.py:752-757, 763-770; util/aep_xdm_utils.py:101-102 skips other web.webinteraction.* subtypes) — so a signup tracked with the exact expected formStart XDM still FAILs GAP_MISSING_TRACKING, and linkClicks-tracked signups FAIL GAP_WRONG_EVENT (772-790). Only the non-default legacy mode (discovery_mode=off) produces a sane, though generic, verdict via interaction_count (prescriptive_probe.py:229-242).

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible forms matching form:has(input[type='password']):has(input[name*='name' i], input[name*='register' i], input[autocomplete='name']) whose text matches /\b(sign\s*up|register|create\s*account|join)\b/i or contains 'name' (auth_probe.py:34-37, 66, 211-222); action = focus first email/text/password input, else click the form (224-238). AEP capture: URL path /ee/(seg/)*vN/(interact|collect) (util/aep_xdm_utils.py:21-30), events[].xdm.eventType from POST body, sendBeacon recovery, HTTP>=400 receipt disqualification. Default prescriptive PASS requires a webInteraction.linkClicks push (activity gate) AND a push with eventType == 'web.webinteraction.formstart' carrying web.webInteraction.name (comparator.py:752-806). Legacy PASS: >=1 non-page-view, non-decisioning XDM eventType beacon (beacon_capture.py:72-85, 257-270).

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:34-37, 211-222, 224-238, 300-310` — Signup selector (password form with name/register field), signup-hint resolver, form-focus action, dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64` — evaluate_probe_interaction called with interaction_filter_key='signup', scenario_id 'signup_tracking'
  - `backend/core/interaction/probes/runner.py:460-483` — Dispatched behind GATE_AUTH_PROBE; subtype narrowing via probe_common.subtype_keys_for_scope (probe_common.py:175-183)
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine stage entry (audit_type='aep_websdk', discovery_mode passthrough)

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — Beacon capture window around the focus action incl. sendBeacon recovery and Edge receipts
  - `backend/util/aep_xdm_utils.py:21-30, 59-82` — Edge URL predicate + parse_aep_post_data normalizing events[].xdm into pushes with lowercased 'event'
  - `backend/core/contract/blueprint/catalog.py:80, 265-285` — Seeded AEP blueprint for 'signup': eventType web.webinteraction.formStart, required web.webInteraction.name
  - `backend/core/contract/comparator.py:742-813` — _compare_aep default verdict; link-click-only activity gate at 752-757/763 blocks formStart evidence
  - `backend/core/interaction/probes/beacon_capture.py:173-194, 257-270` — Legacy-mode AEP interaction classification and PASS/FAIL counter (discovery_mode=off only)

**Heal recipe:**
  - (none)

**Gaps:**
- Same _compare_aep defect as Login: link-click-only activity gate (comparator.py:757, 763-770) makes contract-conformant formStart tracking FAIL GAP_MISSING_TRACKING
- Non-standard expected eventType 'web.webinteraction.formStart' guarantees GAP_WRONG_EVENT on real-world signup tracking (linkClicks/custom events)
- Selector requires a name/register field INSIDE the password form plus a text hint (auth_probe.py:34-37, 219-222) — misses dedicated signup pages without a 'name' field and multi-step registrations
- Signup vs Login distinction is regex-on-form-text only (auth_probe.py:66-67, 207-209, 219-222); no payload-level distinction between sibling verdicts
- No AEP heal recipe: 'signup'/'signup_tracking' resolve to None in core/heal/aep/plan.py (259-289, 235-252) -> heal_supported False

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

### Authentication Interactions → Password toggle

**Status: ❌ BROKEN** · registry key `password_toggle` · verification: SPOT-VERIFIED

The probe clicks show/hide-password controls and even verifies the input type flipped (re-clicking if not), capturing AEP beacons during the click (auth_probe.py:38-41, 251-274, 311-320). The default 'prescriptive' verdict path is defective for this key exactly as for its siblings: the seeded blueprint expects web.webinteraction.formStart (catalog.py:81 + 265-285) — semantically wrong for a click interaction — and _compare_aep's activity gate only counts link-click pushes (comparator.py:752-757, 763-770), so formStart-conformant tracking FAILs GAP_MISSING_TRACKING while a linkClicks-tracked toggle FAILs GAP_WRONG_EVENT (772-790). Legacy mode (non-default) gives a generic interaction_count verdict (prescriptive_probe.py:229-242).

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible controls matching button[aria-label*='password' i], [class*='password-toggle'], [class*='show-password'], [class*='hide-password'] (auth_probe.py:38-41); action = click, wait 300ms, compare the page's FIRST input[type='password'] type attribute before/after and re-click if unchanged (251-274). AEP capture: URL path /ee/(seg/)*vN/(interact|collect), events[].xdm.eventType from POST body, sendBeacon recovery, HTTP>=400 receipt disqualification (beacon_capture.py:325-398, util/aep_xdm_utils.py:21-30). Default prescriptive PASS requires a webInteraction.linkClicks push AND a 'web.webinteraction.formstart' push with web.webInteraction.name (comparator.py:752-806). Legacy PASS: >=1 non-page-view, non-decisioning XDM eventType beacon.

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:38-41, 251-274, 311-320` — Toggle selector, click-and-verify-type-flip action (re-click on no flip), dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64` — evaluate_probe_interaction with interaction_filter_key='password_toggle', scenario_id 'password_toggle_tracking'
  - `backend/core/interaction/probes/runner.py:460-483` — Dispatch behind GATE_AUTH_PROBE (interaction_scope.py:27)
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine stage entry

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — Capture window around the toggle click (network + sendBeacon + Edge receipts)
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL predicate gating which requests count
  - `backend/core/contract/blueprint/catalog.py:81, 265-285` — Seeded AEP blueprint: formStart-on-focus contract applied to this click subtype
  - `backend/core/contract/comparator.py:742-813` — _compare_aep default verdict with the link-click-only activity gate defect (752-757, 763)
  - `backend/core/interaction/probes/beacon_capture.py:173-194, 257-270` — Legacy-mode interaction classification / counter (discovery_mode=off only)

**Heal recipe:**
  - (none)

**Gaps:**
- Same _compare_aep link-click-only activity gate defect (comparator.py:757, 763-770)
- Blueprint contract is doubly wrong for this key: expects formStart on trigger 'focus' (catalog.py:274, 282) though the probe performs a CLICK; no toggle-specific expected event exists
- Type-flip verification uses the page-global first input[type='password'] (auth_probe.py:254), not the input adjacent to the clicked toggle — false re-clicks on multi-form pages
- No password-toggle-specific XDM assertion in legacy mode; any non-page-view event during the click window passes
- No AEP heal recipe: 'password_toggle'/'password_toggle_tracking' resolve to None (core/heal/aep/plan.py:259-289, 235-252)

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

### Authentication Interactions → OTP verification

**Status: ❌ BROKEN** · registry key `otp_verification` · verification: SPOT-VERIFIED

The probe focuses an OTP-shaped input and types '1' while capturing AEP beacons (auth_probe.py:42-45, 276-286, 321-330), and rows are keyed 'otp_verification' end-to-end. The default 'prescriptive' verdict shares the family defect: seeded formStart blueprint (catalog.py:82 + 265-285) judged by _compare_aep whose activity gate accepts only link-click pushes (comparator.py:752-757, 763-770), so even exact-contract formStart tracking FAILs GAP_MISSING_TRACKING. Additionally, OTP inputs practically never exist on the public pages the audit visits (they appear mid-auth-flow after a credential submit), so on most sites this key silently produces zero scenario rows outside scoped runs.

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible inputs matching input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], input[name*='otp' i], input[id*='otp' i], [class*='otp'] input (auth_probe.py:42-45); action = focus + fill('1') + 300ms wait (276-286). AEP capture: URL path /ee/(seg/)*vN/(interact|collect), events[].xdm.eventType from POST body, sendBeacon recovery, HTTP>=400 receipt disqualification (beacon_capture.py:325-398). Default prescriptive PASS requires a webInteraction.linkClicks push AND a 'web.webinteraction.formstart' push with web.webInteraction.name (comparator.py:752-806). Legacy PASS: >=1 non-page-view, non-decisioning XDM eventType beacon. When no OTP control exists, no row is emitted; scoped audits get a score-neutral INFO row (aep.py:608-633, interaction_scope.py:662-683).

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:42-45, 276-286, 321-330` — OTP selector, focus+fill('1') action, dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64` — evaluate_probe_interaction with interaction_filter_key='otp_verification', scenario_id 'otp_verification_tracking'
  - `backend/core/interaction/probes/runner.py:460-483` — Dispatch behind GATE_AUTH_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073, 608-633` — Stage entry + scoped no-target INFO row emission when no OTP control is found

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398` — Capture window around focus/fill (network + sendBeacon + Edge receipts)
  - `backend/util/aep_xdm_utils.py:21-30, 59-82` — Edge URL predicate + XDM push normalization
  - `backend/core/contract/blueprint/catalog.py:82, 265-285` — Seeded AEP blueprint: formStart contract with required web.webInteraction.name
  - `backend/core/contract/comparator.py:742-813` — _compare_aep default verdict; link-click-only activity gate defect (752-757, 763)
  - `backend/core/interaction/probes/beacon_capture.py:173-194, 257-270` — Legacy-mode interaction classification / counter (discovery_mode=off only)

**Heal recipe:**
  - (none)

**Gaps:**
- Same _compare_aep link-click-only activity gate defect (comparator.py:757, 763-770)
- OTP fields only exist mid-auth-flow (post credential submit); the probe never drives a login first, so on real sites this key almost always finds zero targets — needs a flow-aware probe or explicit 'requires user journey' marking
- Blueprint eventType 'web.webinteraction.formStart' is non-standard; no OTP-specific expected event
- Fill('1') into inputs with maxlength=1 exercises only the first box of segmented OTP widgets; input/change-based tracking on completion never fires
- No AEP heal recipe: 'otp_verification'/'otp_verification_tracking' resolve to None (core/heal/aep/plan.py:259-289, 235-252)

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

### Authentication Interactions → Forgot password

**Status: ❌ BROKEN** · registry key `forgot_password` · verification: SPOT-VERIFIED

The probe clicks 'Forgot password' links/buttons and captures AEP beacons during the click, with navigating clicks' linkClicks payloads recoverable via the sendBeacon hook (auth_probe.py:46-49, 240-249, 331-340; beacon_capture.py:297-322, 384-387). The default 'prescriptive' verdict is defective twice over for this key: the seeded blueprint expects formStart (catalog.py:83 + 265-285) though real forgot-password tracking is a link click, so a linkClicks-tracked click FAILs GAP_WRONG_EVENT (comparator.py:772-790), and a formStart-conformant one FAILs the link-click-only activity gate (752-757, 763-770). The probe also has no page restore: forgot_password sorts FIRST in the subtype loop (auth_probe.py:353-359) and its click can navigate away, leaving the remaining five auth subtypes probing the wrong page.

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible controls matching a[href*='forgot' i], button:has-text('Forgot'), a:has-text('Forgot password'), a:has-text('Forgot Password') (auth_probe.py:46-49); action = click + 400ms wait, no navigation guard or go-back (240-249). AEP capture (1.5s settle): URL path /ee/(seg/)*vN/(interact|collect), events[].xdm.eventType from POST body, sendBeacon Blob recovery (critical for navigating clicks), HTTP>=400 receipt disqualification. Destination page-views are excluded (all pageView spellings + decisioning.proposition*, beacon_capture.py:50-85). Default prescriptive PASS requires a webInteraction.linkClicks push AND a 'web.webinteraction.formstart' push with web.webInteraction.name (comparator.py:752-806). Legacy PASS: >=1 non-page-view XDM eventType beacon.

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:46-49, 240-249, 331-340` — Forgot-password selector, click action (400ms wait, no restore), dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64, 353-359` — evaluate_probe_interaction with key 'forgot_password', scenario_id 'forgot_password_tracking'; runs first in the sorted subtype loop
  - `backend/core/interaction/probes/runner.py:460-483` — Dispatch behind GATE_AUTH_PROBE
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine stage entry

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 297-322` — Capture window around the click; sendBeacon Blob recovery rescues alloy /collect link-click payloads on navigation
  - `backend/core/interaction/probes/beacon_capture.py:50-85, 173-194` — Navigation page-view exclusion (all spellings) so the destination page-view can't false-pass the click
  - `backend/util/aep_xdm_utils.py:21-30, 85-110` — Edge URL predicate; link-click XDM evidence rule used by the comparator's activity gate
  - `backend/core/contract/blueprint/catalog.py:83, 265-285` — Seeded AEP blueprint: formStart contract — mismatched to a click interaction
  - `backend/core/contract/comparator.py:742-813` — _compare_aep default verdict; linkClicks-tracked clicks FAIL GAP_WRONG_EVENT (772-790), formStart-tracked FAIL the activity gate (752-757, 763)

**Heal recipe:**
  - (none)

**Gaps:**
- Blueprint/comparator combination cannot PASS realistic tracking: expected formStart vs real-world linkClicks (comparator.py:772-790) and link-click-only activity gate vs contract-conformant formStart (757, 763-770)
- No navigation guard or page restore after the click (auth_probe.py:240-249); forgot_password runs FIRST (sorted loop, 353-359) so a navigating click contaminates the other five auth subtypes' probes on this page
- Expected event for a click subtype should be web.webinteraction.linkClicks (or an acceptance set), not the form template
- No AEP heal recipe: 'forgot_password'/'forgot_password_tracking' resolve to None (core/heal/aep/plan.py:259-289, 235-252)

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

### Authentication Interactions → Social login

**Status: ❌ BROKEN** · registry key `social_login` · verification: SPOT-VERIFIED

The probe clicks social/OAuth controls (Google/Facebook/Apple aria-labels, [class*='social-login'], a[href*='oauth'], 'Continue with' buttons) and captures AEP beacons during the click (auth_probe.py:50-54, 240-249, 341-350). The default 'prescriptive' verdict carries the family defect: seeded formStart blueprint (catalog.py:84 + 265-285) judged by _compare_aep whose activity gate accepts only link-click pushes (comparator.py:752-757, 763-770) and whose wrong-event branch rejects linkClicks-tracked clicks (772-790) — so neither realistic tracking shape can PASS. Clicking a[href*='oauth'] can also navigate to a third-party OAuth page with no restore, where no first-party AEP beacons exist, and although social_login runs last among auth subtypes the gesture probe follows on the wrong page (runner.py:485-508).

**Detection signal (what the current code looks for):**

DOM trigger: up to 2 visible controls matching button[aria-label*='Google' i], button[aria-label*='Facebook' i], button[aria-label*='Apple' i], [class*='social-login'], a[href*='oauth'], button:has-text('Continue with') (auth_probe.py:50-54); action = click + 400ms wait, no navigation guard (240-249). AEP capture (1.5s settle): URL path /ee/(seg/)*vN/(interact|collect) host-agnostic, events[].xdm.eventType from POST body, sendBeacon Blob recovery, HTTP>=400 receipt disqualification; destination/provider page-views excluded. Default prescriptive PASS requires a webInteraction.linkClicks push AND a 'web.webinteraction.formstart' push with web.webInteraction.name (comparator.py:752-806). Legacy PASS: >=1 non-page-view, non-decisioning XDM eventType beacon fired before the OAuth redirect completes.

**Detector / probe code:**
  - `backend/core/interaction/probes/auth_probe.py:50-54, 240-249, 341-350` — Social-login selector, click action (no restore), dispatch entry
  - `backend/core/interaction/probes/auth_probe.py:82-114, 57-64` — evaluate_probe_interaction with interaction_filter_key='social_login', scenario_id 'social_login_tracking'
  - `backend/core/interaction/probes/runner.py:460-483, 485-508` — Dispatch behind GATE_AUTH_PROBE; gesture probe follows immediately (affected if the click navigated)
  - `backend/core/audit/engines/aep.py:2058-2073` — AEP engine stage entry

**AEP evidence path:**
  - `backend/core/interaction/probes/beacon_capture.py:325-398, 297-322` — Capture window around the click incl. sendBeacon recovery for beacons flushed during the OAuth redirect
  - `backend/util/aep_xdm_utils.py:21-30` — AEP Edge URL predicate (first-party CNAMEs count; provider domains produce no matches)
  - `backend/core/contract/blueprint/catalog.py:84, 265-285` — Seeded AEP blueprint: formStart contract — mismatched to a click/redirect interaction
  - `backend/core/contract/comparator.py:742-813` — _compare_aep default verdict with the link-click-only activity gate (752-757, 763) and wrong-event rejection of linkClicks tracking (772-790)
  - `backend/core/interaction/probes/beacon_capture.py:173-194, 257-270` — Legacy-mode interaction classification / counter (discovery_mode=off only)

**Heal recipe:**
  - (none)

**Gaps:**
- Same unwinnable default contract as Forgot password: formStart expected for a click subtype + link-click-only activity gate (comparator.py:752-790, catalog.py:274)
- No navigation guard/restore after clicking OAuth links (auth_probe.py:240-249) — the browser can land on a third-party provider page; the following gesture probe (runner.py:485-508) then runs off-site
- 1.5s settle (beacon_capture.py:329) can miss beacons on slow OAuth redirects even with the sendBeacon hook
- No social-provider-specific assertion (which provider was clicked is only in the row's control_label, never in the XDM check)
- No AEP heal recipe: 'social_login'/'social_login_tracking' resolve to None (core/heal/aep/plan.py:259-289, 235-252)

**Verifier notes:** Decisive citations re-verified manually in the main session: formStart contracts for all 6 keys (catalog.py:79-84 + 265-285), comparator linkClicks-only activity gate (comparator.py:752-770) making formStart contracts structurally unpassable, focus/click probe actions (auth_probe.py:224-254).

---

## Cross-check: existing docs & test bench (leads, not ground truth)

**Test bench:** `C:\Users\roger.a\Desktop\xerabank-Web-App\html\interactions.html`

- header: hamburger_menu (hamburger button w/ aria-controls), menu_navigation, anchor_link_navigation (links point at interactions.html#... anchors)
- #ix-primers (top-of-DOM detection primers, round 3): click_phone (tel: link), click_whatsapp (wa.me link), click_to_top (visible .back-to-top button), hover_dropdown (nav-dropdown-toggle aria-haspopup), plus static samples for modal_interaction (role=dialog aria-modal), alert_popup (role=alertdialog .alert-dialog), fullscreen_overlay (.fullscreen-overlay), loading_indicators (.loading.spinner role=status)
- #ix-inputs: text_input, checkbox_selection, radio_button_selection, date_picker, file_upload, otp_input (ixOtp1-6), multi_select_dropdown
- #ix-selectnav: tabs (ixTabAccounts/Cards/Loans role=tab), filters (data-filter + ix-card data-cat), sort_selection (ixSort), category_selection (ix-category-row), breadcrumb_navigation, pagination (ixPager, <a href> w/ aria-labels), sidebar_navigation
- #ix-popup: popup (ixPromo), modal_interaction (ixModalOpen/Confirm), alert_popup, tooltip (data-tooltip, ixTip), side_drawer (ix-drawer-toggle), fullscreen_overlay (ixOverlay)
- #ix-scroll: horizontal_scroll (offer strip), sticky_scroll (ix-sticky-note), parallax_scroll (ix-parallax), scroll_reveal_animation, infinite_scroll (bounded transaction history, data-page)
- #ix-media: hero_banner, carousel_slider, video_play_pause (ixVideo/ixVideoBtn), image_zoom (ixZoomImg, .zoom-trigger), lightbox_interaction (data-lightbox), gallery_interaction (data-gallery)
- #ix-feedback: loading_indicators, progress_bars (ixProgress), success_messages (ixSaveBanner .success), error_messages (ixPayBanner role=alert), toast_notifications (ixToastWrap seeded .toast), confirmation_dialogs (ixTransferBtn/ixTransferDone)
- #ix-auth: login, signup (ixSignupForm incl. ixSignupPassword), password_toggle (ixPwdToggle), otp_verification (ixOtpVerify), forgot_password, social_login (data-provider)
- #ix-gesture: swipe (ix-swipe-card/prev/next), drag_and_drop (ix-zone-review/approved), pinch_zoom (ix-pinch-stage/plus/minus), pull_to_refresh (ix-ptr-btn/list/spin), long_press (data-long-press)

Deliberately untracked lab page built during the 2026-07-07 overnight run (8 parallel-agent-built sections, scoped CSS + defensive IIFE JS, zero analytics calls so the audit sees genuine gaps). Also searched C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App - no interactions.html there; the only copy is in xerabank-Web-App\html (untracked, no git repo needed). Site backups: xerabank-Web-App\html-backup-2026-07-05|06|07. Page includes probe workarounds worth knowing when cross-checking: position:static header override (fixed .site-header silently intercepted probe clicks), a 1.2s overlay auto-dismiss watchdog (open showModal() dialog blocked all later clicks), same-page header anchors (nav probe never navigates back). Served at https://localhost:8443/interactions.html when the xerabank https server runs. Docs say '71-interaction coverage / 62 probed subtypes'; the current registry (backend/data/audit_interaction_registry.json) contains 70 filter_keys - the 71 vs 70 discrepancy is itself a lead to reconcile.

**Previously documented gaps/bugs (from docs — each must be re-confirmed against current code before acting):**

| Area | Description | Source |
|---|---|---|
| popup_overlay_probe - modal/alert/fullscreen candidate selection | modal_interaction, alert_popup, fullscreen_overlay stayed at 0 across all 3 rounds despite static, visible, correctly-classed twin elements at mid-page AND top of DOM; tooltip and side_drawer from the SAME probe matched fine. Doc's verdict: 'Likely a candidate-selection quirk in the probe (it favor… | docs/AEP-Overnight-Run-2026-07-07.md 'Honest gaps' #1 |
| click_to_top_probe selector shape | A <button class="back-to-top" aria-label="Back to top"> was added; the click_to_top_probe still logged 0, 'so its selector wants a different shape (probably an <a href="#top">-style control or a specific position) - needs a probe read to pin down.' (probe gap) | docs/AEP-Overnight-Run-2026-07-07.md 'Honest gaps' #2 |
| confirmation_dialogs flakiness (feedback probe) | 'matched in round 1, then flaky (0 in rounds 2-3) because the confirm card is display:none until its button is clicked and the probe only catches it if a prior click happened to open it. A static visible twin would make it reliable (not attempted - out of the 3-round budget).' (probe gap) | docs/AEP-Overnight-Run-2026-07-07.md 'Honest gaps' #3 |
| Detector bug: cta_tracking_engine overlay dismissal | 'cta_tracking_engine opens a page's showModal() dialog and only ESC-dismisses overlays after SOME clicks, not every click that opens a layer -> the open modal blocks all subsequent probes.' (detector bug 1/4; root cause of round-1 input/checkbox/radio/otp/navigation zeros) | docs/AEP-Overnight-Run-2026-07-07.md 'Detection-engine robustness findings' |
| Detector bug: probe_common.scroll_control_into_view_if_needed | 'treats box.y >= 0 as "in viewport" and never scrolls clear of a position:fixed header -> top-edge clicks time out.' Was silently killing filters, image_zoom, tabs and more. (detector bug 2/4) | docs/AEP-Overnight-Run-2026-07-07.md 'Detection-engine robustness findings' |
| Detector bug: navigation_probe._run_link_subtype | 'has no navigate-back after clicking an off-page link, and drops any matched element lacking an href attribute (so button-based pagers never survive).' Caused nav-subtype drift to the wrong page. (detector bug 3/4) | docs/AEP-Overnight-Run-2026-07-07.md 'Detection-engine robustness findings' |
| Detector bug: silent per-candidate click failures | 'Per-candidate click failures are swallowed at logger.debug and matched_count counts SUCCESSFUL probes, so "found but all failed" silently reads as "not found".' (detector bug 4/4) | docs/AEP-Overnight-Run-2026-07-07.md 'Detection-engine robustness findings' |
| location_probe classification | Location detection returns 'Not Present' on xerabank index.html and contact.html - the probe does not classify Branch Locator links (a[href*=branch]...) as a location control, so no healable row reaches the UI even though the location heal recipe is live-proven. Detection-side follow-up on location… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md sec.12; ...AEP-AutoHeal-Interaction-Status.md row 12 |
| page_load / aep_page_view wizard surfacing | aep_page_view is an infrastructure-scope signal the interaction wizard doesn't surface; heal only reachable via the heal API with scenario_ids=["aep_page_view"]. 'To make it UI-tickable, the audit needs an infrastructure/page-load scope option in the wizard (detection-side follow-up).' | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md sec.7; ...AEP-AutoHeal-Interaction-Status.md row 7 |
| hover live-firing unconfirmed | Hover heal deploys clean but synthetic Playwright hover produced ZERO events; 'Most likely Core's hover delegate needs a genuine pointer dwell that Playwright's synthetic mouse doesn't fully emulate.' Needs real-mouse manual check; if still dark, hover delegate settings review (delay/mouseenter-vs-… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md sec.10 |
| Tier-2 duplicate/excessive firing corrections | RealTagsClient.correct_firing_rule / restore_firing_rule raise NotImplementedError (only MockTagsClient path exists) - live dedupe/throttle correction never built; detection code exists but needs infra-scope surfacing; documented path = delete-all-but-one (dedupe) / attach core::conditions::max-fre… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md sec.13-14; ...AEP-AutoHeal-Interaction-Status.md rows 13-14 |
| BUG N1: page-view via sendBeacon Blob | 'When a site sends its page view through the browser's sendBeacon fire-and-forget channel, our detection step can't read that message body... so it reports "no valid page view"' - page_load FAIL on chipotle despite firing; fix direction = reuse the in-page hook already used for clicks + accept non-… | git backup-roger_ui-2026-07-06:docs/AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md BUG N1 |
| Obs O3: 9 of 27 interactions have no per-type AEP verdict | button_click / text_link / logo_home / card_click are folded into the generic CTA check (key 'cta'); location / popup / hero_banner have no dedicated AEP probe (discovery-only); click_whatsapp and click_to_top were never exercised on a reachable AEP site. Per-type verdicts would require new probe w… | git backup-roger_ui-2026-07-06:docs/AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md sec.1 + main table |
| internal_search_tracking FAIL on ibm.com (unexplained) | Still FAIL after the Issue 1-2 fixes: 'either IBM's search event shape isn't matched, or it's a true finding. No longer explainable by Issues 1-2.' | git backup-roger_ui-2026-07-06:docs/AEP-Detection-Issues-2026-07-02.md Issue 3 |
| Blanket CTA WARNs | 'Post-fix vasopot still returns WARN for most logo/text-link/hero rows' - expected FAILs for deliberate missing-field/duplicate traps not fully surfacing; CTA WARN strategy listed as open in memory ledger too. | git backup-roger_ui-2026-07-06:docs/AEP-Detection-Issues-2026-07-02.md Issue 3 |
| Bot-blocked / unreachable pages scoring | Issue 5: unreachable pages get a misleading score (adobe.com surfaced it); separately 2026-06-30 doc: marriott/dicks/mcdonalds refuse headless Chromium so neither AEP nor Adobe can be audited - coverage limitation of the whole engine. | git backup-roger_ui-2026-07-06:docs/AEP-Detection-Issues-2026-07-02.md; ...AEP-Interaction-Detection-Live-Findings-2026-06-30.md |
| Structural: quadrants unreachable for interactions | 'count-based interaction probes only emit PASS/FAIL, so Mistracked & Unutilized are unreachable for interactions (ORPHAN is emitted nowhere -> Unutilized is globally dead)'; plus 'Dark data is the wrong label' for coverage gaps. Design fixes were pending user's call as of 2026-06-30. | git backup-roger_ui-2026-07-06:docs/AEP-Interaction-Detection-Live-Findings-2026-06-30.md structural findings |
| Hover-noise domination of Dark Data | 'hover_subtype_probes synthesizes a fixed ~8 FAIL rows from broad overlapping selectors that match any page regardless of whether the site tracks hovers -> hover noise dominates the Dark Data list (and real sites don't track hovers).' | git backup-roger_ui-2026-07-06:docs/AEP-Interaction-Detection-Live-Findings-2026-06-30.md structural findings |
| search key-press variant | Search recipe uses core::events::submit; TRUE non-form search widgets need a key-press(Enter) trigger variant (delegate exists in the live package) - noted as enhancement, not needed for form-based search. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md sec.8 |
| WBS deadline leads (not yet cross-checked) | Per MEMORY.md summary of docs/AEP-WBS-Daily-Plan.xlsx: 21 recipe builds family-batched, '8 never-UI-tested recipes 7.x', 'commerce_events UNPROVEN', '9 detection fixes 8.x' scheduled to the 2026-07-14 deadline. The xlsx is binary and was not parsed this session - treat these numbers as unverified l… | docs/AEP-WBS-Daily-Plan.xlsx (via MEMORY.md aep-wbs-deadline-2026-07-14 summary) |
| Doc location drift (for cross-checking) | AEP-AutoHeal-Interaction-Status.md, AEP-AutoHeal-Overnight-Run-2026-07-05.md, AEP-Detection-Issues-2026-07-02.md, AEP-Interaction-Detection-Live-Findings-2026-06-30.md, AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md and Interaction-Detection-Accuracy.md exist ONLY on branch backup-ro… | git ls-tree across branches (this session) |

<details><summary>Per-interaction claims found in docs/backup branch (click to expand)</summary>

| Key / label | Claim | Source |
|---|---|---|
| (overall detection census) | 3-round detection loop on the interactions.html lab: subtypes detected climbed 32/62 (52%) -> 53/62 (85%) -> 57/62 (92%); engine correctly reports every added-but-untracked control as Dark Data / FAIL. Audit logs: backend/logs/audit_20260707_034620\|042502\|044123_detection-campaign.txt; raw captur… | docs/AEP-Overnight-Run-2026-07-07.md (working tree) |
| button_click | Detection 'live-verified (ibm)'; heal covered by the live-proven per-element click heal (status matrix, 2026-07-05). But 2026-07-01 verification says button clicks are detected only folded into the CTA engine (key 'cta') - no distinct button_click scenario on the AEP path (Obs O3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; git backup-roger_ui-2026-07-06:docs/AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| cta | LIVE-PROVEN 2026-07-05: 11 scoped rules deployed on xerabank; per-row rollback bulb test (1 off, 10 stayed lit). Detection PASS on verizon (aep_cta_3/4), PASS/WARN on macys/intel/ibm/chipotle (2026-07-01). After the 2026-07-02 search-nudge fix, ibm CTA coverage went 1 -> 11 rows; 'Blanket CTA WARNs… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md; ...AEP-Detection-Issues-2026-07-02.md |
| text_link | Detection live-verified on xerabank ('Read More' links - 3 identical links got 3 distinct rules); heal live-proven. 2026-07-01 doc: folded into aep_cta_* family, no distinct text_link scenario (Obs O3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| logo_home | Status matrix: 'code + registry' only (not live-verified). 2026-07-01 doc: classified in discovery inventory, NO distinct AEP scenario emitted (Obs O3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| card_click | Status matrix: code + registry. 2026-07-01: discovery-only, no distinct AEP scenario. 2026-07-02 fix produced 'card_click rows for the first time (W button = FAIL)' on vasopot. 12-Per-Interaction-Reference: 'P1 - listed in blueprint but not yet in default seed... Confirm before heal.' | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-Detection-Issues-2026-07-02.md; backend/docs/12-Per-Interaction-Reference.md (working tree) |
| image_click | Detection via image_click_probe, code + registry per status matrix; 2026-07-01: image_click_tracking PASS on ibm.com (AEP + Adobe agree) and a correct FAIL on intel (0 tracking calls on the logo). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| click_phone | Status matrix: code + registry. 2026-07-01: click_to_phone_tracking PASS on macys.com (tel: link), AEP + Adobe agree. Lab page has a tel: primer link (added round 3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| click_whatsapp | Status matrix: code + registry. 2026-07-01: NOT exercised live - 'Rare on US AEP sites; no reachable AEP site had a wa.me/WhatsApp click' (probe ran, 0 matches). Lab page has a wa.me primer link. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| click_to_top | Status matrix: code + registry. 2026-07-01: not exercised (0 matches). Overnight 2026-07-07: click_to_top_probe still logged 0 on the lab page despite a <button class="back-to-top" aria-label="Back to top"> - 'its selector wants a different shape (probably an <a href="#top">-style control or a spec… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; docs/AEP-Overnight-Run-2026-07-07.md (working tree) |
| hero_banner | Status matrix: detection live-verified (ibm 2026-07-02), heal via same per-element click mechanism. 2026-07-01 doc contradicts partially: 'no distinct AEP scenario (discovery placement only)' (Obs O3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| popup | Status matrix: code + registry, routes to click recipe. 2026-07-01: chipotle modal present but 'no discrete popup scenario on the AEP path' (Obs O3). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| form (submit phase, rows aep_form_submit_{i}) | LIVE-PROVEN 2026-07-05: per-form scoped rules, first-try clean deploy, Edge accepted formSubmit, bulb test passed, intel.com cross-check matched row-for-row. Intel cross-site audit 127: all five form-phase row types detected per-form with real selectors - 'the new row types are not xerabank-specifi… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-AutoHeal-Overnight-Run-2026-07-05.md |
| form (start phase, aep_form_start_{i}) | LIVE-PROVEN 2026-07-05 (first live firing of core::events::focus); 1 clean formStart per field focus. Post-heal re-audit (audit 126): every aep_form_start_{i} and aep_form_view_{i} row flipped FAIL -> PASS while un-healed rows stayed FAIL - product's own detection recognizes the healed state. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-AutoHeal-Interaction-Status.md |
| form (field-error phase, aep_form_field_error_{i}) | LIVE-PROVEN 2026-07-06 (heal-ba38d17d8a9e707e): bad email -> exactly one formError with heal id; valid email -> doorman (custom-code condition !element.checkValidity()) blocked it, zero events; per-row rollback verified at API layer. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md |
| form (view phase, aep_form_view_{i}) | LIVE-PROVEN 2026-07-06 (heal-f6a97ef8bbac7b73): one formView per form (firstEntry kept via event_settings_for), no re-fire on scroll away/back; bulb test passed. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md |
| form (abandon phase, aep_form_abandon_{i}) | LIVE-PROVEN 2026-07-06 (heal-2dd7905cb99f98c1) with honest limits: custom-code EVENT (input/submit/pagehide/beforeunload, fires only when started && !submitted); delivery-at-unload browser-dependent; one observed double-fire, hardened with {once:true}; 'abandon' = started-but-not-submitted-then-lef… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md |
| page_load (aep_page_view) | LIVE-PROVEN 2026-07-06 + 0-events mystery SOLVED: recipe trigger fixed window-loaded -> core::events::library-loaded. Detection-surfacing caveat: aep_page_view is a page-load (infrastructure) signal the interaction wizard does NOT surface; heal was driven via the heal API with scenario_ids=["aep_pa… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| search (internal_search_tracking) | LIVE-PROVEN 2026-07-06 (heal-575e00a8a65b275e) after wrapping xerabank's #siteSearch in a real <form>; Enter fired internalSearch with heal id; rollback + silence confirmed. Enhancement noted: key-press(Enter) trigger variant needed for TRUE non-form search widgets. 2026-07-02: internal_search_trac… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-Detection-Issues-2026-07-02.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| scroll (aep_scroll_depth) | LIVE-PROVEN 2026-07-06 (enters-viewport on footer sentinel) + silence-after-rollback confirmed. 2026-07-01: aep_scroll_depth WARN (null-key infra) on macys, consistent with Adobe (inconclusive on both engines). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| horizontal_scroll / infinite_scroll / sticky_scroll / scroll_reveal_animation / parallax_scroll | 2026-07-01 per-site verdicts: horizontal_scroll FAIL correct (intel); infinite_scroll WARN consistent (chipotle); sticky_scroll PASS (verizon, +3 sites); scroll_reveal_animation WARN consistent (intel); parallax_scroll FAIL correct (macys). Status matrix: all route to the one grouped scroll recipe. | git backup-roger_ui-2026-07-06:docs/AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md; ...AEP-AutoHeal-Interaction-Status.md |
| hover | Status matrix (2026-07-05): heal deploys clean but synthetic hover did NOT fire - 'needs REAL-mouse check'; scroll and click fired fine in the same run so wiring is correct. 2026-07-01: aep_hover_tracking FAIL on intel = CORRECT (sites don't track hover; AEP + Adobe agree across all 6 sites). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| hover_animation / hover_tooltip / hover_dropdown / hover_zoom | 2026-07-01: all detected with right keys and correct FAILs (hover_tooltip had 1 low-confidence PASS attributed to hover-noise). 2026-06-30 structural finding: hover_subtype_probes 'synthesizes a fixed ~8 FAIL rows from broad overlapping selectors that match any page' -> hover noise dominates the Da… | git backup-roger_ui-2026-07-06:docs/AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md; ...AEP-Interaction-Detection-Live-Findings-2026-06-30.md |
| dropdown (dropdown_menu_tracking) | Heal LIVE-PROVEN 2026-07-06 (heal-ed381ac05da54906): click on nav dropdown toggle -> linkClicks with heal id; silence-after-rollback confirmed; one dropdown row showed 'Accurate' because alloy auto-collection reports non-navigating toggle clicks. 2026-07-01 detection: PASS x4 on intel, also PASS ve… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| location (location_interaction_tracking) | Recipe LIVE-PROVEN (heal-a1fdb0b164fa5a6c: branch-locator link click fired linkClicks with heal id) BUT detection gap: location PROBE returned 'Not Present' on both index.html and contact.html - did not classify xerabank's Branch Locator links; no healable row via UI; detection-side follow-up on lo… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-AutoHeal-Interaction-Status.md; ...AEP-New-Site-Interaction-Detection-Verification-2026-07-01.md |
| (Tier-2) duplicate firing / excessive firing (aep_duplicate_events / aep_excessive_firing) | Detection rows exist; LIVE correction path NOT built - RealTagsClient.correct_firing_rule and restore_firing_rule raise NotImplementedError; detection CODE exists but 'needs infra-scope surfacing'; implementation path documented (dedupe = delete all-but-one; throttle = attach core::conditions::max-… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; ...AEP-AutoHeal-Overnight-Run-2026-07-05.md; ...AEP-Detection-Issues-2026-07-02.md |
| (commerce events, aep_commerce_events_classified) | RECIPE-ONLY status: 'a heal recipe exists, but the audit does not yet produce per-element healable rows for it'; detection row is INFO when absent; 'not on the current checklist; e-commerce sites only'. WBS memory flags commerce_events as UNPROVEN. | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; docs/AEP-WBS-Daily-Plan.xlsx (per MEMORY.md summary, xlsx not parsed) |
| text_input / checkbox_selection / radio_button_selection / date_picker / file_upload / otp_input | Status matrix: detection keys exist in registry but 'the rest have NO recipe (detection-only)'. Recipe-Specs decision matrix proposes: checkbox=Yes, radio=Yes, file_upload=Yes, text_input=Probably not (PII), date_picker=On request (DOB PII), otp_input=On request (OTP digits are credentials). | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; docs/AEP-Recipe-Specs-2026-07-07.md (working tree) |
| tabs / filters / sort_selection / category_selection / multi_select_dropdown | Status matrix: detection-only (no heal recipe; dropdown/location are the only Selection-family recipes). Recipe-Specs: tabs=Yes, filters=Yes (highest value, std siteSearch.refinement*), sort=Yes (std siteSearch.sortType/Order), multi_select=Yes, category=Probably not (covered by clicks). Overnight… | git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md; docs/AEP-Recipe-Specs-2026-07-07.md; docs/AEP-Overnight-Run-2026-07-07.md |
| modal_interaction / alert_popup / fullscreen_overlay | Overnight 07-07: still 0 after 3 rounds on the lab page despite static, visible, correctly-classed twin elements placed mid-page and at top of DOM; 'popup_overlay_probe still logged 0 for all three while tooltip and side_drawer from the same probe matched fine. Likely a candidate-selection quirk in… | docs/AEP-Overnight-Run-2026-07-07.md (working tree); git backup-roger_ui-2026-07-06:docs/AEP-AutoHeal-Interaction-Status.md |
| tooltip / side_drawer | Overnight 07-07: both matched fine by popup_overlay_probe on the lab page (tooltip needed data-tooltip attr; side drawer needed ix-drawer-toggle). Detection-only, no heal recipe (Recipe-Specs: tooltip=Probably not; side_drawer=Yes narrow mobile-nav). | docs/AEP-Overnight-Run-2026-07-07.md; docs/AEP-Recipe-Specs-2026-07-07.md |
| confirmation_dialogs | Overnight 07-07: 'matched in round 1, then flaky (0 in rounds 2-3) because the confirm card is display:none until its button is clicked and the probe only catches it if a prior click happened to open it. A static visible twin would make it reliable (not attempted - out of the 3-round budget).' | docs/AEP-Overnight-Run-2026-07-07.md (working tree) |
| menu_navigation / hamburger_menu / breadcrumb_navigation / pagination / sidebar_navigation / anchor_link_navigation / category_selection | Overnight 07-07: nav subtypes recovered in rounds 2-3 after pointing lab header links at same-page anchors (breadcrumb/menu/sidebar/anchor/category/pagination recovered) and adding a hamburger button with aria-controls and pagination as <a href> with aria-labels; root cause was navigation_probe nev… | docs/AEP-Overnight-Run-2026-07-07.md (working tree) |
| swipe / drag_and_drop / pinch_zoom / pull_to_refresh / long_press | Exercised on the lab page's Gesture section (long_press required data-long-press attr add). Recipe-Specs: all gesture family = web relevance low, opt-in only; pinch_zoom = 'Recommend against' (correlates with low-vision users, a11y signal); pull_to_refresh 'native PTR fires no DOM event'. | docs/AEP-Overnight-Run-2026-07-07.md; docs/AEP-Recipe-Specs-2026-07-07.md |
| carousel_slider / video_play_pause / image_zoom / lightbox_interaction / gallery_interaction | Exercised on lab Media section (needed data-lightbox, data-gallery, class=zoom-trigger adds; image_zoom was blocked by the fixed header until round 2). Recipe-Specs: carousel=Yes (click-recipe reskin, auto-rotate must NOT fire), video=Yes lightweight via native Core media delegates, image_zoom=Prob… | docs/AEP-Overnight-Run-2026-07-07.md; docs/AEP-Recipe-Specs-2026-07-07.md |
| loading_indicators / progress_bars / success_messages / error_messages / toast_notifications | Lab round-2 fix: feedback elements were display:none until clicked, probe scans DOM as-is -> rendered visible with classes the probe matches (.spinner, .success, role=alert, seeded .toast). Recipe-Specs: error_messages=Yes (highest of group, web.statusMessage.error, PII risk in strings), success=Ye… | docs/AEP-Overnight-Run-2026-07-07.md; docs/AEP-Recipe-Specs-2026-07-07.md |
| login / signup / password_toggle / otp_verification / forgot_password / social_login | Exercised on lab Authentication section (signup needed a password field added). No recipes exist (all security-review-gated). Recipe-Specs: login=Yes (userAccount.login, attempt != success), signup=Yes (userAccount.createProfile, most PII-dense), forgot_password=Yes (std counter), social_login=Yes… | docs/AEP-Overnight-Run-2026-07-07.md; docs/AEP-Recipe-Specs-2026-07-07.md |
| (engine-level, all interactions) | 2026-06-30 fixed bugs still relevant as leads: Bug A page-view plural spelling counted as click (false positive, usbank/mlb); Bug B sendBeacon /collect Blob invisible (bofa 9/18 clicks missed); Bug C loose /ee\|/interact matcher labels Google Ads/CloudFront/Glassbox as AEP (panera/prudential phanto… | git backup-roger_ui-2026-07-06:docs/AEP-Interaction-Detection-Live-Findings-2026-06-30.md |
| (engine-level, 2026-07-02 campaign) | Issue 1 FIXED: NameError shadowed import killed network beacon capture on every site (92-1147 errors/run). Issue 2 FIXED: early search probe navigated the tab ('test' + Enter), every later stage audited the wrong page - restore via landed_url + _audit_page_urls_equivalent. Still open at doc time: I… | git backup-roger_ui-2026-07-06:docs/AEP-Detection-Issues-2026-07-02.md |
| (per-subtype reference, all 70 registry keys) | backend/docs/12-Per-Interaction-Reference.md (v1.0.0, 2026-07-01) documents per filter key: engine gate/probe, scenario ID, classification rule, audit-gap->heal instruction for every registry subtype, plus subtype->scenario->blueprint cross-reference and the coverage matrix of beacons/fields assert… | backend/docs/12-Per-Interaction-Reference.md (working tree) |
| (shipped heal recipes baseline) | Recipe-Specs lists existing shipped recipes as of 2026-07-07: link/button clicks, page view, all five form phases, internal search, scroll depth, dropdown, hover, location - everything else in the registry has no AEP_HEAL_RECIPES entry (see backend/services/aep_heal_plan.py, now backend/core/... af… | docs/AEP-Recipe-Specs-2026-07-07.md (working tree) |

</details>

## Heal recipe coverage (context only — status above is detection-only)

Coverage: full: 8 · none: 42 · partial: 20

<details><summary>Per-key recipe status (click to expand)</summary>

| Key | Recipe | Deploys | Evidence |
|---|---|---|---|
| `page_load` | full | Rule 'AEP Heal - Page View sendEvent' on Core library-loaded (pageload) + DE 'AEP Heal - Page View XDM' -> alloy sendEvent, XDM web.webPageDetails.pageViews, e… | `backend/core/heal/aep/plan.py:42-49`; `backend/core/heal/aep/plan.py:272` |
| `button_click` | full | Rule 'AEP Heal - Button Click sendEvent' on Core click (a, button, [role=button], input[type=submit\|button]) + DE 'AEP Heal - Link Clicks XDM' -> XDM web.webI… | `backend/core/heal/aep/plan.py:34-41`; `backend/core/heal/aep/plan.py:260` |
| `text_link` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; no text-link-specific eventType or selector | `backend/core/heal/aep/plan.py:262`; `backend/core/contract/blueprint/defaults.py:504` |
| `logo_home` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; no logo/home-specific selector or naming | `backend/core/heal/aep/plan.py:264`; `backend/core/contract/blueprint/defaults.py:505` |
| `click_phone` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; default selector does not target a[href^=tel:] — phone link only covered when t… | `backend/core/heal/aep/plan.py:269`; `backend/core/platform/aep_websdk/rules.py:300-305` |
| `click_whatsapp` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; no wa.me/whatsapp selector — subtype only covered via per-element selector fan-… | `backend/core/heal/aep/plan.py:270`; `backend/core/contract/blueprint/defaults.py:507` |
| `click_to_top` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; no back-to-top-specific selector | `backend/core/heal/aep/plan.py:271`; `backend/core/contract/blueprint/defaults.py:508` |
| `card_click` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; card containers (div/article) not in default selector — covered only via per-el… | `backend/core/heal/aep/plan.py:265`; `backend/core/platform/aep_websdk/rules.py:300-305` |
| `image_click` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; img elements not in default selector — covered only via per-element selector fa… | `backend/core/heal/aep/plan.py:266`; `backend/core/constants/audit_interaction_registry.json:706-1180` |
| `hover` | full | Rule 'AEP Heal - Hover sendEvent' on core::events::hover (a, button, [role=button], delay 0) + DE 'AEP Heal - Hover XDM' -> linkClicks metric with eventType we… | `backend/core/heal/aep/plan.py:163-172`; `backend/core/heal/aep/plan.py:280` |
| `hover_animation` | partial | Fan-in to generic Hover recipe: core hover rule on a/button selectors -> eventType web.webinteraction.hover; no animation-specific handling | `backend/core/heal/aep/plan.py:281`; `backend/core/heal/aep/plan.py:241` |
| `hover_tooltip` | partial | Fan-in to generic Hover recipe: core hover rule -> eventType web.webinteraction.hover; no tooltip-specific selector | `backend/core/heal/aep/plan.py:282` |
| `hover_dropdown` | partial | Fan-in to generic Hover recipe: core hover rule -> eventType web.webinteraction.hover (NOT the dedicated dropdown click recipe) | `backend/core/heal/aep/plan.py:283` |
| `hover_zoom` | partial | Fan-in to generic Hover recipe: core hover rule -> eventType web.webinteraction.hover; no zoom-target selector | `backend/core/heal/aep/plan.py:284` |
| `scroll` | full | Rule 'AEP Heal - Scroll Depth sendEvent' on core::events::enters-viewport (footer, .footer, [data-scroll-sentinel], frequency firstEntry) + DE 'AEP Heal - Scro… | `backend/core/heal/aep/plan.py:140-149`; `backend/core/heal/aep/plan.py:273` |
| `horizontal_scroll` | partial | Fan-in to generic Scroll Depth recipe: vertical near-bottom enters-viewport sentinel -> eventType web.webinteraction.scroll; no horizontal-axis logic | `backend/core/heal/aep/plan.py:274`; `backend/core/platform/aep_websdk/rules.py:308-310` |
| `infinite_scroll` | partial | Fan-in to generic Scroll Depth recipe (firstEntry sentinel fires ONCE — no repeat-load milestones) -> eventType web.webinteraction.scroll | `backend/core/heal/aep/plan.py:275`; `backend/core/platform/aep_websdk/rules.py:310` |
| `sticky_scroll` | partial | Fan-in to generic Scroll Depth recipe -> eventType web.webinteraction.scroll; no sticky-element logic | `backend/core/heal/aep/plan.py:276` |
| `scroll_reveal_animation` | partial | Fan-in to generic Scroll Depth recipe -> eventType web.webinteraction.scroll; no reveal-element targeting | `backend/core/heal/aep/plan.py:277` |
| `parallax_scroll` | partial | Fan-in to generic Scroll Depth recipe -> eventType web.webinteraction.scroll; no parallax-specific handling | `backend/core/heal/aep/plan.py:278` |
| `text_input` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `search` | full | Rule 'AEP Heal - Internal Search sendEvent' on Core submit (form) + DE 'AEP Heal - Site Search XDM' -> linkClicks metric with eventType web.webinteraction.inte… | `backend/core/heal/aep/plan.py:124-139`; `backend/core/heal/aep/plan.py:279` |
| `form` | full | 5-recipe family: filter key routes to 'AEP Heal - Form Submit sendEvent' (Core submit on form, eventType web.webinteraction.formSubmit); scenario/keyword routi… | `backend/core/heal/aep/plan.py:50-123`; `backend/core/heal/aep/plan.py:285` |
| `checkbox_selection` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `radio_button_selection` | partial | ACCIDENTAL keyword hit: scenario id radio_button_selection_tracking contains 'button' -> generic Button Click recipe (Core click on a/button selectors, sendEve… | `backend/core/heal/aep/plan.py:251`; `backend/core/heal/aep/plan.py:259-289` |
| `date_picker` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `file_upload` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `otp_input` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `dropdown` | full | Rule 'AEP Heal - Dropdown sendEvent': Core click scoped to select, [role=combobox], [role=listbox], [role=menu], [aria-haspopup], [aria-expanded] (same control… | `backend/core/heal/aep/plan.py:177-184`; `backend/core/heal/aep/plan.py:287` |
| `multi_select_dropdown` | none | nothing (does NOT fan in to the dropdown recipe — key absent from map and scenario multi_select_dropdown_tracking matches no keyword; 'dropdown' is not a keywo… | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:216-252` |
| `tabs` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `filters` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `sort_selection` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `category_selection` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `location` | full | Rule 'AEP Heal - Location sendEvent': Core click scoped to a[href*=location\|branch], [data-locator], [data-analytics-role=location\|branch-finder], [aria-labe… | `backend/core/heal/aep/plan.py:185-192`; `backend/core/heal/aep/plan.py:288` |
| `popup` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; treats popup open as a generic click, no overlay-specific logic | `backend/core/heal/aep/plan.py:267`; `backend/core/contract/blueprint/defaults.py:510` |
| `modal_interaction` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `alert_popup` | none | nothing (unlike 'popup', alert_popup is NOT in the filter-key map and 'popup' is not a keyword) | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `tooltip` | none | nothing (hover_tooltip fans into hover, but bare tooltip does not) | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `side_drawer` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `fullscreen_overlay` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `menu_navigation` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `hamburger_menu` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `breadcrumb_navigation` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `pagination` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `sidebar_navigation` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `anchor_link_navigation` | partial | ACCIDENTAL keyword hit: scenario id anchor_link_navigation_tracking contains 'link' -> generic Button Click recipe (Core click on a/button selectors, sendEvent… | `backend/core/heal/aep/plan.py:251`; `backend/core/heal/aep/plan.py:259-289` |
| `swipe` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `drag_and_drop` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `pinch_zoom` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `pull_to_refresh` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `long_press` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `hero_banner` | partial | Fan-in to generic Button Click recipe: Core click rule -> sendEvent linkClicks; banner containers only covered via per-element selector fan-out | `backend/core/heal/aep/plan.py:268`; `backend/core/contract/blueprint/defaults.py:509` |
| `carousel_slider` | none | nothing (interaction_defaults classifies carousel_slider_tracking as 'Button / CTA' for AUDIT, but no AEP recipe resolves — key absent, scenario matches no key… | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/interaction_defaults.py:152` |
| `video_play_pause` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `image_zoom` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `lightbox_interaction` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `gallery_interaction` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `loading_indicators` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `progress_bars` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `success_messages` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `error_messages` | none | nothing (does NOT hit the form field-error recipe — its keywords require 'field_error'/'validation_error', not bare 'error') | `backend/core/heal/aep/plan.py:245`; `backend/core/heal/aep/plan.py:259-289` |
| `toast_notifications` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `confirmation_dialogs` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `login` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `signup` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `password_toggle` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `otp_verification` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `forgot_password` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |
| `social_login` | none | nothing | `backend/core/heal/aep/plan.py:259-289`; `backend/core/heal/aep/plan.py:235-252` |

</details>
