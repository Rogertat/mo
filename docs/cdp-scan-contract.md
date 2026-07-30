# CDP Scan Contract

This document freezes the shared language and compatibility rules used across backend, frontend, and exports during the scan-type migration.

## Approved scan types

- `page_scan`
- `deep_scan`
- `tag_scan`

## Compatibility mapping from `audit_depth`

- Legacy requests without `scan_type` keep existing behavior.
- `deep_scan` maps to legacy `audit_depth="all"`.
- `tag_scan` maps to legacy `audit_depth="single"`.
- `page_scan` maps to selected-page execution only:
  - `single` means the project entry/current page
  - `manual_entry` means 1 to 5 selected URLs

## URL normalization

- `url` remains the canonical request field.
- `entry_url` may be accepted as an alias, but both must normalize to the same target.
- Page Scan selected URLs are normalized and deduplicated before execution.
- Deep Scan discovery may add normalized rendered/seed URLs to the declared inventory.

## Production interaction policy

Allowed by default:
- page load
- bounded scroll
- non-destructive click interactions
- approved journey steps within allowed domains

Blocked by default:
- purchase / checkout / payment
- delete / remove
- logout / sign out
- upload
- account changes
- external navigation
- `mailto:` and `tel:`
- unknown submit / confirmation actions

## User-facing completion labels

- `complete` → `Scan complete`
- `partial` → `Scan completed with gaps`
- `failed` → `Scan could not be completed`
- PASS/WARN/FAIL results continue to render as:
  - `Issues found`
  - `No issues found in checked scope`

## Benchmark workload freeze

Phase 0 baseline workloads:
- Page Scan baseline: 1 URL and 5 URLs
- Deep Scan legacy baseline: 10 pages and 50 pages
- Tag Scan baseline: parser throughput only, fixture-sized
