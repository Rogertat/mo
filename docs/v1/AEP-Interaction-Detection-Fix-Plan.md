# AEP Interaction Detection — Fix Plan (Phase 3)

> Drafted 2026-07-12. **No code will be changed until this plan is approved.**
> Sources: [Phase-1 inventory](AEP-Interaction-Detection-Inventory.md) (file:line evidence) and the
> [Phase-2 ground-truth call log](aep-interaction-call-log/README.md) (live captures, 2026-07-12).
> Fix work follows the test-until-green loop in [the progress doc](AEP-Interaction-Detection-Progress.md).

## Ground-truth constraints that shape every fix

1. **`web.webinteraction.formStart` never occurs in the wild** — not even on Adobe's Luma demo. Any contract expecting it is asserting fiction; realistic auth/feedback tracking arrives as `linkClicks` on the triggering click.
2. **Automatic click collection fires `linkClicks` with zero deployed rules** (xerabank, 0-rule container). Click detection must not interpret linkClicks presence as "site has click tracking rules".
3. **Navigating clicks send via `fetch(keepalive)`** — body invisible to Playwright and to our sendBeacon hook. Recoverable only via an in-page fetch wrapper read before navigation (proven in `backend/scripts/capture_aep_ground_truth.py`).
4. **No automatic scroll/hover/input collection exists** — those detections are only meaningful against deployed rules (decision D2).

## Systemic fixes

### F1 — `_compare_aep` activity gate accepts only linkClicks (root cause of 10+ BROKEN)
- **Wrong:** `backend/core/contract/comparator.py:752-770` — `has_xdm_activity = bool(link_click_pushes)`; any non-linkClicks contract FAILs `GAP_MISSING_TRACKING` even with a perfectly matching payload.
- **Fix:** activity = any captured XDM interaction push (page-view spellings and `decisioning.proposition*` stay excluded via the existing `aep_event_type_is_interaction`); keep the wrong-event branch so a mismatched eventType still FAILs `GAP_WRONG_EVENT` with the observed list.
- **Files:** `backend/core/contract/comparator.py` (+ its unit tests).
- **Tests:** unit — formStart-payload vs formStart-contract PASSes; scroll-payload vs scroll-contract PASSes; linkClicks behavior byte-identical (regression); no-payload still FAILs missing_tracking.
- **Fixes rows:** all 6 Authentication Interactions, Vertical scroll (with F3), 4 Feedback keys (with F2), Drag and drop assertion, all 6 broken Input keys (with F2).

