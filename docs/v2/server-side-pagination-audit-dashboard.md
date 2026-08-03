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

1. Receive request  
2. Validate `page` / `page_size` via `normalize_page_params`  
3. Apply project search / filters in SQL (`build_project_filter_statement`)  
4. Fetch latest audit per project (`per_project_limit=1` internally)  
5. Apply status / `action_needed` filters  
6. Sort (`newest` | `oldest` | `health_asc` | `health_desc`)  
7. Count filtered projects  
8. Slice page: `filtered[offset : offset + page_size]`  
9. Optionally re-fetch audits for page IDs if `per_project_limit > 1`  
10. Serialize page + `pagination_meta` + summary  

Helpers: `backend/util/pagination.py`.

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
  → SQL project filter + LIMIT 1 audits (all) + page slice + page audits
  → JSON → table + ProjectPagination
```

---

## Why this is better than before

| Before | After |
|--------|-------|
| Fetch up to 30 audits × all projects | Latest (1) for all; full limit only for page |
| Expand to many audit-run rows, heap-slice | One row per project; `page_size` = table rows |
| Large JSON / slow responses | Page-sized `projects` array |

---

## Related code

- Backend: `controllers/base_controller.py` → `get_analytics_presence_audit_dashboard`
- Pagination helpers: `util/pagination.py`
- Frontend table: `frontend/components/audit-dashboard.tsx`
- API client: `frontend/lib/audit-api.ts` → `getAuditDashboard`
- UI: `frontend/components/project-pagination.tsx`
