# QA & Validation Playbook

**Version:** 1.0.0
**Date:** 2026-07-02
**Audience:** QA engineers, analytics leads, on-call engineers.
**Goal:** Exhaustive test plan, debug recipes, observability hooks and
rollback procedure for the 11-event taxonomy.

---

## 1. Test matrix (per interaction × per platform)

For every interaction in the taxonomy the QA run must execute the test cases
below. Each cell should be marked ✅ / ❌ in the QA sheet. **All cells must
be ✅** before sign-off.

| # | Test case | Form Load | Form Start | Form Complete | Form Steps | Form Abandon | Completion Time | Validation Error | Campaign Click | Search w/ | Search w/o | Search Click |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T01 | Fires on real interaction | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T02 | All required fields populated | ✓ | ✓ | ✓ | ✓ | ✓ | ✓+ms | ✓+`validationError` | ✓ | ✓ | ✓ | ✓ |
| T03 | Correct event key spelling | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T04 | Link beacon for events marked | — | — | — | — | ✓ | — | — | ✓ | — | — | ✓ |
| T05 | No double-fire under 5s | ✓ | ✓ | ✓ | per-step | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T06 | DLV reflects exact value (no quotes) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T07 | Visible in GTM Preview / Launch Debugger | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T08 | GA4 event received in DebugView | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T09 | Adobe Analytics event received in Reports | ✓ | ✓+event8 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T10 | Counter increments in expected property | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| T11 | Comparator reports zero gaps | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

> **T07–T09** are platform-specific and require both Preview mode (GTM) and
> Adobe Experience Platform Debugger / `s_debug` URL parameters.

---

## 2. Field-by-field validation expressions

The comparator at `backend/services/tracking_contract_comparator.py`
evaluates each beacon against `required_field_paths`. QA can re-run the same
checks via curl + jq from the command line:

```bash
curl -s "$BASE/api/tracking/contracts/preview?platform=gtm&key=form_load" | \
  jq '.expected_datalayer_push.form'
# expected output:
# {
#   "name": "<Form Name>",
#   "category": "<Form Category>",
#   "applicationStatus": "<Application Status>",
#   "fieldAbandonment": "<Field Abandonment>",
#   "validationError": "<Validation Error Name with Field Name>"
# }
```

A gap is reported when observed beacons differ from the expected payload.
The structure of the gap report:

```json
{
  "interaction_filter_key": "form_load",
  "platform": "adobe_launch",
  "gap_code": "missing_field",
  "missing_fields": ["form.completionTimeMs"],
  "observed_payload": { "...": "..." }
}
```

---

## 3. Debug recipes

### 3.1 GTM Preview walkthrough

1. Open GTM container → **Preview** → enter URL → **Start**.
2. On the page, walk through the form lifecycle.
3. Each event appears in the **Events** tab. Click → see **DLV** values.
4. **Tags** tab confirms the corresponding GA4 Event tag fired.

### 3.2 Adobe Debugger walkthrough

1. Open Chrome → Adobe Experience Platform Debugger → select property.
2. Filter to **AppMeasurement** (or **AEP Web SDK**).
3. Network tab → confirm `pe=lnk_o` for `formAbandonment`,
   `internalcampaignClick`, `searchresultClick`.
4. Verify `eVar40`–`eVar43`, `eVar46`, `eVar20`–`eVar23`, `eVar50` populate.

### 3.3 Network capture

Use **Network** tab → filter `/ss/` (Adobe) or `/g/collect` (GA4) to verify
beacon transport and payload across both vendors:

| What to look for | Adobe | GA4 |
|---|---|---|
| URL path | `/b/ss/<rsid>/0/` | `/g/collect` |
| POST body shape | URL-encoded query string | JSON payload via `sendBeacon` |
| `pe=` param | `lnk_o` for link events (none for t()) | n/a |
| Required fields | `events`, `eVar40`–`eVar43`, `eVar46` | `en=form_load`, `ep.<param>=<value>` |

### 3.4 Console-sniffer recipe

The dev-only snippet from
[07-Implementation-Cookbook.md §6](./07-Implementation-Cookbook.md) prints every
push to the console. Combined with the Console filter `formLoad` you can
audit at runtime which fields are missing without launching a debugger.

### 3.5 Curl smoke test against the Live environment

```bash
# Pull the expected contract and assert structure
curl -s "$BASE/api/tracking/contracts/preview?key=internal_campaign_click" | \
  jq 'keys' | grep -q expected_datalayer_push && echo OK
```

---

## 4. Transport verification

The three link-beacon events are the most failure-prone. Use this checklist
**per deploy**:

1. **Adobe LiveTrace / Network capture**, confirm `pe=lnk_o` on
   `event44`, `event20`, `event23`.
2. **GA4 Real-Time / DebugView**, confirm the equivalent events
   `form_abandonment`, `internal_campaign_click`, `search_result_click` are
   present **without** a corresponding `page_view` for the same `client_id`.
3. **Bounce & exit rates** in Adobe should not spike after deploy compared to
   the 7-day prior baseline. A spike of >5% indicates link beacons regressed
   to page-view beacons — roll back.

