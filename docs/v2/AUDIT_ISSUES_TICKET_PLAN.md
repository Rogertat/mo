# Audit Queue / Interaction Filter — Ticketed Implementation Plan

Source of truth: [AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md](./AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md) (all Q/A under Issues, plus redundant/duplicate inventories and cleanup priority).

Ticket specs live in [audit-issues-tickets/](./audit-issues-tickets/).

## Status overview

| Ticket | Title | Status | Spec |
|---|---|---|---|
| T01 | FastAPI-only defaults/docs + proof without Celery | **Done** | [T01](./audit-issues-tickets/T01_fastapi_only.md) |
| T02 | Queue not draining | **Cancelled** | — |
| T03 | Watchdog thin guardian | **Cancelled** | — |
| T04 | Durable vs in-process mode markers/docs | **Done** | [T04](./audit-issues-tickets/T04_durable_mode.md) |
| T05 | Deep truncation visibility + budget/target alignment | **Done** | [T05](./audit-issues-tickets/T05_deep_caps.md) |
| T06 | SPA runtime consent/wait hardening | **Done** | [T06](./audit-issues-tickets/T06_spa.md) |
| T07 | CMS variance consent/waits + fixtures | **Done** | [T07](./audit-issues-tickets/T07_cms.md) |
| T08 | Performance cost model | **Cancelled** | — |
| T09 | `interaction_filter_key` classifier + write-time only | **Done** | [T09](./audit-issues-tickets/T09_filter_key.md) |
| T10 | Collapse scenario writers to live+finish helpers | **Done** | [T10](./audit-issues-tickets/T10_scenario_writers.md) |
| T11 | Thin Beat; single schedule start path | Pending | [T11](./audit-issues-tickets/T11_thin_beat.md) |
| T12 | Align manual Page with shared finish/keys (keep in-process) | Pending | [T12](./audit-issues-tickets/T12_align_paths.md) |
| T13 | Remove unnecessary production layers | Pending | [T13](./audit-issues-tickets/T13_cut_complexity.md) |
| T14 | Promote fixtures/oracle gaps only | **Done** | [T14](./audit-issues-tickets/T14_promote_experiments.md) |
| T15 | Durable per-page live scenario persist for UI | **Done** | [T15](./audit-issues-tickets/T15_live_partial.md) |
| T16 | Merge redundant/duplicate files | **Done** | [T16](./audit-issues-tickets/T16_merge_dupes.md) |

## Cancelled tickets

- **T02** — Queued audit job not picked up / queue not reducing
- **T03** — Watchdog is a guardian for RUNNING durable audits
- **T08** — Queued page jobs / webpage audits are performance-extensive

Shared redispatch/top-up merge that was sketched under T03 stays only in **T16** (merge redundant/duplicate files). No separate watchdog or queue-health tickets.

## Locked decisions (from doc)

- Manual `tag_scan` / `page_scan` stay **in-process** via `ScanRouter` ([scan_router.py](../../backend/core/audit/scan_router.py)). Do **not** force manual Page onto Celery.
- Durable remains Deep/Page **execution mode**, gated by `AUDIT_DEEP_DURABLE_ORCHESTRATION`; default stays **off**.
- Experiments stay **reference-only**; never import `experiments/` from production runtime.
- Canonical scenario table write target: `persist_finish_scenario_rows` / `prepare_scenario_db_kwargs` in [runtime_finish.py](../../backend/core/audit/aggregation/runtime_finish.py).
- One schedule timer by default for FastAPI-only installs: keep `AUDIT_SCHEDULE_API_LOOP_ENABLED=1`, set `AUDIT_SCHEDULE_BEAT_ENABLED=0` unless durable workers are intentionally deployed (health check already warns when both off — [audit_schedule_health.py](../../backend/core/jobs/audit_schedule_health.py)).

## Style rules (every ticket)

- Keep files small; minimal edits; simple code.
- No new `try`/`except`.
- No comments longer than 8 words.
- No imports inside functions.
- Max 1 log/print per function (prefer 0).
- No nested function definitions.
- Remove unused vars/imports/unreachable code.
- No new validations.
- Do not big-bang replace production with experiment PoC runners.

## Recommended ticket order (ascending blast radius)

```mermaid
flowchart LR
  T01[T01 FastAPI-only]
  T04[T04 Mode clarity]
  T05[T05 Deep caps]
  T06[T06 SPA variance]
  T07[T07 CMS variance]
  T14[T14 Promote fixtures]
  T15[T15 Live partial durable]
  T09[T09 Filter key]
  T16[T16 Merge dupes]
  T10[T10 Scenario writers]
  T11[T11 Thin Beat]
  T12[T12 Align paths]
  T13[T13 Cut complexity]
  T01 --> T04 --> T05
  T06 --> T07
  T14 --> T15 --> T09 --> T16 --> T10
  T10 --> T11 --> T12 --> T13
```

## Cross-ticket test / proof matrix

| Ticket | Primary DB tables to screenshot | UI / API |
|---|---|---|
| T01 | `analytics_presence_audits`, scenarios | `/run` without workers |
| T04 | `technical_details` markers | side-by-side JSON |
| T05 | truncated flags, page counts | depth/cap comparison |
| T06–T07 | scenarios + evidence | SPA/CMS fixtures; T06 live PoD: audit **1015** (Citi AEP) + crawl logs `…_8e5f7da7*` — see [T06_spa.md](./audit-issues-tickets/T06_spa.md) Verified evidence |
| T09–T10 | `interaction_filter_key` column | API == DB |
| T11 | one audit per schedule fire | Beat vs API loop |
| T12 | schema parity two modes | manual vs scheduled |
| T13–T16 | fewer writers / dead code gone | smokes |
| T15 | live scenarios mid-run | Live Results poll |

## Explicit non-goals (all tickets)

- Big-bang replace with `experiments/cdp-arch` CLI runner.
- Force Tag Scan through page CDP.
- Flip durable ON globally without workers/watchdog proven.
- Delete Playwright / dual finish without separate checklist epic.
- Treat “click every button” as product parity.
- T02 queue-drain health work, T03 watchdog rewrite, T08 performance tuning (cancelled).
