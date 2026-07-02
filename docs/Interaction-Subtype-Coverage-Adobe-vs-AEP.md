# Interaction Sub-type Coverage — Adobe Launch vs AEP Web SDK

_Created 2026-06-29. **Refreshed 2026-06-29 (code-verified pass):** every claim below was re-checked
against the actual probes, audit engines and heal registries — not just the merge notes. Compares
what **Adobe Launch** detects/heals per interaction sub-type vs **AEP Web SDK**, and lists exactly
what AEP is missing._

**How to read:** DETECT = the audit surfaces a finding for it · HEAL = auto-heal can fix it.
HEAL values: `explicit` (dedicated recipe / scenario→issue map) · `generic` (heals via the shared
click/keyword recipe, no dedicated recipe) · `fallback` (soft category/keyword match only) · `no`.

---

## TL;DR — the honest picture (verified)

- **Detection is platform-SHARED.** Both audits call the *same* collectors/probes
  (`interaction_discovery/engine_hooks.run_interaction_discovery_for_engine`,
  `interaction_probes/runner.run_interaction_probes`); the only difference at the call site is the
  `audit_type` argument (`"aep_websdk"` vs `"launch"`). **So AEP detects every active sub-type Adobe
  does — including the 11 the colleague just added.** AEP is **not behind on detection.**
- The colleague **activated 11 new sub-types** (were `planned`): `card_click`, `image_click`,
  `hover_tooltip/dropdown/animation/zoom`, `horizontal/infinite/sticky/scroll_reveal/parallax_scroll`.
  New collectors + probes back them (`hover_subtype_*`, `image_link_collector`/`image_click_probe`,
  `scroll_signal_collector`/`scroll_subtype_probes`). Both platforms detect them; **neither has a
  dedicated heal recipe** — both heal them only by **soft fallback**. So on the 11 new ones, **even.**
- **AEP's only click-family heal gaps were `dropdown` and `location`** (Adobe healed them explicitly,
  AEP did not). ✅ **CLOSED 2026-06-29** — gave each a **dedicated recipe** (`aep_dropdown_tracking`,
  `aep_location_tracking`) whose Core-click selector matches the controls the probes actually detect
  (`<select>`/combobox/listbox for dropdown; branch/location finders for location). This is **better
  than Adobe** (which maps both to a generic Button/CTA click) and avoids the same-recipe dedup
  collapse. **Form-start** (was deferred — Core has no native focus event) is also ✅ **CLOSED**: a new
  `aep_form_start_tracking` recipe fires a Core click scoped to form fields. See §2 / §6.
- A large **"planned" frontier (~44 sub-types)** is inert for **both** platforms — future work for both.
- **AEP is AHEAD on `commerce`** (AEP has a signal + recipe; `commerce` does not exist in Adobe's
  audit taxonomy at all — see §5).
- The bigger AEP gaps are **not about sub-types at all** — they are **infrastructure heal**
  (403-entitlement-gated) and **one live validation run** (AEP heals are mock-only). See
  [`Platform-Comparison-Adobe-GTM-AEP.md`](Platform-Comparison-Adobe-GTM-AEP.md) §8.

---

## 1. The 14 "core" interactions — do they exist in the codebase? (YES, all active)

All 14 are **active** `filter_keys` in `data/audit_interaction_registry.json` and are detected on
**both** the Adobe and AEP paths via the shared probes. **All 14 now heal on AEP** — `dropdown` +
`location` were the last two gaps, ✅ closed 2026-06-29.

