# Input Interactions → Search input

- **Registry key:** `search`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `input[type='search']`
- Action: typed 'savings' + Enter
- Navigated to: https://xerabankaep.xerago.com/products.html#savings

**Edge calls — page-load window (0), interaction window (0):**

*(none — nothing fired in either window)*

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `input[placeholder*='Search' i]`
- Action: typed 'shirt' + Enter
- Navigated to: https://luma.enablementadobe.com/category-women.html

**Edge calls — page-load window (1), interaction window (3):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Women Category | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Women Category | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"web":{"webPageDetails":{"URL":"https://luma.enablementadobe.com/","name":"Home","pageViews":{"value":1}},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscape"},"environment":{"type":"browser","browserDetails":{"viewportWidth":1425,"viewportHeight":900}},"placeContext":{"localTimezoneOffset":-330,"localTime":"2026-07-12T12:26:2
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/input-interactions/search.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/input-interactions/search.json` (+ `.png` screenshot)
