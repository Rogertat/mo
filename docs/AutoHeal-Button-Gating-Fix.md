# Auto Heal button gating — what was fixed, why, and exactly how it shows in the UI

**Built:** 2026-07-07 (~02:30), same session as the 5/5 UI hand-test campaign.
**Companion docs:** `PageLoad-Infrastructure-Toggle-Explainer.md` (the audit scope where this
was found) · `AEP-Heal-Manifest-Notebook-Fix.md` (the other fix from this night).

---

## 1. What was fixed (plain words)

Before this fix, the results table showed the green **"Auto Heal Now"** button on **every**
failing row — including rows the product has **no fix recipe for**. Pressing the button on such
a row could never heal anything; it would only end in an error message.

After this fix, the scanner itself decides at audit time: for every row it writes down
*"does a fix recipe exist for this finding?"* The results screen hides the button (and the
row's Select checkbox) whenever the answer is **no**.

## 2. Why (the real case, 2026-07-07 ~01:49)

A Page-Load-scoped audit of `https://localhost:8443/contact.html` returned the row:

> **404 Error Page Tagging** · Dark Data / Partial Dark ·
> "No soft 404 landing page found (hard 404 response)." · **[ Auto Heal Now ]**

That finding is TRUE (the site returns a bare error for broken links), but it is **not
auto-fixable**: the repair starts with *building an actual "page not found" page on the
website* — web-developer work outside Adobe — and only then could tracking be added. The AEP
heal catalog (`backend/services/aep_heal_plan.py`) has **no 404 recipe**, so the button was a
dead end. Same story for the other infrastructure rows (SDK presence, config ID, stability)
whenever they fail.

## 3. Exactly how it shows in the UI (exact words)

Using the real Page-Load audit of contact.html as the example — **nothing changes on any row
except the unhealable ones:**

| Row (exact title shown in UI) | Issue Type shown | BEFORE the fix | AFTER the fix (new audit) |
|---|---|---|---|
| `window.alloy AND Launch (_satellite)` | Accurate | — | — (unchanged) |
| `AEP /interact or /ee Requests` | Accurate | — | — (unchanged) |
| `AEP Page View (web.webPageDetails.pageViews.value=1)` | Dark Data / Partial Dark | **[ Auto Heal Now ]** | **[ Auto Heal Now ]** (unchanged — recipe exists) |
| `AEP Config ID (datastream)` | Accurate | — | — (unchanged) |
| `404 Error Page Tagging` | Dark Data / Partial Dark | **[ Auto Heal Now ]** ← the bug | **—** (button gone; Select checkbox gone) |

In detail, on a row with no recipe:

- The **AUTO HEAL** column shows the grey em-dash **"—"** (the same empty-cell mark used on
  Accurate rows) instead of the green outlined button labelled **"Auto Heal Now"**.
- The **SELECT** column checkbox disappears too (you can't bulk-select an unhealable row).
- Everything else on the row stays: the **"Dark Data"** issue-type badge, the
  **"Partial Dark"** pill under it, the Detail text (e.g. "No soft 404 landing page found
  (hard 404 response)."), evidence, and the Heal Status "—".
- The row still counts as an issue in the score and in the **"Analytical Issues by
  Category"** cards (e.g. "Error Detection — 1 issue"). The finding is real; only the
  impossible button is removed.

**Which rows lose the button in practice** (AEP audits): `404 Error Page Tagging`,
`window.alloy AND Launch (_satellite)`, `AEP /interact or /ee Requests`,
`AEP Config ID (datastream)`, tracking-stability rows — i.e. infrastructure findings.
**Every interaction row keeps it**: clicks/CTA, all five form phases, dropdown, scroll,
page view, search, hover, location, commerce.

## 4. When you will (and won't) see the change

- **New audits only.** The yes/no stamp is written when an audit runs. Audits saved before
  this fix have no stamp, so their rows keep the old behavior — by design (we never rewrite
  stored results).
- **Backend restart required** once after pulling the change (`cd backend` →
  `.\venv\Scripts\python.exe main.py`) — the backend has no auto-reload.
- Other platforms (Adobe Launch / GTM audits) are untouched: only the AEP scanner writes the
  stamp, and the UI only reacts when the stamp is explicitly "no".

## 5. What exactly changed (symbols, not line numbers)

| File | Change |
|---|---|
| `backend/services/aep_heal_plan.py` | **NEW** `stamp_heal_supported(scenarios)` — sets `heal_supported` on each scenario row from `aep_scenario_is_healable` (recipe resolution: exact → alias → keyword; infrastructure ids resolve to none). Pre-set flags are preserved. |
| `backend/services/aep_websdk_audit_engine.py` | One call at the end of scenario assembly (right after `_add_scoped_no_target_rows`): every row from every source (generated, CTA, probes, 404, search, scroll subtypes, no-target) gets stamped. |
| `frontend/lib/audit-results-filters.ts` | `AuditTableRow` gains optional `heal_supported`; `buildUrlGroupTableRows` passes it through from the stored row. |
| `frontend/components/audit-results-real.tsx` | `showHealNow` (which also drives the Select checkbox) now requires `row.heal_supported !== false` in addition to status FAIL/WARN. |
| `backend/tests/test_aep_heal_plan.py` | +2 tests: stamping per scenario id (healable vs infrastructure) and preserve/tolerate edge cases. |

Colleague-owned code untouched (`audit-heal-possibility.ts` pills logic unchanged — the
"Partial Dark" pill still appears; it describes the finding, not the button).

**Verified:** backend suite **2066 passed / 0 failed / 10 skipped**
(`backend/pytest-heal-supported.txt`); `npm run build` clean.

## 6. Known caveat (deliberate, unchanged behavior)

Tier-2 "correct firing" findings (duplicate events / excessive firing) DO have catalog
recipes, so they keep the button — but their **live** correction path is still
`NotImplementedError` (deliberately deferred; see the interaction status doc items 13–14).
Whether to also hide the button there until Tier-2 ships is a product decision, not taken in
this fix.

## 7. How to remove this fix (if ever asked)

1. Delete `stamp_heal_supported` from `backend/services/aep_heal_plan.py` and its call +
   comment in `aep_websdk_audit_engine.py` (search "stamp_heal_supported").
2. In `frontend/components/audit-results-real.tsx`, restore
   `const showHealNow = status === "FAIL" || status === "WARN"`.
3. Optionally drop the `heal_supported` field from `AuditTableRow` and the passthrough in
   `buildUrlGroupTableRows` (harmless if left).
4. Delete the 2 stamp tests at the end of `backend/tests/test_aep_heal_plan.py`.
5. Run the suite (expect 2 fewer passed) — stored audits need no migration in either
   direction; the stamp is just an extra JSON key.
