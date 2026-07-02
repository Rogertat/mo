# AEP Auto-Heal — Implementation Plan

> ⚠️ **SUPERSEDED (2026-06-30) by [`AEP-WebSDK-AutoHeal-Plan.md`](./AEP-WebSDK-AutoHeal-Plan.md)** + [`AEP-WebSDK-AutoHeal-Progress.md`](./AEP-WebSDK-AutoHeal-Progress.md). This doc chose a **parallel/fork** AEP heal branch; the new plan instead **integrates** AEP into the colleague's generic Dynamic-Fix framework (and adds the runtime-proof closed loop). Kept for history.

_Created 2026-06-29. Owner: roger.a. This is the build plan for making **AEP Web SDK auto-heal**
work the same way the mature **Adobe Analytics / Launch auto-heal** already works._

**Parent docs:** [`AEP-AutoHeal-Gap.md`](AEP-AutoHeal-Gap.md) (the spec) · [`AEP-Implementation-WBS.md`](AEP-Implementation-WBS.md) (broader WBS) ·
**Live progress:** [`AEP-AutoHeal-Progress.md`](AEP-AutoHeal-Progress.md) (updated as work proceeds — check there for status).

---

## 0. Goal, in plain words

A website's Adobe tracking lives as **rules inside Adobe**, not in the site's code. To fix tracking you
**change the rules inside Adobe and publish** — the live site then loads the fixed rules.

**Auto-heal** does that automatically: detect the problem → build the fix → write it into Adobe → publish →
(be able to) undo. The **Adobe Analytics/Launch** version is built and mature. The **AEP (Web SDK)** version
detects problems but **cannot fix them at all yet**. This plan builds the AEP fixer by **copying the Analytics
heal template**, behind mocks first.

---

## 1. Decisions locked (confirmed with the user, 2026-06-29)

| Decision | Choice | Why |
|---|---|---|
| **First scope** | **Reference recipe first** — build the *whole* pipeline end-to-end on **one** signal, `aep_button_click_tracking`, then fan out. | Proves the full path early; remaining recipes become mostly mapping data + small variants. |
| **How to attach** | **Parallel AEP heal branch** — add a new branch for `is_heal_deploy and use_aep_websdk_flow`; **do not modify** the working from-scratch AEP setup (`autotag_main.py:7308–7420`). | Lowest regression risk to the existing AEP initial-deploy and to the 68-failure baseline. |
| **Safety** | Everything behind mocks: `TAGS_MODE=mock`, `AEP_MODE=auto`→mock. **No live writes.** | Client production safety (see §10). |

---

## 2. The template we copy — Adobe Analytics / Launch heal (end-to-end)

The mature path is **generic and data-driven**; the orchestration doesn't hard-code issues:

| # | Step | Symbol |
|---|------|--------|
| 1 | UI row "Auto Heal Now" → builds heal context (`scenarioIds`, `issueTypes`, `rows`, `rowKeys`) | `frontend/components/audit-results-real.tsx:openHealConfirm` |
| 2 | Frontend POSTs the trigger with `heal_context` | `frontend/lib/audit-auto-heal-service.ts:runAuditAutoHealDeploy` |
| 3 | Endpoint validates + queues background task | `backend/routers/autotag_routes.py:trigger_adobe_implementation` |
| 4 | **Heal plan**: `scenario_id → issue_type → interaction → metric → data elements + rules` (DB-backed `HealInteractionMappings`) | `backend/services/adobe_heal_plan.py:build_adobe_deploy_plan` |
| 5 | **Manifest** tracks every created/updated resource | `backend/services/adobe_deploy_manifest.py:new_adobe_deploy_manifest` |
| 6 | **Apply**: auth → reuse property → ensure extensions → `create_data_elements` / `create_rules` (Reactor writes) | `backend/autotag_main.py` (heal branch, `~7174`/`7426+`) |
| 7 | **Publish**: scope to healed resources → build dev → submit → build staging | `collect_heal_publish_resource_ids` → `publish_launch_library` |
| 8 | **Rollback**: read manifest → DELETE created rules/DEs → republish → mark rolled-back | `backend/services/adobe_rollback_service.py:execute_adobe_rollback` |

