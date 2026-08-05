# Tag Scan Design for Adobe Launch, GTM, and AEP Web SDK

> **Audience:** Backend, frontend, automation, QA, and architects  
> **Product:** `Acclerator-XDR-Web-App`  
> **Scope:** Tag Scan only  
> **Goal:** Define one feasible, production-oriented Tag Scan design that supports all three platforms: Adobe Launch, GTM, and AEP Web SDK  

---

## 1. Purpose

This document defines how Tag Scan should work as a separate scan type in the existing audit flow.

Tag Scan is a **configuration assessment**. It does not crawl the full site and it does not prove runtime beacon firing on every live page. Instead, it inspects the deployed public tagging artifacts that a site exposes and compares the recoverable configuration against the customer XDR.

This design covers three platforms:

- Adobe Launch / Adobe Tags
- Google Tag Manager
- Adobe Experience Platform Web SDK

The design must fit into the current audit endpoint, preserve compatibility with the existing audit records and UI flow, and provide a clean implementation path with low operational risk.

---

## 2. Core Product Definition

### What Tag Scan is

Tag Scan is the fastest scan type because it focuses on deployed tagging configuration rather than runtime page-by-page proof.

It answers questions like:

- Is the expected container or deployment artifact present?
- Which rules, tags, variables, data elements, or Web SDK settings are recoverable?
- Which expected XDR items appear mapped?
- Which items are missing, ambiguous, unsupported, or not applicable?

### What Tag Scan is not

Tag Scan must never claim:

- that tags fired on every live page
- that consent-dependent rules executed
- that journeys or interactions produced expected beacons
- that every runtime condition was satisfied

Those outcomes belong to Deep Scan and Page Scan.

---

## 3. Three-Platform Scope

### Adobe Launch / Adobe Tags

Tag Scan should assess public Launch library artifacts and recover where possible:

- library identity
- environment hints
- extensions
- data elements
- rules
- events
- conditions
- actions
- recoverable module relationships
- split-file references

### Google Tag Manager

Tag Scan should assess public GTM runtime/container artifacts and recover where possible:

- container identity
- version hints
- macros / variables
- tags
- predicates / triggers
- trigger-to-tag relationships
- runtime references

### AEP Web SDK

Tag Scan should assess recoverable AEP Web SDK deployment evidence from public artifacts and recover where possible:

- Alloy presence signals
- version hints
- datastream ID
- org ID
- edge domain hints
- Launch-hosted Web SDK extension configuration
- recoverable `sendEvent`, consent, or identity-related markers
- recoverable XDM or event-type literals

### Important AEP distinction

AEP Web SDK is not shaped like GTM.

In production it may appear in one of these forms:

1. Launch-hosted Web SDK, where Alloy configuration is delivered through Adobe Launch
2. standalone Alloy deployment, where the page directly loads `alloy.js`
3. hybrid deployment, where recoverable signals are split across multiple public artifacts

Because of that, AEP Tag Scan is a deployment-artifact assessment, not a single-container parser in the GTM sense.

---

## 4. Position in the Existing Audit Flow

Tag Scan should use the existing audit entry point and remain additive.

```text
Frontend
  -> POST /api/analytics-presence-audit/run
  -> base_controller.py
  -> ScanRouter
      -> deep_scan
      -> page_scan
      -> tag_scan
```

### Existing compatibility rule

- If `scan_type` is absent, the current legacy `audit_depth` path continues unchanged.
- If `scan_type=tag_scan`, the request must route into a dedicated `TagScanService`.

Tag Scan should not be inserted into the current legacy `AuditOrchestrator.create_comprehensive_audit(...)` execution path.

---

## 5. High-Level Architecture

```text
Tag Scan request
  -> ScanRouter
  -> TagScanService
      -> deployment discovery
      -> artifact fetch
      -> platform parser
      -> XDR mapper
      -> coverage summary
      -> completeness gate
      -> persistence
      -> existing result APIs / UI / WebSocket
```

### Recommended modules

```text
backend/core/audit/tag_scan/
  container_discovery.py
  artifact_fetcher.py
  adobe_parser.py
  gtm_parser.py
  aep_parser.py
  xdr_mapper.py
  service.py
  schemas.py
```

### Responsibility split

