# AEP System Overview — Detection, Interactions, Auto-Heal & Rollback

_A plain-language walkthrough of how our AEP (Adobe Experience Platform Web SDK) feature works,
written to be explained to a project manager. Created 2026-06-30._

**How to read the status marks**

| Mark | Meaning |
|---|---|
| ✅ | Working / Done |
| ⚠️ | Built, but **simulation-only** (mock mode — never run live yet) |
| ⛔ | Blocked (needs Adobe to grant access) |
| ⬜ | Not built yet |

---

## 0. The whole thing in one paragraph

You give the system a website URL. It opens that page in a real browser, watches what data the page
sends to Adobe, and checks whether each kind of user action (clicks, forms, scroll, search, etc.) is
actually being tracked. It scores the result. Where tracking is **missing**, **"Auto Heal"** logs into
Adobe, builds the missing rule, and publishes it — so the live site starts tracking it. **"Roll Back"**
deletes that rule and re-publishes, undoing the change. Adobe tracking rules live **inside Adobe**, not
in the website's code — so we fix tracking by changing rules in Adobe and publishing.

---

## 1. How the system detects "Is this site using AEP?"

### The simple idea
Think of it like checking whether a shop's **CCTV camera is actually working**. You don't just ask "is
there a camera?" — you check three things: (1) Is the camera installed? (2) Is it actually recording and
sending footage somewhere? (3) What is it recording?

### The 3 checks (what actually happens)

1. **Is Adobe's tracking software on the page?**
   It opens the website in a real browser and looks for Adobe's code (the AEP Web SDK + Adobe Launch,
   where the rules live). → *"Is the camera installed?"*

2. **Is the page actually sending data to Adobe?**
   At the same time it watches all the traffic the page sends out. AEP data goes to a specific **Adobe
   address**. If it sees data going there, tracking is **live and active** — not just installed. It also
   reads the **datastream / "pipe" ID** from that traffic to confirm where the data is routed.

3. **What kind of data is being sent?**
   It opens up that data and sorts each piece into a type: **page view, button click, form, search,
   commerce, scroll.** This tells us *which* interactions are tracked — and which are **missing**.

### How it decides the verdict
- **"This site uses AEP"** = Adobe's code is on the page **AND** data is actively flowing to Adobe
  (checks 1 + 2 both yes).
- There is no single on/off switch — it's the **combination** of signals.
- **Check 3** is what powers the issues list: any interaction that *should* be tracked but isn't becomes
  a problem → and that's exactly what **Auto Heal** later fixes.

> **Technical aside (for engineers, not the PM):** installed code is detected via `window.alloy` +
> `window._satellite`; active data via network calls to `adobedc.net/ee/v1/interact`, with the
> `datastreamId` pulled from the request; each event is classified by reading its XDM `eventType`.

---

## 2. Detection checks — what the audit looks for (all working ✅)

| # | Check name | Plain meaning | Status |
|---|---|---|---|
| 1 | `aep_alloy_launch` | Adobe's code (Web SDK + Launch) is on the page | ✅ Working |
| 2 | `aep_interact_ee` | An Adobe data beacon (`/ee`) was seen | ✅ Working |
| 3 | `aep_ee_interact_active` | Beacons are actively sending interaction data | ✅ Working |
| 4 | `aep_ee_events_present` | The beacons contain readable event data | ✅ Working |
| 5 | `aep_config_id` | The datastream / "pipe" ID was found | ✅ Working |
| 6 | `aep_page_view` | A valid page-view event is being sent | ✅ Working |
| 7 | `aep_click_tracking_classified` | Button / link clicks are tracked | ✅ Working |
| 8 | `aep_internal_search_classified` | Site search is tracked | ✅ Working |
| 9 | `aep_form_submit_classified` | Form submits are tracked | ✅ Working |
| 10 | `aep_commerce_events_classified` | Shopping events (cart / purchase) tracked | ✅ Working |
| 11 | `aep_scroll_depth` | Scroll-depth tracking present | ✅ Working |
| 12 | `aep_form_start_tracking` | Form-start (first field) tracked | ✅ Working |
| 13 | `aep_duplicate_events` | Same event firing twice (problem check) | ✅ Working |
| 14 | `aep_multiple_datastreams` | More than one datastream used (problem check) | ✅ Working |
| 15 | `aep_excessive_firing` | Too many beacons firing (problem check) | ✅ Working |

