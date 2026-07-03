# Turning on AEP for the web-enablement property — manual setup (≈3 minutes)

_Written 2026-07-03. This is **Option 1**: the small one-time setup you do by hand in the Adobe
UI, in the browser tab that is already switched to the partner sandbox. It installs the one thing
auto-heal cannot install for itself (the Web SDK extension + a datastream); after this, our system
can create all the tracking rules automatically._

> **Why by hand and not by our backend?** Driving the Adobe UI programmatically does not switch the
> active organization — it falls back to the main Xerago org, which holds the 25 **live client
> production** properties we must never write to. Doing this step in your own tab (already in the
> partner sandbox) is both the fastest and the safe path. For full hands-off automation later, use
> the **ROBOT-KEY** task (an org-locked API credential) instead.

---

## Before you start
- Be logged in at **experience.adobe.com**, org switched (top-right) to **"AEP Partner Shared
  Sandbox 2"**, sandbox **`xerago3`**.
- Have a **datastream ID** ready. Reusing vasopot's is fine: `80fbf240-67ac-49c3-93e6-52446e215450`.
  (If you'd rather create a dedicated one, see the last section.)

---

## Step 1 — open the property
1. Left rail → **Data Collection** → **Tags**.
2. In the property search, type **`sandboxprovision`** (searching `web-enablement` alone returned
   nothing before — the partial word matters).
3. Open **"sandboxprovision - Demo System - Xerago (web-enablement)"**.
   - This is the one whose embed code is on xerabank
     (`assets.adobedtm.com/de3a66fdc88b/5d6e16334639/launch-fd4df52da057-development.min.js`).
   - ⚠️ Do **not** use the sibling **(cx-app)** property — that one already has other rules in it.
   - If the property does not appear at all, your account lacks rights to it → ask the DA team:
     *"grant digitalanalytics@xerago.com access to the Tags property 'sandboxprovision - Demo
     System - Xerago (web-enablement)' (company CO463924284f9642be86b17566dd1bec9e)."*

## Step 2 — install the Web SDK extension
1. In the property, left menu → **Extensions** → **Catalog** tab.
2. Find **"Adobe Experience Platform Web SDK"** → **Install**.
3. In its settings, the important field is the **Datastream** (a.k.a. Edge Configuration):
   - Development environment → either pick a datastream from the dropdown, or choose **"Enter
     values manually"** / the ID field and paste **`80fbf240-67ac-49c3-93e6-52446e215450`**.
   - Leave everything else at defaults.
4. **Save**.

## Step 3 — (optional but nice) add a page-view rule
You can skip this and let auto-heal create tracking — but one manual rule gives you an instant
"it works" signal.
1. Left menu → **Rules** → **Add Rule** → name it `AEP Heal - Page View` (or anything).
2. **Events** → Add → Extension **Core**, Event Type **Library Loaded (Page Top)** → Keep Changes.
3. **Actions** → Add → Extension **Adobe Experience Platform Web SDK**, Action Type **Send event**
   → set **Type** to `web.webpagedetails.pageViews` → Keep Changes.
4. **Save**. (No data element needed — the Web SDK attaches page details automatically.)

## Step 4 — build & publish to Development
1. Left menu → **Publishing Flow**.
2. **Add Library** → name it e.g. `initial-websdk` → Environment **Development**.
3. **Add All Changed Resources** (pulls in the extension + any rule).
4. **Save & Build**. Wait for the dot to go green (**Succeeded**).

Your xerabank dev embed serves this build automatically on the next page load — no site change
needed beyond deploying the snippet.

---

## Step 5 — verify it's live
Two ways:
- **In the browser:** open a xerabank page (once the snippet is deployed) → DevTools → **Network**
  → filter `interact`. You should see calls to `.../ee/.../v1/interact`. A page-view rule makes one
  fire on load.
- **In our system:** run an AEP audit against the xerabank URL. It will now detect that AEP is
  present. With only a page-view rule (or nothing) it will correctly report most interactions as
  untracked — which is exactly the starting point Auto Heal fixes.

---

## After this
1. Deploy the snippet to xerabank (PR `feature/aep-websdk-snippet` → `develop` → Jenkins).
2. Tell me it's live — I run the audit against xerabank and we review the findings.
3. When you want the fixes applied automatically end-to-end, do **ROBOT-KEY** and I run the live
   deploy→prove→rollback.

---

## Appendix — creating a dedicated datastream instead of reusing vasopot's
1. Left rail → **Data Collection** → **Datastreams** → **New Datastream**.
2. Name `xerabank-web`; **Event Schema**: pick an XDM ExperienceEvent schema (or create one), or
   leave for later if you only need the Edge to accept beacons.
3. Add the **Adobe Experience Platform** service and point it at a **dataset** (create
   "xerabank web events" if needed).
4. Save; copy the **Datastream ID** from its details page and use that in Step 2 instead.