- `container_discovery.py`: find deployment artifacts from the target URL
- `artifact_fetcher.py`: fetch primary and referenced public files under strict limits
- `adobe_parser.py`: parse Launch/Tags public-build structures
- `gtm_parser.py`: parse GTM public runtime structures
- `aep_parser.py`: recover AEP Web SDK configuration from Launch-hosted or standalone Alloy artifacts
- `xdr_mapper.py`: classify parsed items against XDR expectations
- `service.py`: orchestrate the scan and persistence

---

## 6. Platform-Specific Processing Paths

### 6.1 Adobe Launch path

```text
target URL
  -> discover Launch script or _satellite evidence
  -> fetch Launch library
  -> fetch referenced chunks if needed
  -> parse extensions, rules, events, actions, DEs
  -> map parsed items to XDR
  -> emit coverage + completeness
```

### 6.2 GTM path

```text
target URL
  -> discover GTM container URL / ID
  -> fetch container artifact
  -> parse tags, variables, predicates, trigger relationships
  -> map parsed items to XDR
  -> emit coverage + completeness
```

### 6.3 AEP Web SDK path

```text
target URL
  -> discover Alloy / Launch-hosted Web SDK evidence
  -> determine deployment pattern
      -> Launch-hosted
      -> standalone Alloy
      -> hybrid
  -> fetch relevant public artifacts
  -> recover datastream/org/config/event markers where possible
  -> map parsed items to XDR
  -> emit coverage + completeness
```

---

## 7. Minimal CDP Usage

Tag Scan should use CDP only when static HTML is not sufficient to locate the deployed artifact.

Examples:

- script URL added after client-side boot
- Launch or GTM dynamically injected
- Alloy loaded after app initialization

### CDP usage rules

- load as little as possible
- no BFS crawling
- no interaction execution
- no beacon proof claim
- stop after artifact discovery is complete

This keeps Tag Scan fast and operationally simpler than Deep Scan.

---

## 8. Shared vs Non-Shared Logic

### Reuse from the broader scan architecture

Tag Scan should reuse:

- existing audit endpoint
- scan router
- audit/session creation
- additive request contract
- coverage summary conventions
- completeness status conventions
- existing persistence models
- existing result retrieval endpoints
- existing WebSocket message contract with additive fields
- existing exports with additive sections

### Do not reuse from Deep Scan runtime execution

Tag Scan should not reuse:

- rendered BFS discovery
- page fan-out queueing
- per-page interaction execution
- journey execution
- runtime beacon observation windows
- runtime validation collectors

Deep Scan and Page Scan are runtime evidence systems. Tag Scan is not.

---

## 9. XDR Mapping Model

All three platforms should converge into one mapper contract.

### Classification states

- `mapped`
- `missing`
- `ambiguous`
- `unsupported`
- `not_applicable`

### Classification meaning

These are **backend Tag Scan classification states**. They describe what the parser and mapper were able to conclude from deployed public artifacts before any translation into existing audit UI labels.

#### `mapped`

The deployed artifact contains enough recoverable evidence to match the expected XDR item with acceptable confidence.

Examples:

- a Launch rule and action chain clearly match `page_view_event`
- a GTM tag and trigger relationship clearly map to an expected event
- an AEP Web SDK deployment clearly exposes the required configuration marker

#### `missing`

The expected XDR item was not found in the recoverable deployed configuration.

Examples:

- an expected form submit event is absent from the deployed Launch build
- an expected GTM tag is not present in the fetched artifact
- an expected Web SDK event marker is not recoverable from the AEP deployment artifacts

#### `ambiguous`

Some evidence exists, but it is not strong enough to claim a confident match.

Examples:

- minified or indirect action payload
- custom code reference without a safely recoverable mapping
- AEP marker exists, but the exact XDR event alignment cannot be proven from the artifact alone

#### `unsupported`

The artifact contains something relevant, but the parser cannot safely interpret it.

Examples:

- opaque custom code
- encoded or vendor-shifted constructs outside current parser support
- referenced logic that is technically present but not structurally recoverable

#### `not_applicable`

The XDR item does not apply to the selected platform, URL scope, or requested scan scope.

Examples:

- a GTM-only expectation during a Launch-only Tag Scan
- an interaction intentionally absent for the selected page context

### Mapping principles

- Never invent certainty from minified or opaque constructs.
- Record source location and confidence for every recovered item.
- Keep parser output separate from XDR interpretation.
- Allow platform-specific evidence to map into a common result shape.

