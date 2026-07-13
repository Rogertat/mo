# Selection Interactions → Tabs

- **Registry key:** `tabs`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- **Element: NOT PRESENT on this site.** Selectors tried: `[role='tab']`, `[data-tab]`
- Ground truth: interaction cannot be performed here; no Edge calls attributable to it.

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `button.auth-tab[data-tab='register']`
- Action: clicked element

**Edge calls — page-load window (3), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |
| page_load | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Sign In; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |
| interaction | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Create Account; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Create Account","region":"authModal","type":"other","URL":"https://luma.enablementadobe.com/","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://luma.enablementadobe.com/"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscape"},"environment":{"
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/selection-interactions/tabs.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/selection-interactions/tabs.json` (+ `.png` screenshot)
