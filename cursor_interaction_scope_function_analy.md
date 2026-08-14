# Interaction scope function analysis
_Exported on 8/13/2026 at 17:47:22 GMT+5:30 from Cursor (3.13.25)_

---

**User**

- Confirm if this function:@backend/core/celery_audit_consumer.py:198-226is alone responsible for using nodrive/CDP to simulate the actions passed as "interaction_scope". If not, which other function
- How does it work?
- How do I extend it to interact with ALL the CTAs on the given webpage, with minimal MINIMAL effort?

---

**Cursor**

I'll trace how `interaction_scope` flows into that `act` function and whether nodriver/CDP actions happen anywhere else.

**Short answer:** In the `/run_audit` Celery path, yes — `act` (+ `pick`) is the only place that drives nodriver/CDP actions for `interaction_scope`. Elsewhere in the repo there are richer executors. Today it only hits **one** matching element per scope key, so “all CTAs” needs a small loop change (or reuse of the existing CDP slice), not a catalog rewrite.

---

### 1. Is `act` alone responsible?

**For `celery_audit_consumer` (`POST /api/run_audit`): yes.**

Flow:

```
interaction_scope
  → _resolve_scope()
  → platform_slice(audit_type).specs(scope)   # from aep_catalog
  → visit_page() loops each key
  → act(tab, spec)                             # only DOM executor
  → _wait_for_tracking()
```

`pick` is the selector helper; `act` is the action dispatcher. Nothing else in this file clicks/hovers/fills.

**Not alone in the wider codebase.** Parallel nodriver/CDP paths:

| Path | Where | Behavior |
|------|--------|----------|
| Celery `/run_audit` | `act` / `pick` | 1 element per scope key |
| Main audit when `AUDIT_BROWSER_ENGINE=nodriver` | `cdp_slice/runtime.py` + `runner.py` | Discovers & clicks **many** buttons (`discover_buttons` → `click_selector`) |
| Playwright deep audit | `core/interaction/cta_engine.py` + probes | Full CTA inventory / click engine |

Catalog comment in `aep_catalog.py` says actions drive nodriver CDP; the **full** slice lives under `cdp_slice/`, while Celery uses a thin copy of that idea.

---

### 2. How it works

1. **Scope → specs**  
   Keys like `button_click` map to `AepInteractionSpec(key, label, action, selector)` via `launch_specs_for_keys` / platform slices.

2. **`pick(tab, selector)`**  
   `query_selector_all` → CDP quads → first element with non-zero size. **Returns one node.**

3. **`act(tab, spec)`**  
   - `page_load` / `observe` → no-op  
   - `scroll` / `scroll_h` → `tab.scroll_down()`  
   - `hover` → `el.mouse_move()`  
   - `fill` / `fill_submit` / `form` → `el.send_keys("test")`  
   - everything else (including `click`, `click_to_top`, and unhandled `gesture_*`) → `el.click()`

4. **Verdict**  
   After `act`, network URLs collected since `before` are checked with `platform.is_tracking(url)` → one PASS/FAIL scenario per **scope key**, not per element.

CTA-ish catalog keys already exist: `button_click`, `text_link`, `hero_banner`, `card_click`, `image_click`, plus site-specific `SITE_CTA_*` selectors in `discovery.py`. Putting them in `interaction_scope` still only exercises **the first visible match** of each key.

---

### 3. Minimal effort to hit **all** CTAs

Config-only (`interaction_scope` with more keys) will **not** click every CTA — that only multiplies keys, each still one `pick`.

**Minimal change on this pipeline** (smallest delta):

In `visit_page` (or in `act` for click-like actions), for CTA keys (`button_click`, `text_link`, `hero_banner`, `card_click`, `image_click`), replace “pick one → click once” with:

1. `nodes = await tab.query_selector_all(spec.selector)` (reuse `pick`’s visibility check per node)
2. For each visible `el`: click → wait for tracking → record a scenario (or aggregate)

Even tighter: for `button_click` only, call existing `cdp_runtime.discover_buttons(tab)` and loop `click_selector` the way `runner.py` already does (~lines 2432–2520). That reuses discovery + safety patterns instead of reinventing selectors.

**Do not expand `act`’s action switch** unless you need hover/fill/gestures — CTAs are already `click`.

**Caveats if you go “all”:** navigations leave the page (runner often `preventDefault`s on links); time budget grows; duplicates across overlapping selectors (`button_click` ∩ `hero_banner`). Cap with something like `AUDIT_CDP_MAX_PER_KEY` if needed.

