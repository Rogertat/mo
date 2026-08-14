# Audit page API endpoints
_Exported on 8/13/2026 at 17:47:35 GMT+5:30 from Cursor (3.13.25)_

---

**User**

- Check @frontend/app/audit/page.tsx for the component that gets rendered when the audit is complete, and the project ID etc. are in the query strings.
- In particular, I'm looking for the API endpoints that are used to populate the "Total Pages" metric and the tables, which should have 1 table per URL.

---

**Cursor**

I'll inspect the audit page's completed-state UI and trace which API calls feed "Total Pages" and the per-URL tables.

The completed view is `AuditResults` from `audit-results-real`. I'll trace that component for the Total Pages and per-URL table API calls.

When the audit is complete and query params are present, `page.tsx` renders **`AuditResults`** from `@/components/audit-results-real` (or `MultiPlatformAuditResults`, which wraps the same component per platform).

```1110:1119:frontend/app/audit/page.tsx
        {view === "results" && !isMultiPlatformView ? (
          <AuditResults
            onBack={isLiveResults ? handleBackToProgress : handleBackToDashboard}
            auditId={currentAuditId ?? undefined}
            auditSessionId={currentAuditSessionId ?? undefined}
            projectId={resolvedProjectId}
            preferredAuditType={chosenAuditType || activePlatform || undefined}
            isLive={isLiveResults}
            onRunFinished={handleCompletionNavigation}
          />
```

Relevant query params: `auditId`, `auditSessionId`, `projectId`, `skipLoading`, `auditGroupId`, `activePlatform`, etc.

### API endpoints that populate results

Two primary reads in `AuditResults`:

| Purpose | Client method | Endpoint |
|--------|----------------|----------|
| Audit record (metrics fields, `technical_details`, etc.) | `AuditApiService.getAuditById` / `getAuditBySessionId` | `GET /analytics-presence-audit/by-id/{auditId}` or `GET /analytics-presence-audit/{sessionId}` |
| Per-check rows used for tables | `AuditApiService.getAuditScenarios` | `GET /analytics-presence-audit/{auditId}/scenarios` |

`projectId` is passed through for heal/deploy/project details; it is **not** the source of “Total Pages” or the URL tables.

### “Total Pages Scanned”

Derived client-side from the **audit record** (`evidence_summary` / `technical_details`), not from a separate pages API:

```4929:4936:frontend/components/audit-results-real.tsx
    const totalPagesScanned =
      Number(evidenceSummary.requested_pages) ||
      Number(evidenceSummary.total_pages_scanned) ||
      Number(coverageSummary.urls_declared) ||
      requestedUrls.length ||
      urlGroups.length ||
      0;
```

Priority: `requested_pages` → `total_pages_scanned` → `coverage_summary.urls_declared` → `technical_details.requested_urls.length` → number of URL groups.

### Tables (1 per URL)

Built client-side from **scenarios**, grouped by URL into `urlGroups` (seeded from `technical_details.requested_urls` / audit root URL, then filled from scenario source URLs). Each `urlGroup` renders as its own expandable table section.

So: **audit GET** → Total Pages; **scenarios GET** → table rows; grouping is frontend-only. There is no dedicated “pages list” endpoint used for this completed-results UI (`getAuditPages` exists elsewhere but is not used here).

---

**User**

- Check @backend/ for the logic behind these endpoints, and which tables they query to get their data
- How extensive is the rephrasing of the data from the queries before it is returned to the UI?

Be brief

---

**Cursor**

I'll trace those audit endpoints in the backend and see which tables they hit and how much the response is reshaped.


## Tables

| Endpoint | Tables queried |
|----------|----------------|
| `GET .../by-id/{auditId}` or `.../{sessionId}` | **`analytics_presence_audits`** (+ all rows from **`analytics_presence_scenarios`** for that audit) |
| `GET .../{auditId}/scenarios` | **`analytics_presence_audits`** (existence check) + **`analytics_presence_scenarios`** |

No other tables are hit for these reads. `AuditPageCollectionDB` exists for durable/live page progress but is **not** used here.

## Data flow

**Audit record endpoints** (`base_controller.py` → `_analytics_presence_audit_response`):
- Load audit row from `analytics_presence_audits`
- Load all scenario rows
- Run `build_weighted_audit_snapshot()` which **recomputes** `health_score`, `overall_status`, scenario counts, and `category_scores` from scenarios (weighted PRD scoring)
- Pass through stored JSON blobs: `evidence_summary` (includes `total_pages_scanned`, `requested_pages`) and `technical_details` (includes `requested_urls`)

