# Platform Comparison — Adobe Launch vs GTM vs AEP Web SDK

_Created 2026-06-29. Compares the three tracking platforms this app audits and auto-heals:
**Adobe Analytics / Launch**, **Google Tag Manager (GTM/GA4)**, and **Adobe Experience Platform (AEP) Web SDK**.
Covers detection, auto-heal, rollback, features, maturity, and gaps._

**Verification (this session):** AEP heal/rollback test set = **89 passed**; full backend suite = **68 failed · 1309 passed · 9 skipped** (the 68 are pre-existing auth/`get_db` failures, unrelated). Adobe & GTM heal are pre-existing/mature; AEP is the newly-built work.

---

## Legend
Each interaction cell is **Detect / Heal / Rollback**: ✅ = yes · ❌ = no · — = N/A.
**Mode:** *live* = actually writes to the platform · *mock* = simulated by default (real path exists, not yet run live).

---

## 1. At a glance

| | **Adobe Launch** | **GTM / GA4** | **AEP Web SDK** (our build) |
|---|---|---|---|
| Audit engine | `AdvancedAnalyticsAuditEngine` | `AdvancedAnalyticsAuditEngine` (GA4 mode) | `AepWebSdkAuditEngine` |
| Heal plan | `adobe_heal_plan` (Define-Goals metrics) | GTM blueprint | `aep_heal_plan` (recipe registry) |
| What heal writes | Data elements + rules (Reactor) | Tags + triggers + variables (GTM API) | XDM data element + Web SDK send-event rule (Reactor) |
| Publish | `publish_launch_library` (build → staging) | GTM version publish | `TagsClient.build_and_publish` |
| Rollback service | `adobe_rollback_service.execute_adobe_rollback` | `gtm_rollback_service.execute_gtm_rollback` | `aep_heal_setup.run_aep_heal_rollback` |
| **Mode** | **live** (connected property) | **live** (workspace) | **mock** by default (`TAGS_MODE`); real path built, **not yet run live** |
| Interactions healed | clicks (+sub-types), form, scroll, search, hover, + infrastructure | **infrastructure only** | **9** (7 interactions + 2 firing corrections) |
| Before-apply preview (UI) | ❌ (backend endpoint exists, not surfaced) | ❌ | ❌ (planned **C2**, gated on approval) |
| Post-heal verification | ✅ score impact | partial | ⚠️ not wired |
| Maturity | **mature / production** | production (infra heal only) | **new — mock-built + tested; pending 1 live validation** |

---

## 2. Interaction coverage matrix (Detect / Heal / Rollback)

| Interaction | Adobe Launch | GTM / GA4 | AEP Web SDK |
|---|---|---|---|
| Button / CTA click (+ sub-types: phone, WhatsApp, dropdown, location, back-to-top) | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Form submit | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Form start | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ❌ *(deferred)* / — |
| Scroll depth | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Internal search | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Page view | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Commerce (product view / cart / purchase) | ✅ *(via goals)* / ✅ / ✅ | — / ❌ / — | ✅ / ✅ / ✅ |
| Hover | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ / ✅ |
| Duplicate events (firing) | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ *(Tier-2 correct)* / ✅ *(restore)* |
| Excessive firing | ✅ / ✅ / ✅ | ✅ / ❌ / — | ✅ / ✅ *(Tier-2 correct)* / ✅ *(restore)* |
| Infrastructure (tag present, library valid, datastream/config) | ✅ / ✅ / ✅ | ✅ / ✅ / ✅ | ✅ / ❌ *(needs Adobe Platform access)* / — |

> **Read this carefully:** Adobe's ✅ heals are **live-proven**. AEP's ✅ heals are **mock-proven + unit-tested** — built to Adobe's spec but not yet run against real Adobe. GTM heals **only infrastructure**; its interaction findings (CTA, form, GA4 quality) are **detect-only** (flagged, never fixed).

---

## 3. Detection

| Platform | What it detects |
|---|---|
| **Adobe Launch** | ~12 core scenarios (`adobe_launch`, `adobe_analytics_js/beacons`, `rsid_detection`, `pagename_detection`, `multiple_report_suite`, `multiple_server_calls`, `button_click_tracking`, `scroll_depth_tracking`, `form_tracking_analysis`, `page404_error_tagging`, `adobe_dtm`) **plus** click sub-types / search / hover via the interaction-classification pipeline. |
| **GTM / GA4** | 9 scenarios: infra (`gtm_tag_presence`, `gtm_library_validation`, `gtm_error_detection`), CTA quality (`gtm_cta_tracking` + 4 variants), `gtm_form_start`, GA4 quality (page-view coverage, duplicate events, business events, missing params, multiple properties). |
| **AEP Web SDK** | ~17 active signals (22 defined; 5 filtered at `aep_websdk_audit_engine.py:1790`) across ~7 interaction categories — alloy loaded, `/ee` firing, datastream config, page view, link clicks, form, search, scroll, commerce, hover, duplicate/excessive firing, tracking stability. Engine: `comprehensive_audit_service.py:1835` → `AepWebSdkAuditEngine`. |

---

## 4. Auto-heal mechanism

| Platform | How a fix is built & applied |
|---|---|
| **Adobe Launch** | Detected scenario → `HealInteractionMappings` (issue type → interaction → trigger) → `build_adobe_deploy_plan` builds data elements + `/b/ss/` beacon rules from **Define-Goals metrics** → written to the connected Launch property via Reactor → build + publish to staging. |
| **GTM / GA4** | GTM blueprint → creates GA4 event tags + triggers + variables in the workspace → version publish. **Only infrastructure scenarios are mapped as healable**; CTA/form/GA4-quality findings are audit-only. |
| **AEP Web SDK** | Detected `aep_*` scenario → `aep_heal_plan.AEP_HEAL_RECIPES` (9 recipes) → **two fix types**: (a) **add-rule** — create an XDM data element + alloy send-event rule with a Core trigger (click/pageload/submit/scroll/hover); (b) **correct-firing** (Tier-2) — adjust an existing rule (de-dupe / throttle). Applied via `TagsClient` (mock now, live via `TAGS_MODE=live`). |

