# Input Interactions → Form

- **Registry key:** `form`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/contact.html
- Element: `#contactForm`
- Action: filled 3 field(s) + submit
- Note: contact form has action='#' + novalidate — JS-handled, no navigation

**Edge calls — page-load window (0), interaction window (2):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | 200 | web.webinteraction.linkClicks | linkName=Send Message; type=other; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |
| interaction | sendBeacon | POST | 200 | web.webinteraction.linkClicks | linkName=Send Message; type=other; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Send Message","region":"contactForm","type":"other","URL":"https://xerabankaep.xerago.com/contact.html","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://xerabankaep.xerago.com/contact.html"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscap
```

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `#newsletterForm`
- Action: filled 1 field(s) + submit

**Edge calls — page-load window (2), interaction window (3):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=SUBSCRIBE; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |
| interaction | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| interaction | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"SUBSCRIBE","region":"newsletterForm","type":"other","URL":"https://luma.enablementadobe.com/","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://luma.enablementadobe.com/"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscape"},"environment":{"
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/input-interactions/form.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/input-interactions/form.json` (+ `.png` screenshot)