**Key insight:** adding a Launch recipe is mostly **data** — seed rows in
`backend/services/heal_interaction_defaults.py:default_heal_interaction_mapping_rows()`. The pipeline is generic.

---

## 3. What already exists for AEP (reusable building blocks)

| Piece | File:symbol | Reuse as-is? | Notes |
|---|---|---|---|
| **Deploy manifest** | `adobe_deploy_manifest.py` (`new_adobe_deploy_manifest`, `record_created`, `filter_manifest_for_rollback`, `manifest_rollback_resource_ids`) | ✅ **Reuse directly** | Generic: tracks `rules`/`data_elements` by id + `scenario_id`. Not Analytics-specific. |
| **Web SDK payload builders** | `websdk_rules.py` (`build_xdm_data_element_payload`, `build_websdk_rule_payload`, `build_send_event_component_payload`) | ⚠️ Reuse + extend | Builds the alloy **send-event action** + XDM data element. **Gap:** no triggering **event/click component** builder; XDM field shapes best-effort, not live-validated. |
| **Tags client (mock/live)** | `tags_client.py` + `AutotagService` (`autotag_main.py:1665+`) | ⚠️ Reuse + extend | `RealTagsClient` delegates to **real Reactor httpx calls** (verified): `install_websdk_extension` (idempotent — reuses existing alloy on conflict), `create_xdm_data_element`, `create_websdk_rule` (rule + send-event action), `build_and_publish_websdk` (library + build). **Caveats:** never run live; payload shapes best-effort, **not validated**; rule has a send-event **action but no click trigger** (won't fire yet); publish only *builds* — full staging/prod transition deferred to cutover. **Gap to add:** `delete_*` for rollback. |
| **From-scratch Tags orchestrator** | `websdk_tags_setup.py:run_websdk_tags_setup` | ❌ Template only | Creates one DE+rule per *module* from scratch. We write a **targeted heal** variant from it. |
| **Mapping seed rows** | `heal_interaction_defaults.py` | ✅ Reuse + add | `aep_button_click_tracking` **already mapped** → "Button / CTA" → "Click" (requires rules). Add rows for later AEP signals. |
| **Cloud side (mock)** | `aep_client.py`, `adobe_preflight.py`, `aep_datastream.py` | ➖ Not needed for Tier-1 | Tier-1 fixes are Launch/Reactor only; cloud/datastream is Tier-3 (entitlement-gated). |

---

## 4. The gap (what this plan builds)

1. **No AEP heal executor.** Heal planning/manifest/publish-scoping are all gated `not use_aep_websdk_flow`
   (`autotag_main.py:7174`, `7214`, `7258`). When an AEP flow is a heal, `heal_context` is **ignored** and the
   from-scratch unified setup (`7308–7420`) runs and `return`s. → **"Auto Heal Now" on an AEP issue does not heal today.**
2. **No AEP fix-recipe generator** (no `adobe_heal_plan` equivalent for XDM/send-event).
3. **No AEP rollback** (`adobe_rollback_service` is Analytics-only).
4. **`deploy_fix.py` is orphaned** Analytics scaffolding (injectable applier/deleter never wired).
5. **Missing builders/methods:** Web SDK rule **trigger/event** component; `TagsClient.delete_*`; reuse-existing-extension lookup.

---

## 5. Target architecture — the parallel AEP heal branch

```
execute_implementation()                      (backend/autotag_main.py)
  ├─ if is_heal_deploy and not use_aep_websdk_flow → [Analytics/Launch heal]   (unchanged)
  ├─ if use_aep_websdk_flow and not is_heal_deploy → [AEP from-scratch setup]  (unchanged, 7308–7420)
  └─ if use_aep_websdk_flow and is_heal_deploy     → [AEP HEAL — NEW]          ◀── we build this
            │
            ├─ build_aep_heal_plan(config, heal_context)      services/aep_heal_plan.py   (NEW)
            ├─ new_adobe_deploy_manifest(...)                 adobe_deploy_manifest.py    (reuse)
            ├─ run_aep_heal_fix(tags_client, plan, manifest)  services/aep_heal_setup.py  (NEW)
            │     reuse property + alloy extension + datastream; create ONLY the recipe's
            │     XDM data element + send-event rule (+ trigger); build/publish scoped (mock)
            ├─ append_adobe_heal_history(config, ...)         adobe_heal_history.py       (reuse)
            └─ return
```

**Parity map (Launch piece → AEP piece):**

| Launch | AEP heal | Build |
|---|---|---|
| `build_adobe_deploy_plan` | `build_aep_heal_plan` | **new** `services/aep_heal_plan.py` |
| `create_data_elements`/`create_rules` | `run_aep_heal_fix` via `TagsClient` + `websdk_rules` builders | **new** `services/aep_heal_setup.py` (+ extend `websdk_rules.py`, `tags_client.py`) |
| `new_adobe_deploy_manifest` | same | **reuse** |
| `publish_launch_library` | `TagsClient.build_and_publish` (mock) / `publish_launch_library` at cutover | reuse (mock now) |
| `execute_adobe_rollback` | AEP rollback via `filter_manifest_for_rollback` + `TagsClient.delete_*` | **new/extend** |
| `heal_interaction_defaults` rows | same (button-click already present; add later signals) | reuse + add |

---

## 6. Work breakdown (ordered) — Phase A → B → C

> Status for each item is tracked in [`AEP-AutoHeal-Progress.md`](AEP-AutoHeal-Progress.md).

### Phase A — Make AEP heal reachable & planned (mock)
- **A1** Add the parallel AEP heal branch in `execute_implementation` (`autotag_main.py`): when `is_heal_deploy and use_aep_websdk_flow`, route to the new orchestrator instead of the from-scratch flow. *(Tests: branch-selection unit + mock-integration.)*
- **A2** `build_aep_heal_plan(config_data, heal_context)` — new `services/aep_heal_plan.py`. Maps each healable `aep_*` scenario → `{xdm_path, rule_name, trigger}`. Reference recipe: `aep_button_click_tracking` → `web.webInteraction.linkClicks` + click trigger. *(Tests: scenario→recipe mapping.)*
- **A3** Reuse `new_adobe_deploy_manifest` to track the AEP heal's created DE/rule (with `scenario_id`). *(Tests: manifest records the right entities.)*

### Phase B — Generate + apply the fix (mock)
- **B1** ✅ **DONE.** Added a **trigger/event component** (Core click event) so the send-event rule actually fires on click: `build_rule_event_component_payload` / `event_delegate_for_trigger` / `default_event_settings` in `websdk_rules.py`, `find_core_extension_id` in `websdk_extension.py`, and `AutotagService.create_websdk_rule` now creates the Core click trigger before the alloy send-event action. Delegate ids/selectors are best-effort, **not yet live-validated**. *(Tests: payload shape + delegate mapping.)*
- **B2** `run_aep_heal_fix(tags_client, plan, manifest, ...)` — new `services/aep_heal_setup.py`, adapted from `run_websdk_tags_setup`: **reuse** existing property + alloy extension + datastream (lookup, don't create); create ONLY the recipe's DE + rule + trigger; `build_and_publish` scoped; record into manifest. *(Tests: mock end-to-end produces DE+rule, manifest populated.)*
- **B3** Add a `TagsClient` **lookup** for the existing alloy extension id on the connected property so heal attaches the fix to it (the install path already has idempotent reuse to build on). *(Tests: mock + interface.)*
- **B4** Persist the manifest into config `auto_tag_schema_details` via `append_adobe_heal_history` so rollback can find it. *(Tests: round-trip.)*

### Phase C — Reversibility, preview, UI, tests
- **C1** ✅ **DONE (engine).** `TagsClient.delete_resources` (Mock + Real → reuses `AutotagService.delete_launch_resource`) + `run_aep_heal_rollback` in `aep_heal_setup.py`, reusing the Adobe rollback's manifest helpers (`filter_manifest_for_rollback` → `manifest_rollback_resource_ids`) → delete the created rule + data element → republish. Mock-tested; flips live via `TAGS_MODE`. **Remaining:** a reachable rollback **route/endpoint** + persist the manifest to `adobe_heal_history` so undo is user-invokable (like Adobe's). *(Tests: mock rollback deletes only what was created; real delete delegates per id.)*
- **C2** ⏸️ **GATED — DO NOT BUILD WITHOUT EXPLICIT USER APPROVAL (set 2026-06-29).** Preview-before-apply for AEP heal **with a UI screen**: show the planned changes (rules / data elements to create, or the rule to correct) in the "Auto Heal Now" confirm dialog *before* applying, plus a before/after diff. Mirror the backend `/adobe/heal/send-beacon-preview` pattern (which exists for Adobe at `autotag_routes.py:5401` but is **NOT surfaced in any UI**) and adapt `deploy_fix.build_fix_preview` (currently orphaned). **Context:** no platform (Adobe or GTM) currently shows a before-apply preview to the user — so this would make AEP the *first*. Build only on the user's explicit go-ahead. *(Tests: preview payload + diff.)*
- **C3** ✅ **DONE.** Added backend `POST /aep/trigger-implementation` (injects an AEP marker + empty report suites so `execute_implementation` runs the heal branch) and `POST /aep/rollback` (reads `completion_details['aep_heal_manifest']` → `run_aep_heal_rollback`). Frontend: `aep_websdk` branch in `runAuditAutoHealDeploy` → `/aep/trigger-implementation` with `heal_context`; `rollbackAepAutoHealDeploy` → `/aep/rollback`; `platform` union + "Roll Back" gate + heal-record save + rollback handler extended for AEP. `tsc --noEmit` clean; heal-records Jest test passes. *(Not browser-verified — no e2e harness; mirrors the Adobe/GTM patterns.)*
- **C4** Tests + first live validation: per-recipe mock tests; hold ≤68 baseline. **ONE** supervised live run later on a throwaway property (deferred — see §10/§11).

---

## 7. Reference recipe spec — `aep_button_click_tracking`

| Stage | What happens | Mock result |
|---|---|---|
| **Detect** | Audit emits `aep_button_click_tracking` = FAIL (button/CTA clicks not sent to AEP) | row in audit results |
| **Plan** | `build_aep_heal_plan` → recipe: XDM data element targeting `web.webInteraction.linkClicks` + a **click-triggered** send-event rule | `{scenario_id, xdm_path, rule_name, trigger:"click"}` |
| **Apply** | `run_aep_heal_fix`: reuse property/extension/datastream → create DE + rule (+ click trigger) → build/publish staging | `DE…`, `RL…`, `LB…` ids (mock, `mock:true`) |
| **Manifest** | record created DE + rule with `scenario_id=aep_button_click_tracking` | manifest `created.rules`/`created.data_elements` |
| **Publish** | `TagsClient.build_and_publish` (mock) | `status:"succeeded"` |
| **Rollback** | delete the created DE + rule → rebuild | manifest `rolled_back:true` |
| **Preview** | "Will add a Web SDK send-event rule for button clicks → `web.webInteraction.linkClicks`" | diff payload |

**Definition of done (reference):** detect → recipe → preview → apply (mock) → rollback all work end-to-end, with tests, baseline ≤68.

---

## 8. Signal roadmap (after the reference recipe)

Build **Tier 1 first** (pure Launch/Reactor, no entitlement):

- **Tier 1 (rule-fixable, send-event + XDM):** `aep_button_click_tracking` *(reference)* · `aep_form_interaction_tracking` · `aep_form_start_tracking` · `aep_form_submit_classified` · `aep_scroll_depth` · `aep_click_tracking_classified` · `aep_internal_search_classified` · `aep_commerce_events_classified` · `aep_page_view`
- **Tier 2 (correct existing rule/XDM):** `aep_duplicate_events` · `aep_excessive_firing` · `aep_ee_events_present` · `aep_ee_event_fields_valid`†
- **Tier 3 (Platform/infra — entitlement-gated, report-only until live):** `aep_config_id` · `aep_multiple_datastreams` · `aep_alloy_launch` · `aep_interact_ee` · `aep_ee_interact_active` · `aep_websdk_loaded`† · `aep_websdk_ee_detected`† · `aep_tracking_stability`†

† **Currently filtered out of audit results** (`backend/services/aep_websdk_audit_engine.py:1790`) — must be surfaced as rows before they can be healed.

**Detection scope decision (2026-06-29, confirmed with user):** We will **not** re-enable the 5 filtered signals nor add Adobe-style click sub-types as part of the heal build. Four of the five are redundant with active signals (`aep_websdk_loaded`≈`aep_alloy_launch`, `aep_websdk_ee_detected`≈`aep_interact_ee`, `aep_scroll_tracking_classified`≈`aep_scroll_depth`, `aep_tracking_stability`=noisy health) and were intentionally removed on 2026-04-13 (commit `a5c74c2f`, "Excluded legacy AEP scenarios … to streamline reporting"). Only **`aep_ee_event_fields_valid`** has heal value — re-surface it **together with** the Tier-2 XDM-field recipe. Click sub-types add reporting granularity, not heal capability (the fix shape is identical), so they're a deferred optional "report-parity" task. **Principle: expand detection only alongside a matching fix.**

---

## 9. Test strategy

- **Mock-first.** Every recipe has unit tests (plan/payload) + mock-integration (full apply→rollback) — runnable with no Adobe access.
- **Baseline gate:** post-merge baseline is **`68 failed · 1275 passed · 9 skipped`** (1352 tests). After every change, failures **must not exceed 68**. If they grow → stop, you introduced a regression.
- **No-hang command** (from `CLAUDE.md`, run from `backend/`, foreground, `--timeout=30 --timeout-method=thread`):
  ```powershell
  & ".\venv\Scripts\python.exe" -u -c "import os,sys,pytest; code=pytest.main(['tests/','--no-cov','-p','no:cacheprovider','--timeout=30','--timeout-method=thread','-ra','-q']); sys.stdout.flush(); sys.stderr.flush(); os._exit(int(code))" 2>&1 | Tee-Object pytest-run.txt
  ```
- **Backend has no auto-reload** — restart `python main.py` after backend changes.

---

## 10. Safety gates (do not violate)

- **NEVER** deploy/heal against the **25 live client Launch properties** (banks/enterprises).
- `TAGS_MODE` stays **`mock`** unless the user provides a **throwaway test property** + sets `live`. **Do not add an `auto` mode to `TAGS_MODE`** (deliberate guard in `tags_client.py`).
- `AEP_MODE=auto` → **mock** until the API key is AEP-entitled (currently 403). Platform writes stay mock.
- Build everything **behind mocks**; default modes stay mock. No live write fires from this work.

---

## 11. Live cutover (deferred — not part of this build's live runs)

Going live later = **(a)** Adobe admin adds AEP API + sandbox to the key · **(b)** designate a throwaway test property + set `TAGS_MODE=live` · **(c)** swap the real datastream id into config. Because the heal pipeline is built mock-complete now, cutover is **config + entitlement**, not a rewrite. Three payload shapes remain **best-effort, not live-validated** (alloy data-element/send-event field shapes; publish-to-staging transition; datastream Edge Config) — validate read-only before any live write.

---

## 12. Acceptance criteria

- For the covered AEP signal(s): **detect → recipe → preview → apply (mock) → rollback** all work end-to-end.
- "Auto Heal Now" on an AEP issue produces a Launch library change + publish (mock) and is reversible.
- Backend test baseline does not grow (≤68); new recipes have tests.
- Live behavior unchanged until `TAGS_MODE=live` + a real test property are deliberately set.

---

## 13. Risks / open items

| Item | Mitigation |
|---|---|
| Web SDK rule **trigger/event** component builder missing | Build in B1 before claiming a working click rule. |
| XDM field shapes **not live-validated** | Build to spec; flag for read-only live validation at cutover. |
| Frontend AEP heal may route to a different endpoint (`/aep/trigger-dynamic-implementation`) | C3: confirm the trigger path reaches `execute_implementation` with `heal_context` + AEP markers. |
| `TagsClient` has no `delete_*` for rollback | Add in C1. (Extension reuse already exists in `install_websdk_extension`.) |
| Real Web SDK Reactor calls **never run live** (payloads best-effort) | One supervised live run on a throwaway property at cutover; validate read-only first. |
| Touching the working from-scratch AEP flow | **Avoided by design** (parallel branch, decision A). |
| Baseline regressions | Re-run the no-hang suite after each change; hold ≤68. |