---

## 5. Sampling & observability

### 5.1 Sampling rates

For QA:

- 100% sampling in Preview / DebugView.
- 100% sampling in Adobe by passing `?s_debug=1` (or query-param equivalent).
- Once signed off, fall back to **5% sample rate in production** for 7 days,
  then move to **1%** if no issues.

### 5.2 Production observability hooks

Implement these hooks in the application code:

| Hook | When | Where to log |
|---|---|---|
| `dualPush` wrapper | every push | `console.debug` in dev; structured logger in prod |
| `beforeunload` listener | unload time | capture `navigator.sendBeacon` outcome |
| `formStart` once guard | first focus | set `window.__formStarted = true` |

### 5.3 Dashboards

GA4 dashboards to wire up post-deploy:

- `form_load` count vs page-view count (should be ~1:1 for pages with forms).
- `form_complete` count vs `form_start` count (the **completion rate**).
- `internal_campaign_click` count vs `internalCampaign.slot` distribution.
- `search_with_result` / `search_without_result` ratio.

Adobe Workspace equivalent:

- `event40` – `event46` time-series (form lifecycle).
- `event20` campaign funnel.
- `event21`–`event23` search funnel.

### 5.4 Alerting

In the XDR observability stack:

- **P3 alert** — any of the 11 events has zero fires over a 24h window.
- **P2 alert** — `event44` link beacon share < 95%.
- **P2 alert** — `form_abandonment` count > 1.5 × the 30-day rolling average
  (signals an unusually high abandonment rate due to a UX issue).
- **P1 alert** — comparator parity gap rate > 1% between GTM and Adobe
  (deploy is split; see rollback § 6).

---

## 6. Rollback procedure

If a regression is detected:

1. **Identify the regression window.** Use the dashboard to capture timestamp
   of the regression start. Correlate with the GTM container version or
   Launch library version that published.
2. **GTM rollback** — Container → **Versions** → select the prior published
   version → **Publish** → check the box to skip Preview.
3. **Launch rollback** — Publishing → **Approved Library** → **Revert to
   previous** (only available for 30 days post-publish).
4. **Confirm parity** by re-running the comparator. Expect zero gaps.
5. **Incident report** — open an internal postmortem using the gap report
   from § 2 as the input artifact.

> Coordinate GTM and Launch publishes within 1 minute of each other to
> avoid split-brain. If you must publish them at separate times, ensure a
> cookie-less consent gate covers both halves.

---

## 7. Acceptance criteria (re-stated)

This mirrors [01-README.md §Acceptance gate](./01-README.md) and is the
**single source of truth** for sign-off:

| # | Criterion | Owner | Evidence |
|---|---|---|---|
| 1 | All 11 `interaction_filter_key` rows exist for both platforms | Backend | `GET /api/tracking/contracts/preview?platform=gtm&key=…` returns 11 rows |
| 2 | Comparator reports zero `missing_field` gaps in QA | Analytics | `comparator_output.json` |
| 3 | Link-beacon transport holds on three required events | Frontend | Network capture walk-through |
| 4 | Bounce rate unchanged (±5%) post-deploy | Adobe admin | Workspace dashboard |
| 5 | GA4 completion funnel matches Adobe funnel within 1% | Analytics | Cross-platform reconciliation report |
| 6 | Alerting hooks installed and silenced (not firing) | Platform | PagerDuty test event |

---

## 8. Edge case tests

Beyond the standard matrix (§ 1) the QA plan must include:

| # | Edge case | Expected behavior |
|---|---|---|
| EC01 | Two forms on one page, both filled | both `formLoad` (with distinct `form.id`), both `formStart`, both `formComplete` |
| EC02 | Submit fails server-side | no `formComplete`; `formValidationError` if validation surfaced |
| EC03 | Submit goes off-domain | `formComplete` still fires; link-tracking recommended |
| EC04 | Ad-blocker active | GA4 may not fire `gtm.dom`; use a manual fallback push |
| EC05 | Cookie-less user | both platforms still fire; behaviour identical |
| EC06 | Browser refresh after form start | do NOT fire `formAbandonment`; `formStart` may re-arm |
| EC07 | User returns within 30s of abandonment | both `formAbandonment` AND later `formComplete` valid |
| EC08 | Search autocomplete (no submit) | do NOT fire `searcheswithResult` until results view reached |
| EC09 | Multi-step form with skipped steps | `formStepsComplete` fires only for visited steps |
| EC10 | Validation error fixes itself | only the FIRST occurrence is recorded (`validationError` carries both names) |

---

## 9. Sign-off template

```text
Tracking spec version  : 1.0.0
Taxonomy covered        : 11/11 interactions
Platforms tested        : GTM, Adobe AppMeasurement
Comparator gaps         : 0
Parity delta            : <1%
Date tested             : YYYY-MM-DD
QA owner                : __________
Analytics lead          : __________
Engineering lead        : __________
Decision                : [ ] Ship   [ ] Hold
```

Save the signed PDF into `docs/tracking-discovery/datalayer/signoffs/`.
