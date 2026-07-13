# Scroll Interactions → Vertical scroll

- **Registry key:** `scroll`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- Element: `None`
- Action: scrolled 25/50/75/90/100% with 1.8s pauses

**Edge calls — page-load window (0), interaction window (0):**

*(none — nothing fired in either window)*

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `None`
- Action: scrolled 25/50/75/90/100% with 1.8s pauses

**Edge calls — page-load window (2), interaction window (0):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://edge.adobedc.net/ee/ind1/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4…` |

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/scroll-interactions/scroll.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/scroll-interactions/scroll.json` (+ `.png` screenshot)
