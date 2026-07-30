# Tag Scan — Proposed System Analysis

> **Audience:** Product, architecture, backend, frontend, QA  
> **Scope:** Tag Scan only (`scan_type=tag_scan`)  
> **Sources:** [`TAG_SCAN_THREE_PLATFORM_DESIGN.md`](../v1/docs/TAG_SCAN_THREE_PLATFORM_DESIGN.md), [`cdp-scan-contract.md`](./cdp-scan-contract.md), `backend/core/audit/tag_scan/`  
> **Status:** Design + implementation aligned (TS-0 → TS-7 verification pipeline shipped)

---

## 1. Executive summary

**Tag Scan** is a **configuration assessment** of deployed public tagging artifacts (Adobe Launch, GTM, AEP Web SDK). It recovers what the published container exposes and classifies it against the project XDR.

It is **not** a runtime proof system. It does not crawl the site, execute journeys, or claim that tags fired on live pages. Those outcomes belong to **Page Scan** and **Deep Scan**.

| Property | Tag Scan |
|----------|----------|
| Evidence type | Deployed public JS / container artifacts |
| Speed | Fastest of the three scan types |
| CDP | Minimal discovery fallback only |
| Selection | Explicit `scan_type=tag_scan` (never inferred from `audit_depth`) |
| Platforms | Adobe Launch, GTM, AEP Web SDK |

---

## 2. What it answers / what it never claims

### Answers

- Is the expected container or deployment artifact present?
- Which rules, tags, variables, data elements, or Web SDK settings are recoverable?
- Which XDR items appear mapped, missing, ambiguous, unsupported, or not applicable?
- Was the declared artifact scope fully fetched and classified (`completeness_status`)?

### Never claims

- Tags fired on every live page
- Consent-dependent rules executed
- Journeys / interactions produced expected beacons
- Every runtime condition was satisfied

---

## 3. System architecture diagram

```text
┌─────────────┐     ┌─────────────┐     ┌──────────────────┐
│  Frontend   │────▶│ POST /api/  │────▶│  base_controller │
│ Tag Scan UI │     │ analytics-  │     │                  │
└─────────────┘     │ presence-   │     └────────┬─────────┘
                    │ audit/run   │              │
                    └─────────────┘              ▼
                                        ┌────────────────┐
                                        │   ScanRouter   │
                                        │ scan_type=     │
                                        │   tag_scan     │
                                        └────────┬───────┘
                                                 │
                                                 ▼
┌────────────────────────────────────────────────────────────────────────┐
│                         TagScanService                                 │
│                                                                        │
│  ① Discovery ──▶ ② Fetch ──▶ ③ Parse ──▶ ④ XDR Map                    │
│       │              │           │            │                        │
│       └──────────────┴───────────┴────────────┘                        │
│                         Coverage Ledger                                │
│                              │                                         │
│                              ▼                                         │
│  ⑤ ExactValidation (if XDR) ──▶ ⑥ CompletenessGate ──▶ ⑦ Persist      │
└────────────────────────────────────────────────────────────────────────┘
                                                 │
                                                 ▼
                    evidence_summary + technical_details.tag_scan
                    → existing result APIs / WebSocket / UI / exports
```

### Platform parser branch (step ③)

```text
                    ┌─────────────────┐
                    │ parser_platform │
                    └────────┬────────┘
           ┌─────────────────┼─────────────────┐
           ▼                 ▼                 ▼
   adobe_parser.py    gtm_parser.py     aep_parser.py
   (Launch/Tags)      (GTM container)   (Alloy / Launch-
                                         hosted / hybrid)
           │                 │                 │
           └─────────────────┴─────────────────┘
                             ▼
                       xdr_mapper.py
```

---

## 4. End-to-end pipeline (stage table)

