# Playwright Baseline Benchmarks

This folder freezes the pre-CDP baseline contract for the current audit runtime.

Purpose:
- compare later CDP Deep Scan / Page Scan improvements against measured baseline data
- record workload shape and environment without storing secrets
- keep the 800-page target clearly labeled as unproven until a representative site is benchmarked

Expected workloads:
- Page-like runs: 1 URL and 5 URLs
- Existing presence audits: 10 pages and 50 pages
- Tag Scan parser-throughput target: fixture-based only, since there is no historic runtime Tag Scan baseline

The JSON file is intentionally machine-readable and additive. New captures should append runs instead of replacing the schema.
