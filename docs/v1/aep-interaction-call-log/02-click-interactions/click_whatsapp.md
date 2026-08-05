# Click Interactions → Click to WhatsApp

- **Registry key:** `click_whatsapp`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/contact.html
- Element: `a[href*='wa.me']`
- Action: clicked element

**Edge calls — page-load window (0), interaction window (1):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| interaction | fetch/xhr | POST | 200 | web.webinteraction.linkClicks | linkName=Chat with us on WhatsApp; type=exit; linkClicks.value=1 | `https://adobedc.demdex.net/ee/v1/interact?configId=c015ad57-f769-4bbc-9583-073cc…` |

**Payload sample (interaction window):**

```json
{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"name":"Chat with us on WhatsApp","region":"BODY","type":"exit","URL":"https://wa.me/911800123456?text=Hello%2C%20I%27d%20like%20to%20know%20more%20about%20your%20services","linkClicks":{"value":1}},"webPageDetails":{"URL":"https://xerabankaep.xerago.com/contact.html"},"webReferrer":{"URL":""}},"device":{"scree
```

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/click-interactions/click_whatsapp.json` (+ `.png` screenshot)
