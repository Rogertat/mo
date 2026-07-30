# Click Interactions → Click to phone

- **Registry key:** `click_phone`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/contact.html
- Element: `a[href^='tel:']`
- Action: clicked element

**Edge calls — page-load window (0), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | 200 | web.webinteraction.linkClicks | linkName=+91 1800 123 4567; type=exit; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/click-interactions/click_phone.json` (+ `.png` screenshot)
