# Feedback Interactions → Toast notifications

- **Registry key:** `toast_notifications`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `#newsletterForm`
- Action: filled 1 field(s) + submit
- Note: newsletter submit — toast expected

**Edge calls — page-load window (0), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Subscribe; type=other; linkClicks.value=1 | `https://aeppsemea.data.adobedc.net/ee/ind1/v1/collect?configId=c015ad57-f769-4bb…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Subscribe","region":"newsletterForm","type":"other","URL":"https://xerabankaep.xerago.com/index.html","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://xerabankaep.xerago.com/index.html"},"webReferrer":{"URL":""}},"device":{"screenHeight":900,"screenWidth":1440,"screenOrientation":"landscape"},
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/feedback-interactions/toast_notifications.json` (+ `.png` screenshot)
