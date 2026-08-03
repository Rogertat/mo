# Server-Side Pagination — Audit Dashboard (Existing API)

**Endpoint (unchanged):** `GET /api/analytics-presence-audit/dashboard`  
**Default page size:** `10`  
**Unit of paging:** one table row = one project (latest audit), matching FE `latestOnly: true`

---

## Goal

Keep the existing dashboard API. When `page` / `page_size` are sent, avoid loading `per_project_limit` audits for every project and slicing expanded rows in memory. Instead:

1. Filter projects (SQL)
2. Load **latest audit only** (`LIMIT 1`) for status / summary / sort
3. Filter + sort + **COUNT**
4. Slice the page (`offset = (page - 1) * page_size`)
5. Load up to `per_project_limit` audits **only for page projects**
6. Return pagination metadata

---

## Request examples

```http
GET /api/analytics-presence-audit/dashboard?page=1&page_size=10&per_project_limit=1&sort=newest
GET /api/analytics-presence-audit/dashboard?page=2&page_size=10&per_project_limit=1
GET /api/analytics-presence-audit/dashboard?page=1&page_size=25&q=adobe&status=completed
```

Omit `page` / `page_size` for legacy “return all” (project dropdown).

---

## Response shape

```json
{
  "count": 98,
  "total_records": 98,
  "page": 1,
  "page_size": 10,
  "total_pages": 10,
  "has_next": true,
  "has_previous": false,
  "projects": [ /* current page only */ ],
  "summary": {
    "completed": 40,
    "yet_to_start": 20,
    "cancelled": 5,
    "action_needed": 3,
    "project_count": 98,
    "row_count": 98
  }
}
```

`count` remains for backward compatibility; prefer `total_records`.

---

## Backend processing order

### Fast path (`sort=newest|oldest`, no status / action_needed / health sort)

1. Receive request  
2. Validate `page` / `page_size` via `normalize_page_params`  
3. Apply project search / filters in SQL (`build_project_filter_statement`)  
4. `COUNT` matching projects  
5. `OFFSET/LIMIT` page projects only  
6. Load audits **only for page project IDs**  
7. **Page 1 only:** summary via one SQL join (`compute_analytics_presence_dashboard_summary`) — latest audit meta for filtered projects, no full Project ORM load and no chunked UNION for all IDs  
8. **Page > 1:** `summary_deferred: true` (FE keeps prior card totals)  
9. Serialize page + `pagination_meta` + summary  

### Slow path (status filter, action_needed, or health sort)

Still loads lite latest-audit meta for all filtered projects in memory, then filters/sorts/pages.

Helpers: `backend/util/pagination.py`, `db/query/analytics_presence_queries.py`.

---

## Frontend (`AuditDashboard`)

| State | Role |
|-------|------|
| `currentPage` | Current page (default `1`) |
| `pageSize` | Page size (default `10`; options `10/25/50/100`) |
| `totalCount` | `total_records` / `count` from API |
| `totalPages` | `total_pages` from API |
| `tableRows` | Current page rows |
| `isTableLoading` | Loading flag |

On filter / search / sort / page-size change → reset to page `1` and refetch via existing `AuditApiService.getAuditDashboard`.

Table call uses `per_project_limit: 1` so page size maps 1:1 to visible rows.

---

## Flow

```
User → AuditDashboard → AuditApiService.getAuditDashboard
  → GET .../dashboard?page&page_size&...
  → FastAPI get_analytics_presence_audit_dashboard
  → COUNT + page projects + page audits
  → page 1: SQL summary join (latest meta only)
  → JSON → table + ProjectPagination + summary cards
```

---

## Why this is better than before

| Before | After |
|--------|-------|
| Page 1 loaded all Project ORM rows + chunked UNION audits for summary | One SQL join for latest-audit meta; aggregate in-process |
| Fetch up to 30 audits × all projects | Full audit payload only for current page |
| Expand to many audit-run rows, heap-slice | One row per project; `page_size` = table rows |
| Large JSON / slow responses | Page-sized `projects` array |

---

## Related code

- Backend: `controllers/base_controller.py` → `get_analytics_presence_audit_dashboard`
- Summary SQL: `db/query/analytics_presence_queries.py` → `compute_analytics_presence_dashboard_summary`
- Pagination helpers: `util/pagination.py`
- Frontend table: `frontend/components/audit-dashboard.tsx`
- API client: `frontend/lib/audit-api.ts` → `getAuditDashboard`
- UI: `frontend/components/project-pagination.tsx`
