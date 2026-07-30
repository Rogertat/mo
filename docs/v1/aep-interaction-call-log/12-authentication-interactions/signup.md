# Authentication Interactions → Signup

- **Registry key:** `signup`
- **Captured:** 2026-07-12 (Phase 2 batch 1, headed Chromium 1440×900)
- **Sites:** luma, xerabank

## xerabank (alloy present, 0 rules — tracking-absent baseline + automatic click collection)

- Page: https://xerabankaep.xerago.com/index.html
- **Element: NOT PRESENT on this site.** Selectors tried: `a[href*='signup']`, `a[href*='register']`
- Ground truth: interaction cannot be performed here; no Edge calls attributable to it.

## Luma (fully instrumented Adobe demo)

- Page: https://luma.enablementadobe.com/
- Element: `#registrationForm input[type='email']`
- Action: focused + typed 'groundtruth@example.com'
- Note: focus+type only — deliberately NOT submitted (no junk registrations)

**Edge calls — page-load window (4), interaction window (0):**

| Window | Transport | Method | HTTP | XDM eventType(s) | Payload highlights | URL |
|---|---|---|---|---|---|---|
| page_load | fetch/xhr | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |
| page_load | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Sign In; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |
| page_load | fetch/xhr+in-page-hook | POST | 204 | web.webinteraction.linkClicks | linkName=Create Account; type=other; linkClicks.value=1 | `https://edge.adobedc.net/ee/ind1/v1/collect?configId=fbb4bc11-5957-4086-a78a-c43…` |
| page_load | sendBeacon | POST | 200 | web.webPageDetails.pageView | pageName=Home | `https://adobedc.demdex.net/ee/v1/interact?configId=fbb4bc11-5957-4086-a78a-c4376…` |

## Artifacts

- `logs/aep-interaction-tests/2026-07-12/ground-truth/luma/authentication-interactions/signup.json` (+ `.png` screenshot)
- `logs/aep-interaction-tests/2026-07-12/ground-truth/xerabank/authentication-interactions/signup.json` (+ `.png` screenshot)
