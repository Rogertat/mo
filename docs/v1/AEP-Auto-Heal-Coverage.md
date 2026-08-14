# AEP Auto Heal Coverage vs UI 67 Interactions

Source of truth for the **UI picker count (67)**: frontend alias fold in
`frontend/lib/audit-interaction-filter-config.ts` — registry has 70 keys; three are
merged into siblings (`category_selection` → `filters`, `modal_interaction` /
`alert_popup` → `popup`).

Source of truth for Auto Heal: `backend/core/heal/aep/plan.py` —
`_AEP_FILTER_KEY_RECIPE` and `AEP_HEAL_RECIPES`.

```mermaid
flowchart LR
  registry["Registry: 70 filter keys"]
  ui["UI picker: 67"]
  healMap["_AEP_FILTER_KEY_RECIPE"]
  done["Heal completed: 70 / 70"]
  registry --> ui
  registry --> healMap
  healMap --> done
```

---

## Summary counts

| Metric | Count |
|--------|------:|
| Registry interaction types | **70** |
| UI selectable interactions | **67** |
| Auto Heal **completed** (filter key → recipe) | **70 / 70** |
| Auto Heal **remaining** | **0** |

Notes:

- UI aliases do not remove heal coverage: `category_selection` maps to
  `aep_filter_tracking`; `modal_interaction` / `alert_popup` keep dedicated recipes.
- Gesture recipes use custom eventTypes (`web.gesture.*`) with Core **custom-code**
  events (no `linkClicks` metric — click-contract isolation).
- Navigation recipes reuse `web.webinteraction.linkClicks` with scoped click
  selectors from `navigation_probe`.

---

## Completed by taxonomy (registry)

### Page Lifecycle (1/1)

- `page_load` → `aep_page_view`

### Click Interactions (8/8)

- `button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`,
  `click_to_top`, `card_click`, `image_click` → `aep_button_click_tracking`

### Hover / Scroll / Input / Selection / Popup / Media / Feedback / Auth

- All keys mapped (see `_AEP_FILTER_KEY_RECIPE` in `plan.py`).

### Navigation (6/6)

- `hamburger_menu` → `aep_hamburger_menu_tracking`
- `menu_navigation` → `aep_menu_navigation_tracking`
- `breadcrumb_navigation` → `aep_breadcrumb_navigation_tracking`
- `pagination` → `aep_pagination_tracking`
- `sidebar_navigation` → `aep_sidebar_navigation_tracking`
- `anchor_link_navigation` → `aep_anchor_link_navigation_tracking`

### Gesture Interactions (5/5)

- `swipe` → `aep_swipe_tracking`
- `drag_and_drop` → `aep_drag_and_drop_tracking`
- `pinch_zoom` → `aep_pinch_zoom_tracking`
- `pull_to_refresh` → `aep_pull_to_refresh_tracking`
- `long_press` → `aep_long_press_tracking`

---

## Remaining: 0 / 70

None. UI pending set of 10 (5 Navigation + 5 Gesture) closed in this change.

---

## Bottom line

**70 of 70 registry keys have Auto Heal recipes. UI 67/67 covered** (aliases included).