| # | Stage | Module | What happens | Ledger write |
|---|-------|--------|--------------|--------------|
| 1 | Route | `scan_router` / `base_controller` | Explicit `tag_scan` → `TagScanService` (not legacy orchestrator) | — |
| 2 | Discover | `container_discovery` | Find Launch / GTM / Alloy URLs from HTML; optional minimal CDP if static HTML is insufficient | `record_discovery` |
| 3 | Fetch | `artifact_fetcher` | Fetch primary + referenced public chunks under limits; status, size, sha256 | `record_fetch` |
| 4 | Parse | `adobe_parser` / `gtm_parser` / `aep_parser` | Recover structure with confidence + source location | `record_parse` |
| 5 | Map | `xdr_mapper` | Classify each XDR expectation | `record_mapping` |
| 6 | Validate | `exact_validation_adapter` | If XDR exists: validate **mapped** items only; else `not_run` (+ optional draft blueprint) | — |
| 7 | Gate | `CompletenessGate` | Derive `completeness_status` from ledger invariants | — |
| 8 | Persist | `service._persist_result` | `evidence_summary` + `technical_details.tag_scan` | — |

---

## 5. Position vs Page Scan / Deep Scan

| Dimension | Tag Scan | Page Scan | Deep Scan |
|-----------|----------|-----------|-----------|
| Product intent | Public artifact vs XDR | 1–5 URLs, CDP page executor | Site inventory via BFS + durable queue |
| Evidence | Deployed JS / config | Runtime page + beacons | Runtime multi-page + interactions |
| CDP usage | Minimal discovery fallback | Required per URL | Required + crawl + interactions |
| BFS / frontier | No | No | Yes |
| Beacon proof | No | Yes (scoped) | Yes (site-wide) |
| Selection | Explicit `scan_type` only | Explicit (legacy depth ≈ single) | Explicit (legacy depth ≈ site) |
| Speed / cost | Fastest / cheapest | Medium | Slowest / heaviest |

**Compatibility rule:** Tag Scan is **never** inferred from legacy `audit_depth`. Requests without `scan_type` keep the old path unchanged.

---

## 6. Three platform paths

### Adobe Launch / Adobe Tags

**Recovers:** library identity, environment hints, extensions, data elements, rules, events, conditions, actions, split-file references.

```text
target URL → Launch script / _satellite → fetch library + chunks
          → adobe_parser → XDR map → coverage + gate
```

See **§7 How Adobe Launch data is parsed** for the full parse mechanics.

### Google Tag Manager

**Recovers:** container ID, version hints, macros/variables, tags, predicates/triggers, trigger→tag relationships.

```text
target URL → GTM container URL/ID → fetch container
          → gtm_parser → XDR map → coverage + gate
```

### AEP Web SDK

**Recovers:** Alloy presence/version, datastream ID, org ID, edge domain, Launch-hosted extension config, recoverable `sendEvent` / consent / identity markers, XDM / event-type literals.

| Deployment shape | Where config lives | Parser strategy |
|------------------|--------------------|-----------------|
| Launch-hosted | Launch library + Web SDK extension | Reuse Launch parse; enrich with AEP markers |
| Standalone Alloy | Direct `alloy.js` (+ page config) | `aep_parser` on Alloy artifact |
| Hybrid | Signals split across artifacts | Fetch multiple publics; merge conservatively |

AEP is **not** shaped like a single GTM container — it is a deployment-artifact assessment with higher shape variance. Recommended rollout order: **Launch → GTM → AEP**.

---

## 7. How Adobe Launch data is parsed

> **Code:** `backend/core/audit/tag_scan/adobe_parser.py` (`parse_launch_build`)  
> **Helpers:** `js_extract.py` (balanced `{…}` / `[…]` extraction)  
> **Output model:** `LaunchParseResult` in `schemas.py`  
> **Parser version:** `launch-1.0`

### 7.1 What “Launch tags” means here

In Adobe Launch / Adobe Tags, what practitioners call “tags” are usually **rules** made of:

| Part | Role in the published build |
|------|-----------------------------|
| **Event** | When the rule fires (click, page top, custom event, …) |
| **Condition** | Whether the rule should continue |
| **Action** | What runs (set variables, send beacon, Alloy `sendEvent`, custom code, …) |
| **Data element** | Named value source (`%Page URL%`, DOM path, JS object, …) |
| **Extension** | Vendor module pack (`adobe-analytics`, `core`, `adobe-alloy`, …) |

Tag Scan does **not** call the private Reactor API. It parses the **public Turbine library** served on the page (typically `launch-*.min.js` from `assets.adobedtm.com`).

### 7.2 Input to the parser

