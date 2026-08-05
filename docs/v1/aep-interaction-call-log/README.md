# AEP Interaction Call Log — Ground Truth Library

What ACTUALLY happens in the browser when each interaction is performed on a live AEP Web SDK site.
Implementation is always "this element fires this call with this payload" — never assumption.

## Reference sites

| Site | URL | AEP Web SDK |
|---|---|---|
| xerabank (ours — we may modify) | https://xerabankaep.xerago.com/ | `https://assets.adobedtm.com/de3a66fdc88b/c0862ab55be9/launch-db1a1049e36a-development.min.js` |
| Adobe Luma demo (observe only — never modify) | https://luma.enablementadobe.com/ | `launch-9a00b07b1226-development.min.js` + alloy (new event-driven Luma; the old `/content/luma/us/en.html` AEM path is gone — 404) |

## Capture rules

- Browsers run headed/visible; user OK is required before each batch of live runs.
- Record per interaction: element used, AEP Edge/network calls (`/ee`, `/interact`), XDM `eventType` + relevant payload fields, and what does NOT fire when tracking is absent.
- Note per interaction which site(s) it was observed on.
- One markdown file per sub-interaction inside its category folder, named `<registry-key>.md`, following [TEMPLATE.md](TEMPLATE.md).

## Folders (UI category → sub-interaction)

- [01-page-lifecycle-interactions/](01-page-lifecycle-interactions/) — Page Lifecycle Interactions
- [02-click-interactions/](02-click-interactions/) — Click Interactions
- [03-hover-interactions/](03-hover-interactions/) — Hover Interactions
- [04-scroll-interactions/](04-scroll-interactions/) — Scroll Interactions
- [05-input-interactions/](05-input-interactions/) — Input Interactions
- [06-selection-interactions/](06-selection-interactions/) — Selection Interactions
- [07-popup-overlay-interactions/](07-popup-overlay-interactions/) — Popup & Overlay Interactions
- [08-navigation-interactions/](08-navigation-interactions/) — Navigation Interactions
- [09-gesture-interactions/](09-gesture-interactions/) — Gesture Interactions
- [10-media-interactions/](10-media-interactions/) — Media Interactions
- [11-feedback-interactions/](11-feedback-interactions/) — Feedback Interactions
- [12-authentication-interactions/](12-authentication-interactions/) — Authentication Interactions

## Batch 1 findings (2026-07-12 — xerabank all 70, Luma 16)

1. **Automatic click collection is real and rule-independent.** xerabank's container has **0 rules** (rolled back), yet anchor clicks fire `web.webinteraction.linkClicks` with `linkClicks.value=1` and a descriptive `name` — internal links, `tel:` and `wa.me` exit links alike (alloy's built-in `clickCollectionEnabled`). Detection implication: linkClicks presence does NOT prove deployed rules; a zero-rule site passes click checks.
2. **Navigating clicks lose their payload.** alloy sends the click event via `fetch(..., {keepalive:true})` when the page is about to unload — Playwright returns `post_data=None` for those AND they bypass `navigator.sendBeacon`, so the body is only recoverable via an in-page fetch hook read *before* navigation. The product's `beacon_capture` shares this blind spot.
3. **Buttons without `href` fire nothing automatically** (xerabank Click to top: 0 calls) — automatic collection covers anchors only.
4. **`formStart` does not occur in the wild.** Form-field focus/typing fires nothing on either site — including Adobe's own Luma demo. Blueprint contracts expecting `web.webinteraction.formStart` cannot match real alloy behavior.
5. **Luma behaves differently from xerabank:** page-view on load (`web.webPageDetails.pageView`, sent via BOTH fetch and sendBeacon); navigating internal links → destination page-view with the click body lost (finding 2); non-navigating clicks (tabs, `#` links, login submit) → linkClicks.
6. **Scroll fires nothing without rules on either site** — there is no automatic scroll collection.
7. **45 of 70 interactions have no element on xerabank's live pages** (absence recorded per interaction). The interactions.html test bench is NOT deployed to the live server — deploying it would unlock live validation for most of those 45.
