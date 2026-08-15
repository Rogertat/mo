# T14 — Promote `experiments/` logic into `backend/` with minimal edits



**Status:** Done  

**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)



**Problem (doc):** Most CDP PoC already in prod; promote gaps/fixtures only.



## Work



- Freeze rule: no runtime imports from `experiments/`.

- Copy/move fixtures + `fixture_server.py` under `backend/tests/` or `backend/tools/`.

- Nodriver smoke: page_view / click / scroll / no-beacon on localhost.

- Optional lean report adapter for [audit_oracle.py](../../../backend/tools/audit_oracle.py) behind tools-only usage.

- Optional tiny beacon summary fields in `cdp_slice/beacon.py` only if missing vs experiment.

- Keep `ScanRouter` as only `/run` branch.



## Definition of done



- Fixture suite runs without importing `experiments/`.

- Canary compare completeness/beacon evidence vs baseline recorded.

- Durable remains default off.



## Proof of done



- Test output: fixture server smoke green.

- Screenshot: oracle/lean report on fixture audit.

- Confirm `rg "experiments" backend/core backend/controllers` shows no runtime imports.



## Implementation notes



- Fixtures copied to `backend/tests/fixtures/cdp_arch/` (10 HTML pages from experiments).

- Runnable helper: `backend/tools/fixture_server.py` (serves promoted fixtures).

- Smoke: `backend/tests/test_t14_cdp_arch_fixture_smoke.py` — 3 passed (presence, HTTP serve, nodriver page_view/click/scroll/no-beacon).

- Command: `python -m pytest tests/test_t14_cdp_arch_fixture_smoke.py -o addopts=` → 3 passed in ~17s.

- `rg "experiments" backend/core backend/controllers`: only non-import string in `excel_export.py` (“experiments without IT…”); no runtime imports.

- Durable default: `AUDIT_DEEP_DURABLE_ORCHESTRATION` still defaults false via `env_defaults`.

- Optional lean report / beacon field diffs skipped — prod `extract_payload_summary` sufficient for fixture proof; ScanRouter unchanged.



### Canary vs experiment baseline



| Scenario | Baseline (experiments fixtures) | Promoted suite |

|---|---|---|

| page_view (`index.html`) | launch `/b/ss/` + gtm `en=page_view` + aep interact | same beacons observed via `CdpNetworkCollector` |

| click (`#cta-home`) | `pev2=cta_click` / gtm click | same click beacon evidence |

| scroll | scrollY evaluate only (no scroll beacon in fixture) | scroll JS returns; after ≥ before |

| no-beacon | zero analytics URLs | `beacon_count == 0` |