### F2 — Blueprint contracts misaligned with reality
- **Wrong:** `backend/core/contract/blueprint/catalog.py:79-84` seeds the auth family with formStart (constraint 1 says that's fiction); `catalog.py:64-67` gives passive observe-only feedback keys a click contract while the probe never clicks (`feedback_probe.py:178-186`).
- **Fix:** auth keys → click-shaped contract on the SUBMIT/toggle click (Luma login ground truth: linkClicks); Signup contract keyed to submit, not focus (Luma: focus fires nothing). Feedback observe-only keys (Loading indicators, Progress bars, Success messages, Error messages) → contract asserting any interaction-XDM observed during the feedback moment, not linkClicks specifically; probe action stays passive.
- **Files:** `backend/core/contract/blueprint/catalog.py`, `backend/core/interaction/probes/auth_probe.py` (submit-based action for login), tests `backend/tests/test_tracking_blueprint_registry.py` + new per-key cases.

### F3 — Vertical scroll prescriptive contract (with F1)
- **Wrong:** scroll blueprint expects `web.webinteraction.scroll` but the F1 gate discards scroll pushes before comparison (`comparator.py:752-770`); default `discovery_mode=prescriptive` therefore FAILs correctly-tracking scroll sites (verifier-CORRECTED finding, inventory Scroll section).
- **Fix:** F1 makes scroll pushes count; add a comparator unit test with the exact payload our own scroll heal rule deploys; keep the legacy milestone WARN ladder unchanged.
- **Files:** `backend/core/contract/comparator.py` tests only (code change is F1); validation needs D2.

### F4 — 5 scroll-subtype keys have no tracking capture at all (NOT IMPLEMENTED)
- **Wrong:** `backend/core/interaction/scroll_probes/scroll_subtype_probes.py:50-96` — Horizontal/Infinite/Sticky/Scroll reveal/Parallax PASS on DOM behavior alone; no network evidence consulted.
- **Fix:** wrap each subtype's scroll action in `capture_tracking_during` and verdict through `evaluate_probe_interaction` like every other probe (legacy + prescriptive paths for free); DOM behavior becomes the trigger, tracking evidence becomes the verdict.
- **Files:** `backend/core/interaction/scroll_probes/scroll_subtype_probes.py`, tests `backend/tests/` new file.

### F5 — Navigating-click payload loss (constraint 3)
- **Wrong:** clicks that navigate lose their XDM body: keepalive fetch bodies are `post_data=None` and the in-page sendBeacon store dies with the document. Product blind spot in `beacon_capture.py:297-322` + `cta_engine.py:2481-2519`; probes that click navigating elements without restore compound it (`image_click_probe.py` whole file, `hero_media_probe.py:205-226` lightbox/gallery, `navigation_probe` link subtype).
- **Fix:** (a) add the proven fetch-keepalive wrapper (from `backend/scripts/capture_aep_ground_truth.py`) alongside `SENDBEACON_CAPTURE_HOOK_SCRIPT` in `core/audit/sendbeacon_hook.py` / `core/browser/audit_browser.py`; (b) drain the in-page store synchronously right after the click and BEFORE any navigation settles (framelocator-safe read); (c) add page-restore after navigating candidates in image_click / lightbox / gallery / navigation link probes, mirroring `cta_engine._restore_page_after_cta_click` (`cta_engine.py:2728-2748`).
- **Files:** `backend/core/audit/sendbeacon_hook.py`, `backend/core/browser/audit_browser.py`, `backend/core/interaction/probes/beacon_capture.py`, `image_click_probe.py`, `hero_media_probe.py`, `navigation_probe.py`.
- **Live validation:** Menu navigation + Hero banner interaction on xerabank currently capture a body-less `/collect` — after F5 the linkClicks body must be recovered (call-log files show the exact expected payloads).

### F6 — Card click has no fallback classification rung
- **Wrong:** `cta_engine.py:279-300` — label fallback covers hero/logo/popup only, tag fallback yields button_click/text_link; card_click exists ONLY via discovery classification (`gtm_click_segregation.py:233-240`), so card-scoped audits on unclassified cards emit 'not found on page'.
- **Fix:** add a card rung to `_tag_based_click_key`/label ladder: anchor whose self/ancestor carries card/tile class tokens or `article` tag → card_click (mirror the classifier's own rules); scoped remap in `_aep_cta_subtype_key` gains card_click.
- **Files:** `backend/core/interaction/cta_engine.py`, tests extend the existing subtype-ladder cases.

### F7 — Scroll-into-view runs inside the capture window (false-pass contamination)
- **Wrong:** probe actions call `scroll_control_into_view_if_needed` INSIDE the captured action (`hero_media_probe.py:177`, feedback/gesture same pattern) — a site scroll beacon fired by that scroll lands in the interaction window and can PASS the legacy any-interaction verdict.
- **Fix:** hoist scroll-into-view to a pre-action step outside `capture_tracking_during` for all `_run_selector_subtype`-style probes.
- **Files:** `hero_media_probe.py`, `feedback_probe.py`, `gesture_probe.py`, `popup_overlay_probe.py`, `selection_probe.py` (audit each), shared helper in `probe_common.py`.

### F8 — Subtype-specific assertions for the PARTIAL family
- **Wrong:** legacy verdict counts ANY non-page-view eventType in the window (`beacon_capture.py:258-270`) — no per-subtype signal (inventory PARTIAL rationale on ~20 rows).
- **Fix:** per-key expected-signal table derived from the call log (clicks → linkClicks+value=1; search → siteSearch/eventType~search OR results pageView per Luma truth; selection/popup/media clicks → linkClicks) applied in `evaluate_probe_interaction`'s legacy path as a WARN/PASS discriminator (PASS only on matching signal, WARN on other interaction XDM).
- **Files:** `backend/core/interaction/probes/prescriptive_probe.py`, `beacon_capture.py`, per-probe tests.

### F9 — Gesture input fidelity (lowest priority)
- **Wrong:** swipe/pinch/pull/long-press dispatch `isTrusted=false` TouchEvents (`gesture_probe.py:243-305`) that real widgets ignore; drag already uses real CDP mouse.
- **Fix:** move to CDP `Input.dispatchTouchEvent` sequences; keep drag as the pattern.
- **Files:** `backend/core/interaction/probes/gesture_probe.py`.

## Decisions needed from you before/during Phase 4

- **D1 — Deploy `interactions.html` to the live server?** 45/70 interactions have no element on xerabank's live pages. Deploying the bench (it lives at `C:\Users\roger.a\Desktop\xerabank-Web-App\html\interactions.html`) unlocks live validation for most of them. Without it, those keys validate against absence baselines + unit fixtures only.
- **D2 — Deploy heal rules for tracking-present validation?** The container currently has 0 rules. Scroll/hover/page-view present-case validation needs our heal rules deployed on xerabank (then rolled back). Requires your go per live-deploy rules.
- **D3 — Is F9 (gesture fidelity) in scope for this pass,** or defer past the 2026-07-14 deadline?

## Priority order

| P | Work | Unblocks |
|---|---|---|
| P1 | F1 + F2 + F3 (comparator + contracts) | 17 BROKEN rows incl. all Authentication, 4 Feedback, 6 Input, Vertical scroll |
| P2 | F5 (keepalive recovery + restores) | correctness of every navigating click; Menu navigation, Hero banner, Image click, Lightbox, Gallery |
| P3 | F6 (card fallback) + F4 (scroll subtypes) | Card click; 5 NOT IMPLEMENTED scroll keys |
| P4 | F7 (window contamination) | false-pass risk across 5 probe families |
| P5 | F8 (subtype assertions) | upgrades ~20 PARTIAL rows |
| P6 | F9 (gestures, if D3 = yes) | 5 Gesture rows |

## Test & validation harness (applies to every fix)

1. **Unit tests** — per interaction, named with the exact UI label in the test docstring, in `backend/tests/test_aep_detection_fixes_<area>.py`; existing suites that must stay green: `test_tracking_blueprint_registry.py`, comparator/contract tests, probe tests, `test_aep_*`.
2. **Live checks** — `backend/scripts/capture_aep_ground_truth.py` gains an `--assert` mode: run the real audit-detection path against the live site and compare the per-key verdict to the call-log expectation; artifacts saved to `logs/aep-interaction-tests/<date>/<category>/<sub-interaction>/`.
3. **Loop rule** — implement → unit green → live green → record in the progress doc; 3 failed fix loops ⇒ BLOCKED + flagged, move on.

## Per-interaction worklist

### Page Lifecycle Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Page Load | ✅ WORKING | — | regression guard only; Luma pageView capture is the reference | [page_load.md](aep-interaction-call-log/01-page-lifecycle-interactions/page_load.md) |

### Click Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Button click | ✅ WORKING | F5 hardening | xerabank: linkClicks name='Open an Account' captured | [button_click.md](aep-interaction-call-log/02-click-interactions/button_click.md) |
| Text link click | ✅ WORKING | F5 hardening | xerabank + Luma captures | [text_link.md](aep-interaction-call-log/02-click-interactions/text_link.md) |
| Logo/Home click | ✅ WORKING | F5 hardening | xerabank capture | [logo_home.md](aep-interaction-call-log/02-click-interactions/logo_home.md) |
| Click to phone | ✅ WORKING | — | xerabank: tel: linkClicks captured | [click_phone.md](aep-interaction-call-log/02-click-interactions/click_phone.md) |
| Click to WhatsApp | ✅ WORKING | F5 hardening | xerabank: exit-link linkClicks captured | [click_whatsapp.md](aep-interaction-call-log/02-click-interactions/click_whatsapp.md) |
| Click to top | ✅ WORKING | — | xerabank: 0 calls (href-less button — correct absence) | [click_to_top.md](aep-interaction-call-log/02-click-interactions/click_to_top.md) |
| Card click | 🟡 PARTIAL | F6 | xerabank: card anchor linkClicks captured | [card_click.md](aep-interaction-call-log/02-click-interactions/card_click.md) |
| Image click | 🟡 PARTIAL | F5 | xerabank: image-anchor linkClicks captured | [image_click.md](aep-interaction-call-log/02-click-interactions/image_click.md) |

### Hover Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Hover highlight | ✅ WORKING | — | absence baseline both sites (no hover tracking anywhere); D2 for present-case | [hover.md](aep-interaction-call-log/03-hover-interactions/hover.md) |
| Hover animation | 🟡 PARTIAL | F8 | absence baseline; D1/D2 for element + present-case | [hover_animation.md](aep-interaction-call-log/03-hover-interactions/hover_animation.md) |
| Hover tooltip | 🟡 PARTIAL | F8 | absence baseline; D1/D2 | [hover_tooltip.md](aep-interaction-call-log/03-hover-interactions/hover_tooltip.md) |
| Hover dropdown | 🟡 PARTIAL | F8 | xerabank: hover on nav-dropdown-toggle → 0 calls (absence baseline) | [hover_dropdown.md](aep-interaction-call-log/03-hover-interactions/hover_dropdown.md) |
| Hover zoom | 🟡 PARTIAL | F8 | absence baseline; D1/D2 | [hover_zoom.md](aep-interaction-call-log/03-hover-interactions/hover_zoom.md) |

### Scroll Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Vertical scroll | ❌ BROKEN | F1+F3 | xerabank: 0 calls with 0 rules (absence); present-case needs D2 scroll rule | [scroll.md](aep-interaction-call-log/04-scroll-interactions/scroll.md) |
| Horizontal scroll | ⬜ NOT IMPLEMENTED | F4 | carousel scrolled on xerabank → 0 calls (absence); D1 for richer element | [horizontal_scroll.md](aep-interaction-call-log/04-scroll-interactions/horizontal_scroll.md) |
| Infinite scroll | ⬜ NOT IMPLEMENTED | F4 | no element live (D1) | [infinite_scroll.md](aep-interaction-call-log/04-scroll-interactions/infinite_scroll.md) |
| Sticky scroll | ⬜ NOT IMPLEMENTED | F4 | no element live (D1) | [sticky_scroll.md](aep-interaction-call-log/04-scroll-interactions/sticky_scroll.md) |
| Scroll reveal animation | ⬜ NOT IMPLEMENTED | F4 | no element live (D1) | [scroll_reveal_animation.md](aep-interaction-call-log/04-scroll-interactions/scroll_reveal_animation.md) |
| Parallax scroll | ⬜ NOT IMPLEMENTED | F4 | no element live (D1) | [parallax_scroll.md](aep-interaction-call-log/04-scroll-interactions/parallax_scroll.md) |

### Input Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Text input | ❌ BROKEN | F1+F2 | xerabank: typing fires nothing (absence baseline) | [text_input.md](aep-interaction-call-log/05-input-interactions/text_input.md) |
| Search input | 🟡 PARTIAL | F8 | Luma: search Enter → results pageView captured (NOT a search eventType) | [search.md](aep-interaction-call-log/05-input-interactions/search.md) |
| Form | ✅ WORKING | F5 hardening | xerabank: submit → linkClicks captured; Luma newsletter captured | [form.md](aep-interaction-call-log/05-input-interactions/form.md) |
| Checkbox selection | ❌ BROKEN | F1+F2 | no element live (D1) | [checkbox_selection.md](aep-interaction-call-log/05-input-interactions/checkbox_selection.md) |
| Radio button selection | ❌ BROKEN | F1+F2 | no element live (D1) | [radio_button_selection.md](aep-interaction-call-log/05-input-interactions/radio_button_selection.md) |
| Date picker | ❌ BROKEN | F1+F2 | no element live (D1) | [date_picker.md](aep-interaction-call-log/05-input-interactions/date_picker.md) |
| File upload | ❌ BROKEN | F1+F2 | no element live (D1) | [file_upload.md](aep-interaction-call-log/05-input-interactions/file_upload.md) |
| OTP input | ❌ BROKEN | F1+F2 | no element live (D1) | [otp_input.md](aep-interaction-call-log/05-input-interactions/otp_input.md) |

### Selection Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Dropdown menus | ✅ WORKING | — | xerabank: select#subject option pick → 0 calls (absence baseline) | [dropdown.md](aep-interaction-call-log/06-selection-interactions/dropdown.md) |
| Multi-select dropdown | 🟡 PARTIAL | F8 | no element live (D1) | [multi_select_dropdown.md](aep-interaction-call-log/06-selection-interactions/multi_select_dropdown.md) |
| Tabs | 🟡 PARTIAL | F8 | Luma: auth-tab click → linkClicks captured | [tabs.md](aep-interaction-call-log/06-selection-interactions/tabs.md) |
| Filters | ✅ WORKING | — | no element live (D1) | [filters.md](aep-interaction-call-log/06-selection-interactions/filters.md) |
| Sort selection | 🟡 PARTIAL | F8 | no element live (D1) | [sort_selection.md](aep-interaction-call-log/06-selection-interactions/sort_selection.md) |
| Category selection | 🟡 PARTIAL | F8 | no element live (D1) | [category_selection.md](aep-interaction-call-log/06-selection-interactions/category_selection.md) |
| Location selection | 🟡 PARTIAL | F8 | xerabank: branch-search submit → linkClicks captured | [location.md](aep-interaction-call-log/06-selection-interactions/location.md) |

### Popup & Overlay Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Pop up interaction | 🟡 PARTIAL | F7+F8 | no element live (D1) | [popup.md](aep-interaction-call-log/07-popup-overlay-interactions/popup.md) |
| Modal interaction | 🟡 PARTIAL | F8 | no element live (D1) | [modal_interaction.md](aep-interaction-call-log/07-popup-overlay-interactions/modal_interaction.md) |
| Alert popup | 🟡 PARTIAL | F8 | no element live (D1) | [alert_popup.md](aep-interaction-call-log/07-popup-overlay-interactions/alert_popup.md) |
| Tooltip | 🟡 PARTIAL | F8 | no element live (D1) | [tooltip.md](aep-interaction-call-log/07-popup-overlay-interactions/tooltip.md) |
| Side drawer | 🟡 PARTIAL | F8 | no element live (D1) | [side_drawer.md](aep-interaction-call-log/07-popup-overlay-interactions/side_drawer.md) |
| Full-screen overlay | 🟡 PARTIAL | F8 | xerabank: search-overlay open → 0 calls (absence baseline) | [fullscreen_overlay.md](aep-interaction-call-log/07-popup-overlay-interactions/fullscreen_overlay.md) |

### Navigation Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Menu navigation | 🟡 PARTIAL | F5 | xerabank: nav click body lost to navigation — exactly the F5 case | [menu_navigation.md](aep-interaction-call-log/08-navigation-interactions/menu_navigation.md) |
| Hamburger menu | ✅ WORKING | — | xerabank mobile viewport: toggle → 0 calls (absence baseline) | [hamburger_menu.md](aep-interaction-call-log/08-navigation-interactions/hamburger_menu.md) |
| Breadcrumb navigation | 🟡 PARTIAL | F5+F8 | no element live (D1) | [breadcrumb_navigation.md](aep-interaction-call-log/08-navigation-interactions/breadcrumb_navigation.md) |
| Pagination | 🟡 PARTIAL | F5+F8 | no element live (D1) | [pagination.md](aep-interaction-call-log/08-navigation-interactions/pagination.md) |
| Sidebar navigation | 🟡 PARTIAL | F5+F8 | no element live (D1) | [sidebar_navigation.md](aep-interaction-call-log/08-navigation-interactions/sidebar_navigation.md) |
| Anchor link navigation | ✅ WORKING | — | no element live (D1) | [anchor_link_navigation.md](aep-interaction-call-log/08-navigation-interactions/anchor_link_navigation.md) |

### Gesture Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Swipe | 🟡 PARTIAL | F9 | no element live (D1) | [swipe.md](aep-interaction-call-log/09-gesture-interactions/swipe.md) |
| Drag and drop | 🟡 PARTIAL | F1 (contract) + F9 | no element live (D1) | [drag_and_drop.md](aep-interaction-call-log/09-gesture-interactions/drag_and_drop.md) |
| Pinch zoom | 🟡 PARTIAL | F9 | no element live (D1) | [pinch_zoom.md](aep-interaction-call-log/09-gesture-interactions/pinch_zoom.md) |
| Pull to refresh | 🟡 PARTIAL | F9 | no element live (D1) | [pull_to_refresh.md](aep-interaction-call-log/09-gesture-interactions/pull_to_refresh.md) |
| Long press | 🟡 PARTIAL | F9 | no element live (D1) | [long_press.md](aep-interaction-call-log/09-gesture-interactions/long_press.md) |

### Media Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Hero banner interaction | ✅ WORKING | F5 hardening | xerabank: hero click body lost to navigation (F5 case) | [hero_banner.md](aep-interaction-call-log/10-media-interactions/hero_banner.md) |
| Carousel/slider | 🟡 PARTIAL | F7+F8 | no next-control live (D1); Luma home none either | [carousel_slider.md](aep-interaction-call-log/10-media-interactions/carousel_slider.md) |
| Video play/pause | 🟡 PARTIAL | F8 | no element live (D1); Luma home iframe absent on capture day | [video_play_pause.md](aep-interaction-call-log/10-media-interactions/video_play_pause.md) |
| Image zoom | 🟡 PARTIAL | F7+F8 | no element live (D1) | [image_zoom.md](aep-interaction-call-log/10-media-interactions/image_zoom.md) |
| Lightbox interaction | 🟡 PARTIAL | F5+F7 | no element live (D1) | [lightbox_interaction.md](aep-interaction-call-log/10-media-interactions/lightbox_interaction.md) |
| Gallery interaction | 🟡 PARTIAL | F5+F7 | no element live (D1) | [gallery_interaction.md](aep-interaction-call-log/10-media-interactions/gallery_interaction.md) |

### Feedback Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Loading indicators | ❌ BROKEN | F1+F2 | no element live (D1) | [loading_indicators.md](aep-interaction-call-log/11-feedback-interactions/loading_indicators.md) |
| Progress bars | ❌ BROKEN | F1+F2 | no element live (D1) | [progress_bars.md](aep-interaction-call-log/11-feedback-interactions/progress_bars.md) |
| Success messages | ❌ BROKEN | F1+F2 | xerabank: valid contact submit → linkClicks captured | [success_messages.md](aep-interaction-call-log/11-feedback-interactions/success_messages.md) |
| Error messages | ❌ BROKEN | F1+F2 | xerabank: empty submit → linkClicks captured (submit button click) | [error_messages.md](aep-interaction-call-log/11-feedback-interactions/error_messages.md) |
| Toast notifications | 🟡 PARTIAL | F8 | xerabank: newsletter submit → linkClicks captured | [toast_notifications.md](aep-interaction-call-log/11-feedback-interactions/toast_notifications.md) |
| Confirmation dialogs | 🟡 PARTIAL | F8 | no element live (D1) | [confirmation_dialogs.md](aep-interaction-call-log/11-feedback-interactions/confirmation_dialogs.md) |

### Authentication Interactions

| Sub-interaction | Phase-1 | Fixes | What proves it (live) | Call log |
|---|---|---|---|---|
| Login | ❌ BROKEN | F1+F2 | Luma: login submit → linkClicks captured (call-log login.md) | [login.md](aep-interaction-call-log/12-authentication-interactions/login.md) |
| Signup | ❌ BROKEN | F1+F2 | Luma: focus+type fires NOTHING — contract must be submit-based | [signup.md](aep-interaction-call-log/12-authentication-interactions/signup.md) |
| Password toggle | ❌ BROKEN | F1+F2 | absent on both sites (D1) | [password_toggle.md](aep-interaction-call-log/12-authentication-interactions/password_toggle.md) |
| OTP verification | ❌ BROKEN | F1+F2 | absent on both sites (D1) | [otp_verification.md](aep-interaction-call-log/12-authentication-interactions/otp_verification.md) |
| Forgot password | ❌ BROKEN | F1+F2 | absent on both sites (D1) | [forgot_password.md](aep-interaction-call-log/12-authentication-interactions/forgot_password.md) |
| Social login | ❌ BROKEN | F1+F2 | absent on both sites (D1) | [social_login.md](aep-interaction-call-log/12-authentication-interactions/social_login.md) |
