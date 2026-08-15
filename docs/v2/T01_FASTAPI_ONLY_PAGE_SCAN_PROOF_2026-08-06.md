# T01 Proof — FastAPI-only `page_scan`

Date: 2026-08-06

UI:
https://localhost:3000/audit?fromNewTab=true&projectId=731&auditSessionId=audit_6f779c68-8320-4580-a700-206108435d7d&auditType=aep_websdk&skipLoading=true

(Local UI used during capture:)
http://localhost:3000/audit?fromNewTab=true&projectId=731&auditSessionId=audit_6f779c68-8320-4580-a700-206108435d7d&auditType=aep_websdk&skipLoading=true

API used for proof:
`GET http://localhost:8000/api/analytics-presence-audit/audit_6f779c68-8320-4580-a700-206108435d7d`

Scenarios API:
`GET http://localhost:8000/api/analytics-presence-audit/967/scenarios`

## 1. Run identity (`page_scan`, in-process)

Equivalent of what `POST /api/analytics-presence-audit/run` returns for this session:

| Field | Value |
|---|---|
| `audit_id` | `967` |
| `audit_session_id` | `audit_6f779c68-8320-4580-a700-206108435d7d` |
| `project_id` | `731` |
| `scan_type` | `page_scan` |
| `page_scan_pipeline` | `cdp_direct` |
| `initial_url` | `https://citibank.com.sg/` |

Notes:

- `technical_details.scheduled` is `true`, so this run may have been schedule-triggered with in-process execution.
- It still has **no** `celery_task_id` and **no** `durable_orchestration` marker.

## 2. `analytics_presence_audits` row

| Field | Value |
|---|---|
| `id` | `967` |
| `audit_session_id` | `audit_6f779c68-8320-4580-a700-206108435d7d` |
| `project_id` | `731` |
| `overall_status` | `FAIL` (terminal finished status) |
| `health_score` | `3` |
| `celery_task_id` in `technical_details` | **absent** |
| `durable_orchestration` in `technical_details` | **absent** |

Observed `technical_details` keys (no `celery_task_id`):

- `aggregation_rejected`
- `bfs_skipped`
- `category_breakdown`
- `coverage_summary`
- `discovered_interactions`
- `discovery_source`
- `durable_progress`
- `frontier_used`
- `initial_url`
- `journeys`
- `page_collections`
- `page_scan_finished`
- `page_scan_outcomes`
- `page_scan_pipeline`
- `requested_urls`
- `scan_type`
- `schedule_id`
- `schedule_trigger_mode`
- `scheduled`
- `successful_urls`
- `validation_layers`
- `validation_summary`
- `verification_spine`

## 3. `analytics_presence_scenarios` rows

| Metric | Value |
|---|---|
| Scenario count | `139` |
| Status mix | PASS=`1`, INFO=`52`, WARN=`3`, FAIL=`83` |
| `source_url` | `https://citibank.com.sg/` |

Sample rows:

| id | status | `interaction_filter_key` | `source_url` |
|---|---|---|---|
| 132777 | PASS | `page_load` | `https://citibank.com.sg/` |
| 132778 | INFO | `click_to_top` | `https://citibank.com.sg/` |
| 132779 | WARN | `button_click` | `https://citibank.com.sg/` |
| 132780 | FAIL | `button_click` | `https://citibank.com.sg/` |
| 132781 | FAIL | `button_click` | `https://citibank.com.sg/` |
| 132782 | INFO | `text_link` | `https://citibank.com.sg/` |
| 132783 | INFO | `logo_home` | `https://citibank.com.sg/` |
| 132784 | INFO | `click_phone` | `https://citibank.com.sg/` |

`interaction_filter_key` sample present in this audit:

`page_load`, `click_to_top`, `button_click`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `card_click`, `image_click`, `popup`, `hero_banner`, `hover`, `hover_dropdown`, `hover_zoom`, `scroll`

## Verdict

Audit **967** is a finished `page_scan` (`cdp_direct`) with **no** `celery_task_id`, and **139** scenario rows exist in `analytics_presence_scenarios`.
