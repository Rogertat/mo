# T15 — Intermediate Deep Scan page data visible in UI (durable gap)



**Status:** Done  

**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)



**Problem (doc):** In-process Deep live-persists scenarios via `_persist_completed_url_live`; durable `scan_page_task` only stages `audit_page_collections` until aggregate — Live Results can be empty until finish.



## Work



- After successful `persist_page_collection_to_audit` in `scan_page_task`, call shared “persist one URL live” (same as orchestrator live helper / T10).

- Stamp audit: `live_partial=true`, `completed_urls`/`total_urls`, keep `overall_status=RUNNING`.

- Keep final `persist_finish_scenario_rows` as replace-all.

- Do not finish status mid-run; do not rely only on Redis/WS.



## Definition of done



- Durable Deep with durable on: after N pages, scenarios API returns those URLs while status still RUNNING.

- UI Live Results fills page-by-page.

- Finish still authoritative.



## Proof of done



- DB after ~3 pages: `analytics_presence_scenarios` rows for those `source_url`s; audit `evidence_summary.completed_urls == 3`, `live_partial == true`, status RUNNING.

- API screenshot: `GET .../scenarios` during run.

- UI screenshot: Live Results showing 3 pages before 100%.

- After complete: `live_partial` cleared; final scenario set coherent.



## Implementation notes (2026-08-07)



- Added `persist_one_url_live` in `runtime_finish.py` (uses `persist_live_scenario_rows` + stamps `live_partial` / counters / `overall_status=RUNNING`).

- Wired in `scan_page_task` after `persist_page_collection_to_audit`, before `ledger.complete` (counters = completed+1 / page_count).

- Finish still clears `live_partial` via existing `persist_finish_scenario_rows` / finish spine (`evidence_out.pop("live_partial")`).

- Proof (unit): `tests/test_live_partial_durable_t15.py`

  - `test_persist_one_url_live_writes_scenarios_and_stamps_running`

  - `test_persist_one_url_live_skips_cancelled`

  - `test_scan_page_task_calls_persist_one_url_live`

  - Also green: `test_scenario_writers_t10.py`, `test_live_partial_url_seed.py` (9 passed).

- Gap vs full PoD: no live DB/API/UI screenshots in this environment; code path + unit proof only.