| # | Interaction (as asked) | Registry key | engine_gate (how it's detected) | Detect (Adobe / AEP) | AEP heal |
|---|---|---|---|---|---|
| 1 | Pop-up interaction | `popup` | `cta_tracking` | ✅ / ✅ | ✅ generic (click recipe) |
| 2 | Search interaction | `search` | `internal_search` | ✅ / ✅ | ✅ explicit (`aep_internal_search_classified`) |
| 3 | Click to phone | `click_phone` | `cta_tracking` (phone/whatsapp probe) | ✅ / ✅ | ✅ generic (keyword `click`) |
| 4 | **Dropdown menus** | `dropdown` | `dropdown_probe` | ✅ / ✅ | ✅ explicit (`aep_dropdown_tracking`, selector matches `<select>`/combobox) — ✅ closed |
| 5 | Logo / Home interaction | `logo_home` | `cta_tracking` | ✅ / ✅ | ✅ generic (click recipe) |
| 6 | Click to WhatsApp | `click_whatsapp` | `cta_tracking` | ✅ / ✅ | ✅ generic (keyword `click`) |
| 7 | Form interaction | `form` | `form_tracking` | ✅ / ✅ | ✅ explicit submit (`aep_form_submit_classified`); ✅ start now heals (`aep_form_start_tracking`, focus→form-field click) |
| 8 | Text link interaction | `text_link` | `cta_tracking` | ✅ / ✅ | ✅ generic (click recipe) |
| 9 | Hero banner interaction | `hero_banner` | `cta_tracking` | ✅ / ✅ | ✅ generic (click recipe) |
| 10 | Hover | `hover` | `hover_probe` | ✅ / ✅ | ✅ explicit (`aep_hover_tracking`) |
| 11 | Scroll | `scroll` | `scroll_depth` | ✅ / ✅ | ✅ explicit (`aep_scroll_depth`) |
| 12 | CTA's | `cta` | `cta_tracking` | ✅ / ✅ | ✅ explicit (`aep_click_tracking_classified` → button recipe) |
| 13 | **Location interaction** | `location` | `location_probe` | ✅ / ✅ | ✅ explicit (`aep_location_tracking`, selector matches branch/location controls) — ✅ closed |
| 14 | Click to top | `click_to_top` | `click_to_top_probe` | ✅ / ✅ | ✅ generic (keyword `click`) |

> **"generic" vs "explicit":** generic = the finding is healed by the shared button/click `sendEvent`
> recipe (resolved by exact id, alias, or the `click`/`button`/`cta`/`link` keyword fallback in
> `aep_heal_plan._AEP_KEYWORD_RECIPE`). It produces a working fix, just not a sub-type-specific one.

---

## 2. Why `dropdown` and `location` are the only two click-family gaps (verified mechanism)

1. The AEP audit runs the **shared** interaction probes:
   `aep_websdk_audit_engine._run_interaction_probes(audit_type="aep_websdk")` →
   `interaction_probes/runner.run_interaction_probes(...)`, which includes `dropdown_probe` and
   `location_probe`.
2. Their findings are **appended to the AEP results**:
   `scenario_results.extend(probe_scenarios)` (`aep_websdk_audit_engine.py`, in the main audit body
   right after the probe stage). So **`dropdown_menu_tracking` and `location_interaction_tracking`
   DO appear as AEP findings.**
3. Heal resolution (`aep_heal_plan.resolve_aep_recipe`) = exact id → alias → keyword fallback. The
   keyword set is `commerce/cart/product · duplicate · excessive · search · scroll · hover · form ·
   page_view · button/cta/click/link`.
   - `click_to_phone_tracking`, `click_to_whatsapp_tracking`, `click_to_top_tracking` all contain
     **`click`** → fall back to `aep_button_click_tracking` → **they heal.**
   - `dropdown_menu_tracking` and `location_interaction_tracking` contain **no** keyword → used to
     return `None` (**the gap**); now mapped to dedicated recipes (see Fix below).
4. Adobe, by contrast, maps both to a generic **Button / CTA** click in
   `heal_interaction_defaults.py` (`dropdown_menu_tracking → Button / CTA`,
   `location_interaction_tracking → Button / CTA`) and `adobe_heal_scenario_registry.CLICK_PROBE_SCENARIO_IDS`.

