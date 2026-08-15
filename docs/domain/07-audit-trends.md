# Screen: Audit Trends / Periodic Analysis (`/audit-trends`, `/audit-trends/:projectId`)

**Page:** `frontend/app/audit-trends/page.tsx`  
**Routes:** `/audit-trends` (picker / prompt) and `/audit-trends/:projectId` (project-scoped charts)  
**Libs:** Recharts line charts; `date-fns` range helpers  
**Data:** read-only — `ProjectsApi.getProjects` / `getProjectById`, `AuditApiService.getProjectAudits`  
**Entry:** in-page project selector, or Audit Results / dashboard → `navigate(/audit-trends/{id})`

> UI title: **Periodic Analysis**. Shows health and Johari-style pass/warn/fail trends over completed audits for one project. Does not start audits, heal, or mutate data.

**Verification (2026-08-05):** Code-path review of `page.tsx` + `get_project_analytics_presence_audits` (no dedicated e2e yet). Gaps below fixed in app code.  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Audit Trends `/audit-trends` | `/audit-trends/:projectId`
├── 0. Back navigation
├── 1. Select / change project
├── 2. Load project audits for selected project
├── 3. Date range presets (7d / 3m / 6m / custom)
├── 4. Summary metric cards + variance
├── 5. Health score trend chart
└── 6. Issue / Johari trend chart (pass / warn / fail)
```

---

## 0. Back navigation

### Flow

```
UI: Back → navigate(-1) (previous history entry)
```

### Test cases (how it must work)

- ✓ Back must leave Periodic Analysis without changing any audit or project data. *(code)*
- ✓ If the user arrived from Audit Results, Back should return to that prior page (browser history). *(code: `navigate(-1)`)*

---

## 1. Select / change project

### Flow

```
UI: project selector (always in header)
  → ProjectsApi.getProjects()
  → uniqueProjectOptions:
       dedupe by id
       collapse same display name + same prod domain → newest created / highest id
  → selecting id → navigate(`/audit-trends/{id}`, { replace: true })
  → clearing selection → `/audit-trends`
DB: projects (read)
```

### Test cases (how it must work)

- ✓ Without a `projectId`, the page must prompt the user to pick a project (or open from Audit Results). *(code)*
- ✓ Project options must not show duplicate IDs; same name+domain duplicates must collapse to one sensible option. *(code: `uniqueProjectOptions`)*
- ✓ Selecting a project must update the URL to `/audit-trends/{id}` and load that project’s trends. *(code)*
- ✓ Changing project must replace the current charts with the new project’s data (no mixed series). *(code: effect on `selectedProjectId`)*
- ✓ Invalid / non-numeric `projectId` in the URL must fail gracefully (treated as no project → prompt), not hang. *(code)*
- ✓ Unknown numeric `projectId` must show load error (API 404), not hang or fabricate chart points. *(code + API)*

---

## 2. Load project audits

### Flow

```
UI: when selectedProjectId set
  → ProjectsApi.getProjectById (website / prod URL for header link)
  → AuditApiService.getProjectAudits(projectId, { limit: 500 })  // API max
  → keep audit list in memory; filter client-side by date range
DB: project; analytics_presence_audit history (health_score, passed/warning/failed/total scenarios, created_date, overall_status)
```

### Test cases (how it must work)

- ✓ Valid project must show project website when available (header link); otherwise project name / “—”. *(code)*
- ✓ Historical audits for the project are fetched with `limit: 500` (API maximum) so range filtering is not capped at the default 50. *(code)*
- ✓ Load failure must show an error state; charts must not show fabricated points. *(code)*
- ✓ Empty audit history / empty filtered range must show empty-chart / no-data state, not a crash. *(code)*
- ✓ Loading indicator must appear while fetches are in flight. *(code)*

---

## 3. Date range presets

### Flow

```
UI: 7 days | 3 months (default) | 6 months | Custom
  → compute { start, end } from now (or custom start/end inputs)
  → Custom: startOfDay / endOfDay; if start > end → swap
  → invalid parse → fallback 3m / now
  → filter audits where created_date within [start, end]
  → rebuild chart rows + summary from filtered set
