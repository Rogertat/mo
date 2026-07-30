# Media Interactions → Video play/pause

- **Registry key:** `video_play_pause`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- **Element: NOT PRESENT on this site.** Selectors tried: `video`, `iframe[src*='youtube']`, `[class*='video-player']`
- Ground truth: interaction cannot be performed here; no Edge calls attributable to it.

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- **Element: NOT PRESENT on this site.** Selectors tried: `iframe[src*='youtube']`, `video`
- Ground truth: interaction cannot be performed here; no Edge calls attributable to it.

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/media-interactions/video_play_pause.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/media-interactions/video_play_pause.json` (+ `.png` screenshot)