```text
1. Discovery finds the Launch script URL on the page
2. Artifact fetcher downloads the JS body (and referenced chunks when present)
3. TagScanService calls parse_launch_build(body, artifact_url=…)
```

The parser receives a **minified JS string**. It is a **heuristic / literal extract**, not a full JavaScript AST or a Reactor property export.

### 7.3 Parse pipeline (step by step)

```text
parse_launch_build(body)
  │
  ├─ build_metadata          ← buildInfo { buildDate, turbineVersion, … }
  ├─ extensions              ← extensions:{…} block + known package markers
  ├─ rule_details            ← rules:[ { id, name, events, conditions, actions } ]
  ├─ data_element_details    ← dataElements:{ name: { modulePath, settings } }
  │     │
  │     └─ if structured blocks missing → named-resource heuristic fallback
  │
  ├─ delegates               ← classic `ext::events::click` + modern modulePath
  ├─ org_ids                 ← `…@AdobeOrg`
  ├─ environment mentions    ← development / staging / production string literals
  ├─ event_types             ← eventType / XDM web.* literals + rule eventKey
  ├─ report_suite_candidates ← reportSuiteId(s) near Analytics markers
  ├─ custom_code_indicators  ← custom-code modules / opaque function settings
  └─ property_metadata       ← property:{ name, id, domains } + company.orgId
```

### 7.4 How structured objects are cut out of minified JS

Launch builds embed Turbine config as large object/array literals. Helpers in `js_extract.py`:

| Helper | Job |
|--------|-----|
| `find_assignment_start(text, key)` | Find `rules:` / `dataElements:` / `extensions:` / `settings:` opener |
| `extract_balanced(text, start)` | Walk braces/brackets with string awareness → full `{…}` or `[…]` |
| `split_top_level_objects(array)` | Split `[{…},{…}]` into rule/component objects |
| `split_top_level_object_entries(obj)` | Split `{ name: {…}, … }` for data elements / extensions |

This lets the parser work on **minified** builds without needing pretty-printed JSON.

### 7.5 Rules — the main “tag” recovery path

Primary path: find the Turbine `rules` array, then for each rule object:

1. Read top-level string fields: `id`, `name`
2. Parse nested arrays: `events`, `conditions`, `actions`
3. For each component, read `modulePath` and `settings`
4. Normalize `modulePath` into a delegate id

**Modern Turbine modulePath form**

```text
adobe-analytics/src/lib/actions/setVariables.js
        │              │         │
   extension      component   leaf (action name)
```

Normalized to: `adobe-analytics::actions::setVariables`

**Classic delegate form** (also scanned globally)

```text
core::events::click
adobe-analytics::actions::send-beacon
```

| Component field | Meaning |
|-----------------|---------|
| `module_path` | Raw path from the build |
| `extension` / `leaf` / `delegate_id` | Normalized identity |
| `settings_summary` | Safe string fields from `settings` (eventKey, path, type, …) |
| `data_element_refs` | `%Data Element Name%` references found in settings |
| `is_custom_code` | Custom-code module or opaque `function(` settings |
| `is_send_beacon` | Analytics send-beacon style action |
| `disposition` | `discovered` or `unsupported` (custom code) |
| `confidence` | `high` / `medium` |

If any component is custom code, the **rule disposition** becomes `ambiguous` — evidence exists, but the action payload is not fully understandable from the public build.

### 7.6 Data elements

Primary path: Turbine `dataElements:{ Name: { modulePath, settings }, … }`

For each entry:

- Key → data element **name**
- `modulePath` → extension + leaf (e.g. `core` / `javascript-variable`)
- `settings` → path / attribute / type summaries
- Custom-code DEs → `disposition=unsupported`

### 7.7 Extensions, property, and secondary signals

| Recovered signal | How it is found |
|------------------|-----------------|
| Extensions | `extensions:{…}` block; else known package strings (`adobe-analytics`, `adobe-alloy`, …) |
| Build metadata | `buildInfo` object (`buildDate`, `turbineVersion`, `appVersion`, …) |
| Property | `property:{ name, id, settings.domains }` |
| Company org | `company:{ orgId }` and/or `@AdobeOrg` literals |
| Event types | `eventType` / `web.webinteraction.*` / `web.webpagedetails.*` literals; plus rule `eventKey` |
| Report suites | `reportSuiteId(s)` near Analytics markers |
| Env mentions | String literals like `production` — **mention only**, not proof of that published archive |

