# AEP — Handover (14 July 2026)

One page. What was built, what is proven, what is honestly still open, and how to demo it.

---

## 1. What the product does now

An audit walks a customer's website, performs every interaction like a real visitor, and reports
which ones Adobe Experience Platform actually receives. Where tracking is missing, **Auto Heal**
shows exactly what it will change, deploys the missing Launch rules on approval, and can **undo**
itself precisely. A scheduled **re-check** later confirms the tracking is still firing.

---

## 2. Status at a glance

| Area | Status |
|---|---|
| Interaction detection (70 interactions) | **61 proven live end to end**, 9 marked with reasons — 0 unaccounted |
| Auto Heal recipes | 52 of 70 interactions have a heal recipe; the rest are the 5 gestures + blocked items below |
| Heal Preview (show-before-apply) | Built, tested, hand-verified in the UI |
| Manager approval gate | Built, tested, proven live (editor request → admin approve & run) |
| Rollback | Proven live and repeatedly — property always returns to zero rules |
| Scheduled re-check | Enabled and fired live; records a verification proof per heal |
| Backend test suite | Green (see §7) |
| Branch | `feature/aep-heal-preview-merged-develop`, merged with the latest `develop` |

---

## 3. The demo (about 5 minutes)

1. **Audit** the site → results show *Accurate* rows (already tracked) and *Dark Data* rows
   (invisible to Adobe). Adobe's property is empty at this point — verifiable in the published
   library (`rules:[]`).
2. **Editor** ticks a Dark Data row and clicks *Auto Heal Now* → a **request is filed**, nothing
   is deployed. (Editors can never touch Adobe.)
3. **Admin** opens *Approvals* → *Approve & Run* → the **Preview** appears: every rule and data
   element it will create, in plain language, with *Confirm & Apply* / *Cancel*. Cancel writes
   nothing.
4. **Confirm** → the rule is created in Adobe and the library is published. Show it in Adobe
   Launch, and in the browser's network tab: the event fires with the correct type, the clicked
   element's name, and the click value.
5. **Scheduled re-check** visits the page later and records whether the heal is still firing.
6. **Rollback** → the rule is removed, the library republished, and the page verified silent.
   The property is back to `rules:[]`.

**Guarantee worth stating out loud:** the plan shown in the Preview is the plan that runs. The
system fingerprints it and refuses to proceed if anything changed in between.

---

## 4. Interaction coverage (70 total)

**61 closed** — each proven with a full cycle: the audit correctly reports it as missing, the heal
deploys, the audit then reports it as tracked, the rollback removes it, and the page is verified
silent again.

**9 marked, with the honest reason:**

| Interaction | Why it is not closed |
|---|---|
| Swipe, Drag and drop, Pinch zoom, Pull to refresh, Long press | Adobe's Core extension provides **no touch triggers at all** (verified against all 33 available). These need custom code and a real device — recommended **out of scope** for this phase. |
| Form | The heal recipe is **proven working**, but the audit's form simulator produces no network traffic, so the row cannot flip. The simulator is owned by another team member. |
| Pop up interaction, Hero banner interaction | The discovery step never maps these elements to their category (colleague-owned placement mapping covers 3 of 8 slots). |
| Horizontal scroll | A scroll-**depth** rule genuinely cannot detect sideways movement; it needs its own signal. Marking it green would be a false pass. |

---

## 5. Notable defects found and fixed by live testing

These were invisible to unit tests and only surfaced by running against real Adobe:

- **Hover tracking never worked.** The rule shipped a delay of 0 where Adobe requires at least 1,
  so the trigger never armed. One value changed — all five hover interactions started working, and
  the long-standing "hover needs a real mouse" theory was retired.
- **Events were sent without the clicked element's name**, so correct tracking still failed the
  audit. Rules now resolve and send the control's name.
- **The click metric carried a serialized object instead of the value 1**, which the strict
  comparator rejected.
- **Exit links (phone / WhatsApp) poisoned their browser tab** — after one such click, every later
  exit-link click went silent. Each now gets a clean tab.
- **AEP heals never stored the page they targeted**, so every scheduled re-check reported
  "unverifiable — no target URL". The URL is now persisted (found while enabling the re-check).
- **Heal records would have vanished from the UI** after the latest `develop` refactor changed the
  storage shape of the heal manifest. Caught during the merge; readers now accept both shapes.

---

## 6. Open items

| Item | Note |
|---|---|
| Gesture interactions (5) | Adobe offers no touch triggers. Recommend declaring out of scope. |
| Form / Pop up / Hero banner | Blocked on colleague-owned probe and discovery code. Needs a short conversation, not new architecture. |
| Horizontal scroll | Needs its own tracking signal (design decision). |
| Rules-from-goals — live proof | The code path is verified (goals → KPIs → metrics → events → rule payloads → deploy), but was never exercised live because the test project has **no saved goals**. Not demo-critical. |
| Re-check confidence label | The re-check confirms tracking is firing, but attributes it with *low confidence* because the shared payload element carries an earlier heal's identifier. **Tracking itself is correct** — this only affects the verification badge. Fix identified. |
| Download package | Withdrawn by JK — audit results download stays as-is; no deploy/approval log sheet. |

---

## 7. Quality

- Backend suite: green on the merge branch (2,894 passed / 0 failed at the last full run before the
  final `heal_url` commit; excludes `test_database.py`, which fails on any clean tree for
  environmental reasons).
- Frontend: type-check clean; the only failing jest suites are the ones that were already failing
  before this work began.
- Every live heal in this campaign ended with the Adobe property verified back to zero rules —
  both through Adobe's API and by re-fetching the published library.

---

## 8. Where things live

| What | Where |
|---|---|
| Per-interaction status (all 70) | `docs/AEP-Interaction-Detection-Progress.md` — final summary table |
| Manual test steps per interaction | `docs/AEP-Interaction-Manual-Test-Guide.md` |
| Heal Preview design | `docs/aep/Heal-Preview-Implementation.md` |
| Approval gate design + live run ledger | `docs/aep/Roles-Approval-Rebuild-Progress.md` |
| Evidence for every live cycle | `logs/aep-interaction-tests/<date>/` |