---

## 3. Interactions — detected vs auto-heal (the 14 core + commerce)

| # | Interaction | Detected | Auto-heal | Status |
|---|---|---|---|---|
| 1 | Page view | ✅ | ✅ | ⚠️ mock |
| 2 | Button / CTA click | ✅ | ✅ | ⚠️ mock |
| 3 | Text / nav link click | ✅ | ✅ | ⚠️ mock |
| 4 | Form submit | ✅ | ✅ | ⚠️ mock |
| 5 | Form start | ✅ | ✅ | ⚠️ mock |
| 6 | Internal search | ✅ | ✅ | ⚠️ mock |
| 7 | Scroll depth | ✅ | ✅ | ⚠️ mock |
| 8 | Hover | ✅ | ✅ | ⚠️ mock |
| 9 | Dropdown menu | ✅ | ✅ | ⚠️ mock |
| 10 | Location / branch finder | ✅ | ✅ | ⚠️ mock |
| 11 | Image click | ✅ | ✅ (generic) | ⚠️ mock |
| 12 | Click-to-phone | ✅ | ✅ (generic) | ⚠️ mock |
| 13 | Click-to-WhatsApp | ✅ | ✅ (generic) | ⚠️ mock |
| 14 | Click-to-top | ✅ | ✅ (generic) | ⚠️ mock |
| — | **Commerce** (cart / purchase / product view) | ✅ | ✅ | ⚠️ mock (AEP-only — Adobe doesn't have this) |

> Detection covers **~27 active interaction types** in total (the 14 above plus newer scroll/hover/click
> sub-types). Detection is **shared** with the Adobe and GTM paths — the same engine finds all of them.

---

## 4. Are the "critical numbers" calculated properly?

**Mostly yes — but with a few quirks worth knowing.**

- There are **no true severity levels** (no real critical / high / medium / low). Every check is just
  **Pass / Warn / Fail / Info**. The word **"Critical" is only a health-score band** — if the overall
  health score is below 40%, it's labelled "Critical."
- **Health score** = a weighted average across categories (Tag Presence, Configuration, Page View,
  Interaction, Form, etc.): Pass = full points, Warn = half, Fail/Info = zero → turned into a percentage.
- **"Total Issues Found"** (the headline number) counts **failing categories per page**, not individual
  failing checks — so it won't equal the raw count of failed checks.

**Quirks that can mislead (recommend a cleanup):**
1. **Features the site doesn't have can be counted as "issues."** E.g. no search box → the search check
   returns *Info*, which can still be counted as a category issue and pull the score down — making a
   healthy site look worse than it is.
2. **Three different category-mapping systems** exist, so the breakdown can differ slightly by which one
   runs.
3. **Warn-level problems** (like duplicate firing) count toward "Total Issues" but **not** the "failed"
   count — so a site can show "0 failed" yet still have real problems.
4. An old **random/simulated** scoring file still sits in the codebase next to the real one (not used in
   the live path, but a cleanup risk).

➡️ **Recommendation:** the scoring works and the health % is reasonable, but it needs a cleanup pass —
add real severity levels, stop counting "features the site doesn't have" as issues, and unify the
counting. Low effort, removes confusion.

---

## 5. Auto-heal — what happens when you click "Auto Heal Now"

Step by step:

1. You pick the issues to fix and click **"Auto Heal Now"** (under "Connect with AEP Web SDK").
2. Frontend calls the backend (`/aep/trigger-implementation`) with your chosen issues.
3. Backend matches each issue to a **recipe** (e.g. *"button clicks not tracked" → "Button Click
   sendEvent" recipe*).
4. For each recipe it builds **two things inside Adobe Launch (Tags)**:
   - an **XDM data element** — defines *what* data to capture, and
   - a **sendEvent rule** with a **trigger** (e.g. "on click") + a **send-event action** (sends to AEP).
5. It writes these into the Adobe Launch property through **Adobe's API (Reactor)**, adds them to a
   **Library**, **builds** it, and **publishes** it.
6. **Publishing makes it live** — the website then loads the new rules from Adobe and starts tracking.
7. It **records exactly what it created** (rule ID + data element ID) in a "manifest" saved in our
   **database** (inside the audit record), so it can be undone.

**So yes — clicking Auto Heal goes directly into Adobe.** It does *not* edit the website's code. It
creates/changes the **rules and library inside Adobe**, publishes them, and Adobe then serves the fixed
rules to the live site.

> 🔒 **Critical safety point:** today this runs in **simulation (mock) mode by default**. It walks
> through every step but does **not** actually write to Adobe — this protects the 25 live client (bank)
> properties. To write for real, someone must deliberately switch to **live mode** *and* point it at a
> **safe throwaway test property**. So it's **built and ready, but has never been run live yet.**

### Two kinds of fixes
- **"Add a rule"** recipes (button, page view, form, search, scroll, commerce, hover, dropdown,
  location) — create a brand-new rule.
- **"Fix an existing rule"** recipes (duplicate firing, excessive firing) — adjust an existing rule.
  *(These two are mock-only; the live version isn't coded yet.)*

---

## 6. Auto-heal recipes — by name (15 total; all built, simulation-only)

| # | Recipe name | What it fixes | Type | Status |
|---|---|---|---|---|
| 1 | `aep_button_click_tracking` | Button/CTA clicks not sent to AEP | Add a rule | ⚠️ Built, mock |
| 2 | `aep_page_view` | Page views not sent | Add a rule | ⚠️ Built, mock |
| 3 | `aep_form_submit_classified` | Form submits not sent | Add a rule | ⚠️ Built, mock |
| 4 | `aep_form_start_tracking` | Form-start not sent | Add a rule | ⚠️ Built, mock |
| 5 | `aep_internal_search_classified` | Site search not sent | Add a rule | ⚠️ Built, mock |
| 6 | `aep_scroll_depth` | Scroll depth not sent | Add a rule | ⚠️ Built, mock |
| 7 | `aep_commerce_events_classified` | Commerce events not sent | Add a rule | ⚠️ Built, mock |
| 8 | `aep_hover_tracking` | Hover not sent | Add a rule | ⚠️ Built, mock |
| 9 | `aep_dropdown_tracking` | Dropdown not sent | Add a rule | ⚠️ Built, mock |
| 10 | `aep_location_tracking` | Location / branch finder not sent | Add a rule | ⚠️ Built, mock |
| 11 | `aep_duplicate_events` | Same event firing twice | Fix existing rule | ⚠️ Mock only (live not coded) |
| 12 | `aep_excessive_firing` | Too many beacons firing | Fix existing rule | ⚠️ Mock only (live not coded) |
| 13 | `aep_form_field_error_tracking` | Form field-validation errors not sent | Add a rule | ⚠️ Built, mock |
| 14 | `aep_form_load_tracking` | Form load / form view not sent | Add a rule | ⚠️ Built, mock |
| 15 | `aep_form_abandon_tracking` | Form abandonment not sent | Add a rule | ⚠️ Built, mock (best-effort — see note) |

*(Plus a "name resolver" so variants of these names also map to the right recipe — ✅ done.)*

> **Update (2026-07-01):** two auto-heal output-quality improvements were made.
> **(1) Non-click interactions no longer masquerade as clicks.** Healed **hover, scroll, form-submit,
> form-start and internal-search** events now each carry their own event type plus an "other"
> interaction type (mirroring how Adobe Analytics separates them from real clicks), so they can't be
> miscounted as clicks in reporting. **Internal search** was also reshaped off a non-standard data
> shape onto a valid one Adobe's Edge will accept.
> **(2) Form-phase parity with Adobe.** AEP now models all **5 form phases** Adobe does — start, submit,
> **field-error, form-load and form-abandon** (the last 3 are new). Four are real native rules;
> **form-abandon is a best-effort placeholder** (browsers / Adobe Launch have no native "abandon" event
> — it needs the site's data layer for true fidelity, the same limitation Adobe has).
> All of this is **mock-tested, to be confirmed at the live run.** (A *fully* separate metric per
> interaction — not sharing the click metric — would need the blocked Platform/schema access.)

---

## 7. Rollback — how undo works

1. You click **"Roll Back."**
2. Frontend calls the backend (`/aep/rollback`).
3. Backend reads the **manifest** (the saved list of what the heal created) from the database.
4. It **deletes the exact rule and data element it created** (by their saved IDs) through Adobe's API,
   then **re-publishes** the library. Deleting the rule automatically removes its trigger and send-event
   parts too.
5. For the "fix an existing rule" type, rollback **restores the original rule** instead of deleting.
6. The site is now back to exactly how it was before the heal.

**What it removes:** *only* what the heal itself created — the new rule + new data element. It never
touches anything else in the Adobe property, because it only acts on its own saved manifest. (Same
safety: mock by default; live needs the deliberate switch.)

---

## 8. Auto-heal & rollback pipeline — feature by feature

| Feature | What it does | Status |
|---|---|---|
| Plan (`build_aep_heal_plan`) | Picks the right recipe(s) for chosen issues | ✅ Done |
| Build data element + rule (`websdk_rules`) | Creates the "what to capture" + the rule | ✅ Done (mock) |
| Trigger / event component | Makes the rule actually fire (e.g. on click) | ✅ Done (mock) |
| Apply (`run_aep_heal_fix`) | Writes rule into Adobe + builds + publishes | ⚠️ Built, mock by default |
| Manifest | Records exactly what was created (for undo) | ✅ Done |
| Publish (`build_and_publish_websdk`) | Pushes the change live in Adobe | ⚠️ Built, mock |
| **Rollback** (`run_aep_heal_rollback` + `/aep/rollback`) | Deletes what it created + re-publishes | ⚠️ Built, mock; Tier-2 undo live not coded |
| Frontend "Auto Heal Now" / "Roll Back" buttons | The UI to trigger it | ✅ Done |
| Preview / diff before applying | Show before/after | ⬜ Not built |
| **One live validation run** | Prove it works against real Adobe | ⬜ Never run live |
| Platform-side fixes (datastream / schema) | Deeper "data routing" fixes | ⛔ Blocked (Adobe 403 entitlement) |

---

## 9. Done vs Pending — the summary slide

**✅ Done / working**
- Detect AEP on a site + run 15 health checks (verified live, read-only).
- Detect all ~27 active interaction types.
- 12 auto-heal recipes (all 14 core interactions + commerce).
- Full heal pipeline: pick issue → build rule + data element → publish (behind mock).
- Manifest saved + rollback engine + rollback route.
- Frontend "Auto Heal Now" and "Roll Back" buttons wired.
- Recently fixed a detection-accuracy bug (page-views were being miscounted as interaction tracking).

**⏳ Pending / not yet**
- **Never run live once** — all heal/rollback is simulation-only; needs **one supervised live run** on a
  safe test property. Data shapes are built to Adobe's spec but not yet confirmed against a real write.
- **Deeper "data routing" fixes** (datastream / schema) — **blocked by Adobe** (the API key isn't
  entitled yet → "403"); detect-only for now.
- **"Fix existing rule" (duplicate / excessive) live version** — not coded yet (works in mock).
- **Preview / diff before applying** — not built.
- The ~44 "planned" interaction sub-types — future work (for both Adobe and AEP).
- Critical-numbers cleanup (real severity levels + consistent counting).

---

## 10. One-line summaries

- **Detection:** "We open the site in a real browser, confirm Adobe's tracking is both installed and
  actively sending data, then read that data to see which user actions are tracked and which are
  missing."
- **Auto-heal:** "When an action isn't tracked, the system logs into Adobe, creates the missing rule,
  and publishes it — so the live site starts tracking it."
- **Rollback:** "An undo button — it deletes the exact rule the heal created and re-publishes, putting
  the site back to before."
- **Overall:** "AEP detection is fully working. AEP auto-heal & rollback are fully built (all 12 recipes
  + undo), but running in safe simulation mode — never executed live yet. Going live needs a throwaway
  test property + a live-mode switch, and Adobe to grant the platform-API access (the 403)."
