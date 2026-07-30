# Click Interactions → Card click

- **Registry key:** `card_click`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `[class*='card'] a`
- Action: clicked element
- Navigated to: https://xerabankaep.xerago.com/products.html#savings

**Edge calls — page-load window (0), interaction window (2):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Learn More; type=other; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Learn More; type=other; linkClicks.value=1 | `https://aeppsemea.data.adobedc.net/ee/v1/interact?configId=c015ad57-f769-4bbc-95…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Learn More","region":"savings-highlight","type":"other","URL":"https://xerabankaep.xerago.com/products.html#savings","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://xerabankaep.xerago.com/index.html"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/click-interactions/card_click.json` (+ `.png` screenshot)
