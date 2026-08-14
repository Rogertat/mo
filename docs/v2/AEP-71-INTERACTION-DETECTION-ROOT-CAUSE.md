# AEP / Launch / GTM — All-Interaction Detection Root Cause and Fix List

**Date:** 2026-08-13  
**Pipeline:** `/run_audit` → `celery_audit_consumer.visit_page` (same loop for every catalog key)  
**Catalog:** `backend/core/audit/cdp_slice/aep_catalog.py` + `audit_interaction_registry.json`  
**Scope:** Every interaction type (page load included as **one** key, not the only key)

This document explains why the audit **misses beacons that are visible in a manual Network tab** across the full interaction set, what differs by family, and what to fix so all keys are scored correctly.

---

## 1. How every interaction is scored

There is **one** visit loop. GTM, Launch, and AEP share it. Each catalog key does:

```
navigate (once)
  → for each key in scope (page_load first, then the rest):
       snapshot bucket length
       act(selector)          # click / hover / fill / scroll / observe / …
       wait for preferred kind in bucket[since:]
       PASS if a matching tracking URL exists, else FAIL
```

Preferred kind (`_prefer_kind_for_key`):

| Condition | Kind required for PASS |
|---|---|
| `page_load` | `page_view` |
| key/action contains `scroll` | `scroll` |
| action `observe` (feedback) | **any** platform tracking URL |
| everything else (click, nav, hover, form, fill, gesture, video, …) | **`click`** |

A destination **page view after navigation does not PASS** a click/nav/form key. That is intentional (dark data), but it only works if the real interaction XDM was captured.

`/run_audit` active slice drops three gesture keys (`pinch_zoom`, `pull_to_refresh`, `long_press`). Registry/catalog still define **70 keys** (product docs often say 71). Fixes below apply to **all of them**.

---

## 2. Root cause (shared by all keys)

The consumer does not fail because “the site has no tags.” It fails because **evidence is captured or classified wrong** before PASS/FAIL.

### R1 — CMP / other page gates (all platforms, all keys)

`visit_page` never calls `apply_consent()`, never waits for `alloy` / `_satellite` / `dataLayer`, never detects a bot/WAF page.

Until cookies are accepted (or a later catalog click hits Accept by accident), **no key** can see a real beacon. Page load is first, so it always takes this miss; later keys only recover if something dismissed the banner.

Same class of gate: geo/country interstitial, login wall, Cloudflare/Akamai challenge, consent in iframe/shadow DOM.

### R2 — AEP kind lives in the POST body, not the URL (AEP only, all keys)

```
GTM:    /g/collect?...&en=page_view|click|scroll     ← kind in URL
Launch: /b/ss/...?pe= | pe=lnk_* | pageName=         ← kind in URL
AEP:    /ee/.../interact|collect?configId=           ← kind ONLY in XDM JSON
```

Chrome often omits Blob/`fetch` POST bodies from CDP. Then:

- Empty AEP `eventType` → kind **`identity`** (`is_aep_identity_or_consent_beacon`)
- Page load fallback accepts `page_view`/`other`, **not** `identity`
- Click/scroll have **no fallback** — empty body never PASSes

`FETCH_HOOK` only stores `typeof body === "string"`. Alloy page views and many `sendEvent` interactions use Blob/`Request`. `sendBeacon` clicks are recovered; `fetch` interactions are not.

**This is why AEP breaks and GTM/Launch often do not** — for every key, not only page load. GTM/Launch can classify from the URL with an empty body. AEP cannot.

### R3 — Click matcher is too greedy (AEP only, harms many keys)

`is_click_beacon` is true if the body contains `linkClicks` **or** `eventType` contains `webinteraction`. Kind order is identity → **click** → scroll → page_view.

Effects on the full catalog:

- A page-view XDM that also mentions `webInteraction` is scored as **click** (page_load never late-binds).
- A scroll XDM (`web.webinteraction.scroll`) is scored as **click**, so **all six scroll keys FAIL** even when a scroll beacon fired.
- Hover/form/media may PASS on a leftover click beacon, or FAIL when the real event is not `linkClicks`.

Launch (`pe=lnk_*`) and GTM (`en=…click`) do not have this substring bug.