### Backend-to-UI translation contract

These backend classification states are not the same thing as the UI labels shown in the existing audit results table.

Recommended translation into the current UI vocabulary:

| Backend Tag Scan classification | Existing UI label |
|---|---|
| `mapped` | `Accurate` |
| `missing` | `Dark Data` |
| `ambiguous` | `Mistracked` |
| `unsupported` | `Mistracked` |
| `not_applicable` | `Not Present` |

### Why the translation exists

Tag Scan needs two vocabularies:

1. a **precise backend vocabulary** for parser confidence and mapping integrity
2. an **existing frontend vocabulary** that keeps the audit results screen visually and behaviorally consistent with the current product

`Unutilized` should not be the default output of a raw parser state. It should be used only when product/business logic concludes that configuration exists but is not meaningfully aligned with reporting or consumption semantics.

### Example mapping output

```json
{
  "platform": "aep_websdk",
  "xdr_item": "checkout_start_event",
  "classification": "ambiguous",
  "confidence": "low",
  "source": {
    "artifact_url": "https://cdn.example.com/alloy.min.js",
    "location_hint": "minified literal reference"
  },
  "reason": "runtime_only_configuration"
}
```

---

## 10. Completeness Semantics

Tag Scan is complete when:

- the primary artifact was found and fetched
- required referenced files were fetched or clearly reported as missing
- parsing terminated without fatal failure
- every in-scope XDR item received a classification

Tag Scan is partial when:

- some referenced files were unavailable
- parts of the artifact were unreadable or too opaque
- parsing completed but with unresolved ambiguity or missing dependencies

Tag Scan fails when:

- no relevant deployment artifact was found
- primary artifact fetch failed
- parsing could not produce a trustworthy assessment

### Important rule

Ambiguity does not automatically mean failure.

If the system can clearly explain why a construct is ambiguous or unsupported, Tag Scan can still produce a useful partial result.

---

## 11. Persistence and Result Shape

Tag Scan should persist into the existing audit result flow with additive fields only.

### Expected summary additions

Inside `evidence_summary`:

- `scan_type: "tag_scan"`
- `completeness_status`
- `validation_status`
- `coverage_summary`

### Recommended Tag Scan coverage fields

- `container_files_checked`
- `platforms_detected`
- `launch_rules_found`
- `gtm_tags_found`
- `aep_config_signals_found`
- `xdr_items_mapped`
- `xdr_items_missing`
- `xdr_items_ambiguous`
- `xdr_items_unsupported`

The UI should keep the wording explicit:

- "Configuration assessment"
- "This scan checks deployed container or Web SDK artifacts."
- "It does not prove tags fired on every live page."

### Code realization note

At the time of writing, this document is ahead of the production implementation.

Current repository reality:

- the request model still centers on `audit_depth`, `audit_type`, and `audit_types`
- there is currently no implemented `backend/core/audit/tag_scan/` package
- there is currently no implemented `backend/core/audit/scan_router.py`
- the current frontend results table already exists and should be reused where practical

This document therefore defines the **target code structure**, not a claim that the full Tag Scan path already exists in production.

---

## 12. Frontend Experience

### Selector behavior

The user selects `Tag Scan` explicitly.

It must not be inferred from `audit_depth`.

### Progress wording

Recommended stages:

- Preparing scan
- Locating deployed artifacts
- Fetching configuration files
- Interpreting tagging configuration
- Comparing with XDR
- Preparing report

### Result summary

Show:

- platform(s) detected
- container or artifact files checked
- rules / tags / variables / data elements found
- AEP Web SDK configuration signals found
- XDR items matched
- missing items
- items needing manual review
- parser confidence and limitations

### Single-platform Tag Scan result view

For the first production Tag Scan result view, prefer a **single-platform result layout** that reuses the existing audit results pattern rather than introducing a separate visual system.

Recommended behavior:

- one selected platform per result view
- one URL-group box using the existing result-page structure
- one table that shows all recovered configuration interaction results for that platform
- summary cards above the table
- audit snapshot and explanation panel on the right

The rows represent **configuration interaction results**, not runtime browser-executed interactions.

### Table contract

The first Tag Scan UI should reuse the current issue-list table shape from the existing audit results flow.

Recommended columns:

- `Interaction Type`
- `Tracking Event`
- `Metadata`
- `Issue Type`
- `Detail`
- `Technical Fix`
- `Select`
- `Auto Heal`
- `Heal Status`

