# Message draft — Suhail (get the working Postman API credential)

Chat-friendly (Teams/WhatsApp) — single ask, no decisions needed on his side.

---

Hi Suhail, quick request — Deepika pointed me to you (she's away from her laptop today).

I'm setting up our AEP auto-heal test against the demo org (65B229AE5ED637A00A495E96@AdobeOrg).
Deepika shared the credential from the "Xerago - Web Property 4" setup (client id
fb1105e0d01a4218842df2a7b1e40189), and it logs in fine — but the Launch/Tags API
(reactor.adobe.io) rejects it with 403 "API key is invalid", meaning that credential's project
doesn't have the Launch API service added.

Deepika said you have the working API configurations in Postman. Could you share the values
from the Postman environment you use for **reactor.adobe.io** calls (the one used for the
rules/rule_components requests)? I just need:

1. Client ID
2. Client Secret
3. The scope string

That's all — I'll verify from my side with a read-only check, nothing gets created or changed.

(If you'd rather not share the secret directly, either of these works instead: add the
"Experience Platform Launch API" service to the fb1105e0… credential's project in
developer.adobe.com/console, or add my Adobe ID to your project so I can copy the values
myself.)

Thanks!
Roger