### R4 — Per-key wait is too short (all platforms, all keys except page_load’s longer window)

Clicks/hover/fill/scroll/observe: wait **0.7s**, give up at **0.35s** if the preferred kind is not seen. The CDP slice waits the full window if *any* platform traffic appears.

Alloy (and often GTM/Launch after CMP) is slower than 0.35s. **Every key after page_load** can miss a real beacon that shows up in DevTools.

### R5 — Act often does nothing, then the key is still scored FAIL

`act()` no-ops when the selector is missing, not visible, or the action is `observe` / `page_load`. The consumer still waits and FAILs.

That mixes two different outcomes in one FAIL:

| Real situation | Should be |
|---|---|
| Control not on this page | SKIP / INFO (not Dark Data) |
| Control present, tag did not fire | FAIL (Dark Data) |
| Control present, tag fired, we dropped the body / wrong kind | FAIL (false) — **this is the detection bug** |

Citibank AEP: 4 PASS / 60 FAIL. Many FAILs are “no element” or “no rule.” The detection bug is the subset where Network showed an Edge call and the row still said `kinds=none` or the wrong kind.

### R6 — Navigating clicks destroy the evidence window

Menu, logo, text_link, pagination, breadcrumbs, cards, images, hero: `el.click()` leaves the page. Alloy sends via `fetch(keepalive)` or `sendBeacon`. The in-page hook store dies with the document unless drained **before** navigation. Destination page view is correctly rejected as click evidence — so the key FAILs unless the click XDM was already merged.

### R7 — One physical click is reused as many keys (discover-once is missing on `/run_audit`)

Durable CDP slice maps one control → many keys and clicks once. The consumer clicks **each key’s selector independently**. The first broad `button_click` may consume CMP/Alloy; later keys click something else or nothing. Duplicate or stolen beacons. No restore after navigation.

---

## 3. Impact by interaction family

Same root causes; different preferred kind and typical Alloy transport.

### Page lifecycle (1)

| Key | Prefer | Typical miss |
|---|---|---|
| `page_load` | `page_view` | CMP + fetch Blob body + empty → identity; late-bind needs kind `page_view` |

### Click (8)

`button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `click_to_top`, `card_click`, `image_click`

Prefer **`click`**. Miss when: empty `/interact` body; navigating `fetch(keepalive)`; tel/mailto skipped; `a.cmp-button` is an **AEM component**, not a cookie CMP.

### Navigation (6)

`menu_navigation`, `hamburger_menu`, `breadcrumb_navigation`, `pagination`, `sidebar_navigation`, `anchor_link_navigation`

Prefer **`click`**. Worst R6 (full navigation). `hamburger_menu` can PASS without navigation (in-page toggle) — seen on Citibank.

### Hover (5)

`hover`, `hover_tooltip`, `hover_dropdown`, `hover_animation`, `hover_zoom`

Prefer **`click`** even though the action is `hover`. Sites almost never send `linkClicks` on mouse-move. Durable path treats hover as unconstrained interaction XDM. Consumer will FAIL a real hover event that is not classified as click.

### Scroll (6)

`scroll`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll`

Prefer **`scroll`**. AEP `web.webinteraction.scroll` is classified as **click** (R3) → systematic FAIL. Consumer `act()` only `scroll_down()`; subtypes (sticky, parallax, reveal) are not distinct probes.

### Input (8)

`form`, `search`, `text_input`, `checkbox_selection`, `radio_button_selection`, `date_picker`, `file_upload`, `otp_input`

Prefer **`click`** (including `fill` / `form` / `file`). `send_keys("test")` often fires nothing; real tags fire on submit/change. Checkbox/radio clicks can work if sendBeacon body is recovered.

### Selection (7)

`dropdown`, `multi_select_dropdown`, `tabs`, `filters`, `sort_selection`, `category_selection`, `location`

Prefer **`click`**. Same as click family. Dropdown PASSed on Citibank when Alloy sent interaction XDM after the first CTA.

### Popup / overlay (6)

`popup`, `modal_interaction`, `alert_popup`, `tooltip`, `side_drawer`, `fullscreen_overlay`

