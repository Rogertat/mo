# Adobe Launch Tag Scan POC

Standalone proof of concept for **Adobe Launch / Adobe Tags** public-container **Tag Scan**.

Aligned with Phase 9 of [`docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md`](../docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md):
deployed-container artifact assessment with inventory, coverage ledger, evidence
correlation, and completeness gate.

Lives **outside** `backend/`. No frontend, database, or TrueMeasure API dependencies. **Python stdlib only.**

> Configuration assessment — checks deployed public Launch files.  
> Does **not** prove tags fired on live pages.  
> Tag Scan **interactions** are configured rule events/actions, not CDP page CTA execution.

## Quick start

```bash
cd launch_tag_scan_poc

# Offline demo
python run_launch_tag_scan.py --fixture

# Page with Launch embed
python run_launch_tag_scan.py https://xerabank.xerago.com/

# Direct Launch library URL
python run_launch_tag_scan.py "https://assets.adobedtm.com/.../launch-....min.js"

# JSON
python run_launch_tag_scan.py --fixture --json

# Tests
python -m unittest discover -s tests -v
```

Requires **Python 3.10+**. No `pip install` needed.

## Architecture (CDP Scan Phase 9 mapping)

```text
page/container URL
    -> discovery (locate public Launch/DTM)
    -> fetch (+ sha256)
    -> validate (_satellite / Turbine)
    -> parse (extensions, rules, events, actions, DEs)
    -> interaction inventory (configured rule events)
    -> evidence correlation (event↔action↔DE refs)
    -> coverage ledger (disposition per item)
    -> completeness gate (complete | partial | failed)
    -> report
```

| CDP Scan concept | Tag Scan demo analog |
|------------------|----------------------|
| Interaction discovery | Recover rule events as configured interactions |
| Event collection | Collect event modules / `eventKey` / XDM literals from container |
| Evidence correlation | Link events → actions → `%data element%` refs |
| Coverage ledger | Disposition: discovered / ambiguous / unsupported / missing |
| Completeness gate | Phase 9 Tag Scan complete/partial/failed rules |

## What it recovers

- Launch validation + environment (Development / Staging / Production)
- Library identity (archive, library id, build metadata, CDN path hints)
- Extensions, rules, events, conditions, actions, data elements
- Modern Turbine `modulePath` form **and** classic `ext::events::name` delegates
- Configured interaction inventory with eligibility + reason codes
- Config-side evidence graph and coverage summary
- Custom-code markers as `unsupported` (opaque in public builds)

## Layout

```text
launch_tag_scan_poc/
  run_launch_tag_scan.py
  README.md
  fixtures/
  tests/
  launch_tag_scan/
    discovery.py
    fetch.py
    validator.py
    environment.py
    parser.py          # Adobe public-build parser
    js_extract.py      # balanced JS literal extraction
    inventory.py       # configured interaction inventory
    evidence.py        # event/action/DE correlation
    coverage/          # ledger + completeness gate
    service.py
    report.py
```

## Limits (intentional)

- Heuristic / Turbine-literal recovery — not Reactor API
- Custom code remains opaque
- No XDR mapper yet (`xdr_items_*` remain null until Phase 9-S4)
- No CDP runtime page execution in this POC
- Ready to port under `backend/core/audit/tag_scan/` later

## Relation to CDP Deep/Page Scan

Deep/Page Scan use CDP to **execute** page interactions and correlate beacons.
Tag Scan assesses **deployed configuration** only. Both share disposition language,
coverage summaries, and “every item accounted for” gate semantics.
