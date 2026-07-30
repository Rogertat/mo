# Playwright Baseline Benchmarks

This folder freezes the pre-CDP baseline contract for the current audit runtime
and holds Phase 7 CDP Deep Scan acceptance templates.

## Purpose

- Compare later CDP Deep Scan / Page Scan improvements against measured baseline data
- Record workload shape and environment without storing secrets
- Keep the 800-page target clearly labeled as unproven until a representative site is benchmarked

## Expected workloads

| Workload label | Shape | Required measured runs |
|----------------|-------|------------------------|
| `page-like-1` | Page Scan, 1 URL | 3 |
| `page-like-5` | Page Scan, 5 URLs | 3 |
| `presence-10-pages` | Deep Scan, 10 pages | 3 |
| `presence-50-pages` | Deep Scan, 50 pages | 3 |
| `tag-scan-parser-throughput` | Tag Scan parser fixture throughput | 3 |

## Phase 7 CDP Deep Scan templates

| File | Pages | Notes |
|------|-------|-------|
| `cdp-deep-scan-50.json` | 50 | Synthetic template until measured |
| `cdp-deep-scan-200.json` | 200 | Synthetic template until measured |
| `cdp-deep-scan-800.json` | 800 | Synthetic; SLA provisional per Phase 0 ADR |

`capture_mode: synthetic_fixture` does **not** satisfy the Phase 7 exit gate. Replace
runs with measured CDP durable Deep Scan captures (or document an ADR-revised target).

## Capture workflow (Phase 0 / E0-S1)

From the repository root:

```powershell
cd backend

# Check capture progress
python scripts/capture_playwright_baseline.py --status

# Record a measured run from a completed audit payload JSON
python scripts/capture_playwright_baseline.py `
  --workload page-like-1 `
  --from-audit-json path\to\audit_payload.json `
  --test-site "public demo site (no auth)"

# Schema validation only (synthetic fixture — not for cutover)
python scripts/capture_playwright_baseline.py --workload page-like-1 --synthetic
```

Measured runs must use `--from-audit-json` with audit `technical_details` / `evidence_summary` that include `workflow_timing` from the existing orchestrator. Do not store credentials, cookies, or customer-specific URLs in the JSON file.

## Run the Phase 0 test gate

```powershell
.\backend\scripts\run_phase0_test_gate.ps1
```

## Run the Phase 7 test gate

```powershell
.\backend\scripts\run_phase7_test_gate.ps1
```

## File rules

- `playwright-baseline.json` is machine-readable and additive — append runs, do not replace the schema
- Synthetic runs are labeled `capture_mode: synthetic_fixture` and do not count toward the required measured baseline
- Only `capture_mode: measured` runs satisfy the Phase 0 / Phase 7 measured exit criteria
