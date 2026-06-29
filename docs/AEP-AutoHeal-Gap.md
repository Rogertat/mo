# AEP Auto-Heal — Build Spec & Gap Plan

_Updated: 2026-06-29. This is the execution doc for the current task: build **AEP Web SDK auto-heal**
to work the same way the existing **Adobe Analytics / Launch auto-heal** works._

> New session: read this whole doc, then explore the code listed under "Anchor files", re-establish
> the test baseline, summarize your plan back to the user, and build **behind mocks first**.

---

## 0. In plain words (the mental model)

A website's Adobe tracking is **not** in the website's code — it's a set of **rules stored inside
Adobe**. The site loads those rules from Adobe. So to fix tracking you **change the rules inside
Adobe and publish** — the live site then uses the fixed rules.

**Auto-heal** = the system does that automatically: log in to Adobe → change the broken rule →
publish. The Adobe Analytics/Launch version is **built and mature**. The **AEP (Web SDK) version is
the gap** — detection works, but the actual *fixing* is mostly not built.

---

## 1. How the fix is applied (the template to copy)

### Adobe Analytics / Launch auto-heal — already built ✅
1. **Detect** — audit produces issues/scenarios.
2. **Map** — DB-backed `HealInteractionMappings` maps each scenario → interaction type → the rules /
   data elements required to fix it.
3. **Generate** — builds the rule + data-element payloads.
4. **Apply** — writes rules / data elements / extension into the **Launch property via Reactor API**,
   adds them to a **Library → builds → publishes** to an environment. Publishing makes the fix live.
5. **Rollback** — can undo the rules/data elements it changed.
6. **Mode gate** — `TAGS_MODE` (`mock` default; `live` needs a throwaway test property).

### AEP Web SDK — where the fix must happen (two surfaces)
| Surface | What lives there | Fixed via | Status |
|---|---|---|---|
| **Adobe Launch (Tags)** | Web SDK (alloy) extension, `sendEvent` rules, XDM data elements | Reactor API (**same path as Analytics heal**) | ✅ works live |
| **AEP Platform** | schema, dataset, datastream (routing) | Platform API | ⚠️ entitlement-gated (403), mock-only |

**Most AEP issues are runtime behavior** (alloy loaded? `/ee` firing? duplicate events? button/form/
scroll tracked? XDM correct?) → fixed in **Adobe Launch**, the **same place + same publish mechanism**
as Analytics heal. Only datastream/schema issues need the Platform side.

Examples: *button click not sent to AEP* → add a `sendEvent` rule → publish · *duplicate AEP events* →
fix the double-firing rule → publish · *missing XDM fields* → fix the XDM data element → publish ·
*wrong datastream routing* → fix datastream on AEP Platform (needs entitlement).

---

## 2. Anchor files / symbols (anchor on SYMBOLS, not line numbers)

**Adobe Launch heal = the working template to mirror:**
- `backend/services/heal_interaction_config_service.py` — `get_heal_interaction_mappings`
- `backend/services/heal_interaction_mappings.py` — `HealInteractionMappings`
- `backend/services/adobe_heal_scenario_registry.py` — scenario → interaction mapping (`aep_button_click_tracking` already here)
- `backend/services/adobe_heal_metrics.py`
- `backend/services/adobe_rollback_service.py` — rollback of rules/data elements
- `backend/autotag_main.py` — publish/build path: `publish_launch_library_to_staging`,
  `build_and_publish_websdk`, `collect_heal_publish_resource_ids`,
  `heal_manifest_has_publishable_changes`, `validate_launch_publish_readiness`,
  `launch_resource_has_pending_publish_changes`; Reactor writes (data_elements / rules / libraries / extensions endpoints)
- Frontend: `frontend/lib/audit-auto-heal-service.ts`, `frontend/lib/audit-adobe-heal-validation.ts`,
  `frontend/lib/audit-heal-scenario-registry.ts`, `frontend/components/audit-results-real.tsx`,
  `frontend/lib/audit-deploy-connection.ts` (`deployConnectButtonLabel`, `deployOptionForAuditType`,
  `isDeployConfigurationSaved`, `isAepWebSdkConfigurationSaved`)

**AEP Web SDK pieces that already exist (mostly mock / setup-only):**
- `backend/services/deploy_fix.py` — the fix-one engine: `select_manifest_entity`, `scope_fix_to_entity`,
  `apply_single_fix` (**mock / "live-deferred" applier**), `build_fix_preview`, `diff_manifests`
- `backend/services/websdk_rules.py`, `websdk_extension.py`, `websdk_publish.py`,
  `websdk_tags_setup.py`, `websdk_environments.py`
- `backend/services/aep_client.py`, `aep_config.py`, `aep_datastream.py`, `aep_cloud_setup.py`,
  `tags_client.py` (TAGS_MODE guard), `adobe_preflight.py`
