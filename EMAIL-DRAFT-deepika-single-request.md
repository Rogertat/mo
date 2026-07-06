# Email draft — single request version (send this one)

**To:** deepika.selvaraj@xerago.com
**Cc:** srividya.v@xerago.com
**Subject:** RE: Adobe API credential — one small addition needed (2-minute console change)

---

Hi Deepika,

Thank you for the details — they work. Sorry to reach out on a weekend; there is just **one
small thing** needed, and it takes about 2 minutes in the Adobe console. After this, nothing
else is needed from your side.

**What happened:** the Client ID/Secret log in successfully, but Adobe blocks the credential
from the Launch (Tags) API with the error 403 "API key is invalid". This error means the
credential's project does not have the Launch API service attached to it. Our tool works
through that API, so it cannot proceed without this.

**The one change needed:**

1. Go to **developer.adobe.com/console** (make sure the org selected at the top-right is
   65B229AE5ED637A00A495E96@AdobeOrg).
2. Open the **project** that contains the credential with Client ID
   `fb1105e0d01a4218842df2a7b1e40189`.
3. Click **"Add API"** and choose **"Experience Platform Launch API"**
   (it may be shown as "Adobe Experience Platform Launch API").
4. When it asks which credential to use, select the **existing OAuth Server-to-Server
   credential** (please do not create a new one).
5. On the product profile step, **tick all the product profiles shown**, then Save.

That's all. The Client ID and Secret stay exactly the same, so there is nothing to send back
to us — we will verify from our side and take it from there.

Thank you very much!

Roger