### 7.8 Fallback when structured Turbine blocks are missing

If `rules` / `dataElements` structured recovery fails (older/minified variants), `_classify_named_resources` scans `name:"…"` literals and classifies them by nearby markers:

- Near `type:"rule"` / `::events::` / `::actions::` → rule candidate  
- Near data-element / `path:` markers → data element candidate  
- Keyword-only names → low-confidence `rule_candidate`

Fallback is capped (≈80 names) and marked medium/low confidence. `parse_status` becomes **`partial`** when no structured rules were recovered.

### 7.9 What the parser produces (`LaunchParseResult`)

| Field | Content |
|-------|---------|
| `rule_details` | Full rules with events / conditions / actions |
| `data_element_details` | Named DEs with module + settings summary |
| `rules` / `data_elements` | Flat finding lists (for counts / inventory UI) |
| `extensions` / `delegates` | Extension and module identities |
| `event_types` / `report_suite_candidates` / `org_ids` | Analytics / XDM signals |
| `custom_code_indicators` | Opaque constructs that must not be over-claimed |
| `property_metadata` | Property name, domains, org |
| `parse_status` | `complete` \| `partial` \| `failed` |
| `limitations` | Human-readable disclaimer list (always attached) |
| `counts` | Totals for coverage summary (`launch_rules_found`, …) |

### 7.10 How parsed Launch data becomes XDR results

```text
LaunchParseResult
      │
      ▼
map_launch_parse_to_xdr(parse, expectations)
      │
      ├─ no XDR → inventory-only / observed rows (+ optional draft blueprint)
      └─ with XDR → each expectation classified:
            mapped | missing | ambiguous | unsupported | not_applicable
      │
      ▼
ExactValidation (mapped items only) → CompletenessGate → UI labels
```

Mapping uses recoverable rule names, event/action delegates, DE names, and settings summaries. Custom-code-heavy rules tend toward **ambiguous** / **unsupported**, not false **mapped**.

### 7.11 Explicit limitations (honest uncertainty)

| Limitation | Consequence |
|------------|-------------|
| Public builds are minified | Display names may be incomplete |
| Heuristic extract, not full AST | Some constructs recovered only partially |
| Custom-code modules are opaque | Must not treat as fully understood config |
| Reactor API exports out of scope | No private property JSON |
| Config assessment only | Does **not** prove the tag fired on a live page |
| Rule events/actions ≠ live CTA clicks | UI “interactions” are configured rule components |

### 7.12 Example (conceptual)

Given a Turbine fragment conceptually like:

```js
rules:[{
  id:"RL123",
  name:"Page Load - AA",
  events:[{ modulePath:"core/src/lib/events/library-loaded.js", settings:{} }],
  conditions:[],
  actions:[{
    modulePath:"adobe-analytics/src/lib/actions/setVariables.js",
    settings:{ /* eVars, props, %Page Name% refs */ }
  },{
    modulePath:"adobe-analytics/src/lib/actions/send-beacon.js",
    settings:{}
  }]
}]
```

The parser recovers roughly:

| Output | Value |
|--------|-------|
| Rule | `Page Load - AA` (`RL123`) |
| Event | `core::events::library-loaded` |
| Actions | `adobe-analytics::actions::setVariables`, `…::send-beacon` |
| DE refs | Any `%…%` names inside setVariables settings |
| Disposition | `discovered` (no custom code) |
| Confidence | `high` when name + events present |

That structured rule then feeds XDR mapping (e.g. expected `page_view_event` → `mapped` / `missing` / …).

---

## 8. XDR classification model

Backend states are precise. The UI reuses existing Johari-style issue labels.

| Backend classification | Meaning | UI issue label | Example |
|------------------------|---------|----------------|---------|
| `mapped` | Enough recoverable evidence to match XDR with confidence | Accurate | Launch rule + action chain matches `page_view_event` |
| `missing` | Expected XDR item not found in deployed config | Dark Data | Form submit absent from published build |
| `ambiguous` | Some evidence, not strong enough for confident match | Mistracked | Minified custom code with weak literals |
| `unsupported` | Relevant but parser cannot safely interpret | Mistracked | Opaque / encoded vendor construct |
| `not_applicable` | Out of platform or scan scope | Not Present | GTM-only expectation on Launch-only scan |

