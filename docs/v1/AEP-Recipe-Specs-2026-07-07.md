# AEP Web SDK — Heal-Recipe Specs for the Un-Recipe'd Interaction Families

**Compiled:** 2026-07-07 (overnight run). **Method:** 8 parallel research agents, each grounding
proposals in Adobe's official XDM / Web SDK docs (experienceleague.adobe.com) and the
`adobe/xdm` schema repo. **Scope:** the interaction families the audit can *detect* but for which
no `AEP_HEAL_RECIPES` entry exists today (see `backend/services/aep_heal_plan.py`).

**This is a DESIGN document for team review, not shipped code.** Nothing here was deployed.
Every recipe that touches auth / error text / file uploads is flagged **security-review-gated**.

---

## How to read this

Existing shipped recipes (for reference): link/button clicks (`web.webinteraction.linkClicks`),
page view (`web.webpagedetails.pageViews`), all five form phases, internal search, scroll depth,
dropdown, hover, location. Trigger delegates available in Adobe Launch **Core**: click (with
`elementSelector`), submit, change, focus, library-loaded, enters-viewport, key-press, the native
**media** delegates (play/pause/ended/time-played), hover, element-exists, and custom-code
events/conditions.

**Grounding fact that recurs everywhere:** XDM `eventType` is an **extensible enum** — custom
strings are explicitly allowed — but the only *standard* web values are
`web.webinteraction.linkClicks`, `web.webpagedetails.pageViews`, and `web.formFilledOut`.
`web.webInteraction.type` is a **closed** enum: `download | exit | other`. So most proposals below
reuse `linkClicks` + `type:"other"` + a `name` naming convention, exactly like our shipped
click/dropdown recipes.

---

## Decision matrix (the TL;DR for the team)

