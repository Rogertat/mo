# AEP Auto-Heal — Interaction Status Matrix

**Updated: 2026-07-05 (late night).** Source of truth = the CODEBASE + live deploy/rollback
logs, verified item by item (recipes in `services/aep_heal_plan.py`, filter-key registry in
the `audit_interaction_filter_keys` DB table, scoping in `_SCOPED_TRIGGER_KIND`, live proofs
in `backend/logs/aep_heal_deploy|aep_heal_rollback/` + scripted browser tests). Not copied
from older planning docs.

**Legend**
- ✅ **LIVE-PROVEN** — deployed to the demo property AND the event was seen firing with the heal correlation id (and rollback verified where noted)
- 🔨 **CODE-READY** — detection rows + heal recipe + tests all green; never run live
- 🧩 **RECIPE-ONLY** — a heal recipe exists, but the audit does not yet produce per-element healable rows for it
- ⏳ **PENDING** — needs work before it can heal

---

## 1. The main checklist (heal + rollback per interaction)

| # | Interaction | Detection rows | Per-element scoping | Heal recipe (trigger) | Status | Next / notes |
|---|---|---|---|---|---|---|
| 1 | Button/CTA clicks | per-element `aep_cta_N` rows with unique selectors | ✅ (`click`) | `aep_button_click_tracking` (Core click) | ✅ LIVE-PROVEN 2026-07-05 (11 scoped rules; per-row rollback bulb test: 1 off, 10 stayed lit) | done |
| 2 | Form submit | per-form `aep_form_submit_{i}` rows | ✅ (`submit`) | `aep_form_submit_classified` (Core submit) | ✅ LIVE-PROVEN 2026-07-05 (first-try clean deploy; Edge accepted formSubmit; bulb test passed; intel.com cross-check matched) | done |
| 3 | Form start | per-form `aep_form_start_{i}` rows (genuinely per-form evidence from the formStart simulation) | ✅ (`focus`, fields-inside-form) | `aep_form_start_tracking` (Core focus — REAL delegate, first live firing ever 2026-07-05) | ✅ LIVE-PROVEN 2026-07-05 (1 clean formStart event per field focus) | done |
| 4 | Form field-error | per-form `aep_form_field_error_{i}` rows | ✅ (`change`, fields-inside-form) | `aep_form_field_error_tracking` (Core change + **custom-code condition** "only when field invalid") | ✅ LIVE-PROVEN 2026-07-06 (bad email → formError; valid → doorman silences; per-row rollback correct) | done |
| 5 | Form view | per-form `aep_form_view_{i}` rows | ✅ (`formview`, `event_settings_for` keeps firstEntry) | `aep_form_load_tracking` (enters-viewport, firstEntry) | ✅ LIVE-PROVEN 2026-07-06 (one view per form; no re-fire) | done |
| 6 | Form abandon | per-form `aep_form_abandon_{i}` rows | ✅ (custom-code event; form embedded in source) | `aep_form_abandon_tracking` (custom-code EVENT: input/submit/pagehide/beforeunload) | ✅ LIVE-PROVEN 2026-07-06 (fires typed-then-left; silent after submit) | done; unload-delivery + double-fire limits documented |
| 7 | Page view | `aep_page_view` (infra scope; wizard doesn't surface) | n/a | `aep_page_view` (**Core library-loaded** — FIXED from window-loaded) | ✅ LIVE-PROVEN 2026-07-06 — **0-events mystery SOLVED** | detection-surfacing follow-up (infra scope in wizard) |
| 8 | Internal search | `internal_search_tracking` FAIL row | n/a | `aep_internal_search_classified` (Core submit) | ✅ LIVE-PROVEN 2026-07-06 (added real `<form>` to xerabank search; Enter → internalSearch w/ heal id; rollback+silence) | key-press variant only needed for non-form search widgets |
| 9 | Scroll depth | `aep_scroll_depth` FAIL row | n/a (footer sentinel) | `aep_scroll_depth` (enters-viewport on footer) | ✅ LIVE-PROVEN 2026-07-06 (scroll event; + silence-after-rollback) | done |
| 10 | Hover | `aep_hover_tracking` FAIL rows | possible | `aep_hover_tracking` (Core hover) | ⚠️ deploys clean; synthetic hover did NOT fire — needs REAL-mouse check | validate real-mouse; review hover delegate if still dark |
| 11 | Dropdown | `dropdown_menu_tracking` rows | possible | `aep_dropdown_tracking` (Core click on dropdown controls) | ✅ LIVE-PROVEN 2026-07-06 (nav toggle → linkClicks; + silence-after-rollback) | done |
| 12 | Location/branch | probe: `aep_scoped_no_target_location` ("Not Present") | possible | `aep_location_tracking` (Core click on `a[href*=branch]`…) | ✅ recipe LIVE-PROVEN (branch-locator link fires); ⚠️ detection "Not Present" | detection follow-up: location_probe patterns |
| 13 | Duplicate firing (Tier-2) | duplicate detection rows exist | n/a (correction) | `aep_duplicate_events` (correct_firing/dedupe) | ❌ live NOT built (`correct_firing_rule`=NotImplementedError) | dedupe = delete all-but-one matching rule |
| 14 | Excessive firing (Tier-2) | detection rows exist | n/a | `aep_excessive_firing` (correct_firing/throttle) | ❌ live NOT built (same) | throttle = attach `core::conditions::max-frequency` (delegate exists) |
| — | Commerce events | `aep_commerce_events_classified` row (INFO when absent) | ⏳ | `aep_commerce_events_classified` (pageload) | 🧩 RECIPE-ONLY | not on the current checklist; e-commerce sites only |

---

## 2. CLICK family — sub-interactions (per the filter-key registry + recipe routing)

All click-family keys route to the same click recipe (`_AEP_FILTER_KEY_RECIPE`), and every
row that carries a captured element selector heals **per-element** (its own rule). "Detection
live-verified" = the subtype key was observed attributed on real sites (ibm/intel campaigns
2026-07-02+) or on xerabank.