---

**Verdict:** For Celery `/run_audit`, extend the **per-key loop** (or reuse `discover_buttons`), not the action-type switch in `act`. For production-grade “all CTAs,” the existing `cdp_slice` runner is already that design.

Should I sketch the exact loop patch against `visit_page` / `act` (still Ask mode — guidance only), or are you on Agent mode and want it implemented?

---

**User**

I don't want the "even tighter" "button-click only" solution.
Implement the one you've given above it:
"1. nodes = await tab.query_selector_all(spec.selector) (reuse pick’s visibility check per node)
2. For each visible el: click → wait for tracking → record a scenario (or aggregate)"

Implement it:

Keep it simple, minimal edits.
No try-catch.
No implicit try-catch, like if(...) raise Exception etc.
No comments.
No imports inside functions.
No print statements/logs.
No new function definitions inside function definitions.
Remove unused variables, unused imports and unreachable code.
No validations.

---

**Cursor**

I'll implement multi-element click + wait + scenario recording in the visit loop, keeping edits minimal and matching your constraints.

Implementing multi-element click for click-like specs: extract visibility to a module-level helper, then loop `query_selector_all` → click → wait → record in `visit_page`.

**COMPLETE** — click-like `interaction_scope` keys now click every visible match and record one scenario each.

**Files modified:** `backend/core/celery_audit_consumer.py`

**What changed:**
- `_is_visible` shares pick’s CDP size check
- Click-like actions (`button_click`, `text_link`, `hero_banner`, …): `query_selector_all` → each visible → click → wait → scenario
- Non-multi actions (page_load / scroll / hover / fill / form) still use single `act`
- Removed try/catch around `pick` / `act` / the interaction loop, and the debug `print`

**Side effect:** More scenarios per page; a navigational click can leave the page and fail later clicks (no swallow).

**PENDING:** none for this unit.

Should I continue?

---

**User**

@backend/core/celery_audit_consumer.py 
- What does nodes and 'el' mean

---

**Cursor**

**`nodes`** — the list of DOM elements matching `spec.selector`, from `tab.query_selector_all(...)`. Example: for `button_click`, every `<button>`, `a.btn`, etc. on the page. Each item is a nodriver element handle (CDP remote node), not a raw HTML string.

**`el`** — one element from that list (short for “element”). In the loops, each `el` is one match you may click / hover / type into.

Flow in the multi-click path:

```331:340:backend/core/celery_audit_consumer.py
                    nodes = await tab.query_selector_all(spec.selector)
                    els = []
                    for el in nodes or []:
                        if await _is_visible(tab, el):
                            els.append(el)
                    ...
                    for el in els:
                        ...
                        await el.click()
```

- `nodes` = all matches  
- `els` = visible subset  
- `el` = current one being acted on

---

**User**

@c:\Users\pitambar.sai\.cursor\projects\c-Users-pitambar-sai-Downloads-true-measure-true-measure-src\terminals\29.txt Inspect @backend/core/celery_audit_consumer.py and tell me why the errors in the terminal are showing. Be brief and to the point, and only reference functions implemented in the code

---

**Cursor**

**Cause:** In `visit_page`, for click keys, all matches are collected once, then each `el.click()` runs in a loop. An earlier click mutates/navigates the page, so later handles are stale. CDP then raises `Node with given id does not belong to the document` on `el.click()`.

That exception leaves `visit_page` uncaught, so `visit` logs `run_audit visit failed` / `audit_failed`.

The many `status: FAIL` lines are not that crash — `_wait_for_tracking` found no tracking hits after those clicks.

---

**User**

How to keep the collected matches fresh, or prevent the handles from mutating. Will opening all clicks in a new tab help?

Be brief.

---

**Cursor**

**Fresh matches:** Don’t keep a list of handles. On each iteration, re-run `query_selector_all`, skip indexes already done, click the next visible one. Or store stable selectors/`backend_node_id`s and re-resolve right before click.

**New tab:** Helps only if navigation would leave the audit page. It does **not** keep handles fresh — DOM still changes, overlays still invalidate nodes. You’d still need re-query (and extra work to open/close tabs and keep network capture on the right target).

**Minimal fix:** re-query before each click; optional: after click, navigate back to the original URL before the next one.

---

**User**

