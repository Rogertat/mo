# Q&A — Multi-map controls (discover-all / execute-once)

**Updated:** 2026-08-07  
**Code:** `backend/core/audit/cdp_slice/runner.py`  
**Prior model (superseded for discrete controls):** exclusive claim → `discovered_not_audited` skips

---

## Q1. What changed?

**Previous (claim ownership):**  
First matching interaction claimed a DOM control. Later matches were skipped as `discovered_not_audited` / “already claimed.” That avoided duplicate clicks but **hid valid interaction mappings**.

**Current (multi-map):**

1. **Discover** every catalog key that matches a control  
2. **Map** all those keys onto one physical control identity  
3. **Execute once** under the highest-priority mapped key  
4. **Fan-out** a scored scenario to **every** mapped key (shared evidence window)

Duplicate actions are still avoided; reporting keeps full interaction coverage.

---

## Q2. How is the same control identified across keys?

Registry identity (`_control_multi_map_identity`):

1. `audit_uid` when CDP stamped the node (preferred)  
2. Else soft identity: `tag|text|href|stable_classes|aria_label` (state classes like `visible` ignored)  
3. Else selector / anon fallback

Rediscoveries under `image_click` and `hover` unify when uid or soft facts match.

---

## Q3. Which key performs the action?

`_pick_primary_filter_key(mapped_keys)`:

- `_CLAIM_PRIORITY_KEYS` first (e.g. `image_click`, `checkbox_selection`)  
- middle catalog keys next  
- `_BROAD_CLAIM_LAST_KEYS` last (`button_click`, `hover`, `hover_animation`, `hover_zoom`, …)

Example: mapped `{image_click, hover, hover_zoom}` → execute as **`image_click`** (click once).

---

## Q4. What does each mapped key receive?

For every mapped key, the runner emits a scenario with:

| Field | Meaning |
|---|---|
| `interaction_filter_key` | That mapped key |
| `status` / `details` | Key-specific verdict on the **shared** beacon window |
| `element_metadata.mapped_interaction_keys` | Full set of mapped keys |
| `element_metadata.executed_as_filter_key` | Primary key that performed the action |
| `element_metadata.shared_execution` | `true` when this row is not the primary |
| details suffix | `(shared execution via <primary>; mapped keys: …)` for non-primary rows |

Primary key’s action is used once (`click` / `hover` / `fill` / …). Non-primary keys are **not** re-acted; they are scored against the same network window (so a hover key may FAIL if only a click beacon fired — that is intentional accuracy signaling).

---

## Q5. What about classifier remapping (e.g. checkbox → button_click)?

For keys in `CANONICAL_CONTROL_KEYS`, discovery still runs `classify_interaction`.

**Multi-map rule:** keep the **discovering** key **and** add the canonical owner when it is in scope. Neither is dropped.

Example: checkbox selector finds `"essential"`, classifier says `button_click` → mapped `{checkbox_selection, button_click}` → execute as `checkbox_selection` (higher priority) → both keys get scored rows.

---

## Q6. When is a key still SKIPPED (`interaction_not_on_page`)?

Only when **no** control was registered for that key after the full discovery pass (and it is not a page-level scroll / page_load path).

`discovered_not_audited` is no longer emitted for “already claimed” discrete controls under this model.

---

## Q7. How does this map to the nine keys from the Citibank run?

Under the **old** log those keys were skipped as claimed/deferred. Under **multi-map**, if the same DOM nodes still match:

| Key | Expected new behavior |
|---|---|
| `checkbox_selection` / `dropdown` / `text_input` | Stay mapped with `button_click` (or other canonical); executed once under primary; both scored |
| `form` / `anchor_link_navigation` / `button_click` | Mapped if selectors hit; shared execution with whoever else matched the same node |
| `hover` / `hover_animation` / `hover_zoom` | Mapped alongside `image_click` (etc.); one action; hover rows show `shared_execution` + own verdict |

Re-run an AEP page scan to refresh the detail log; old `0541970f` artifacts still reflect the claim model.

---

## Q8. Where is this implemented?

| Piece | Location |
|---|---|
| Soft / multi-map identity | `_control_soft_identity`, `_control_multi_map_identity` |
| Register mappings | `_register_mapped_control` |
| Pick executor | `_pick_primary_filter_key` |
| Execute once + fan-out | `_exercise_mapped_control_once` |
| Catalog orchestration | `_run_catalog_slice` (discover → execute → missing INFO) |
| Tests | `tests/test_cdp_claim_order_and_handoff.py`, `tests/test_cdp_click_to_top_discovery.py` |

---

## Q9. Product goal alignment

| Goal | Multi-map support |
|---|---|
| Detect all matching interactions for a control | Yes — all discovering (+ canonical) keys registered |
| Avoid duplicate DOM actions | Yes — one execute per physical control |
| Preserve mappings for reporting / audit | Yes — one scenario row per mapped key |
| Honest per-key beacon accuracy | Yes — each key scored on shared window |