**Scenarios endpoint**:
- `SELECT * FROM analytics_presence_scenarios WHERE audit_id = ? ORDER BY id`
- Light pass: `enrich_scenario_api_dict()` promotes prescriptive fields from `element_metadata` JSON to top-level keys
- Otherwise returns row fields as-is (`scenario_title`, `status`, `source_url`, `details`, `evidence`, `category`, `ui_details`, etc.)

## Rephrasing extent

**Backend: moderate for audit, minimal for scenarios.**

- **Total Pages** — not computed at read time; comes from pre-written `evidence_summary.total_pages_scanned` / `requested_pages` (set during the audit run in the orchestrator/coverage stamp logic).
- **Audit GET** — stored JSON is mostly returned as-is, but scores/status/counts are **re-derived** from scenario rows on every request.
- **Scenarios GET** — near-direct DB projection; only metadata field promotion.
- **Per-URL table grouping** — done entirely on the **frontend** (`urlGroups` memo), not the backend.

---

**User**

- Why are the audit results tables in the UI showing only one URL despite there being multiple URLs in the analytics_presence_scenarios table for audit_id=2880? This error was not there earlier.

- Give me the minimal effort fix to fix this, and also the "Total Pages" which show 1, for audit_id=2880, despite analytics_presence_scenarios having multiple URLs.

---

**Cursor**

I'll trace how URL groups and Total Pages are derived for a multi-URL audit, focusing on what could collapse audit 2880 to a single URL.

The UI seeds tables from `requested_urls` / page-count fields, not from distinct scenario `source_url`s — checking what recent save/finish paths write for those fields.

## Why

Two UI behaviors stack:

1. **Tables** seed from `technical_details.requested_urls` (else the single `audit.url`). Scenarios are then forced into those buckets via `matchScenarioUrlToRequestedBucket`.

2. That helper **collapses paths onto one URL** when `requested_urls` has one entry (or when only the host matches):

```155:157:frontend/lib/audit-url-normalize.ts
  if (requestedUrls.length === 1) {
    return normalizeAuditUrl(requestedUrls[0])
  }
```

So if audit `2880` has many distinct `source_url`s in `analytics_presence_scenarios`, but `requested_urls` / page counters were saved as **1**, every scenario lands in one table.

3. **Total Pages** prefers stored evidence first:

`requested_pages` → `total_pages_scanned` → … → never looks at distinct scenario URLs if evidence says `1`.

This is a display/grouping bug for incomplete `requested_urls` page metadata — scenarios themselves are fine.

---

## Minimal fix (frontend only — fixes 2880 without DB rewrite)

**A. `frontend/lib/audit-url-normalize.ts`**  
Remove the host-path collapse and the `requestedUrls.length === 1` fallback. Keep only exact/normalized equality (www/apex already handled by `normalizeAuditUrl`).

**B. `urlGroups` in `audit-results-real.tsx`**  
Union-seed from scenario `source_url`s; if a scenario doesn’t match a requested bucket, **create a new group** instead of dropping / remapping it.

**C. `auditMetrics.totalPagesScanned`**  
Use something like:

`Math.max(evidencePageCount, uniqueScenarioUrls, urlGroups.length)`

instead of the `||` chain that sticks at `1`.

---

Optional backend follow-up (not required to unblock UI): on finish, set `requested_urls` / `requested_pages` / `total_pages_scanned` from distinct scenario `source_url`s when that set is larger than what’s stamped. That prevents new audits from writing bad page metadata.

I'm in Ask mode — switch to Agent mode if you want this applied.

---

**User**

Implement it:

Keep it simple, minimal edits.
No try-catch.
No implicit try-catch, like if(...) raise Exception etc.
No comments.
No imports inside functions.
No print statements/logs.
No new function definitions inside function definitions.
Remove unused variables, unused imports and unreachable code.
No validations.

---

**Cursor**

Implementing the three minimal frontend fixes: URL bucket matching, urlGroups seeding, and Total Pages.

**COMPLETE**

- `matchScenarioUrlToRequestedBucket` only exact-matches; no host/single-URL collapse
- `urlGroups` keeps distinct scenario URLs instead of dropping/remapping them
- **Total Pages** uses `Math.max(evidencePages, urlGroups.length)`

**Files:** `frontend/lib/audit-url-normalize.ts`, `frontend/components/audit-results-real.tsx`, `frontend/tests/lib/audit-url-normalize.test.ts`

**Classification:** [MODERATE]

Should I continue?

