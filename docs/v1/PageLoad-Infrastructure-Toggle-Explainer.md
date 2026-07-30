# The "Show infrastructure / Page Load issues" checkbox — what it is, in plain words

**Written:** 2026-07-07, during the page-view auto-heal hand-test.
**Where you see it:** Audit wizard → step 3 (Interaction) → appears automatically the moment
you tick **"Page Load"** under **Page Lifecycle Interactions**.

---

## 1. Two different kinds of checks

The audit can check two different kinds of things:

| Kind | Question it answers | Examples |
|---|---|---|
| **Interaction checks** | "When a *visitor does something*, is it tracked?" | click a button, submit a form, pick a dropdown option, scroll |
| **Infrastructure / Page Load checks** | "Is the *page itself* set up correctly, before anyone touches anything?" | Is the AEP SDK (alloy) present? Is the datastream config ID set? Does a **page view** event fire on load? Is the 404 error page tagged? |

"Page Load" is not something a visitor *does* — the page loads by itself. That's why these
checks are grouped separately and called **infrastructure**.

## 2. What the checkbox does

> **"Show infrastructure / Page Load issues in results"**

It controls only one thing: whether the infrastructure rows are **shown in the results
table**.

- ✅ **Ticked** → rows like "AEP Page View", "window.alloy present", "AEP Config ID",
  "404 Error Page Tagging" appear in the results — including their **Auto Heal Now** buttons
  where applicable.
- ❌ **Unticked** → the checks still run in the background, but those rows are **hidden**
  from the results table (the UI's own wording: "run Page Load checks but hide
  infrastructure rows in results").

It ticks **itself** automatically when you select "Page Load" — that is by design, because
selecting Page Load almost always means you *want* to see those rows.

## 3. When to keep it ticked / untick it

- **Keep it ticked** whenever you selected Page Load on purpose — especially for the
  **page-view auto-heal test**: the "AEP Page View" row (with its Auto Heal Now button) only
  appears in the results if this is ticked. Unticked = no row = no heal button = test
  impossible.
- **Untick it** only if you're running a big mixed audit (many interaction types at once) and
  you want the results table to show *user-interaction* issues only, without the page-setup
  rows mixed in.

**Rule of thumb: if you don't have a specific reason to untick it, leave it ticked.**

## 4. Verified example (2026-07-07, xerabank contact.html)

Page-Load-scoped audit with the box ticked returned 5 rows:

1. window.alloy AND Launch present → Accurate (SDK is on the page)
2. AEP /interact or /ee requests → Accurate (2 — the SDK's identity bootstrap calls on load;
   **not** page views)
3. **AEP Page View → Dark Data + Auto Heal Now** (the page fires no real page-view event —
   confirmed root cause: the "Xerabank Baseline - Page View sendEvent" rule exists on the
   Adobe property but was never included in any built library, so it never ships to the site)
4. AEP Config ID → Accurate (datastream e18ceda4-…)
5. 404 Error Page Tagging → Dark Data (true finding, but a separate feature family — its AEP
   heal path is unverified; deliberately not healed during the 5-type hand-test campaign)

## 5. For developers (symbols, not line numbers)

- Frontend: `frontend/components/ui/audit-wizard-interaction-picker.tsx` — the checkbox is
  `showInfrastructureIssues`; it auto-syncs via `syncInfrastructureToggle` whenever an
  infrastructure key (like `page_load`) enters/leaves the selected scope. Category grouping
  comes from the DB-backed filter registry (`/api/audit/interaction-filters`).
- The `aep_page_view` scenario gets its `page_load` scope key from the DB mapping table
  (`scenario_filter_key`: `aep_page_view → page_load`), not from a hardcoded stamp in
  `aep_websdk_audit_engine.py`.