Prefer **`click`** except `tooltip` (hover action, still prefer click). Overlay may be the CMP; dismissing it as `popup` steals the first Edge call from page_load.

### Media (6)

`hero_banner`, `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction`

Prefer **`click`**. `video` action is not implemented in consumer `act()` (falls through to `el.click()`). Hero/gallery often navigate (R6).

### Feedback (6)

`loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs`

`observe` → prefer **`any`**. No user action, so they only PASS if a platform hit lands in a 0.35s idle window (usually leftover traffic). `confirmation_dialogs` is a click.

### Authentication (6)

`login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login`

Prefer **`click`**. `form` action only `send_keys` on the first field — does not submit. Social/login often navigate off-origin (R6).

### Gesture (5)

`swipe`, `drag_and_drop`, `pinch_zoom`, `pull_to_refresh`, `long_press`

Prefer **`click`**. Consumer `act()` has **no gesture implementation** (unknown action → `el.click()`). Last three keys are excluded from the active slice entirely.

---

## 4. Full key list (catalog)

Prefer = what `/run_audit` requires. Action = catalog `AepInteractionSpec.action`.

| # | Key | Category | Action | Prefer | Main detection gaps |
|---|---|---|---|---|---|
| 1 | `page_load` | Page Lifecycle | `page_load` | page_view | R1, R2, R3, late-bind |
| 2 | `button_click` | Click | `click` | click | R1, R2, R4, R7 |
| 3 | `text_link` | Click | `click` | click | R2, R4, R6 |
| 4 | `logo_home` | Click | `click` | click | R2, R4, R6 |
| 5 | `click_phone` | Click | `click` | click | R4; tel: often skipped / no tag |
| 6 | `click_whatsapp` | Click | `click` | click | R4; external URL |
| 7 | `click_to_top` | Click | `click_to_top` | click | R2, R4 |
| 8 | `card_click` | Click | `click` | click | R2, R4, R6 |
| 9 | `image_click` | Click | `click` | click | R2, R4, R6 |
| 10 | `hero_banner` | Media | `click` | click | R2, R4, R6 |
| 11 | `carousel_slider` | Media | `click` | click | R2, R4 |
| 12 | `video_play_pause` | Media | `video` | click | `act()` not a real play; R4 |
| 13 | `image_zoom` | Media | `click` | click | R2, R4 |
| 14 | `lightbox_interaction` | Media | `click` | click | R2, R4, R6 |
| 15 | `gallery_interaction` | Media | `click` | click | R2, R4, R6 |
| 16 | `hover` | Hover | `hover` | click | Prefer click on hover XDM; R4 |
| 17 | `hover_tooltip` | Hover | `hover` | click | same |
| 18 | `hover_dropdown` | Hover | `hover` | click | same |
| 19 | `hover_animation` | Hover | `hover` | click | same |
| 20 | `hover_zoom` | Hover | `hover` | click | same |
| 21 | `scroll` | Scroll | `scroll` | scroll | R3 (scroll→click), R4 |
| 22 | `horizontal_scroll` | Scroll | `scroll_h` | scroll | R3, R4; weak `act()` |
| 23 | `infinite_scroll` | Scroll | `scroll` | scroll | R3, R4 |
| 24 | `sticky_scroll` | Scroll | `scroll` | scroll | R3, R4; not a distinct probe |
| 25 | `scroll_reveal_animation` | Scroll | `scroll` | scroll | R3, R4 |
| 26 | `parallax_scroll` | Scroll | `scroll` | scroll | R3, R4 |
| 27 | `form` | Input | `form` | click | fill≠submit; R2, R4 |
| 28 | `search` | Input | `fill_submit` | click | same; results page_view ≠ click |
| 29 | `text_input` | Input | `fill` | click | fill often no beacon |
| 30 | `checkbox_selection` | Input | `click` | click | R2, R4 |
| 31 | `radio_button_selection` | Input | `click` | click | R2, R4 |
| 32 | `date_picker` | Input | `fill` | click | fill often no beacon |
| 33 | `file_upload` | Input | `file` | click | `act()` not a real upload |
| 34 | `otp_input` | Input | `fill` | click | fill often no beacon |
| 35 | `dropdown` | Selection | `click` | click | R2, R4 |
| 36 | `multi_select_dropdown` | Selection | `click` | click | R2, R4 |
| 37 | `tabs` | Selection | `click` | click | R2, R4 |
| 38 | `filters` | Selection | `click` | click | R2, R4 |
| 39 | `sort_selection` | Selection | `click` | click | R2, R4 |
| 40 | `category_selection` | Selection | `click` | click | R2, R4 |
| 41 | `location` | Selection | `click` | click | R2, R4 |
| 42 | `popup` | Popup | `click` | click | R1 steal, R2, R4 |
| 43 | `modal_interaction` | Popup | `click` | click | R2, R4 |
| 44 | `alert_popup` | Popup | `click` | click | R2, R4 |
| 45 | `tooltip` | Popup | `hover` | click | hover vs click kind |
| 46 | `side_drawer` | Popup | `click` | click | R2, R4 |
| 47 | `fullscreen_overlay` | Popup | `click` | click | R1 steal, R2, R4 |
| 48 | `menu_navigation` | Navigation | `click_nav` | click | R6, R2, R4 |
| 49 | `hamburger_menu` | Navigation | `click` | click | R2, R4 |
| 50 | `breadcrumb_navigation` | Navigation | `click_nav` | click | R6, R2, R4 |
| 51 | `pagination` | Navigation | `click_nav` | click | R6, R2, R4 |
| 52 | `sidebar_navigation` | Navigation | `click_nav` | click | R6, R2, R4 |
| 53 | `anchor_link_navigation` | Navigation | `click` | click | R2, R4 |
| 54 | `loading_indicators` | Feedback | `observe` | any | no action; 0.35s idle |
| 55 | `progress_bars` | Feedback | `observe` | any | same |
| 56 | `success_messages` | Feedback | `observe` | any | same |
| 57 | `error_messages` | Feedback | `observe` | any | same |
| 58 | `toast_notifications` | Feedback | `observe` | any | same |
| 59 | `confirmation_dialogs` | Feedback | `click` | click | R2, R4 |
| 60 | `login` | Auth | `form` | click | fill≠submit; R6 |
| 61 | `signup` | Auth | `form` | click | fill≠submit |
| 62 | `password_toggle` | Auth | `click` | click | R2, R4 |
| 63 | `otp_verification` | Auth | `fill` | click | fill often no beacon |
| 64 | `forgot_password` | Auth | `click` | click | R2, R4, R6 |
| 65 | `social_login` | Auth | `click` | click | R6 off-origin |
| 66 | `swipe` | Gesture | `gesture_swipe` | click | `act()` not a swipe |
| 67 | `drag_and_drop` | Gesture | `gesture_drag` | click | `act()` not a drag |
| 68 | `pinch_zoom` | Gesture | `gesture_pinch` | click | excluded from active slice |
| 69 | `pull_to_refresh` | Gesture | `gesture_pull` | click | excluded from active slice |
| 70 | `long_press` | Gesture | `gesture_longpress` | click | excluded from active slice |