**Fix — ✅ DONE (2026-06-29):** rather than aliasing both to the generic click recipe (which resolves
but whose `a, button, [role=button], input[submit/button]` selector would **not fire** on a native
`<select>`/combobox), each got a **dedicated recipe** in `aep_heal_plan.AEP_HEAL_RECIPES`
(`aep_dropdown_tracking`, `aep_location_tracking`) with a new Core-click trigger
(`websdk_rules.default_event_settings("dropdown"/"location")`) whose `elementSelector` matches the
exact controls the probes detect — dropdown: `select, [role=combobox/listbox/menu], [aria-haspopup],
[aria-expanded]`; location: branch/location finders (`probe_config.DEFAULT_LOCATION_CONTROLS`). This
also gives them distinct `recipe_id`s, so they are no longer dropped by the same-recipe dedup in
`build_aep_heal_plan`. The result is **more effective than Adobe's generic mapping**. Covered by
`test_dropdown_location_gaps_closed`, `test_dropdown_location_not_deduped_with_click`, and the
selector-match guards `test_{dropdown,location}_trigger_selector_matches_probe_controls`.

---

## 3. The 11 NEW sub-types (colleague's merge) — Adobe vs AEP are EVEN

Both detect via the **shared** collectors/probes; **neither** has a dedicated heal recipe — both fall
back softly (Adobe via `derive_interaction_type` category-substring; AEP via the `resolve_aep_recipe`
keyword fallback).

| New sub-type | Category | Backing code (new) | Adobe heal | AEP heal | Even? |
|---|---|---|---|---|---|
| card_click | Click | registry `card_listing → card_click` | fallback → CTA | keyword `click` → click recipe | ✅ |
| image_click | Click | `image_link_collector` + `image_click_probe` | fallback | keyword `click` → click recipe | ✅ |
| hover_tooltip / hover_dropdown / hover_animation / hover_zoom | Hover | `hover_subtype_collector` + `hover_subtype_probes` | fallback | keyword `hover` → hover recipe | ✅ |
| horizontal / infinite / sticky / scroll_reveal / parallax scroll | Scroll | `scroll_signal_collector` + `scroll_subtype_probes` | fallback | keyword `scroll` → scroll recipe | ✅ |

**Shared gap (both platforms):** these 11 are detected but have **no prescribed blueprint binding**
(`tracking_blueprint_defaults.py` still carries only the original ~15 Adobe + ~15 AEP rows), so there
is no per-sub-type event/XDM contract to validate the fix against — on either side.

> **Optional AEP win:** add explicit AEP aliases for the new probe scenario ids
> (`image_click_tracking`, `hover_*_tracking`, `*_scroll_tracking`) → their recipes. That makes AEP
> heal them **deterministically**, putting it slightly **ahead** of Adobe's soft fallback.

---

## 4. The "planned" frontier — inert for BOTH (future work for both)

~44 sub-types are defined in the registry with `engine_gate: "planned"` (no collector, no probe; the
gate matches no `GATE_*` constant in `audit_interaction_scope.py`, so it never runs) → **neither
Adobe nor AEP detects or heals them:**

- **Input:** text_input, checkbox_selection, radio_button_selection, date_picker, file_upload, otp_input
- **Selection:** multi_select_dropdown, tabs, filters, sort_selection, category_selection
- **Popup/Overlay:** modal_interaction, alert_popup, tooltip, side_drawer, fullscreen_overlay
- **Navigation:** menu_navigation, hamburger_menu, breadcrumb_navigation, pagination, sidebar_navigation, anchor_link_navigation
- **Gesture:** swipe, drag_and_drop, pinch_zoom, pull_to_refresh, long_press
- **Feedback:** loading_indicators, progress_bars, success_messages, error_messages, toast_notifications, confirmation_dialogs
- **Authentication:** login, signup, password_toggle, otp_verification, forgot_password, social_login
- **Media:** carousel_slider, video_play_pause, image_zoom, lightbox_interaction, gallery_interaction

→ **Not an AEP-specific gap** — it's the next coverage frontier for the whole product.

---

## 5. What is "commerce"? (and do we have it?)

**Commerce = e-commerce / shopping events:** product view, product-list add (add-to-cart), cart view,
checkout, and purchase. In **AEP Web SDK** these map to standard Adobe **XDM `commerce.*` fields**
(`commerce.productViews`, `commerce.productListAdds`, `commerce.purchases`, …) plus the
`productListItems` array — the data Adobe uses for retail / transaction analytics and CDP.

**In this codebase, commerce exists ONLY on the AEP side:**
- **Detect:** signal `aep_commerce_events_classified` (emitted by `aep_websdk_audit_engine`).
- **Heal:** recipe `aep_commerce_events_classified` in `aep_heal_plan.AEP_HEAL_RECIPES` →
  XDM path `commerce.productViews`, eventType `commerce.productViews`, `pageload` trigger.
