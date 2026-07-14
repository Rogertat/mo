# Click Interactions → Button click

- **Registry key:** `button_click`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `a.btn-primary`
- Action: clicked element
- Navigated to: https://xerabankaep.xerago.com/products.html#savings

**Edge calls — page-load window (0), interaction window (2):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Open an Account; type=other; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Open an Account; type=other; linkClicks.value=1 | `https://aeppsemea.data.adobedc.net/ee/v1/interact?configId=c015ad57-f769-4bbc-95…` |

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `a.btn`
- Action: clicked element
- Navigated to: https://luma.enablementadobe.com/category-women.html

**Edge calls — page-load window (1), interaction window (3):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | fetch/xhr | POST | 204 | (body not recoverable) | — | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |
| interaction | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Women Category | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Women Category | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |

**Payload sample (interaction window):**

```json
{"events":[{"query":{"personalization":{"schemas":["https://ns.adobe.com/personalization/default-content-item","https://ns.adobe.com/personalization/html-content-item","https://ns.adobe.com/personalization/json-content-item","https://ns.adobe.com/personalization/redirect-item","https://ns.adobe.com/personalization/ruleset-item","https://ns.adobe.com/personalization/message/in-app","https://ns.adob
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/click-interactions/button_click.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/click-interactions/button_click.json` (+ `.png` screenshot)