How to " skip indexes already done" if the DOM mutates? That means there is some index which can be recognised after mutation. In which case, why can't we use those indexes in place of the handles currently used?

---

**Cursor**

You’re right to push on that.

**Index ≠ stable identity.** After mutation, “index 5” is only “the 5th current match of this selector,” not “the same CTA as before.”

**What “skip indexes already done” actually means:**  
You’ve already clicked `i` times → re-query → click the element now at position `i` (then `i+1`, …). You’re advancing a **counter**, not reusing a stored node. That avoids stale **handles**; it does **not** prove each click is the same logical element.

**Why not store indexes instead of handles?**  
You can — and for the click loop that’s better than keeping handles — but an index is only a position in today’s list. If a prior click removes/reorders matches, index `3` can be a different button (or gone). Handles fail harder (CDP `-32000`); indexes fail quieter (wrong or missing target).

**If you need recognisable identity across mutation**, store something re-resolvable: `id`, `href`, unique CSS/`data-*`, not handle or index. Re-query by that key each click; skip keys already clicked.

---

**User**

Forget it. If re-querying is not a slow/heavy task, do that.

Keep it simple, minimal edits.
No try-catch.
No implicit try-catch, like if(...) raise Exception etc.
No comments.
No imports inside functions.
No print statements/logs.
No new function definitions inside function definitions.
Remove unused variables, unused imports and unreachable code.
No validations.

---

**Cursor**

I'll switch the multi-click loop to re-query before each click instead of holding stale handles.

**COMPLETE** — multi-click path re-queries before every click and advances by index `i`.

**File:** `backend/core/celery_audit_consumer.py`  
Also removed the leftover `print`.

Should I continue?

---

**User**

The same error. @ @c:\Users\pitambar.sai\.cursor\projects\c-Users-pitambar-sai-Downloads-true-measure-true-measure-src\terminals\30.txt:7-335 

---

**Cursor**

Navigation from link clicks leaves the tab on a new document, so re-query still fails. I'll reload the audit URL before each click iteration.


Link clicks navigate away; re-query runs on the wrong document. Reloading the audit URL at the start of each click iteration.


**Cause:** `text_link` clicks navigated off `https://xerago.ai/`. The next scope (`logo_home`) called `query_selector_all` on a stale/wrong document → CDP `-32000`.

**Fix:** `await tab.get(url)` at the start of each multi-click loop iteration so every click runs on a fresh load of the audit page.

Should I continue?

---

**User**

@c:\Users\pitambar.sai\.cursor\projects\c-Users-pitambar-sai-Downloads-true-measure-true-measure-src\terminals\30.txt What is this error now?
Please look at @backend/core/celery_audit_consumer.py closely and diagnose.

Be very brief.

---

**Cursor**

**Two runs in that terminal:**

**2896 (lines 6–18) — crash:** `query_selector_all` in `visit_page` after `text_link` had navigated away. Stale/wrong document → CDP `Could not find node with given id`. That run was **before** `await tab.get(url)` per loop iteration (traceback line 332 = `query_selector_all`, not reload).

**2897 (lines 48–100) — no crash:** Audit finished (`page_visit_done`, `audit_finalize`). The `-32000` error is **gone**.

What you see now is **audit FAIL**, not a Python error: every `interaction_done` has `status: 'FAIL', hit_count: 0` because `_wait_for_tracking` + `platform.is_tracking()` found no GTM beacon after each click. Also only **one scenario per scope key** (~300ms each) — likely one visible match per selector on that page, so the `while` loop exits after `i=1`.

---

**User**

But this is what I'm getting in the UI after the audit is complete.

---

**Cursor**

The audit finished on the backend; the UI error is separate — I'll find where `hasRequestedUrlScope` is referenced but not defined.


**Not a backend/Celery error.** The audit finished; the UI crashes while rendering results.

**Error:** `ReferenceError: hasRequestedUrlScope is not defined`

**Where:** `urlGroups` `useMemo` in `frontend/components/audit-results-real.tsx` — lines **2765** and **2792** use `hasRequestedUrlScope` and `requestedUrlSet`, but neither is defined in that block.

**Context:** The memo defines `requestedUrls` and `normalizedRequestedUrls` (~2590–2604), then later references the missing names — likely an incomplete refactor.

**Fix (when you switch to Agent mode):** Define them from existing data, e.g.:

```ts
const hasRequestedUrlScope = normalizedRequestedUrls.length > 0
const requestedUrlSet = new Set(normalizedRequestedUrls)
```

