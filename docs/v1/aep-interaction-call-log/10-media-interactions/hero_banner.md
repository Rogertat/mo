# Media Interactions → Hero banner interaction

- **Registry key:** `hero_banner`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `[class*='hero'] a`
- Action: clicked element
- Navigated to: https://xerabankaep.xerago.com/products.html#savings

**Edge calls — page-load window (0), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | — | (body not recoverable) | — | `https://aeppsemea.data.adobedc.net/ee/ind1/v1/collect?configId=c015ad57-f769-4bb…` |

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/media-interactions/hero_banner.json` (+ `.png` screenshot)