| Family | Build a recipe? | Proposed eventType | Trigger | Headline risk |
|---|---|---|---|---|
| **Input** |
| Text input | Probably not | `web.webinteraction.fieldChange` (custom) | change | PII — never read `.value` |
| Checkbox selection | **Yes** | `web.webinteraction.fieldChange` | change | consent checkboxes belong to the CMP |
| Radio selection | **Yes** | `web.webinteraction.fieldChange` | change | capture `value` token, not label |
| Date picker | On request | `web.webinteraction.fieldChange` | change (+ custom-code for JS widgets) | raw date = DOB PII |
| File upload | **Yes** | `web.webinteraction.fileUpload` (custom) | change | never capture file name/path |
| OTP input | On request | `web.formFilledOut` (standard!) | custom-code (all boxes filled) | OTP digits are credentials |
| **Selection** |
| Multi-select dropdown | **Yes** | `linkClicks` reuse | change on `select[multiple]` | fires per toggle — debounce |
| Tabs | **Yes** | `linkClicks` reuse | click `[role=tab]` | keyboard activation missed; double-count |
| Filters | **Yes** (highest value) | `linkClicks` + std `siteSearch.refinement*` | change/click | selector fragility; schema mount |
| Sort selection | **Yes** | `linkClicks` + std `siteSearch.sortType/Order` | change on select | query-string sorts redundant on non-SPA |
| Category selection | Probably not (covered by clicks) | `linkClicks` (native) | click | double-count + nav race (`documentUnloading`) |
| **Popup & Overlay** |
| Pop up | Yes (impression + reuse clicks) | `web.popup.impression` + `linkClicks` | enters-viewport + click | CMP pop-ups in shadow DOM |
| Modal | **Yes** (highest of group) | `linkClicks` (open/confirm/cancel phases in name) | click scoped in dialog | Esc/backdrop dismiss undercounts cancel |
| Alert popup | Probably not | `web.alert.shown` (custom) | custom-code MutationObserver | PII in message text |
| Tooltip | Probably not | `web.tooltip.view` (custom) | hover with dwell | hover exhaust; CSS-only tooltips invisible |
| Side drawer | Yes (narrow: mobile nav) | `linkClicks` (surface in name) | click on `[aria-expanded]` toggle | double-count opens without aria check |
| Full-screen overlay | **Yes** (impression is the product) | `decisioning.propositionDisplay` IF personalization, else `web.overlay.impression` | enters-viewport | never fake proposition ids |
| **Navigation** (mostly covered by clicks — enrich, don't duplicate) |
| Menu navigation | Probably not | `linkClicks` + `name` prefix `nav:menu:` | click | double-count with generic click rule |
| Hamburger menu | **Yes** (only genuinely uncovered one) | `web.webinteraction.navToggle` (custom) | click on `[aria-controls][aria-expanded]` | selector fragility |
| Breadcrumb | Probably not | `linkClicks` + `nav:breadcrumb:{pos}` | click | destination page-view already covers |
| Pagination | On request (SPA only) | `linkClicks` + `nav:pagination:{action}` | click (incl. `button`) | 3-way double-count |
| Sidebar nav | Probably not | `linkClicks` + `nav:sidebar:` | click | same as menu |
| Anchor link | On request (docs/TOC) | `linkClicks` + `nav:anchor:{frag}` | click `a[href^="#"]` guarded | false positives from `#`-buttons |
| **Gesture** (web relevance low — opt-in only) |
| Swipe | On request (carousels) | `web.gesture.swipe` (custom) | custom-code pointer | prefer carousel's own API |
| Drag & drop | Probably not | `web.gesture.dragDrop` | custom-code | web-app pattern; slider = use change recipe |
| Pinch zoom | **Recommend against** | — | — | correlates with low-vision users (a11y signal) |
| Pull to refresh | Probably not | (enrich page-view `navigation.type=reload`) | none for native | native PTR fires no DOM event |
| Long press | On request | `web.gesture.longPress` | custom-code (~500ms timer) | double-fire with click |
| **Media** |
| Carousel/slider | **Yes** (≈ click recipe reskin) | `linkClicks` reuse | click on arrows/dots | auto-rotate must NOT fire |
| Video play/pause | **Yes** (lightweight tier) | `linkClicks` reuse (NOT bare `media.play`) | **native Core media delegates** | autoplay/muted fires with no intent |
| Image zoom | Probably not | `linkClicks` reuse | click on zoom control | hover magnifiers flood |
| Lightbox | On request | `linkClicks` reuse (open only) | click on opener | open/close symmetry double-counts |
| Gallery | On request | `linkClicks` reuse | click on thumbs | flicking noise — first-per-gallery |
| **Feedback** |
| Loading indicators | Probably not | `web.statusMessage.info` (threshold only) | custom-code MutationObserver | flood (one per fetch) |
| Progress bars | Probably not | `web.statusMessage.info` (quartiles) | custom-code | re-render floods; latch quartiles |
| Success messages | **Yes** | `web.statusMessage.success` | enters-viewport + MutationObserver | never send element text |
| Error messages | **Yes** (highest of group) | `web.statusMessage.error` (+ std `isErrorPage` on error pages) | MutationObserver on `[role=alert]` | PII in error strings — codes only |
| Toast notifications | On request | `web.statusMessage.*` `displayType:toast` | MutationObserver | event floods; AJO in-app has its own eventTypes |
| Confirmation dialogs | Extend click recipe | `linkClicks` `dialog:<id>:<confirm\|cancel>` | click scoped to dialog buttons | dialog titles interpolate PII |
| **Authentication** (all security-review-gated; separate auth domain) |
| Login | **Yes** (top KPI) | `userAccount.login` (Adobe-documented) | submit (attempt) + library-loaded (success) | attempt ≠ success; never serialize fields |
| Signup | **Yes** | `userAccount.createProfile` (Adobe-documented) | submit + confirmation page | most PII-dense surface |
| Password toggle | Probably not | `linkClicks` | click | micro-UX; lives beside credential field |
| OTP verification | On request | `userAccount.login` + `loginMultiFactor:true` | submit | highest security bar; OTP = credential |
| Forgot password | **Yes** (std counter exists) | `userAccount.forgotPassword` + std counter | click (begin) + reset page | cross-domain begin→complete |
| Social login | **Yes** | `userAccount.login` + `loginThirdParty:1` | click + OAuth-return page | provider buttons often in iframes (undetectable) |

**Standard XDM fields worth knowing (verified):** the **User Login Process** field group
(`experienceevent-user-login-details`) ships `userAccount.{login, loginFailure, forgotPassword,
resetPassword, loginThirdParty, loginThirdPartySite, loginType, loginMultiFactor, logout,
sessionTimeout}`. The **Internal Site Search** data type ships `refinementType/Value/Instances`
and `sortType/sortOrder` (the natural home for filter/sort data — but as a data type it needs a
schema field-group mount, i.e. a Platform-side touch, not just a Reactor deploy). The one standard
error marker on web is `web.webPageDetails.isErrorPage` (boolean).

---

## Cross-cutting engineering notes (apply to many recipes)

1. **Double-fire with the generic click recipe is the #1 risk.** Nav / category / tab / carousel /
   confirmation-dialog clicks all also match the shipped `linkClicks` rule. Fix with ONE of:
   (a) a custom-code "doorman" condition (the pattern we already ship) suppressing the generic rule
   when `target.closest(<region>)` matches; (b) a `:not(...)` exclusion on the generic selector;
   (c) alloy `clickCollection` dedupe. Prefer a single enriched rule over N near-duplicate recipes.
2. **Navigation race:** click recipes on real links must send with `documentUnloading: true` so
   alloy uses `sendBeacon` — otherwise the beacon is lost when the page unloads.
3. **Never capture element text or field values by default.** Error strings, success banners,
   dialog titles, file names, and form fields all interpolate PII (emails, account numbers). Send
   selector-derived ids / codes / categories only; add an email/long-digit regex scrubber as a
   second fence.
4. **Impression vs interaction:** for pop-ups / overlays / carousels the *impression* is often the
   product (CTR needs a denominator) — use `enters-viewport`, first-time-per-pageview, and label it
   an impression, not a click.
5. **Auto-motion must never fire events:** carousel auto-advance, autoplay video, auto-cycling
   galleries — only *trusted user* actions should emit. Using the Click / native-media delegates
   guarantees this; a custom-code slide-change listener would wrongly capture auto-advance.
6. **Personalization overlaps:** full-screen takeovers rendered from Target/AJO/Offer Decisioning
   must use `decisioning.propositionDisplay/Interact/Dismiss` with REAL proposition ids read from
   the SDK — never fabricate them. Toasts from AJO in-app messaging already emit
   `inappmessageTracking.*` — don't reinvent.

---

## Per-family detail

The full per-interaction write-ups (requirements 1–5, payload sketches, and cited sources) from
each research agent are preserved verbatim in the session scratchpad
(`specs/*.md`). The decision matrix above is the synthesis; consult the detail files when
implementing a specific recipe. Highest-value builds to sequence first, per the agents' verdicts:

1. **Error messages** (failed-payment visibility — no standard capture exists today).
2. **Login / Signup** (top conversion KPIs; Adobe-documented `userAccount.*` eventTypes).
3. **Filters + Sort** (standard `siteSearch` XDM home; high commerce value).
4. **Checkbox / Radio** (near-zero cost over the shipped change-on-select mechanics).
5. **Modal confirm/cancel + Success messages** (decision points + funnel-close signals).
6. **Carousel + Video (lightweight)** (ubiquitous; ≈ reskins of shipped recipes).

Everything else is "probably not / on request / recommend against" — build only when a client asks
and the value clears the double-count and PII risks noted above.