Place those before line 2765 in the same `useMemo`.

---

**User**

Do it

---

**Cursor**

**COMPLETE** — defined the missing variables in the `urlGroups` `useMemo`:

- `hasRequestedUrlScope` — `normalizedRequestedUrls.length > 0`
- `requestedUrlSet` — `new Set(normalizedRequestedUrls)`

**File:** `frontend/components/audit-results-real.tsx`

Reload the audit results page after the run finishes; the `hasRequestedUrlScope is not defined` crash should be gone.

---

**User**

@backend/core/celery_audit_consumer.py 
My understanding is that, per each "scope", there are multiple CTAs, and each should be interacted with.
However, I think I see only one interaction per "scope" value (e.g. Image click etc.).
@c:\Users\pitambar.sai\.cursor\projects\c-Users-pitambar-sai-Downloads-true-measure-true-measure-src\terminals\32.txt 

---

**Cursor**

Your understanding matches the design: the `while` loop in `visit_page` is meant to click **every visible match** for each click-like scope (`button_click`, `image_click`, etc.) and record one scenario per click.

**Why you only see one per scope (terminal 32):**

Each iteration does:

```331:349:backend/core/celery_audit_consumer.py
                    while True:
                        await tab.get(url)
                        nodes = await tab.query_selector_all(spec.selector)
                        ...
                        if i >= len(els):
                            ...
                            break
                        await els[i].click()
                        ...
                        i += 1
```

After the navigation fix, **every click starts with a full reload**, then an immediate query. The page often isn’t fully rendered yet, so `_is_visible` only sees **one** element (sometimes zero). Flow:

1. `i=0` → reload → 1 visible match → click → `i=1`
2. `i=1` → reload → still 1 visible match → `i >= len(els)` → **break**

So you get one `interaction_done` per scope key (~300ms each), not dozens.

**Contrast:** Before `tab.get(url)` each iteration, a single query on a settled page found many buttons (`button_click` had ~29 scenarios on xerago.ai). Reload fixed stale CDP nodes but removed the “fully loaded DOM” you were querying against.

**Bottom line:** Not a scope/catalog limit — the reload-without-wait + re-query pattern collapses multi-CTA discovery to one element per scope. You’d need a post-`tab.get` settle/wait (or reload only when navigation actually happened) before `query_selector_all` to get all CTAs again.

---

**User**

In minimal edits, implement the "reload only when navigation actually happened", as well as a wait, but cap the wait at 1000 milisec.

Keep it simple, minimal edits.
No try-catch.
No implicit try-catch, like if(...) raise Exception etc.
No comments.
No imports inside functions.
No print statements/logs.
No new function definitions inside function definitions.
Remove unused variables, unused imports and unreachable code.
No validations.

---

**Cursor**

**COMPLETE**

Multi-click loop now:
1. Re-queries visible matches each iteration (no reload every time → multiple CTAs per scope again)
2. Compares `location.href` before/after each click
3. Reloads with `tab.get(url)` only when URL changed, then `asyncio.sleep(1.0)` (1000ms cap)

**File:** `backend/core/celery_audit_consumer.py`

---

**User**

- @ctas.json 
If we had data about the doc's elements like this, will it be easy to iterate over and interact with them without all this indexes/handles issue? (See @c:\Users\pitambar.sai\.cursor\projects\c-Users-pitambar-sai-Downloads-true-measure-true-measure-src\terminals\32.txt - same error again in latest run)

Be brief

---

**Cursor**

**Yes — mostly easier**, if each CTA row includes a **stable re-locatable key** (unique `href` + `text`, or a generated CSS selector), not a CDP handle.

Flow becomes: loop JSON → build selector from `tag`/`href`/`classes`/`text` → `query_selector` / JS click **right then** → wait for beacons → reload only if `location.href` changed. No pre-collected handle list, no index-into-live-DOM-list.

**Caveats with `ctas.json` as-is:**
- Many rows share empty `text` or `/` — you still need **nth-match or a unique selector** for duplicates
- Snapshot can **drift** if DOM changes after scroll/lazy-load — resolve at click time, not from a frozen handle
- Navigation/reload problem **remains**; metadata doesn’t remove that

**Your latest crash (terminal 32):** Multi-CTA worked again (`button_click` ~29, `text_link` ~16), then **`card_click`** died on `query_selector_all` — tab/document still stale after `text_link` navigations. `location.href` compare likely **missed** some navigations (SPA, hash, or same-origin path changes), so reload didn’t run before the next scope.