If the product registry is labeled “71,” it is this catalog plus historical naming; there is no second pipeline.

---

## 5. What needs to be fixed

Fixes are for **all keys**, not page load only. Align `/run_audit` with the durable CDP slice where it already does the right thing.

### P0 — Capture and gates (unblocks every AEP key)

1. **`apply_consent()` once after navigate, before any catalog key.** Optional reload if Alloy/Launch loads only after Accept. Do not use `button_click` / `popup` as the Accept click.  
   **Keys:** all 70, all three platforms.

2. **Wait for tag library** (`wait_for_page_readiness`: `alloy` / `_satellite` / `dataLayer`) before page_load and before the click loop.

3. **Recover `fetch` Blob / `Request` / keepalive bodies** in `FETCH_HOOK` (same as sendBeacon `.text()`). Drain hooks **immediately after every `act()`**, including before navigation settles.  
   **Keys:** page_load + every `sendEvent` / navigating click / form submit.

4. **`Network.getRequestPostData`** when CDP `post_data` is empty (reuse `CdpNetworkCollector`).  
   **Keys:** all AEP keys.

5. **Empty AEP Edge URL is not identity for scoring.** Leave empty-body `/ee/.../interact|collect` as `other` until a body is merged. Page load may use `other` as last-resort presence; **click/scroll must still require a real kind** (no URL-only click PASS).

