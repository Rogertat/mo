# AEP Web SDK Auto-Heal — Master Implementation Plan

**Version:** 1.0.0
**Date:** 2026-06-30
**Audience:** Backend engineers (primary), frontend, QA, PM
**Status of this doc:** Authoritative build plan for AEP Web SDK auto-heal. **Supersedes** `AEP-AutoHeal-Implementation-Plan.md` and `AEP-AutoHeal-Gap.md` (kept for history).
**Companion:** [`AEP-WebSDK-AutoHeal-Progress.md`](./AEP-WebSDK-AutoHeal-Progress.md) (live status + dated log).
**Related:** [`Interaction-Auto-Heal-Dynamic-Fix-Guide.md`](./Interaction-Auto-Heal-Dynamic-Fix-Guide.md) (the colleague's generic heal framework — the template), [`Interaction-Auto-Heal-Category-Implementation-Plan.md`](./Interaction-Auto-Heal-Category-Implementation-Plan.md), [`AEP-Interaction-Detection-Live-Findings-2026-06-30.md`](./AEP-Interaction-Detection-Live-Findings-2026-06-30.md).

---

## 1. Executive summary

**Goal:** make AEP (Adobe Experience Platform Web SDK / "alloy") auto-heal a **closed loop that is as good as or better than the mature Adobe Analytics/Launch heal** — *detect → deploy the fix into Adobe (Tags/Reactor rules + XDM data elements, and where needed the AEP Platform datastream/schema) → **prove at runtime that the fix actually fires** → score the improvement → roll back on failure* — and do it **the same way, in the same place** as the Launch heal, reusing the colleague's new generic framework rather than forking it.

**Where it stands (verified 2026-06-30 by full codebase + docs + Adobe-docs research):**

- **Detection of AEP issues = DONE** (`aep_websdk_audit_engine.py`, ~25 `aep_*` signals).
- **Deploy of fixes = SUBSTANTIALLY DONE behind mocks.** There are **11 data-driven heal recipes** (`aep_heal_plan.py`), a recipe-agnostic apply/publish/rollback pipeline (`aep_heal_setup.py`), a Reactor `TagsClient` (mock/real), an AEP Platform `AEPClient` (mock/real/auto), datastream/schema/extension builders, and a read-only preflight. Live Reactor/Platform writes are coded but **never run live** (no throwaway test property; Platform 403 entitlement gap).
- **The closed loop was the missing half.** Until now there was **no runtime verification** after a heal (no proof the deployed rule fires), and AEP **deliberately bypasses** the colleague's generic framework (the resolver raises `AEPNotSupported`).

**This plan closes both gaps.** Phase 1 (the runtime-proof engine) is **DONE in this change** (`aep_heal_runtime_proof.py`). The remaining phases integrate AEP into the generic framework via the seams it already reserves (`Platform.AEP`, `aep_rule`, `heal_supported_aep`), flip the capability flag, wire score-delta, finish Tier-2/Tier-3, and run the one supervised live validation.

### 1.1 The core decision: integrate, don't fork

There are two AEP heal positions in the repo today and they are mutually unaware:

| | "AEP-AutoHeal" feature work (the fork) | The generic "Dynamic Fix" framework |
|---|---|---|
| Files | `aep_heal_plan.py`, `aep_heal_setup.py`, `tags_client.py`, `websdk_rules.py`, route `/aep/trigger-implementation` | `heal_gap_resolver.py`, `interaction_heal_orchestrator.py`, `runtime_proof_runner.py`, `heal_score_delta.py`, `tracking_contract_*`, `audit_diagnosis_capabilities.py` |
| Heals AEP? | **Yes** (11 recipes, mock, with rollback) | **No** — `resolve_heal_actions` raises `AEPNotSupported`; orchestrator returns `UNSUPPORTED_PLATFORM`; capability `heal_supported=False` |
| Routes by | `scenario_id → recipe` | `GapCode × Platform × contract` |
| Runtime proof | none | `RuntimeProofRunner` (correlation id, retries, PASS/LOW/FAIL, negative control) |

**Decision:** keep the proven recipe/apply/rollback machinery (`aep_heal_plan` + `aep_heal_setup`) as the **deploy adapter**, and plug it into the generic framework through the seams the framework already reserves. The framework's **comparator already speaks AEP** (`tracking_contract_comparator._compare_aep` emits the same `GapCode`s), so detection→contract→gap is AEP-ready; only the resolver/orchestrator/capabilities/proof halves needed AEP support — which this plan adds. This gives AEP, for free, the same score-delta, capability gating, async job, concurrency lock, and step-logging the Launch heal uses — and a single mental model for the whole product.

---

## 2. Current state (what exists vs. what's missing)

### 2.1 What exists (do not rebuild)
- **Detection:** `aep_websdk_audit_engine.py` — Playwright capture of `/interact`/`/ee` + alloy/`_satellite`, XDM classification, ~25 `aep_*` scenarios, weighted score. `aep_xdm_utils.py` parses Edge payloads (host-agnostic path match for `/ee/.../v{N}/(interact|collect)`).
- **Recipes:** `aep_heal_plan.py::AEP_HEAL_RECIPES` — 11 recipes (Tier-1: button/CTA, page view, form submit, form start, internal search, scroll, commerce, hover, dropdown, location; Tier-2: dedupe, throttle), with alias + keyword resolution. **Data-driven** (apply pipeline is recipe-agnostic).
- **Apply / rollback:** `aep_heal_setup.py::run_aep_heal_fix` / `run_aep_heal_rollback` — creates XDM data element + send-event rule per fix, builds/publishes, records a manifest; rollback deletes rules + data elements and republishes (rollback parity with the Launch heal via shared `adobe_deploy_manifest` helpers).
- **Clients (mock/real, safety-gated):** `tags_client.py` (Reactor; `TAGS_MODE` mock default, **no auto** — live is explicit opt-in), `aep_client.py` (Platform; `AEP_MODE` auto/mock/live; `auto`→mock unless preflight `aep_ready`). `adobe_preflight.py` = read-only token→Reactor→Platform probe (`aep_ready=False` today: 403).
- **Cloud/datastream builders:** `aep_datastream.py`, `aep_cloud_setup.py`, `websdk_extension.py`, `websdk_rules.py`, `websdk_publish.py`, `websdk_environments.py`, `aep_tag_link.py` (payload/parse helpers; live writes unexercised).

### 2.2 What's missing (the work)
1. **Runtime proof for AEP** — ✅ **delivered in this change** (`aep_heal_runtime_proof.py`, §5 Phase 1).
2. **Framework integration** — the 4 resolver seams + orchestrator deploy adapter + proof correlation (§3.2).
3. **`heal_supported_aep` capability flag** is hardcoded `False` — must be computed (§6).
4. **Score-delta for AEP** — attach a `GapCode` to each AEP heal row so `compute_score_delta` works (§7).
5. **Tier-2 live** — `RealTagsClient.correct_firing_rule` / `restore_firing_rule` raise `NotImplementedError` (need live rule inventory).
6. **Tier-3** (XDM-field correction, datastream/schema fixes) — placeholder only; entitlement-gated.
7. **Heal-path safety** — `run_aep_heal_fix` doesn't guard an empty `find_websdk_extension` result; orphan helpers (`verify_datastream_link`, `validate_publish_readiness`) not wired.
8. **One supervised live validation** of the 3 best-effort payload shapes + Core delegate IDs against a throwaway property (§11).

---

## 3. Target architecture

### 3.1 The closed loop (parity with the Dynamic Fix Guide)
```
AEP audit FAIL row
  → classify interaction (interaction_filter_key)        [registry: aep_* → filter_key]
  → detect gap (_compare_aep → GapCode)                  [comparator: already AEP-ready]
  → resolve fix actions (heal_gap_resolver, Platform.AEP) [NEW seam → bridges to recipe]
  → deploy (run_aep_heal_fix via TagsClient)             [existing apply pipeline]
  → PROVE at runtime (aep_heal_runtime_proof)            [NEW — closes the loop]
  → score delta (heal_score_delta, by GapCode)           [reused]
  → roll back on failure (run_aep_heal_rollback)         [existing]
  → log STEP_AUTO_HEAL / STEP_VERIFICATION               [reused]
```

### 3.2 The integration map (where AEP plugs into the generic framework)

| Framework seam | File:symbol | Today | AEP integration |
|---|---|---|---|
| Platform enum | `heal_gap_resolver.Platform.AEP` | exists | reuse as-is |
| Resolver gate | `heal_gap_resolver._raise_if_blocked` | raises `AEPNotSupported` | lift behind an `AEP_HEAL_ENABLED` flag → AEP flows through |
| AEP action plan | `heal_gap_resolver._actions_for_platform` (AEP branch) | maps every GapCode→`["aep_rule"]` (unreachable) | reachable once gate lifted; optionally split into `aep_data_element` / `aep_send_event` / `aep_correct_firing` |
| AEP action builder | `heal_gap_resolver._action_aep_rule` | stub ("out of MVP") | emit real XDM-DE + send-event payload; bridge to `aep_heal_plan` recipe + `websdk_rules` builders |
| Rollback handler | `heal_gap_resolver.register_rollback_handler` | none for `aep_rule` | register `aep_rule → run_aep_heal_rollback` |
| Capability flag | `audit_diagnosis_capabilities` (lines ~66-67) | hardcoded `heal=False`, "AEP heal not implemented" | compute from `aep_heal_plan.resolve_aep_recipe` / `heal_issue_types` |
| Orchestrator deploy | `interaction_heal_orchestrator.__init__(deploy_fn=…)` | injected callable | supply an AEP adapter → `run_aep_heal_fix` via `TagsClient`; returns `{implementation_id}` |
| Proof correlation | `runtime_proof_runner` (PASS needs `has_correlation_id`) | eVar-based | **done for AEP** via tenant XDM field in `aep_heal_runtime_proof` |
| Contract / gap input | `tracking_contract_comparator._compare_aep` | already emits GapCodes | feed `ComparisonResult.gap_code` + `TrackingContract` into `ResolveContext(platform=AEP)` |
| Score delta | `heal_score_delta.compute_score_delta` | keyed by GapCode | attach a `gap_code` to each AEP heal row |
| Registry bridge | `audit_interaction_registry.json` | 8 `aep_*`→filter_key + 19 issue-type rows | populate `interaction_filter_key`; (no `heal_profile` key exists) |

---

## 4. Internet-verified AEP technical reference

> Verified against official Adobe docs on 2026-06-30. Confidence + sources noted; **flagged** items must be read-only validated before any live write.

### 4.1 alloy `sendEvent` + XDM `eventType` (HIGH confidence)
- One command — `sendEvent`. The Edge infers hit type from the XDM. Canonical event types:
  - Page view: `web.webpagedetails.pageViews` (+ `xdm.web.webPageDetails.pageViews.value = 1`).
  - Click: `web.webinteraction.linkClicks` (+ `xdm.web.webInteraction.linkClicks.value = 1`).
  - Commerce: `commerce.productViews|productListAdds|checkouts|purchases` (+ `.value = 1`).
- **No standard eventType for form submit, scroll, or search.** Model them as a **link click** with a descriptive `web.webInteraction.name`, or a **custom eventType string** (the field is an extensible enum) + a tenant field. (This matches `aep_heal_plan.py`, which uses custom `web.webinteraction.formSubmit|scroll` strings.)
- `web.webInteraction.type` ∈ `{other, download, exit}`. `clickCollectionEnabled` (default `true`) auto-collects `<a>` clicks; buttons/CTAs without `href` need a manual `sendEvent`.
- Sources: [eventType](https://experienceleague.adobe.com/en/docs/experience-platform/web-sdk/commands/sendevent/type), [Track Links](https://experienceleague.adobe.com/en/docs/experience-platform/edge/data-collection/track-links), [ExperienceEvent class](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/classes/experienceevent).

### 4.2 XDM schema, field groups & the heal correlation field (HIGH)
- Web SDK events use the **XDM ExperienceEvent** class. Compose field groups: *Adobe Experience Edge Autofilled Environment Details* (Edge auto-fills environment/device/identity/timestamp), *Web Details* (`web.webPageDetails`, `web.webInteraction`), Consent, Commerce, etc. `identityMap` is added by the class (ECID stitching).
- **Custom fields live under the tenant namespace** `_{tenantId}` (e.g. `_xerago`). **The heal correlation id is `xdm._{tenant}.healCorrelationId`** — this is the AEP analog of the Launch correlation eVar and is what the runtime proof matches.
- Adding the field via Schema Registry API (`https://platform.adobe.io/data/foundation/schemaregistry`): `POST /tenant/fieldgroups` (extends ExperienceEvent class `$id`), then `PATCH /tenant/schemas/{urlEncodedId}` adding the field-group `$id` to `allOf` + `meta:extends`. Headers: `Authorization`, `x-api-key`, `x-gw-ims-org-id`, `x-sandbox-name`. (Entitlement-gated — 403 today.)
- Sources: [Schema Registry API](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/api/getting-started), [Add fields via API](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/tutorials/specific-fields-api), [Schema composition / tenant namespace](https://experienceleague.adobe.com/en/docs/experience-platform/xdm/schema/composition).

### 4.3 Datastream / Edge config (HIGH for behavior; **LOW for REST create payload**)
- A datastream (legacy "Edge Config") routes Edge events to services; alloy references it via `configure({ datastreamId })` (the Tags extension field is named `edgeConfigId`, identical value).
- Enabling the **Adobe Experience Platform** service requires an **Event Dataset** (schema on ExperienceEvent class). **Sandbox is immutable** after creation. **~35-minute propagation** after any save — runtime proof must tolerate this.
- REST host `POST https://platform.adobe.io/data/core/edge/configs` (standard AEP headers). **Adobe does not publish the create payload** — **read back an existing datastream via `GET` and mirror its shape before any live write.** Approx body: `{name, settings:{input:{schemaId,tenantId}, services:{com.adobe.experience_platform:{enabled:true, datasets:{event:{datasetId}}}}}}` (**unverified field names**).
- Sources: [Configure datastreams](https://experienceleague.adobe.com/en/docs/experience-platform/datastreams/configure), [edgeConfigOverrides](https://experienceleague.adobe.com/en/docs/experience-platform/collection/js/commands/configure/edgeconfigoverrides).

### 4.4 Reactor/Tags API for Web SDK deploy (HIGH — delegate ids verified from extension source)
- Base `https://reactor.adobe.io` (JSON:API; `Accept`/`Content-Type: application/vnd.api+json`). Extension package: **`adobe-alloy`** ("Adobe Experience Platform Web SDK"). Delegate descriptor ids `extension-package::type::name`:
  - `adobe-alloy::extensionConfiguration::config` — settings hold an **`instances`** array; each instance needs `name` + `edgeConfigId` and supports `stagingEdgeConfigId` / `developmentEdgeConfigId`, `orgId`, `sandbox`. **This binds the datastream per environment.**
  - `adobe-alloy::dataElements::xdm-object` ("XDM Object"), `…::identity-map`, `…::variable`.
  - `adobe-alloy::actions::send-event` (the heal action). Settings: `instanceName`, **`type`** (= the XDM `eventType`), `xdm` (a `%XDM data element%` token), optional `data`, `datasetId`, `edgeConfigOverrides`.
  - The **rule-triggering event** is normally from **Core** (`core::events::click` for clicks, `core::events::page-bottom`/`library-loaded`/`dom-ready` for page views) — not from `adobe-alloy`. (Matches `websdk_rules.event_delegate_for_trigger`.)
- Create flow (JSON:API): install extension → create data element (`xdm-object`) → create rule → create rule_components (each with `delegate_descriptor_id`, `settings` as a JSON **string**, **and both** `extension` + `rules` relationships) → create library → set environment relationship → create build; promote dev→staging→production.
- Sources: [Delegate Descriptor IDs](https://experienceleague.adobe.com/en/docs/experience-platform/tags/api/guides/delegate-descriptor-ids), [Rule components](https://experienceleague.adobe.com/en/docs/experience-platform/tags/api/endpoints/rule-components), [Web SDK extension action types](https://experienceleague.adobe.com/en/docs/experience-platform/tags/extensions/client/web-sdk/action-types), source `adobe/reactor-extension-alloy`.

### 4.5 Edge Network interact endpoint (runtime proof) (HIGH endpoints; MEDIUM full envelope)
- alloy posts to `https://edge.adobedc.net/ee/v2/interact?datastreamId={ID}` (and `…/ee/{LOCATION_HINT}/v2/interact` after the first response). `v2` current; `/ee/v2/collect` is the fire-and-forget sibling. Server-side host `server.adobedc.net`.
- **Real browser body:** `{ "events": [ { "xdm": { eventType, web:{…}, identityMap:{ECID:[…]}, _yourtenant:{healCorrelationId}, … } } ], "query": {…}, "meta": {…} }`. The proof matches: host/path `~ /ee(/{hint})?/v2/(interact|collect)`, read `datastreamId` from query, then assert `events[].xdm.eventType`, the expected `web.*` block, **and the `_{tenant}.healCorrelationId`**. (`aep_xdm_utils.is_aep_tracking_url` already does the path match; `aep_heal_runtime_proof.iter_xdm_events` keeps the raw XDM so the correlation field survives.)
- 200 + a `handle` array (`locationHint:result`, `state:store`, `identity:result`) confirms the Edge **accepted** the event — it does **not** prove dataset landing (needs AEP service enabled + downstream check).
- Sources: [Interact endpoint](https://developer.adobe.com/data-collection-apis/docs/endpoints/interact/), [Server API](https://experienceleague.adobe.com/en/docs/analytics-platform/using/cja-data-ingestion/ingest-use-guides/edge-network/serverapi).

### 4.6 Gotchas for automated heal (MEDIUM-HIGH)
- **ECID is auto-handled** — never set `identityMap.ECID` in a heal (don't break identity).
- **Consent gating** — if default consent is pending, Edge queues/drops events; verify consent before declaring PASS/FAIL.
- **Per-environment datastream binding** — heal into, and verify against, the **same** environment (a staging fix won't appear on production; a staging datastream may write to a dev sandbox).
- **~35-min datastream + Tags/CDN propagation** — an immediate re-scan can false-FAIL.
- **False PASS from legacy tracking** — a page with legacy AppMeasurement or `clickCollectionEnabled` auto-fire can emit a "correct-looking" event the healed rule didn't produce. **Mitigation = the unique `_{tenant}.healCorrelationId` + driving a real DOM interaction** (both built into `aep_heal_runtime_proof`).
- **Entitlement / 403** — Platform/Schema/Datastream APIs need the "Adobe Experience Platform API" entitlement; Reactor + Edge interact are separately entitled (Reactor can work while Platform is 403).

---

## 5. Phased plan

### Phase 0 — Baseline & safety (DONE)
- Test baseline **68 failed / 1605 passed / 9 skipped** (1682 collected) after Phases 1–5. Hold ≤ 68. Mock-first defaults intact (`AEP_MODE=auto`→mock on 403; `TAGS_MODE=mock`, no auto; `AEP_HEAL_ENABLED` + `AEP_HEAL_RECHECK_ENABLED` default OFF; correlation stamping off unless an id is supplied).

### Phase 1 — AEP runtime-proof engine (✅ DONE in this change)
- **`backend/services/aep_heal_runtime_proof.py`** + **`backend/tests/test_aep_heal_runtime_proof.py`** (16 tests, green).
- Mirrors `runtime_proof_runner` VERIFY-SPEC: per-row `PASS / LOW_CONFIDENCE / FAIL`, `pass_threshold=2`, up to 3 attempts 1.5s apart, negative control. AEP correlation via **tenant XDM field** matched in captured Edge beacons (reuses `aep_xdm_utils`). Transport-agnostic (injected async driver) so it is unit-tested with no browser. `proof_rows_from_heal_plan()` bridges Tier-1 recipes → proof rows (Tier-2 needs a count-based proof — noted).
- **Why first:** biggest gap (closes the loop), new isolated file (zero regression risk to the merged framework or the AEP fork), reuses existing parsing, and demonstrates parity-or-better with the Launch heal.

### Phase 2 — Resolver seam: route AEP through the generic framework (✅ DONE 2026-06-30)
- Added `AEP_HEAL_ENABLED` flag (`env_defaults.env_aep_heal_enabled`, default OFF). When on, `heal_gap_resolver._raise_if_blocked` no longer raises for AEP (it honours the universal block guards instead); `_action_aep_rule` emits a real payload via the new bridge `aep_heal_plan.aep_fix_action_payload` (filter_key/gap → recipe; returns a 1:1 drop-in fix for `run_aep_heal_fix`).
- Tests pinning `AEPNotSupported` stay valid with the flag off (verified — no regression). **Rollback handler registration deferred to Phase 3** (needs the deploy manifest + `TagsClient`).

### Phase 3 — Closed-loop coordinator (✅ DONE 2026-06-30)
- Built a **dedicated `services/aep_heal_orchestrator.py`** (`AepHealOrchestrator`) rather than retrofit the generic `InteractionHealOrchestrator` — its proof-row builder hard-codes `scenario_id=""`/no `expected_event_type` (would FAIL every AEP row), its driver contract differs, and its rollback path has no manifest concept. The coordinator owns only the sequencing and **reuses every shared piece**: `run_aep_heal_fix` (deploy) → `proof_rows_from_heal_plan` + `AepHealRuntimeProof` (prove) → `compute_score_delta` (score) → `run_aep_heal_rollback` (rollback-on-fail) → log. Fully unit-tested behind mocks (`MockTagsClient` + scripted fake `proof_driver`; +10 tests).
- AEP rollback is done **directly by the coordinator** (it holds the manifest + client); the resolver's sync rollback registry is intentionally not used for AEP (would need a fragile async→sync bridge).

### Phase 4 — Correlation stamping + real proof driver (✅ DONE 2026-06-30)
- **Deploy side:** `xdm._{tenant}.healCorrelationId` is stamped by `build_xdm_data_element_payload` and threaded `create_xdm_data_element` → `run_aep_heal_fix` → `AepHealOrchestrator.execute` (the **same** id used for proof). All new params optional/`""`-default → existing payloads byte-identical (backward-compatible).
- **Verify side:** `services/aep_heal_proof_driver.py` — `build_aep_proof_driver(page, …)` (navigate → DOM interaction per `trigger` → capture Edge beacons → `{"beacons":[…]}`; negative control flags uncorrelated interaction beacons) + `verify_aep_heal(page, heal_plan, …)` (read-only). Browser seams injectable → unit-tested with a fake page, **no Chromium**.

### Phase 5 — Read-only proof endpoint + scheduled-recheck wiring (✅ DONE 2026-06-30)
- **`services/aep_heal_proof_service.py`** — `run_aep_heal_proof_for_config(completion_details, *, page_factory, verify=verify_aep_heal)` (shared by endpoint + re-check; read-only; guards no-fixes/no-correlation/no-url) + `real_audit_page_factory`.
- **`POST /aep/heal-runtime-proof`** (`autotag_routes.py`) — mirrors `/adobe/heal/runtime-proof`; loads the stored heal, runs the proof, returns `{status, proof, negative_control}`. **Not** inline in `execute_implementation` (a synchronous post-deploy proof would false-FAIL on propagation delay and roll back a good deploy).
- **Scheduled re-check** (`deploy_scheduler.py`) — additive, flag-gated branch (`AEP_HEAL_RECHECK_ENABLED`, default OFF, separate from the master recheck flag) that proves AEP-heal configs and persists `recheck_proof`; Analytics path byte-identical when off.
- **Deploy now persists** `correlation_id` (minted + threaded into `run_aep_heal_fix`) + `heal_url` in `completion_details`, so the proof has what it needs.

### Phase 6 — Supervised live validation (owed; needs you)
- One supervised run against a **throwaway test property** (`TAGS_MODE=live`) + the AEP entitlement: read-only validate the 3 best-effort payload shapes (alloy DE/send-event field shapes + Core delegate ids; publish-to-staging; datastream Edge Config) before any live write, then a single guarded deploy→prove cycle (resolves the real `_{tenant}` for the correlation field).

### Phase 5 — Capabilities + score-delta
- Compute `heal_supported_aep` per key from `resolve_aep_recipe` / `heal_issue_types` (§6). Attach a `GapCode` to each AEP heal row so `compute_score_delta` scores AEP (§7). Frontend `diagnosis-capabilities.ts` lights up AEP "Fix Now" automatically.

### Phase 6 — Tier-2 live + heal-path hardening
- Implement `RealTagsClient.correct_firing_rule` / `restore_firing_rule` against a live rule inventory; guard empty `find_websdk_extension`; wire `verify_datastream_link` + `validate_publish_readiness` into the heal/setup flow; async job id + per-property concurrency lock (reuse the framework's Phase-6 hardening).

### Phase 7 — Tier-3 (entitlement-gated) + one supervised live validation
- XDM-field corrections + datastream/schema fixes once the "Adobe Experience Platform API" entitlement lands. Then the single supervised live run (§11) validating the 3 best-effort payload shapes + Core delegate ids against a throwaway property.

---

## 6. Capabilities (`heal_supported_aep`)
Replace the hardcoded `False` in `audit_diagnosis_capabilities` for `aep_websdk` with a computed flag: a key is AEP-heal-supported iff `aep_heal_plan.resolve_aep_recipe(scenario_id)` resolves (or `bool(heal_issue_types)`), gated by `AEP_HEAL_ENABLED`. Infra signals (`aep_alloy_launch`, `aep_config_id`, `aep_interact_ee`) collapse to `page_load → "Tag presence"` and stay diagnosis-only with a "Manual fix required" badge — they must **not** silently disappear.

## 7. VERIFY-SPEC & SCORE-DELTA for AEP
- **VERIFY-SPEC:** implemented by `aep_heal_runtime_proof` (§5 Phase 1) — correlation id required; ≥2 matched attempts **with** the correlation id = PASS; matched-but-no-correlation or below threshold = LOW_CONFIDENCE (not healed); none = FAIL; negative control flags unrelated interactions that start firing.
- **SCORE-DELTA:** reuse `heal_score_delta.compute_score_delta`. Each AEP heal row carries a `GapCode` (from `_compare_aep`). Weights (shared): `missing_tracking=5, missing_datalayer=4, wrong_beacon_type=3, wrong_event=3, missing_field=2, duplicate_tracking=2, unclassified/no_blueprint=0`; regressions ×1.5. Only `status==PASS` rows count.

## 8. Files to create / modify
**New (done):** `backend/services/aep_heal_runtime_proof.py` ✅ + tests (Phase 1); the resolver bridge `aep_heal_plan.aep_fix_action_payload` + `env_defaults.env_aep_heal_enabled` (Phase 2); `backend/services/aep_heal_orchestrator.py` ✅ + tests (Phase 3); `backend/services/aep_heal_proof_driver.py` ✅ + tests + correlation stamping across `websdk_rules`/`tags_client`/`aep_heal_setup`/`autotag_main` (Phase 4); `backend/services/aep_heal_proof_service.py` ✅ + tests + `POST /aep/heal-runtime-proof` + `deploy_scheduler` recheck branch + `env_aep_heal_recheck_enabled` (Phase 5). **Owed:** the supervised live validation (Phase 6).
**Modify (later phases):** `heal_gap_resolver.py` (lift AEP gate behind flag; real `_action_aep_rule`; rollback handler), `audit_diagnosis_capabilities.py` (compute `heal_supported_aep`), `aep_heal_setup.py` (correlation stamping; empty-extension guard; wire verify helpers), `tags_client.py` (Tier-2 live), `autotag_routes.py`/`autotag_main.py` (call proof + score-delta after heal; async job).

## 9. Test strategy
- **Unit (mock-first):** every recipe × gap-code matrix; proof PASS/LOW/FAIL; negative control; correlation extraction; payload builders. (Phase 1 adds 16; the suite holds at 68 failed.)
- **Integration (mock autotag):** orchestrator AEP path resolve→deploy→proof→score with an injected mock `TagsClient`.
- **Live (owed, supervised):** the §11 read-only validation, then a single guarded write to a throwaway property.

## 10. Safety / live-call gates (CRITICAL — client production)
- The 25 visible Reactor properties are **LIVE CLIENT PRODUCTION** — NEVER deploy/test against them. Live Reactor writes require BOTH a **designated throwaway test property** AND explicit **`TAGS_MODE=live`** (default `mock`, **no auto** — do not add one). `AEP_MODE=auto` resolves to mock while Platform returns 403. No live AEP write APIs until entitlement + sandbox confirmed. Rotate any client secret used in testing; keep secrets out of git.

## 11. Owed work / open decisions
- **One supervised live validation** of: (1) alloy data-element/send-event field shapes + Core delegate ids; (2) publish-to-staging transition; (3) datastream Edge Config create payload (read back via `GET` first). All best-effort-to-spec, **never run live**.
- **Entitlement unblock:** add "Adobe Experience Platform API" to the Developer Console project + grant the product profile sandbox access → `AEP_MODE=auto` flips mock→live; re-verify read-only first.
- **Decision (Phase 2):** ship the resolver-integration behind `AEP_HEAL_ENABLED` and gradually retire the standalone fork, vs. keep both paths during transition. Recommended: behind the flag, integrate incrementally, keep the fork as the deploy adapter.

## 12. Acceptance criteria
- [x] Runtime-proof engine exists with PASS/LOW_CONFIDENCE/FAIL + negative control, unit-tested, no browser in tests. *(Phase 1)*
- [x] AEP resolves through `heal_gap_resolver` behind `AEP_HEAL_ENABLED` (flag default OFF; real `aep_rule` actions). *(Phase 2)*
- [x] Closed-loop coordinator `AepHealOrchestrator` (deploy→prove→score→rollback→log), unit-tested behind mocks. *(Phase 3)*
- [x] Correlation-field stamping (`xdm._{tenant}.healCorrelationId`, backward-compatible) + real Playwright `proof_driver` (`aep_heal_proof_driver.py`, fake-page tested). *(Phase 4)*
- [x] Read-only `POST /aep/heal-runtime-proof` endpoint + scheduled-recheck wiring (`AEP_HEAL_RECHECK_ENABLED`) + deploy persists `correlation_id`/`heal_url`. *(Phase 5)*
- [ ] One supervised live validation against a throwaway test property. *(Phase 6 — needs a live Adobe session)*
- [ ] `heal_supported_aep` computed (frontend "Fix Now" appears per healable key).
- [ ] Score-delta produced for AEP heals.
- [ ] `STEP_AUTO_HEAL` + `STEP_VERIFICATION` logged on the AEP path.
- [ ] Failed test count holds ≤ 68 at every step.
- [ ] One supervised live validation completed; cutover checklist green.