| Sub-interaction (filter key) | Detected by | Routes to recipe | Detection status | Heal status |
|---|---|---|---|---|
| `button_click` | cta_tracking engine | button-click recipe | ✅ live-verified (ibm) | ✅ covered by the live-proven per-element click heal |
| `cta` | cta_tracking | button-click recipe | ✅ live-verified (xerabank 11-rule heal) | ✅ live-proven |
| `text_link` | cta_tracking | button-click recipe | ✅ (xerabank "Read More" links — 3 identical links got 3 distinct rules) | ✅ live-proven |
| `logo_home` | cta_tracking (placement+nav rule) | button-click recipe | ✅ code + registry | ✅ same mechanism (selector-scoped) |
| `card_click` | cta_tracking | button-click recipe | ✅ code + registry | ✅ same mechanism |
| `image_click` | image_click_probe | button-click recipe | ✅ code + registry | ✅ same mechanism |
| `click_phone` | cta_tracking | button-click recipe | ✅ code + registry | ✅ same mechanism |
| `click_whatsapp` | cta_tracking | button-click recipe | ✅ code + registry | ✅ same mechanism |
| `click_to_top` | click_to_top_probe | button-click recipe | ✅ code + registry | ✅ same mechanism |
| `hero_banner` | cta_tracking (subtype attribution) | button-click recipe | ✅ live-verified (ibm 2026-07-02) | ✅ same mechanism |
| `popup` | cta_tracking | button-click recipe | ✅ code + registry | ✅ same mechanism |

*"Same mechanism" = these subtypes produce `aep_cta_N` rows with selectors; the live-proven
per-element click heal covers whichever subtype the row carries — no subtype-specific heal
code exists or is needed.*

## 3. FORM family — sub-interactions (phases)

| Phase | Audit rows | Trigger (live-verified?) | Doorman/condition | Status |
|---|---|---|---|---|
| Submit | `aep_form_submit_{i}` per form | `core::events::submit` ✅ fired live | none needed | ✅ LIVE-PROVEN |
| Start | `aep_form_start_{i}` per form | `core::events::focus` ✅ fired live (first ever) | none (multi-fire-per-field caveat documented) | ✅ LIVE-PROVEN |
| Field-error | `aep_form_field_error_{i}` per form | `core::events::change` (delegate schema verified live; never fired live) | ✅ custom-code condition: `!element.checkValidity()` | 🔨 CODE-READY — next live step |
| View | aggregate only | enters-viewport (delegate verified live via listing) | maybe "first time only" | 🧩 RECIPE-ONLY |
| Abandon | none | currently click approximation; `core::events::blur` EXISTS live — upgrade planned | needs "started but not submitted" state | 🧩 RECIPE-ONLY (weakest — expect rework) |

## 4. Other registry families (detection keys exist; heal rounds not started)

| Family | Filter keys in registry | Heal today |
|---|---|---|
| Hover | hover, hover_animation, hover_tooltip, hover_dropdown, hover_zoom | all route to the one hover recipe (grouped) |
| Scroll | scroll, horizontal_scroll, infinite_scroll, sticky_scroll, scroll_reveal_animation, parallax_scroll | all route to the one scroll recipe (grouped) |
| Input | text_input, search, form, checkbox_selection, radio_button_selection, date_picker, file_upload, otp_input | `form`→form recipes (per-form ✅); `search`→search recipe; the rest have NO recipe (detection-only) |
| Selection | dropdown, multi_select_dropdown, tabs, filters, sort_selection, category_selection, location | dropdown/location have recipes; tabs/filters/sort/category are detection-only |
| Popup/Overlay | popup, modal_interaction, alert_popup, tooltip, side_drawer | popup routes to click recipe; the rest detection-only |

---

## The working order (user-approved): 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14
Each item = detect rows → heal live on xerabank → fire-proof with heal id → per-row rollback
where meaningful → docs updated → next.
