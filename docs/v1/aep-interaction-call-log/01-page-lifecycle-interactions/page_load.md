# Page Lifecycle Interactions → Page Load

- **Registry key:** `page_load`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `None`
- Action: page load only (no interaction)

**Edge calls — page-load window (0), interaction window (0):**

*(none — nothing fired in either window)*

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `None`
- Action: page load only (no interaction)

**Edge calls — page-load window (2), interaction window (0):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/page-lifecycle-interactions/page_load.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/page-lifecycle-interactions/page_load.json` (+ `.png` screenshot)