---

## 5. Rollback

All three are **generic, manifest-driven** (no per-recipe logic): the heal records every created/updated resource, and rollback reverses it + republishes.

| Platform | Entry point | What it does |
|---|---|---|
| **Adobe Launch** | `adobe_rollback_service.execute_adobe_rollback` | Deletes created rules + data elements (Reactor), republishes. |
| **GTM / GA4** | `gtm_rollback_service.execute_gtm_rollback` | Deletes created tags + triggers + variables (GTM API), publishes version. |
| **AEP Web SDK** | `aep_heal_setup.run_aep_heal_rollback` | **Deletes** added rules/data elements *and* **restores** corrected rules (Tier-2), then republishes. Reuses the shared manifest helpers (`filter_manifest_for_rollback`, `manifest_rollback_resource_ids`). |

---

## 6. Features

| Feature | Adobe | GTM | AEP |
|---|---|---|---|
| Mock/live switch | live only | live only | ✅ `AEP_MODE` (cloud) + `TAGS_MODE` (tags), mock-default, no `auto` on tags (safety) |
| Before-apply preview (UI) | ❌ (backend `/adobe/heal/send-beacon-preview` exists, not surfaced) | ❌ | ❌ — planned **C2** (gated on approval) |
| Post-heal verification (score impact) | ✅ `computeAdobeHealImpact` + re-audit | partial | ❌ not wired |
| "Auto Heal Now" + "Roll Back" UI buttons | ✅ | ✅ | ✅ (wired this build; tsc-clean, not browser-tested) |
| Two-surface (Tags + Platform) | n/a | n/a | ✅ (Tags via Reactor live-capable; Platform side gated at 403) |

---

## 7. Maturity & gaps per platform

- **Adobe Launch — most mature.** Heals the widest set of interactions + infrastructure, live and production-proven. Only notable gap: no UI preview before apply.
- **GTM — narrowest healer.** Strong detection (incl. GA4 quality), but **only infrastructure is auto-healed**; all interaction findings are detect-only. No interaction-level auto-heal, no preview.
- **AEP Web SDK — newest, fast-rising.** Now heals **more interactions than GTM** and approaches Adobe. Built behind mocks with full test coverage + rollback. Gaps below (§8).

---

## 8. AEP — what's still missing / owed

1. **One supervised live validation** *(biggest)* — the heal has **never run against real Adobe**. Form/scroll/search payloads + Core trigger delegate ids are built-to-spec but **best-effort, unvalidated**. Needs a designated **throwaway test property** + `TAGS_MODE=live`. (The 25 visible properties are live client production — never use them.)
2. **Form start** — deferred (Adobe Core has no native "focus" event trigger).
3. **Infrastructure healing** (datastream / config / schema) — needs the **Adobe Platform entitlement** (currently 403-locked); detect-only until granted.
4. **Tier-2 real correction logic** — `correct_firing_rule` is mock-only; the live version needs the **live rule inventory** to identify which rule misfires (`RealTagsClient` raises a clear NotImplementedError).
5. **C2 preview UI** — not built; in the plan, **gated on explicit approval**.
6. **Frontend never browser-tested** — heal/undo buttons are wired + type-clean, but no end-to-end click-through yet.
7. ~~Recipe ↔ signal id coverage~~ — ✅ **CLOSED (2026-06-29):** `resolve_aep_recipe` now maps variant labels (exact → alias → keyword fallback), mirroring Adobe's `adobe_heal_scenario_registry`, so AEP heals the variants too (e.g. `aep_click_tracking_classified` → click recipe) — no longer limited to the 9 exact ids.
8. **`build_and_publish_websdk` only builds** — the full staging/prod transition is deferred to live cutover.

---

## 9. Key files

| Area | Adobe | GTM | AEP |
|---|---|---|---|
| Audit engine | `services/advanced_analytics_audit_engine.py` | same (GA4 mode) | `services/aep_websdk_audit_engine.py` |
| Heal plan | `services/adobe_heal_plan.py` | GTM blueprint | `services/aep_heal_plan.py` |
| Apply | `autotag_main.py` (`create_data_elements`/`create_rules`) | GTM workspace | `services/aep_heal_setup.py` + `services/websdk_rules.py` + `services/tags_client.py` |
| Rollback | `services/adobe_rollback_service.py` | `services/gtm_rollback_service.py` | `services/aep_heal_setup.py:run_aep_heal_rollback` |
| Routes | `autotag_routes.py:/adobe/trigger-implementation`, `/adobe/rollback` | `/gtm/trigger-implementation`, `/gtm/rollback` | `/aep/trigger-implementation`, `/aep/rollback` |
| Mapping seed | `services/heal_interaction_defaults.py` | same | same + `AEP_HEAL_RECIPES` |
| Recipe registry | (metric-driven) | (blueprint) | `services/aep_heal_plan.py:AEP_HEAL_RECIPES` |

**Related docs:** [`AEP-AutoHeal-Implementation-Plan.md`](AEP-AutoHeal-Implementation-Plan.md) · [`AEP-AutoHeal-Progress.md`](AEP-AutoHeal-Progress.md) · [`AEP-AutoHeal-Gap.md`](AEP-AutoHeal-Gap.md)
