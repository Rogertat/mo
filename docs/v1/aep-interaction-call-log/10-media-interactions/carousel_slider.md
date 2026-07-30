# Media Interactions → Carousel/slider

- **Registry key:** `carousel_slider`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `[class*='carousel'] [class*='next']`
- Action: clicked element

**Edge calls — page-load window (0), interaction window (0):**

*(none — nothing fired in either window)*

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- **Element: NOT PRESENT on this site.** Selectors tried: `[class*='carousel'] [class*='next']`, `[aria-label='Next']`
- Ground truth: interaction cannot be performed here; no Edge calls attributable to it.

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/media-interactions/carousel_slider.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/media-interactions/carousel_slider.json` (+ `.png` screenshot)
