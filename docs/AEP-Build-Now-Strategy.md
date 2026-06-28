# AEP Implementation — Build-Now Strategy (Credentials → What to Build)

**Goal of this doc:** Show exactly what we have, what we can build *today*, and what waits for AEP — using a **"build everything now, switch on when credentials arrive"** approach so no rewrite is needed later.

**Last verified:** 2026-06-24 (live read-only credential test — no Adobe resources were created)

---

## 1. Credentials — what we HAVE vs what we DON'T

### 1a. What we have (and whether it actually works — live tested)

| Credential / Access | Have it? | Live test result | Works for |
|---|---|---|---|
| Adobe Client ID (API key) | ✅ Yes | — | All API logins |
| Adobe Client Secret | ✅ Yes | — | Token request |
| IMS Org ID | ✅ Yes | — | API headers |
| Company ID | ✅ Yes | — | Tags/Launch |
| OAuth scope string | ✅ Yes | — | Token request |
| **IMS access token** (login) | ✅ | **PASS** (HTTP 200) | Proves keys are valid |
| **Adobe Tags / Launch (Reactor) API** | ✅ | **PASS** (HTTP 200, 25 properties visible) | Full Tags/Launch deploy |
| Report Suite RSID (`ageo1xxsindigitalanalytics`) | ✅ Yes | — | **Adobe Analytics path only** |

### 1b. What we DON'T have — **AEP specifically**

| AEP item | Have it? | Live test result | Impact |
|---|---|---|---|
| **AEP (Experience Platform) API access** | ❌ No | **FAIL** — HTTP 403 `"Api Key is invalid"` | Cannot create schema/dataset/datastream **for real** |
| **Sandbox `xerago3` access** | ❌ No | **Blocked** by the 403 above (never reached) | Cannot target any sandbox yet |
| Permission: create schema / dataset | ❌ Unconfirmed | — | Needs AEP access first |
| Permission: create / edit **datastream** (data link) | ❌ Unconfirmed | — | Needs AEP access first |
| Real **target website URL** to scan/validate | ❌ Not provided | — | Needed for live validation |
| Chosen **safe test Launch property** | ❌ Not chosen | — | 25 visible are **live client** sites — do not use |

> **Why AEP fails but Tags works:** the same key opens `reactor.adobe.io` but is rejected by `platform.adobe.io`. That means the Adobe key was set up for **Tags only** — **"Adobe Experience Platform API" was never added to it.** Valid key, missing entitlement.

---

## 2. The strategy: build everything now, switch on later

We build **all** features now. The parts that need AEP are written against **fake/mock data** behind a single on/off switch. When AEP access arrives, we flip the switch — **no rewrite, it just works.**

```
[ Build now with current keys / no keys ]  ---->  works today
[ Build now with MOCK AEP data ]           ---->  flip switch when AEP arrives ----> works for real
```

---

## 3. What we can BUILD NOW

### 3a. Needs NO Adobe access at all

| Feature | Status today | Build now? |
|---|---|---|
| Quick scan (is tracking present?) | Already works | ✅ Polish/ship |
| Full site check (clicks, forms, scroll, beacons) | Already works | ✅ Polish/ship |
| Results screen + downloadable report | Already works | ✅ Polish/ship |
| Save deploy settings in **database** (not browser) | Partial | ✅ Build |
| Step-by-step deploy screen + clear errors | Partial | ✅ Build |
| Manager approval queue (Phase 3) | Not built | ✅ Build |

### 3b. Uses our WORKING Tags/Launch keys (Adobe Analytics path)

| Feature | Status today | Build/Test now? |
|---|---|---|
| Create/select Launch property | Already built | ✅ Test (safe property only) |
| Install extensions (analytics, data layer, core) | Already built | ✅ Test |
| Create data elements + rules from goals | Already built | ✅ Test |
| Build + publish library (push live) | Already built | ✅ Test |
| Rollback / Auto-Heal | Already built | ✅ Test |

> ⚠️ **Safety:** the Tags account holds **25 production client properties (banks, enterprises)**. All testing must use a **throwaway test property** — never the client ones.

---

## 4. What needs AEP — build now with MOCKS, run for real later

| Feature | Code exists today? | What we do now | Runs for real when… |
|---|---|---|---|
| Create tenant / schema / field group / dataset | ✅ Exists (cannot run — 403) | Test against mock responses | AEP API + sandbox granted |
| Create **datastream** (the "data link") | ❌ Not built | **Build it now** + mock tests | AEP API + datastream permission |
| Install **Web SDK** tag on the website | ❌ Not built | **Build it now** + mock tests | AEP + property + publish rights |
| Goal-driven **Web SDK rules** | ❌ Not built | **Build it now** + mock tests | AEP + Tags publish |
| Post-deploy AEP validation (Web SDK beacons) | Audit can already detect | Wire into deploy flow | A real deployed site |

**Path switch reminder:** leave **report suites empty** for the AEP Web SDK path; fill the RSID only for the Adobe Analytics path (`_is_aep_websdk_flow` in `backend/autotag_main.py`).

---

## 5. Recommended build order

| Order | Build | Needs | Value |
|---|---|---|---|
| 1 | Harden scan/audit + report download | Nothing | Ship now |
| 2 | Move deploy settings to DB + deploy screen + errors | Nothing | Ship now |
| 3 | Test full Tags/Launch deploy on a **test property** | Current keys | Real deploy proven |
| 4 | Approval queue (Phase 3) | Nothing | Ship now |
| 5 | Build datastream + Web SDK modules behind a switch | Mocks | Ready for AEP |
| 6 | **Flip switch + run for real** | **AEP access** | Full plan live |

---

## 6. The ONE thing to request (unlocks step 6)

Ask the **Adobe System Admin**:

> "Please add the **Adobe Experience Platform API** to this API key's project in Adobe Developer Console, and grant its product profile access to the **sandbox** we should use (e.g. `xerago3` or the correct name)."

When done, we re-run the **same 1-minute read-only test** to confirm AEP + sandbox open. Nothing else about our build changes — we just flip the switch.

---

## 7. Quick summary

| Question | Answer |
|---|---|
| Do our keys work? | ✅ Yes — for **Tags/Launch** and login |
| Do we have AEP? | ❌ No — AEP API + sandbox **blocked** (key not entitled) |
| Are we blocked from building? | ❌ No — most of the plan needs no AEP |
| Can we prepare the AEP parts now? | ✅ Yes — build with mocks behind a switch |
| What flips it all on? | Adding **AEP API access + sandbox** to the key |

---

## Notes / housekeeping
- The client secret has now been used in testing and sits in untracked `docs/` files + a temp script — consider **rotating it** and keeping secrets out of git.
- "Build behind a switch" = same code path, AEP calls gated by a config flag + a mock layer for tests, so going live = config change, not code change.
