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

## 7. XDR classification model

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

## 8. Three independent statuses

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

## 9. Coverage ledger (authoritative)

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

## 10. Module map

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

## 11. Frontend experience contract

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

## 12. Deep analysis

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

## 13. Mental model

Think of Tag Scan as **static analysis of the published tag-manager build**, not a browser test suite.

1. **Discovery** finds the build.  
2. **Fetch** makes inputs deterministic.  
3. **Parsers** recover structure.  
4. **Mapper** grades it against XDR.  
5. **Gate** answers: *did we finish the declared work?*  
6. **Validation** answers: *among what we mapped, does it satisfy the contract?*

Use **Page Scan** / **Deep Scan** when you need runtime beacon proof, consent-path execution, or multi-page journey evidence.

---

## 14. Related documents

| Document | Role |
|----------|------|
| [`TAG_SCAN_THREE_PLATFORM_DESIGN.md`](../v1/docs/TAG_SCAN_THREE_PLATFORM_DESIGN.md) | Original three-platform design + implementation path |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Frozen JSON shapes, ledger, completeness / validation |
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Implementation status (Tag Scan TS-0→TS-7 marked DONE) |
| [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) | Broader CDP architecture context |