- `backend/autotag_main.py` — `_is_aep_websdk_flow`, `get_aep_tenant_id`, `create_aep_datatype`,
  `create_aep_fieldgroup`, `create_aep_web_event_schema`, `create_aep_web_event_dataset`
- Frontend: `frontend/lib/aep-preflight-banner.ts`, `frontend/lib/deploy-step-view.ts`,
  `frontend/lib/constants/aep-schema-fields.ts`, `frontend/lib/constants/identity-namespaces.ts`

---

## 3. The AEP signals that need fix-recipes

Detected today in `frontend/components/audit-results-real.tsx` (~25 signals). Only
`aep_button_click_tracking` has a heal recipe so far. For each, decide: **rule-fixable** (Launch
`sendEvent`/XDM), **Platform-config** (needs entitlement), or **manual-only** (report, can't auto-fix).

**Likely rule-fixable (do these first — same path as Analytics heal):**
`aep_button_click_tracking` (DONE) · `aep_form_interaction_tracking` · `aep_form_start_tracking` ·
`aep_form_submit_classified` · `aep_scroll_depth` / `aep_scroll_tracking_classified` ·
`aep_click_tracking_classified` · `aep_internal_search_classified` · `aep_commerce_events_classified` ·
`aep_page_view`

**Fix-by-correcting-existing-rules:**
`aep_duplicate_events` (de-dupe firing) · `aep_excessive_firing` (tighten conditions) ·
`aep_ee_event_fields_valid` / `aep_ee_events_present` (fix XDM data element)

**Likely Platform-config / infra (gated on entitlement, may be report-only at first):**
`aep_config_id` (datastream routing) · `aep_multiple_datastreams` · `aep_websdk_loaded` /
`aep_websdk_ee_detected` / `aep_ee_detected` / `aep_ee_interact_active` (extension + datastream) ·
`aep_tracking_stability`

> Confirm this categorization against the actual audit code before committing to it.

---

## 4. Build work items (ordered)

1. **Fix recipes for each AEP signal** *(biggest gap)* — add mappings + recipes following the
   `HealInteractionMappings` / `adobe_heal_scenario_registry` pattern. Start with the rule-fixable set.
2. **Web SDK fix generators** — produce the alloy `sendEvent` rule + XDM data element for a given issue
   (distinct from Analytics `/b/ss/` generators). Adapt `websdk_rules` / `websdk_extension` from
   "full setup" into "targeted single-issue fix."
3. **Live apply wiring** — replace the mock/"live-deferred" applier in `deploy_fix.apply_single_fix`
   with one that writes the Web SDK change via Reactor → build → publish (reuse
   `build_and_publish_websdk` → `publish_launch_library_to_staging`). Gate `TAGS_MODE=live` + test property.
4. **AEP Platform-side fixes** — datastream/schema issues: needs entitlement + payloads validated live.
5. **Rollback parity** — extend `adobe_rollback_service` to cover Web SDK rule/data-element heals
   (and any Platform change).
6. **Preview/diff** — make `build_fix_preview` show a meaningful before/after for Web SDK changes.
7. **UI wiring** — ensure each AEP issue row offers **"Auto Heal Now"** under the AEP Web SDK platform
   (the *Connect with AEP Web SDK* + *Auto Heal Now* UI already exists — wire the recipes behind it).
8. **Tests + first live validation** — mock tests per recipe; then ONE supervised live run on a
   throwaway test property (alloy/datastream payload shapes have never been validated live).

---

## 5. Acceptance criteria
- For each covered AEP signal: detect → recipe → preview → apply (mock) → rollback all work end-to-end.
- "Auto Heal Now" on an AEP issue produces a Launch library change + publish (mock) and is reversible.
- Backend test baseline does not grow; new recipes have tests.
- Live behavior unchanged until `TAGS_MODE=live` + a real test property are deliberately set.

## 6. Gates & safety (do not violate)
- **Build behind mocks first.** Default modes stay mock.
- **NEVER** deploy/heal against the **25 live client Launch properties** (banks/enterprises).
- `TAGS_MODE` stays `mock` unless the user provides a **throwaway test property** + sets `live`.
  Do **not** add an `auto` mode to `TAGS_MODE`.
- `AEP_MODE=auto` → mock until the API key is **AEP-entitled** (currently 403). Platform writes stay mock.
- **Re-establish the test baseline** (the old `67` is stale post-merge) and hold it.
- Backend has **no auto-reload** — restart after changes. Run tests with the no-hang command in `CLAUDE.md`.

## 7. Current state summary
| Step in the goal | Ready? |
|---|---|
| Detect the site uses AEP | ✅ |
| Find the AEP issues | ✅ (~25 checks) |
| **Auto-heal the AEP issues** | ⚠️ ≈1 recipe, mock-only, never run live |
