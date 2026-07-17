# AEP Auto Heal Coverage vs 70 Interactions

Source of truth for the **70** interactions: `backend/core/constants/audit_interaction_registry.json`.

Source of truth for Auto Heal: `backend/core/heal/aep/plan.py` — `_AEP_FILTER_KEY_RECIPE` (direct filter-key → recipe) and `AEP_HEAL_RECIPES` (53 recipes).

```mermaid
flowchart LR
  registry["Registry: 70 filter keys"]
  healMap["_AEP_FILTER_KEY_RECIPE"]
  recipes["AEP_HEAL_RECIPES: 53"]
  done["Heal completed: 59"]
  remaining["Heal remaining: 11"]
  registry --> healMap
  healMap --> done
  registry --> remaining
  healMap --> recipes
```

---

## Summary counts

| Metric | Count |
|--------|------:|
| Total AEP interaction types (registry) | **70** |
| Auto Heal **completed** (key present in `_AEP_FILTER_KEY_RECIPE`) | **59** (~84%) |
| Auto Heal **remaining** (no direct filter-key recipe) | **11** (~16%) |
| Distinct heal recipes deployed by those keys | 39 (+ form-phase / Tier-2 recipes exist outside the 70-key map) |

Notes:

- Heal map also contains legacy/extra keys `click`, `cta`, `commerce` that are **not** among the active 70; they are excluded from the 59.
- Form phases (`form_start`, field error, load, abandon) have recipes but sit under the single registry key `form` (already counted completed).
- Remaining work is primarily **new recipe + `_AEP_FILTER_KEY_RECIPE` entries**, not UI/button plumbing.

---

## Completed: 59 / 70 (by taxonomy)

### Page Lifecycle (1/1)

- `page_load` → `aep_page_view`

### Click Interactions (8/8)

- `button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `click_to_top`, `card_click`, `image_click` → `aep_button_click_tracking`

### Hover Interactions (5/5)

- `hover`, `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom` → `aep_hover_tracking`

### Scroll Interactions (6/6)

- `scroll` → `aep_scroll_depth` (vertical milestones `V-25%`…`V-100%`; rule **AEP Heal - Vertical Scroll sendEvent**)
- `horizontal_scroll` → `aep_horizontal_scroll` (`H-25%`…`H-100%` on `#product-scroll` / `.horizontal-scroll-track`)
- `parallax_scroll` → `aep_parallax_scroll` (`P-25%`…`P-100%` on `.parallax-section` / `#parallax-banking`)
- `sticky_scroll` → `aep_sticky_scroll` (`S-25%`…`S-100%` while sticky/fixed header is stuck)
- `infinite_scroll` → `aep_infinite_scroll` (`I-25%`…`I-100%` as list height grows near bottom)
- `scroll_reveal_animation` → `aep_scroll_reveal` (`R-25%`…`R-100%` as reveal/animate-on-scroll nodes enter view)

Audit Accurate requires the matching milestone prefix in `web.webInteraction.name` (e.g. sticky does not PASS on vertical `V-%` alone).

### Input Interactions (8/8)

- `text_input`, `search`, `form`, `checkbox_selection`, `radio_button_selection`, `date_picker`, `file_upload`, `otp_input`

### Selection Interactions (6/7)

- Done: `dropdown`, `multi_select_dropdown`, `tabs`, `filters`, `sort_selection`, `location`
- Remaining: `category_selection` (below)

### Popup & Overlay (6/6)

- `popup`, `modal_interaction`, `alert_popup`, `tooltip`, `side_drawer`, `fullscreen_overlay`

### Navigation (1/6)

- Done: `hamburger_menu`
- Remaining: five nav keys (below)

### Media (6/6)

- `hero_banner`, `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction`

### Feedback (6/6)

- `loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs`

### Authentication (6/6)

- `login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login`

### Gesture Interactions (0/5)

- All remaining (below)

---

## Remaining: 11 / 70

| # | Interaction key | Taxonomy | Suggested approach |
|---|-----------------|----------|--------------------|
| 1 | `category_selection` | Selection | New/extend click-family recipe (often chip/category control → linkClicks), add to `_AEP_FILTER_KEY_RECIPE` |
| 2 | `menu_navigation` | Navigation | Dedicated nav-menu recipe or fan-in to `aep_button_click_tracking` with menu-scoped selector |
| 3 | `breadcrumb_navigation` | Navigation | Same as menu (linkClicks + breadcrumb scope) |
| 4 | `pagination` | Navigation | Same (pagination control click) |
| 5 | `sidebar_navigation` | Navigation | Same |
| 6 | `anchor_link_navigation` | Navigation | Same (in-page `#` anchors) |
| 7 | `swipe` | Gesture | Needs custom/trigger strategy (no Core swipe event); likely custom-code / deferred or approximate |
| 8 | `drag_and_drop` | Gesture | Same — no native Launch drag event |
| 9 | `pinch_zoom` | Gesture | Same |
| 10 | `pull_to_refresh` | Gesture | Same |
| 11 | `long_press` | Gesture | Same |

**Suggested build order for remaining:**

1. **Navigation five + `category_selection` (6)** — same XDM shape as existing click heal (`web.webinteraction.linkClicks`); mostly selector/trigger scoping. Fastest path to 65/70.
2. **Gesture five (5)** — harder; decide deferred (`AEP_DEFERRED_SCENARIOS`) vs custom-code approximations. Likely last.

---

## What “completed” means operationally

For a Dark Data / Mistracked row, Auto Heal works when `aep_fix_action_payload(interaction_filter_key, gap_code)` resolves a recipe and `run_aep_heal_fix` (in `backend/core/heal/aep/setup.py`) can deploy it. UI respects `heal_supported` from `stamp_heal_supported()`.

For the **11 remaining**, Auto Heal Now has no reliable direct filter-key recipe today (may still fail with “No AEP Web SDK heal recipe…” unless scenario_id keyword luckily resolves).

---

## Implementation checklist (when closing the gap)

1. Add recipes (or fan-in mappings) for the 6 nav/selection keys in `backend/core/heal/aep/plan.py`.
2. Explicitly mark the 5 gesture keys deferred **or** design custom-code triggers.
3. Add tests asserting all 70 registry keys are either in `_AEP_FILTER_KEY_RECIPE` or `AEP_DEFERRED_SCENARIOS`.
4. Keep this doc updated as coverage changes.

---

## Bottom line

**59 of 70 Auto Heal completed. 11 remaining** — 6 click-shaped (nav + category) plus 5 gesture interactions.
