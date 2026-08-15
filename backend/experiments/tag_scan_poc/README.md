# Tag Scan POC (standalone) — AEP Web SDK / Adobe Launch

Standalone proof of concept for **Tag Scan**: deployed-container configuration
assessment for **Adobe Experience Platform Web SDK** (and Launch hosts that embed it).

Aligned with Phase 9 of [`docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md`](../docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md).

Lives **outside** `backend/`. **Python stdlib only.**

> Configuration assessment — checks deployed container files.  
> Does **not** prove tags fired on live pages.  
> Interactions = configured rules / alloy clickCollection / XDM templates — not CDP page clicks.

## Quick start

```bash
cd tag_scan_poc

# Offline demo
python run_tag_scan.py --fixture

# AEP demo site
python run_tag_scan.py https://xerabankaep.xerago.com/

# Direct container URL
python run_tag_scan.py "https://assets.adobedtm.com/.../launch-....min.js"

# JSON
python run_tag_scan.py --fixture --json

# Tests
python -m unittest discover -s tests -v
```

## Architecture (same as Launch Tag Scan demo)

```text
page/container URL
  -> discovery
  -> fetch
  -> parse (Turbine + adobe-alloy / XDM / datastream)
  -> interaction inventory
  -> evidence correlation
  -> coverage ledger
  -> completeness gate
  -> report
```

| CDP Scan concept | AEP Tag Scan analog |
|------------------|---------------------|
| Interaction discovery | Rules + alloy clickCollection + XDM DE templates |
| Event collection | XDM `eventType` / `web.webinteraction.*` literals |
| Evidence correlation | Interaction -> action/DE/datastream/eventType |
| Coverage ledger | Disposition per recovered item |
| Completeness gate | Phase 9 complete / partial / failed |

## AEP-specific recoveries

- `adobe-alloy` extension + instance name
- `edgeConfigId` / staging / development datastream IDs
- `clickCollectionEnabled` (eligible when true; inventoried when false)
- Turbine `rules` / `dataElements` (including empty `rules:[]`)
- XDM object data elements with embedded `eventType`
- `sendEvent` modulePath delegates (`adobe-alloy/dist/lib/...`)

Empty `rules:[]` is **not** a failure for AEP — many properties rely on alloy
auto-collection and/or XDM templates (see xerabankaep).

## Layout

```text
tag_scan_poc/
  run_tag_scan.py
  fixtures/
  tests/
  tag_scan/
    adobe_parser.py
    js_extract.py
    inventory.py
    evidence.py
    coverage/
    discovery.py / fetch.py / service.py / report.py
```

## Related

- `launch_tag_scan_poc/` — Analytics/Launch-focused sibling with the same architecture
- Product port target: `backend/core/audit/tag_scan/`