### Existing-flow label contract

To match the current audit results experience, `Issue Type` must follow the existing Johari-style labels already used in the product:

- `Accurate`
- `Mistracked`
- `Dark Data`
- `Unutilized`
- `Not Present`

Tag Scan should map its configuration findings into those UI labels rather than introducing a new result vocabulary in the table itself.

Suggested mapping:

- confidently recovered and aligned configuration -> `Accurate`
- recoverable but unclear / partially opaque mapping -> `Mistracked`
- expected interaction/configuration missing from deployed artifact -> `Dark Data`
- deployed configuration present but not meaningfully consumed in reporting semantics -> `Unutilized`
- interaction not exposed for the selected page/platform scope -> `Not Present`

The important distinction is:

- `mapped`, `missing`, `ambiguous`, `unsupported`, and `not_applicable` are backend assessment states
- `Accurate`, `Mistracked`, `Dark Data`, `Unutilized`, and `Not Present` are frontend display labels in the existing audit flow

### Detail column behavior

The `Detail` column should match the existing flow and use `Current:` / `Expected:` wording where applicable.

Examples:

- `Current: the deployed rule and action chain were recoverable and aligned with the expected configuration.`
- `Current: the interaction rule was recoverable, but the payload was too opaque to confirm the mapping. Expected: a recoverable event/action mapping for signup_click.`
- `Current: no recoverable rule/action combination was found for lead_submit. Expected: a deployed rule that maps the form submission interaction to the configured tracking event.`

Guidelines:

- `Accurate` rows may show only `Current:` when no expectation gap exists
- `Mistracked` and `Dark Data` rows should usually show both `Current:` and `Expected:`
- `Not Present` rows should explain whether absence is acceptable for the selected scope

### Technical Fix column behavior

The `Technical Fix` column should remain because it already exists in the product and helps engineering actionability.

Rules:

- `Accurate` -> show `—`
- `Not Present` -> show `—` unless a missing interaction is truly required for scope
- `Mistracked` -> provide an action-oriented correction
- `Dark Data` -> provide a concrete implementation or deployment fix
- `Unutilized` -> provide guidance on cleanup, enablement, or reporting alignment where relevant

Examples:

- `Review the Launch rule action and data element references so the deployed library exposes a clear mapping for signup_click.`
- `Add or restore a Launch rule for the form submission event and publish the library so lead_submit is present in the deployed configuration.`
- `Move the critical consent tracking into a recoverable configuration pattern, or validate it using Deep Scan or Page Scan runtime evidence if custom code is required.`

### Select / Auto Heal / Heal Status behavior

For the first Tag Scan version, these columns should be treated as compatibility columns rather than active features.

Recommended initial behavior:

- `Select` -> disabled or hidden
- `Auto Heal` -> render `Not in scope` or hide behind future capability flags
- `Heal Status` -> render `—`

Do not promise Auto Heal support for Tag Scan in the initial implementation unless a platform-specific remediation workflow is actually implemented.

### Summary wording above the table

For the URL-group summary line, use the same result vocabulary as the existing flow.

Example:

- `12 interaction result(s) • 7 accurate • 3 mistracked • 1 dark data • 1 not present`

This keeps Tag Scan visually aligned with the existing audit results screen even though the underlying evidence source is configuration assessment rather than runtime proof.

---

## 13. Implementation Path

### Step-by-step implementation

This section is the recommended execution order for implementation. It is intentionally incremental so Tag Scan can be added without destabilizing the current audit flow.

### Step 1: extend the request contract

Goal:

- allow the API to accept Tag Scan explicitly without breaking old requests

Changes:

- update `backend/models/analytics_presence_schemas.py`
- add additive `scan_type`
- keep `audit_depth` for compatibility
- validate that `tag_scan` requires `url` or `entry_url`

Outcome:

- the backend can recognize Tag Scan requests
- legacy audit requests continue unchanged

### Step 2: add the scan router

Goal:

- create one branching point for `deep_scan`, `page_scan`, and `tag_scan`

Changes:

- add `backend/core/audit/scan_router.py`
- update `backend/controllers/base_controller.py`
- update scheduled-audit routing if needed

Router responsibilities:

- resolve `scan_type`
- validate scan-specific inputs
- create audit/session records
- route only explicit `tag_scan` requests into `TagScanService`
- leave old execution on the legacy path when `scan_type` is absent

Outcome:

- Tag Scan is reachable through the existing endpoint
- old code path remains stable during rollout

### Step 3: create the Tag Scan package skeleton

Goal:

- establish the backend module boundary before implementing parser logic

Create:

- `backend/core/audit/tag_scan/__init__.py`
- `backend/core/audit/tag_scan/service.py`
- `backend/core/audit/tag_scan/container_discovery.py`
- `backend/core/audit/tag_scan/artifact_fetcher.py`
- `backend/core/audit/tag_scan/xdr_mapper.py`
- optional `backend/core/audit/tag_scan/schemas.py`

Outcome:

- the project has a dedicated Tag Scan package
- responsibilities are separated from the start

### Step 4: implement container and deployment discovery

Goal:

- identify which platform artifact exists before parsing

Implement in `container_discovery.py`:

- Launch library detection
- GTM container detection
- standalone Alloy detection
- Launch-hosted AEP Web SDK detection
- minimal CDP fallback when static HTML is insufficient

Capture:

- source page URL
- discovered artifact URL
- environment hints
- detected platform(s)

Outcome:

- Tag Scan can reliably determine which parser path to use

### Step 5: implement artifact fetching

Goal:

- fetch the minimum set of public files needed for interpretation

Implement in `artifact_fetcher.py`:

- fetch primary artifact
- follow referenced public chunks under strict limits
- record fetch status, URL, checksum, and size
- return missing or unreadable references explicitly

Outcome:

- all parser inputs become deterministic and testable

### Step 6: implement Adobe Launch parser

Goal:

- deliver the first working Tag Scan path on the most prepared platform

Implement in `adobe_parser.py`:

- extensions
- rules
- events
- conditions
- actions
- data elements
- split-file references
- confidence and source location metadata

Outcome:

- Adobe Launch Tag Scan becomes the first end-to-end backend slice

### Step 7: implement GTM parser

Goal:

- support GTM using the same service and result model

Implement in `gtm_parser.py`:

- tags
- triggers
- variables
- predicates
- trigger relationships
- runtime references where recoverable

Rules:

- do not invent names
- treat format drift as partial, not success
- mark encoded or opaque structures as ambiguous

Outcome:

- GTM joins the same Tag Scan pipeline without changing the top-level service contract

### Step 8: implement AEP parser

Goal:

- support AEP Web SDK as an explicit Tag Scan platform

Implement in `aep_parser.py`:

- Launch-hosted AEP Web SDK configuration recovery
- standalone Alloy recovery
- hybrid deployment support
- datastream ID
- org ID
- edge-domain hints
- recoverable `sendEvent`, consent, and identity markers
- recoverable XDM/event-type literals

Important:

- reuse normalized Launch parser output when AEP is delivered through Launch
- do not claim runtime `/interact` or `/ee` proof

Outcome:

- all three platforms are covered in the backend design

### Step 9: implement XDR mapping

Goal:

- convert normalized parser output into one common result model

Implement in `xdr_mapper.py`:

- platform-specific mapping logic
- shared output shape
- classification states:
  - `mapped`
  - `missing`
  - `ambiguous`
  - `unsupported`
  - `not_applicable`
- source references
- reason codes
- confidence

Outcome:

- parser outputs become consistent and UI-ready

### Step 10: implement completeness and result summary assembly

Goal:

- produce one final Tag Scan assessment object

Implement in `service.py`:

- call discovery
- call fetcher
- call parser
- call XDR mapper
- build `coverage_summary`
- determine completeness
- prepare `evidence_summary`

Summary fields should include:

- `scan_type`
- `completeness_status`
- `validation_status`
- `container_files_checked`
- `platforms_detected`
- `launch_rules_found`
- `gtm_tags_found`
- `aep_config_signals_found`
- `xdr_items_mapped`
- `xdr_items_missing`
- `xdr_items_ambiguous`
- `xdr_items_unsupported`

Outcome:

- Tag Scan has a single authoritative backend result payload

### Step 11: persist into the existing audit result flow

Goal:

- make Tag Scan visible to current result APIs without creating a separate report system

Persist:

- audit/session status
- additive `evidence_summary`
- additive `technical_details`
- scenario/result rows as needed for existing table rendering

Outcome:

- existing audit retrieval endpoints can serve Tag Scan results

### Step 12: adapt the frontend summary

Goal:

- show Tag Scan in the current audit result experience

Frontend work:

- add Tag Scan summary rendering
- add scan-type-aware badges and disclaimers
- render single-platform summary cards
- show platform detection and parser limitations

Outcome:

- users can recognize Tag Scan as a configuration assessment

### Step 13: adapt the existing results table for Tag Scan

Goal:

- reuse the current table structure with Tag Scan-specific row semantics

Use the existing table columns:

- `Interaction Type`
- `Tracking Event`
- `Metadata`
- `Issue Type`
- `Detail`
- `Technical Fix`
- `Select`
- `Auto Heal`
- `Heal Status`

Tag Scan-specific behavior:

- keep existing UI labels:
  - `Accurate`
  - `Mistracked`
  - `Dark Data`
  - `Unutilized`
  - `Not Present`
- format `Detail` using `Current:` / `Expected:`
- keep `Technical Fix` actionable for non-accurate rows
- disable or hide `Select`, `Auto Heal`, and `Heal Status` initially

Outcome:

- Tag Scan results fit naturally into the current audit results page

### Step 14: add exports and reporting support

Goal:

- keep Tag Scan consistent with the current reporting/export model

Implement:

- export summary support
- JSON payload support
- optional CSV/XLSX/PDF inclusion if the current export path supports additive sections

Outcome:

- Tag Scan can be reviewed outside the UI

### Step 15: add test coverage in the same order

Goal:

- verify each layer before rollout

Recommended order:

1. unit tests for discovery
2. unit tests for artifact fetcher
3. unit tests for Launch parser
4. unit tests for GTM parser
5. unit tests for AEP parser
6. unit tests for XDR mapping
7. integration tests for router and persistence
8. frontend rendering tests
9. mocked E2E flow

Outcome:

- implementation remains stable as each platform path is added

### Step 16: rollout order

Recommended rollout:

1. Adobe Launch
2. GTM
3. AEP Web SDK

Reason:

- Launch already has the strongest POC grounding
- GTM is structurally similar in terms of artifact assessment
- AEP has the highest deployment-shape variance and should come last

### Minimum viable first release

The best first release should include:

- explicit `scan_type=tag_scan`
- router support
- Launch-only backend path
- result summary rendering
- existing-table adaptation
- no Auto Heal promise

That gives the team a production-shaped vertical slice before adding GTM and AEP.

### Code-level execution shape

The intended code path is:

```text
POST /api/analytics-presence-audit/run
  -> base_controller.py
  -> ScanRouter
  -> TagScanService
      -> container_discovery.py
      -> artifact_fetcher.py
      -> adobe_parser.py | gtm_parser.py | aep_parser.py
      -> xdr_mapper.py
      -> completeness evaluation
      -> persistence into existing audit result flow
```

### Intended module responsibilities

#### `scan_router.py`

- resolve `scan_type`
- validate scan-specific inputs
- route explicit `tag_scan` requests to `TagScanService`
- preserve existing response shape

#### `service.py`

- orchestrate the full Tag Scan
- decide which parser path is needed
- aggregate parser outputs
- invoke XDR mapping
- build the result summary
- persist additive result fields

#### `container_discovery.py`

- discover Launch, GTM, Alloy, or related deployment URLs and IDs
- use minimal CDP fallback only when static HTML is insufficient

#### `artifact_fetcher.py`

- fetch primary artifacts
- fetch referenced public chunks within strict limits
- capture fetch success/failure, URL, and checksum metadata

#### `adobe_parser.py`

- recover Launch/Tags extensions, rules, events, conditions, actions, and data elements

#### `gtm_parser.py`

- recover GTM tags, triggers, variables, predicates, and relationships

#### `aep_parser.py`

- recover AEP Web SDK deployment evidence from Launch-hosted, standalone Alloy, or hybrid public artifacts

#### `xdr_mapper.py`

- compare normalized parser output with expected XDR items
- emit backend classification states
- provide source references, reason codes, and confidence

### Phase 3: platform parsers

1. Implement `adobe_parser.py`
2. Implement `gtm_parser.py`
3. Implement `aep_parser.py`

### Phase 4: UI and reporting

1. Add Tag Scan summary component
2. Add exports
3. Add mocked E2E flow

### Lowest-risk delivery order

