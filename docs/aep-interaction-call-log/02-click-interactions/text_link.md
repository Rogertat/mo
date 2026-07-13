# Click Interactions → Text link click

- **Registry key:** `text_link`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `footer a[href$='.html']`
- Action: clicked element

**Edge calls — page-load window (0), interaction window (2):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Xera BANK; type=other; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |
| interaction | fetch/xhr | POST | — | web.webinteraction.linkClicks | linkName=Xera BANK; type=other; linkClicks.value=1 | `https://aeppsemea.data.adobedc.net/ee/v1/interact?configId=c015ad57-f769-4bbc-95…` |

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `footer a`
- Action: clicked element
- Navigated to: https://luma.enablementadobe.com/#

**Edge calls — page-load window (2), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Our Story; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Our Story","region":"FOOTER","type":"other","URL":"https://luma.enablementadobe.com/#","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://luma.enablementadobe.com/"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscape"},"environment":{"type":"
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/click-interactions/text_link.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/click-interactions/text_link.json` (+ `.png` screenshot)