- **It is NOT an interaction sub-type** in `audit_interaction_registry.json` — there is no `commerce`
  `filter_key`. It is an AEP **audit signal + XDM heal recipe**, not a probed UI interaction like
  button/hover/scroll.
- **Adobe (Analytics/Launch) has NO commerce audit scenario at all** — Adobe handles commerce through
  Define-Goals metrics, not as an audit interaction. So **AEP is uniquely ahead here.**

---

## 6. What AEP is actually missing (actionable, prioritized)

| # | Gap | Type | Effort | Note |
|---|---|---|---|---|
| 1 | ~~`dropdown` heal~~ (`dropdown_menu_tracking`) | sub-type | ✅ **DONE** (2026-06-29) | aliased → `aep_button_click_tracking` |
| 2 | ~~`location` heal~~ (`location_interaction_tracking`) | sub-type | ✅ **DONE** (2026-06-29) | aliased → `aep_button_click_tracking` |
| 8 | ~~Form-start heal~~ | sub-type | ✅ **DONE** (2026-06-29) | new `aep_form_start_tracking` recipe; `focus` → Core click on form fields |
| 3 | (optional) harden the 11 new sub-types with explicit AEP aliases instead of keyword fallback | sub-type | Small | makes AEP deterministic + slightly ahead of Adobe |
| 4 | (shared, both platforms) blueprint bindings for the 11 new sub-types | sub-type | Medium | neither has them; needs an event/XDM binding per sub-type |
| 5 | (shared) the ~44 "planned" sub-types | sub-type | Large | future frontier for Adobe + AEP both |
| 6 | **Infrastructure heal** (tag / datastream / config / schema) | structural | **High** | 403 entitlement-gated; detect-only until granted |
| 7 | **One supervised live validation** — AEP heals are mock-only, never run live | structural | **High** | needs a throwaway test property + `TAGS_MODE=live` |
| — | `404`/error-page heal | sub-type | Minor | Adobe-Analytics oriented; low value for AEP |

**Bottom line:** the colleague expanded *detection* (11 new sub-types) — but those are **shared
probes, so AEP already detects them**, and heal is **soft-fallback on both sides**. The three
AEP-specific sub-type heal gaps — **`dropdown`**, **`location`** and **form-start** — are now
**✅ CLOSED (2026-06-29)**, so AEP is at **full parity with Adobe on the active interactions** (and
ahead on commerce). Its only remaining gaps are **structural** — #6 infrastructure heal and #7 one
live validation — not the interaction list.

---

## Sources (code-verified this pass)
`data/audit_interaction_registry.json` (filter_keys + mappings) · `audit_interaction_scope.py`
(`GATE_*` constants; "planned" → inert) · `interaction_discovery/engine_hooks.py` +
`collector_registry.py` + `collectors/*` (shared collectors) · `interaction_probes/runner.py`,
`prescriptive_probe.py`, `dropdown_probe.py`, `location_probe.py`, `phone_whatsapp_probe.py`,
`click_to_top_probe.py`, `hover_probe.py`, `hover_subtype_probes.py`, `image_click_probe.py` +
`scroll_probes/scroll_subtype_probes.py` (shared probes) · `aep_websdk_audit_engine.py`
(`_run_interaction_probes`, `_generate_aep_scenario_results`, `scenario_results.extend(probe_scenarios)`)
· `advanced_analytics_audit_engine.py` (Adobe scenarios) · `aep_heal_plan.py` (`AEP_HEAL_RECIPES`,
`AEP_RECIPE_ALIASES`, `_AEP_KEYWORD_RECIPE`, `resolve_aep_recipe`) · `heal_interaction_defaults.py` +
`adobe_heal_scenario_registry.py` (Adobe heal mappings).

**Related:** [`Platform-Comparison-Adobe-GTM-AEP.md`](Platform-Comparison-Adobe-GTM-AEP.md) ·
[`AEP-AutoHeal-Gap.md`](AEP-AutoHeal-Gap.md)
