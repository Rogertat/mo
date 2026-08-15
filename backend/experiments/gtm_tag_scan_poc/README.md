# Google Tag Manager Tag Scan POC

Standalone proof of concept for **Google Tag Manager** public-container **Tag Scan**.

Aligned with Phase 9 of [`docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md`](../docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md):
deployed-container artifact assessment with inventory, coverage ledger, evidence
correlation, and completeness gate.

Lives **outside** `backend/`. No frontend, database, or TrueMeasure API dependencies. **Python stdlib only.**

> Configuration assessment — checks deployed public `gtm.js` files.  
> Does **not** prove tags fired on live pages.  
> Tag Scan **interactions** are configured trigger/tag wiring, not CDP page execution.

## Quick start

```bash
cd gtm_tag_scan_poc

# Offline demo
python run_gtm_tag_scan.py --fixture

# Page with GTM embed
python run_gtm_tag_scan.py https://www.xerago.ai/

# Direct gtm.js URL
python run_gtm_tag_scan.py "https://www.googletagmanager.com/gtm.js?id=GTM-XXXX"

# JSON
python run_gtm_tag_scan.py --fixture --json

# Tests
python -m unittest discover -s tests -v
```

Requires **Python 3.10+**. No `pip install` needed.

## Architecture (CDP Scan Phase 9 mapping)

```text
page/container URL
    -> discovery (locate public gtm.js)
    -> fetch (+ sha256)
    -> validate (GTM resource markers)
    -> parse (macros, tags, predicates, firing rules)
    -> interaction inventory (configured trigger -> tag wiring)
    -> evidence correlation (rule -> predicate -> tag)
    -> coverage ledger (disposition per item)
    -> completeness gate (complete | partial | failed)
    -> report
```

| CDP Scan concept | GTM Tag Scan demo analog |
|------------------|--------------------------|
| Interaction discovery | Recover firing rules as configured interactions |
| Event collection | Collect trigger events / GA4 event names from container |
| Evidence correlation | Link rules → predicates → tags |
| Coverage ledger | Disposition: discovered / ambiguous / unsupported / missing |
| Completeness gate | Phase 9 Tag Scan complete/partial/failed rules |

## What it recovers

- GTM validation + container id / version
- GA4 measurement ids (`G-XXXX`) from constants/macros
- Macros (variables), tags, predicates (triggers), firing rules
- Configured interaction inventory with eligibility + reason codes
- Config-side evidence graph and coverage summary
- Custom HTML tags marked `unsupported` (opaque in public builds)

## Layout

```text
gtm_tag_scan_poc/
  run_gtm_tag_scan.py
  README.md
  fixtures/
  tests/
  gtm_tag_scan/
    discovery.py
    fetch.py
    validator.py
    parser.py          # GTM public-build parser
    container_metadata.py
    inventory.py
    evidence.py
    coverage/          # ledger + completeness gate
    service.py
    report.py
```

## Limits (intentional)

- Heuristic recovery from minified `gtm.js` — not GTM API / export
- Custom HTML and community templates remain partially opaque
- No XDR mapper yet (`xdr_items_*` remain null until Phase 9-S4)
- No CDP runtime page execution in this POC
- Ready to port under `backend/core/audit/tag_scan/` later

## Relation to other POCs

| POC | Platform | Entry script |
|-----|----------|--------------|
| `tag_scan_poc` | AEP Web SDK (Launch container) | `run_tag_scan.py` |
| `launch_tag_scan_poc` | Adobe Launch / Tags | `run_launch_tag_scan.py` |
| `gtm_tag_scan_poc` | Google Tag Manager | `run_gtm_tag_scan.py` |

All three share Phase 9 disposition language and completeness gate semantics.
