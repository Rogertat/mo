# Navigation Interactions → Menu navigation

- **Registry key:** `menu_navigation`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `.main-nav a[href='about.html']`
- Action: clicked element
- Navigated to: https://xerabankaep.xerago.com/about.html

**Edge calls — page-load window (0), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | — | (body not recoverable) | — | `https://aeppsemea.data.adobedc.net/ee/ind1/v1/collect?configId=c015ad57-f769-4bb…` |

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `nav a`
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

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/navigation-interactions/menu_navigation.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/navigation-interactions/menu_navigation.json` (+ `.png` screenshot)