```

### Test cases (how it must work)

- ✓ Default range must be 3 months unless the user changes it. *(code: `preset` init `"3m"`)*
- ✓ Switching presets must immediately refilter points without refetching unless project changed. *(code: client filter on `allAudits`)*
- ✓ Custom range must use the chosen start/end; invalid dates fall back safely; inverted start/end are swapped. *(code)*
- ✓ Audits outside the selected window must not appear on charts or in period summary variance. *(code: `withinRange`)*
- ✓ Custom end boundary uses end-of-day so same-day audits are not dropped. *(code)*

---

## 4. Summary metric cards + variance

### Flow

```
UI: cards from filtered audits
  → Latest health score (absolute) + range / audit count
  → Accurate / Mistracked / Dark Data = first→last variance in range
       higher-is-better for pass (“Improved/Dropped”)
       lower-is-better for warn/fail (“Improved/Worse”)
       from-0 delta when previous is 0 and current ≠ 0
Note: `avgHealth` is computed in `summarize` but not shown on any card.
```

### Test cases (how it must work)

- ✓ With ≥1 audit in range, Latest health card must reflect the latest audit’s health_score. *(code)*
- ✓ Variance cards use first vs last audit **inside the selected range** (not a separate previous period). *(code: `johariVariance`)*
- ✓ With fewer than 2 points, variance must not show a false % — UI shows “Need 2+ audits”. *(code)*
- ✓ When previous value is 0 and current is non-zero, UI shows a from-0 style delta (not a meaningless %). *(code: `formatVariance`)*
- ✓ Lower-is-better metrics (warn/fail) must label a decrease as improvement and an increase as worse. *(code)*
- ✓ Absolute latest pass/warn/fail counts appear in the variance card footers as `PASS/WARN/FAIL first → last` when 2+ audits exist. *(code)*

---

## 5. Health score trend chart

### Flow

```
UI: Recharts LineChart
  → points sorted ascending by audit created_date
  → Y = health_score per audit (safeNumber → 0 if missing)
  → tooltip shows timestamp
```

### Test cases (how it must work)

- ✓ Health chart must plot one point per audit in range, ordered oldest → newest. *(code: `buildChartRows`)*
- ✓ Missing/non-numeric health must render as 0 without breaking the chart. *(code: `safeNumber`)*
- ✓ Empty range must show an empty state (“No data for selected range.”), not a misleading flat line. *(code)*
- ✓ Tooltip/axis labels must show human-readable dates. *(code: `dd MMM` / tooltip datetime)*

---

## 6. Issue / Johari trend chart

### Flow

```
UI: second LineChart
  → healthy = passed_scenarios (Accurate)
  → inconsistent = warning_scenarios (Mistracked)
  → blindSpot = failed_scenarios (Dark Data)
  → dynamic Y-axis ticks based on max counts in range
```

### Test cases (how it must work)

- ✓ Pass/warn/fail series must align to the same audit timestamps as the health chart. *(code: same `chartRows`)*
- ✓ Series values must match the audit’s passed/warning/failed scenario fields. *(code)*
- ✓ Y-axis scale must adjust so small counts remain visually separable. *(code: `johariYAxis`)*
- ✓ Empty data must show empty state consistently with the health chart. *(code)*

---

## Cross-cutting

### Test cases (how it must work)

- ✓ This screen is **read-only**: no schedule create, no audit start, no heal/rollback. *(code)*
- ✓ Deep-link `/audit-trends/{projectId}` must work on refresh (reload project + audits). *(code: `useParams` + effect)*
- ✓ Trends are derived from stored audit summaries; they do not re-run browsers or CDP. *(code)*
