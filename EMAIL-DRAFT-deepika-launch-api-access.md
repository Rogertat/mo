# Email draft — reply to Deepika (Launch API access for the demo-org credential)

**To:** deepika.selvaraj@xerago.com
**Cc:** srividya.v@xerago.com, vinoth@xerago.com, ashokkumar.m@xerago.com
**Subject:** RE: Request: Adobe API credential and Web SDK setup for demo org (sandboxprovision)

---

Hi Deepika,

Thank you — the details work partially, and we're very close. We tested the credential
read-only today (no changes made) and found one gap:

- Logging in works: the Client ID/Secret successfully returns an access token from Adobe IMS. ✅
- But the **Tags (Launch) API rejects the key**: `GET https://reactor.adobe.io/companies`
  returns **403 "API key is invalid"**. That error means the Developer Console project this
  credential belongs to does not have the **"Experience Platform Launch API"** service added,
  so the key cannot read or write any Launch property yet — and our auto-heal tool works
  entirely through that API.

**Could you please add the Launch API to the credential?** Steps on your side:

1. Open **developer.adobe.com/console** in the demo org (65B229AE5ED637A00A495E96@AdobeOrg).
2. Open the project that contains client id `fb1105e0d01a4218842df2a7b1e40189`.
3. **Add API → "Experience Platform Launch API"** (sometimes shown as "Adobe Experience
   Platform Launch API" under Experience Cloud) → attach it to the same OAuth
   Server-to-Server credential.
4. In the product profile it asks for, grant access to **"Xerago - Web Property 4"** — and if
   possible also to **"sandboxprovision - Demo System - Xerago (web-enablement)"**
   (PRfad223143a5841d89265b36e0960a9eb), since our test site currently carries that
   property's embed code.

No new credential is needed — just that one service added to the existing project. The Client
ID/Secret stay the same, so nothing needs to be re-shared.

One optional extra, only if easy: granting the credential's product profile **read access to
the AEP sandbox** would also let us read the datastream/schema via the Platform API (today it
returns "no sandbox permission"). Not blocking — we can read the datastream ID from the Web
SDK extension settings once the Launch API works.

Also, one quick question so we don't disturb anything: is it OK for us to create a few test
rules/data elements in "Xerago - Web Property 4" and publish to its **development**
environment during our auto-heal test (we roll everything back afterwards)? If you'd rather
keep that property untouched, granting the empty sandboxprovision property instead is
perfectly fine for us — we can set up the Web SDK extension there ourselves through the API,
pointed at your existing "Web Event - Data Stream (Postman API)" datastream.

Thanks again for the quick turnaround!

Roger
