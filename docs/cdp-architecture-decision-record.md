# CDP Architecture Decision Record

> **Moved:** Prefer [`docs/v2/cdp-architecture-decision-record.md`](./v2/cdp-architecture-decision-record.md) for the Phase 0 ADR with capacity worksheet, spike checklist, and numeric thresholds.

## Decision

Status: `GO for implementation`, with explicit constraints.

This repository may continue the CDP/nodriver migration for Deep Scan and Page Scan, but the brief's 800-page / 40-minute Deep Scan target is **not yet proven** and must remain a benchmark gate, not a promise.

## Approved assumptions

- Production browser target remains CDP through nodriver.
- Frontend Playwright remains test-only.
- Durable Deep Scan requires Redis/Celery-backed orchestration.
- Page Scan reuses the validated CDP page executor and does not create a second interaction engine.
- Validation must run through isolated per-run output paths, not shared global files.

## Capacity worksheet assumptions

Workload classes to measure and tune separately:
- 50 pages
- 200 pages
- 800 pages

Required active page slots:

```text
required_active_page_slots =
    ceil((page_count × measured_p95_page_seconds × retry_factor) / available_scan_seconds)
```

Starting operational defaults:
- customer-domain concurrency: `2-4`
- stale lease recovery: `visibility timeout + 30s`
- browser crash rate target: `< 0.5%`
- duplicate final writes: `0`
- data-layer required-field parity on golden fixtures: `100%`
- beacon recall against baseline: `>= 99.5%` with no missing mandatory beacon class

## Known open limitations

- Representative 800-page fixture benchmarking is still pending.
- Authenticated proxy, crash soak, and Linux production-like proof must be captured in benchmark evidence.
- Final SLA publication must wait for measured Phase 7 acceptance data.