6. **If any platform traffic appears, wait the full beacon window** (drop the 0.35s dead-probe exit when Edge/GA/`/b/ss/` already fired).  
   **Keys:** all except a true dead selector.

### P1 — Classifier (correct kind for every family)

7. **AEP kind order:** real identity/consent `eventType` → **page_view** → **scroll** → **click** → other.  
   Require `linkClicks.value >= 1` or `eventType` ~ `linkClicks` for click; `web.webinteraction.scroll` for scroll. Do not match a mixin field named `linkClicks` with value 0.

8. **Prefer kind must match the action family:**
   - hover keys → accept interaction XDM, not only `click`
   - observe keys → keep `any`, but window must be after a real trigger (or SKIP if no control)
   - form/search → accept submit/search XDM **or** click on submit, not destination page view alone
   - video → media/interaction XDM, not only `linkClicks`

9. **Late-bind is not page_load-only.** After the loop (and after hook drain), re-score any FAIL whose window contains the right kind that arrived late. Do not assign one beacon to two keys.

### P2 — Act, navigation, SKIP vs FAIL (catalog correctness)

10. **SKIP/INFO when `pick()` finds no visible control.** FAIL only when the control was exercised and no matching beacon arrived.

11. **Drain beacons, then restore URL** after `click_nav` / navigating click (durable slice already restores).

12. **Discover-once / execute-once** (or at least: one CMP dismiss, then unique controls). Stop 67 independent CSS clicks.

13. **Implement or skip honestly:**
    - `video` → play/pause or SKIP
    - `file` → SKIP if no real upload
    - `gesture_*` → CDP gestures or SKIP (do not `el.click()`)
    - `fill_submit` → fill **and** submit
    - `form` / `login` / `signup` → submit the form, do not only type in the first field

14. **Bot/WAF/CAPTCHA detect** (`block_detection`) before scoring any key.

15. **Log every platform hit in the key window** (URL, kind, body length), including identity/other. `tracking: NONE` with `/ee/` on the wire is how this bug stayed hidden.

### P3 — Tests (must cover families, not only page_load)

16. Empty-body AEP `/interact` + hook-filled `pageViews` → `page_load` PASS; that hit does **not** PASS `button_click`.  
17. `web.webinteraction.scroll` XDM → `scroll` PASS, `button_click` FAIL.  
18. `linkClicks` sendBeacon after click → `button_click` PASS.  
19. Navigating `fetch(keepalive)` Blob click → menu/logo PASS after restore.  
20. Hover XDM (non-linkClicks interaction) → hover keys PASS.  
21. No matching selector → SKIP, not FAIL.  
22. GTM `en=` and Launch `pe=` / `pageName` still classify with empty POST body (no AEP-only regression).

---

## 6. Files to change

| File | Why |
|---|---|
| `backend/core/celery_audit_consumer.py` | Consent, readiness, waits, drain-before-nav, SKIP vs FAIL, late-bind, logging |
| `backend/core/audit/sendbeacon_hook.py` | Fetch Blob / Request / keepalive for **all** AEP events |
| `backend/core/audit/cdp_slice/beacon.py` | Kind order, empty-body identity, tight click/scroll |
| `backend/core/browser/cdp_network_collector.py` | Reuse POST-body recovery |
| `backend/core/audit/cdp_slice/aep_catalog.py` | Action/prefer alignment if hover/form/video stay wrong |
| `backend/tests/test_celery_audit_consumer_crawl_logging.py` | Family cases 16–22 |

---

## 7. Done when

On an AEP site with CMP (e.g. citibank.com.sg) **and** on GTM/Launch sites:

- A beacon that is visible in DevTools for an exercised control is credited to **that** key with the **correct kind**.
- Keys with no control on the page are SKIP, not FAIL.
- Page view, click, and scroll are not interchangeable.
- One Edge/collect/`/b/ss/` hit is not used as PASS evidence for unrelated keys.
- Crawl logs show URL + kind + body length for every window, including misses.