1. Adobe Launch
2. GTM
3. AEP Web SDK

That order is operationally safe because the Adobe Launch POC already exists and AEP has the highest deployment-shape variance.

---

## 14. Coding Standards and Design Rules

### Keep the controller thin

`base_controller.py` should validate request/auth/project access and delegate to the router. It should not contain Tag Scan parsing logic.

### Keep parsers pure

Parsers should mostly be deterministic transforms:

- input: artifact text plus metadata
- output: normalized parsed model plus warnings, confidence, and source references

### Keep parser and mapper separate

Do not mix artifact parsing and XDR policy interpretation in the same module.

### Treat uncertainty honestly

If a construct cannot be interpreted with confidence:

- mark `ambiguous`, not `mapped`
- mark `unsupported`, not silently ignored

### Reuse Launch output for AEP when appropriate

If AEP Web SDK is deployed through Adobe Launch, the AEP parser should consume normalized Launch parser output where possible instead of reparsing the same artifact from scratch.

### Do not overbuild orchestration

The initial Tag Scan path should be simpler than Deep Scan:

- no durable per-page queue
- no discovery frontier
- no multi-page BFS

Only add heavier orchestration if measurement later proves a real need.

---

## 15. Testing Strategy

### Unit tests

- Launch parser fixtures
- GTM parser fixtures
- AEP parser fixtures
- XDR mapping classification rules
- completeness gate rules
- artifact discovery normalization

### Integration tests

- request routed by `scan_type=tag_scan`
- one result persisted through existing audit tables
- additive summary fields preserved
- legacy requests still unchanged

### Fixture coverage

- valid Launch build
- split Launch build
- valid GTM artifact
- changed/minified GTM format
- Launch-hosted AEP Web SDK
- standalone Alloy deployment
- hybrid AEP deployment
- missing referenced chunk
- unreadable or unsupported construct

### E2E tests

- start Tag Scan
- show progress
- render configuration assessment
- render partial result with limitations

---

## 16. Risks and Mitigations

### Risk: false certainty from public artifacts

Mitigation:

- require confidence metadata
- use `ambiguous` and `unsupported` classifications
- keep the runtime-proof disclaimer visible

### Risk: AEP deployment shape variance

Mitigation:

- support Launch-hosted, standalone Alloy, and hybrid patterns
- keep the first version conservative
- classify uncertain runtime-only constructs as ambiguous

### Risk: parser brittleness against minified vendor changes

Mitigation:

- version parsers
- maintain golden fixtures
- treat parse drift as partial, not success

### Risk: over-coupling with Deep Scan

Mitigation:

- share contracts and result shape
- keep execution path separate

---

## 17. Final Recommended Position

Tag Scan should be implemented as a **separate service path** inside the existing audit endpoint and router, not as a branch inside the legacy runtime audit executor.

The platform model should be:

- Adobe Launch parser for Launch/Tags deployments
- GTM parser for GTM deployments
- AEP parser for Launch-hosted or standalone Alloy recoverable configuration

All three should feed one common XDR mapping and result model.

This is the most feasible production path because it:

- preserves current API compatibility
- keeps runtime and configuration evidence clearly separated
- supports all three platforms explicitly
- allows incremental rollout
- keeps the implementation modular and testable

---

## 18. Recommended File Plan

### Backend

- `backend/models/analytics_presence_schemas.py`
- `backend/controllers/base_controller.py`
- `backend/core/audit/scan_router.py`
- `backend/core/audit/tag_scan/container_discovery.py`
- `backend/core/audit/tag_scan/artifact_fetcher.py`
- `backend/core/audit/tag_scan/adobe_parser.py`
- `backend/core/audit/tag_scan/gtm_parser.py`
- `backend/core/audit/tag_scan/aep_parser.py`
- `backend/core/audit/tag_scan/xdr_mapper.py`
- `backend/core/audit/tag_scan/service.py`

### Frontend

- `frontend/components/tag-scan-summary.tsx`
- `frontend/components/ui/scan-type-picker.tsx`
- `frontend/components/audit-results-real.tsx`
- `frontend/lib/audit-api.ts`
- `frontend/lib/audit-export-utils.ts`

### Documentation

- `docs/docs/CDP_SCAN_IMPLEMENTATION_PLAN.md`
- `docs/docs/TAG_SCAN_THREE_PLATFORM_DESIGN.md`