**Principles**

- Never invent certainty from minified or opaque constructs.
- Keep parser output separate from XDR policy (`xdr_mapper`).
- Record source location and confidence for every recovered item.
- `Unutilized` is a product/business conclusion, not a raw parser default.

---

## 9. Three independent statuses

These must never be conflated:

| Field | Question | Owner | Key rule |
|-------|----------|-------|----------|
| `completeness_status` | Was declared artifact scope fully accounted for? | Ledger + CompletenessGate | Missing XDR items ≠ incomplete collection |
| `validation_status` | Did recoverable evidence conform to XDR? | ExactValidation adapter | Issues found does not make collection incomplete |
| `overall_status` | PASS / WARN / FAIL from health score | Existing scoring | Unchanged product semantics |

### Completeness values

| Value | When | User-facing |
|-------|------|-------------|
| `complete` | Primary fetched; refs terminal; parse OK; every XDR row classified | Scan complete |
| `partial` | Some refs failed / parse partial / unresolved ambiguous\|unsupported | Completed with gaps |
| `failed` | No container, primary fetch fail, or fatal parse | Could not be completed |
| `awaiting_blueprint` | Inventory recovered but no XDR to classify against | Configure XDR to enable mapping |
| `pending` | In flight only — must not persist on completed scans | — |

### Validation values

| Value | Meaning |
|-------|---------|
| `no_issues` | Adapter ran; no contract issues in checked (mapped) scope |
| `issues_found` | One or more XDR contract issues on mapped items |
| `not_run` | No XDR blueprint / inventory-only |
| `failed` | Validation engine error (not a business-rule failure) |
| `pending` | Transient while running |

**Validation scope (v1):** run only when XDR expectations exist; validate **mapped** items only; do not re-judge `missing` / `ambiguous` / `unsupported`.

---

## 10. Coverage ledger (authoritative)

`coverage_summary` is a **derived** projection. The ledger is the source of truth at `technical_details.tag_scan.ledger`.

| `item_type` | Description | Example |
|-------------|-------------|---------|
| `container_artifact` | Primary deployment file on the page | `launch-*.min.js` |
| `referenced_chunk` | Secondary file needed to interpret container | Split rule module / GTM chunk |
| `parse_item` | Recoverable entity from a parser | Launch rule, GTM tag, AEP signal |
| `xdr_expectation` | One XDR blueprint row vs container evidence | Page Load + eVar mapping |

### Terminal dispositions

`observed` · `mapped` · `missing` · `ambiguous` · `unsupported` · `not_applicable` · `failed` · `skipped`

Every `failed` or `skipped` row must include a `reason_code`.

### Invariants (before gate)

```text
artifacts_discovered = fetched + failed + skipped

xdr_items_total = mapped + missing + ambiguous + unsupported
                + not_applicable + observed

xdr_items_total = count(ledger rows where item_type = xdr_expectation)
```

Unclassified XDR rows block `completeness_status: complete`.

---

## 11. Module map

| File | Responsibility |
|------|----------------|
| `scan_router.py` | Resolve `scan_type`; route `tag_scan`; keep legacy path intact |
| `tag_scan/service.py` | Orchestrate discovery → fetch → parse → map → validate → gate → persist |
| `container_discovery.py` | Detect platform artifacts; optional CDP fallback |
| `artifact_fetcher.py` | Fetch publics under limits; status, size, sha256 |
| `adobe_parser.py` | Launch / Tags structural recovery |
| `gtm_parser.py` | GTM tags / triggers / variables |
| `aep_parser.py` | Alloy / Launch-hosted / hybrid AEP signals |
| `xdr_mapper.py` | Common classification + draft blueprint when no XDR |
| `exact_validation_adapter.py` | Container-side ExactValidation for mapped rows |
| `coverage/tag_scan_ledger.py` | Ledger writes + `coverage_summary` projection |
| `verification_contract.py` | Frozen gate / validation result shapes |
| `frontend/components/tag-scan-summary.tsx` | Summary badges, disclaimer, coverage display |