**Better than raw index:** same pattern as `cdp_slice/runtime.py` `discover_buttons` — store `{selector, text, href}` per CTA, re-resolve once per click. That’s essentially what `ctas.json` enables.

---

**User**

The function in @backend/core/audit/cdp_slice/runtime.py is fine for button clicks, what about for other scope values like hover and link-clicks? (Ref. @backend/experiments/audit_save/audit.py:13-96 

---

**Cursor**

**`runtime.py` is not button-only.** It has per-action helpers used by the CDP runner:

| Action kind | `runtime.py` | Scope examples from your list |
|---|---|---|
| Click | `click_selector`, `discover_by_selector` | `button_click`, `text_link`, `logo_home`, `card_click`, `image_click`, `hero_banner`, `popup`, … |
| Hover | `hover_selector` | `hover`, `hover_tooltip`, `hover_dropdown`, `hover_animation`, `hover_zoom` |
| Fill / form | `fill_selector`, `fill_and_submit`, `form_engage` | `text_input`, `search`, `form`, `login`, `signup`, `otp_input` |
| Scroll | `bounded_scroll`, `horizontal_scroll` | `scroll`, `infinite_scroll`, `horizontal_scroll`, … |
| Other | `video_play`, `run_gesture`, `set_file_input`, `observe_selector` | `video_play_pause`, `swipe`, `file_upload`, `loading_indicators` |

**How the runner uses them (not all like `discover_buttons`):**

- **`button_click`** — special path: `discover_buttons()` → loop `click_selector()`.
- **Link clicks** (`text_link`, etc.) — generic path: `discover_by_selector(spec.selector)` → stored `{selector, text, href}` → `_perform_action(..., "click", ...)`. Same stable-selector idea, different discovery CSS.
- **Hover / fill / form** — same generic discover path, but `_perform_action` runs `hover`, `fill`, `form`, etc. via `action_engine`, not `discover_buttons`.
- **Scroll / page_load** — page-level (`bounded_scroll`, no per-CTA loop).

**For your full `interaction_scope` list:** most keys are covered by catalog + `discover_by_selector` + `_perform_action`. Gaps: some keys are excluded from the active slice (`pinch_zoom`, `pull_to_refresh`, `long_press`), and gesture/video/file paths are weaker than click/hover.

**vs `celery_audit_consumer`:** that file only does nodriver `el.click()` / `mouse_move()` / `send_keys()` — it does **not** use `runtime.py`’s JS-based `click_selector` / `hover_selector` / `restore_url_if_needed`, which is why links/handles behave worse there.

---

**User**

With minimal edits to @backend/core/celery_audit_consumer.py , I want to use the methods of gathering DOM elements as you have mentioned above, from @backend/core/audit/cdp_slice/runtime.py , and use these elements for interactions, per page.

---

**Cursor**

Reviewing both files to draft a minimal integration plan using `cdp_slice/runtime.py` for discovery and interactions.


I have enough context. Creating a minimal integration plan.


---

**User**

Implement the plan as specified, it is attached for your reference. Do NOT edit the plan file itself.

To-do's from the plan have already been created. Do not create them again. Mark them as in_progress as you work, starting with the first one. Don't stop until you have completed all the to-dos.

---

**Cursor**

Implementing CDP runtime discovery: adding the import and replacing the interaction helpers and visit loop.


**COMPLETE** — CDP runtime discovery is wired into the Celery consumer.

**File:** [`backend/core/celery_audit_consumer.py`](backend/core/celery_audit_consumer.py)

**Changes:**
- Import `cdp_runtime`
- `_perform_control()` maps `spec.action` → `hover_selector`, `fill_selector`, `click_selector`, etc.
- Removed `_is_visible`, `pick`, `act`, `_NON_MULTI_ACTIONS`
- After page load: `warm_page_for_catalog(tab)`
- Per scope:
  - `page_load` / `observe` → tracking wait only
  - `scroll` → `bounded_scroll`
  - `scroll_h` → `horizontal_scroll`
  - Others → `discover_buttons` (for `button_click`) or `discover_by_selector`, loop stamped selectors, `_perform_control`, wait, `restore_url_if_needed`

Restart the Celery worker and re-run an audit to validate multi-CTA behavior and no `-32000` crashes.