---

## 12. Frontend experience contract

### Progress stages

1. Preparing scan  
2. Locating deployed artifacts  
3. Fetching configuration files  
4. Interpreting tagging configuration  
5. Comparing with XDR  
6. Preparing report  

### Must show

- Platform(s) detected and files checked  
- Rules / tags / AEP signals found  
- XDR mapped / missing / needs review  
- Completeness + validation badges  
- Required disclaimer: **does not prove tags fired on every live page**

### Results table

Reuses the existing audit results table. Rows are **configuration interaction results**, not browser-executed interactions.

| Column behaviour (v1) | Rule |
|-----------------------|------|
| Issue Type | Accurate / Mistracked / Dark Data / Unutilized / Not Present |
| Detail | Prefer `Current:` / `Expected:` wording |
| Technical Fix | Actionable for non-Accurate rows; `—` for Accurate / Not Present |
| Select / Auto Heal / Heal Status | Compatibility only — not active remediation |

---

## 13. Deep analysis

### Architectural strengths

| Strength | Why it matters |
|----------|----------------|
| Separate service path | Avoids Deep Scan frontier/queue coupling; keeps Tag Scan simple and fast |
| Explicit `scan_type` | Prevents silent misrouting from `audit_depth`; preserves legacy behaviour |
| Parser ≠ mapper | Honest uncertainty; parsers stay deterministic; policy lives in mapper |
| Ledger + dual statuses | Separates “we checked fully” from “implementation has issues” |
| Additive persistence | Reuses audit APIs, WebSocket, exports without a parallel report system |
| Incremental rollout | Launch → GTM → AEP reduces risk where AEP shapes vary most |

### Risk register

| Risk | Impact | Mitigation |
|------|--------|------------|
| False certainty from public JS | Users treat config match as runtime proof | Confidence metadata; `ambiguous`/`unsupported`; mandatory disclaimer |
| AEP shape variance | Missed or wrong config recovery | Three shapes; conservative mapping; reuse Launch when hosted |
| Vendor minify / format drift | Parser brittleness → false partial/fail | Golden fixtures; treat drift as partial, not success |
| Auth-walled CDN chunks | Incomplete parse of split builds | Terminal dispositions + `skipped_items`; partial not silent drop |
| Over-coupling to Deep Scan | Operational complexity / false claims | Share contracts only; separate execution path |
| No XDR blueprint | Inventory without mapped/missing story | `awaiting_blueprint` + `draft_blueprint` from parse |

### Locked product decisions

| Decision | Rationale |
|----------|-----------|
| Configuration assessment, not runtime proof | Enables a fast scan type with clear SLA and lower CDP cost |
| Minimal CDP only for discovery | Handles SPA-injected scripts without becoming a crawler |
| Validate mapped items only | Avoid double-judging missing / ambiguous / unsupported mapper outcomes |
| Ambiguity ≠ failure | Useful partial reports beat empty fails when constructs are opaque |
| UI vocabulary translation | Keeps results screen consistent while backend stays precise |
| No Auto Heal in v1 | Avoid promising remediation without platform workflows |

---

## 14. Mental model

Think of Tag Scan as **static analysis of the published tag-manager build**, not a browser test suite.

1. **Discovery** finds the build.  
2. **Fetch** makes inputs deterministic.  
3. **Parsers** recover structure.  
4. **Mapper** grades it against XDR.  
5. **Gate** answers: *did we finish the declared work?*  
6. **Validation** answers: *among what we mapped, does it satisfy the contract?*

Use **Page Scan** / **Deep Scan** when you need runtime beacon proof, consent-path execution, or multi-page journey evidence.

---

## 15. Related documents

| Document | Role |
|----------|------|
| [`TAG_SCAN_THREE_PLATFORM_DESIGN.md`](../v1/docs/TAG_SCAN_THREE_PLATFORM_DESIGN.md) | Original three-platform design + implementation path |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Frozen JSON shapes, ledger, completeness / validation |
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Implementation status (Tag Scan TS-0→TS-7 marked DONE) |
| [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) | Broader CDP architecture context |

---

## 16. Why GTM Tag Scan fails (reason reference)

> **Code:** `gtm_parser.py`, `completeness_gate._evaluate_gtm`, `container_discovery._discover_gtm_artifacts`  
> When the UI / `evidence_summary` shows **`completeness_status: failed`** (or `parse_status: failed`) for GTM, use this section.

### Gate-level reason (what the CompletenessGate returns)

| Gate `reason_code` | Meaning | Typical root cause |
|--------------------|---------|-------------------|
| `container_not_found` | No GTM artifact on the page | Page has no `GTM-XXXX` / `gtm.js`; wrong URL; SPA injects GTM after static HTML (CDP fallback did not find it) |
| `primary_fetch_failed` | GTM URL discovered but body not fetched | CDN blocked, network error, auth wall, empty response, size/limit skip |
| `parse_failed` | Container fetched but parser could not recover usable structure | See parser warnings below — **most common live failure** |

Partial (not failed) uses codes like `parse_partial`, `parse_warnings`, `missing_referenced_chunk`, `unresolved_mapping`.

### Parser-level reasons (`gtm_parse.warnings` / `parse_status: failed`)

GTM Tag Scan does **not** call the GTM API. It downloads the **public** `gtm.js?id=GTM-…` runtime and heuristically extracts a JSON-ish `resource` / `data` / `__resource` object (`tags`, `predicates`, `macros`, `rules`).

| Warning / condition | Why it fails |
|---------------------|--------------|
| `empty_gtm_container_body` | Fetched body is empty — nothing to parse |
| `gtm_resource_object_not_recovered` | No balanced `resource`/`data`/`__resource` object could be cut out and JSON-decoded |
| `gtm_container_format_drift_or_unsupported_encoding` | Script looks like GTM (`googletagmanager.com` / `google_tag_manager`) but encoding/minify shape drifted beyond the heuristic extractor |
| `gtm_*_json_decode_failed` | Object literal found but not convertible to JSON |
| `gtm_embedded_fields_without_resource_wrapper` | `tags`/`macros`/`predicates` markers exist without a recoverable wrapper |
| `no_recoverable_gtm_tags_or_triggers` | Resource recovered but both tag and trigger arrays are empty / unusable |
| `gtm_opaque_tag_function:*` | Custom HTML / `__html` / `__img` tags → **ambiguous**, not usually a hard fail alone |

### Primary reason GTM fails in practice

```text
Public GTM containers are heavily minified / obfuscated.
Tag Scan’s gtm_parser is a heuristic literal extract — not a full GTM compiler
and not the GTM Admin API.

If the published gtm.js no longer embeds a recoverable resource object
in a shape the extractor understands → parse_status = failed
→ CompletenessGate reason_code = parse_failed
→ completeness_status = failed
→ UI: “Scan could not be completed”
```

That is **not** the same as “GTM is missing on the site.” Discovery and fetch can succeed while parse still fails.

### What to check when debugging a failed GTM Tag Scan

1. `technical_details.tag_scan.discovery` — was `gtm` detected? Is `gtm.js?id=GTM-…` present?  
2. `technical_details.tag_scan.fetch` — was the primary artifact `status: fetched` with non-empty body?  
3. `technical_details.tag_scan.parse.gtm.parse_status` + `warnings` — look for `gtm_resource_object_not_recovered` or `format_drift`.  
4. `completeness_gate.reason_codes` — maps to the table above.  
5. Confirm the scanned page is the one that actually loads that container (not a wrong host / blocked region).

### What GTM failure does *not* mean

| Misread | Reality |
|---------|---------|
| “Tags never fire on the site” | Tag Scan never proves runtime fire — use Page/Deep Scan |
| “XDR mapping failed” | Mapping only runs after a usable parse; failed usually stops at discover/fetch/parse |
| “Ambiguous custom HTML = failed” | Opaque tags are `ambiguous` / partial; they alone should not force `failed` |

### Honest product stance

GTM Tag Scan succeeds when the **public container shape** matches what `gtm_parser` can recover (see fixture `gtm-GTM-DEMO123.js`). Live Google-published containers that have drifted encoding → **expected `parse_failed` until the parser is updated**, not a silent false success.
