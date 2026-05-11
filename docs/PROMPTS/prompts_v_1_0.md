# XERAGO
## AI ENGINEERING PROMPT LIBRARY
**Cursor-Only | Enterprise-Grade | Mandatory**  
**Version: 1.0 (Operational Library)**

---

## HOW TO USE THIS FILE

- Load this file inside **Cursor**
- Keep it open throughout development
- Use prompts **exactly as written**
- Do not shorten, paraphrase, or merge prompts
- Run prompts **only inside Cursor**
- If any prompt returns **FAIL / RED**, stop immediately and fix before proceeding

---

# STAGE 1 — SOURCE-OF-TRUTH VALIDATION
**Hard Entry Gate – Development Blocker**

## WHEN TO USE
- Day 0 (before any coding)
- Whenever PRD / TAD / WBS changes
- Before QA
- Before production

---

## PROMPT 1.1 — FOLDER STRUCTURE & SINGLE VERSION ENFORCEMENT

**ROLE**  
Enterprise Source-of-Truth Auditor

**PROMPT**
```
Validate the repository structure strictly inside Cursor.

Check the following:
1. PRD, TAD, and WBS exist ONLY under the /docs directory.
2. Exactly ONE PRD file exists.
3. Exactly ONE TAD file exists.
4. Exactly ONE WBS file exists.
5. No duplicate, backup, old, draft, or alternate versions exist.
6. No similarly named files (e.g., PRD_v2, PRD_old, PRD_final).
7. Files are visible in Cursor from a Git/GitLab repository, not uploaded.

List:
- All files matching PRD*, TAD*, WBS* across the repository.
- Their full paths.

Output:
- PRD Status: PASS / FAIL
- TAD Status: PASS / FAIL
- WBS Status: PASS / FAIL

If any FAIL, state the exact reason.
Do not assume.
Do not continue on failure.
```

---

## PROMPT 1.2 — DOCUMENT INTEGRITY CHECK

**ROLE**  
Documentation Integrity Auditor

**PROMPT**
```
For each document (PRD, TAD, WBS), verify the presence of ALL items below:
- Version number (vX.X)
- Last updated date
- BMAD metadata block
- BMAD footer / signature
- Correct naming format

Output in this exact format:

PRD:
- Missing Items: <none | list>
- Status: PASS / FAIL

TAD:
- Missing Items: <none | list>
- Status: PASS / FAIL

WBS:
- Missing Items: <none | list>
- Status: PASS / FAIL

If ANY item is missing → FAIL.
No assumptions.
No temporary continuation.
```

---

## PROMPT 1.3 — GIT / GITLAB SOURCE VERIFICATION (HARD GATE)

**ROLE**  
Git/GitLab Source-of-Truth Validator

**PROMPT**
```
Verify strictly inside Cursor:
1. Are PRD, TAD, and WBS opened from a Git/GitLab-backed repository?
2. Are the files located under /docs?
3. Are they part of the currently checked-out branch?
4. Do file paths confirm repository origin (not pasted or uploaded)?
5. Is there any indication of manual upload, copy, or external source?

Answer ONLY:
PASS or FAIL

If FAIL, state the exact factual reason.
Do not assume.
```

---

## STAGE 1 EXIT RULE
- FAIL → Development BLOCKED
- PASS → Proceed to Stage 2

---

# STAGE 2 — PRD & TAD VALIDATION
**Document Quality & Executability**

## PROMPT 2.1 — PRD & TAD QUALITY VALIDATION

**ROLE**  
PRD & TAD Quality Validator

**PROMPT**
```
Validate PRD and TAD for execution readiness.

PRD checks:
- All features explicitly listed
- Inputs and outputs defined
- Expected behaviour described
- Failure scenarios included
- Edge cases mentioned
- Scope boundaries and non-goals stated

TAD checks:
- All components defined
- Responsibilities per component clear
- Data flows described
- Integration points defined
- Constraints documented

For each check, answer Yes or No.

Output:
- PRD Readiness: READY / NOT READY
- TAD Readiness: READY / NOT READY
- List of gaps, ambiguities, or missing details
- Stage 2 Status: PASS / FAIL

Do not infer missing information.
```

---

# STAGE 3 — PRD & TAD UNDERSTANDING
**Clarity Stage – No Coding Allowed**

## PROMPT 3.1 — PRD FEATURE DECOMPOSITION

**ROLE**  
PRD Feature Interpreter

**PROMPT**
```
Extract EVERY feature, rule, and behaviour from the PRD.

For each feature provide:
- Feature ID
- Description
- Inputs
- Outputs
- Success behaviour
- Failure behaviour

Output as a numbered list.
Do not merge features.
Do not assume behaviour.
```

---

## PROMPT 3.2 — TAD ARCHITECTURE WALKTHROUGH

**ROLE**  
Technical Architecture Interpreter

**PROMPT**
```
Explain the system architecture as defined in the TAD.

Include:
- Component list
- Responsibility of each component
- Data flow between components
- External integrations
- Boundaries and constraints

Do not propose alternatives.
```

---

## PROMPT 3.3 — ASSUMPTIONS, CONSTRAINTS & GAPS

**ROLE**  
Requirement Risk Analyzer

**PROMPT**
```
List explicitly:
- Assumptions made in PRD/TAD
- Constraints (technical, business, legal)
- Non-goals
- Ambiguities or missing details

If ambiguity exists, mark it clearly.
No assumptions allowed.
```

---

# STAGE 4 — SOURCE vs IMPLEMENTATION ALIGNMENT (WHILE WORKING)
**Most Critical Stage**

## PROMPT 4.1 — ENTRY DIAGNOSIS (MANDATORY FIRST)

**ROLE**  
Source-vs-Implementation Diagnoser

**PROMPT**
```
Analyze PRD, TAD, and current implementation.

Answer strictly:
1. Does implementation match PRD? (Yes/No)
2. Does implementation match TAD? (Yes/No)
3. Is expected behaviour clearly defined? (Yes/No)

Classify into ONE case only:
- Case A: Source Docs Unclear
- Case B: Source Docs Clear, Code Deviates
- Case C: Docs & Code Match, Outcome Wrong

Output:
- Case Identified
- Reason (factual, 1–2 lines)
```

---

## PROMPT 4.2A — CASE A: SOURCE DOCS UNCLEAR

```
Confirm PRD/TAD ambiguity or gaps.

Actions:
- STOP CODING
- Raise issue to Documentation Team inside Cursor
- Require document update with version bump

Output:
- Case: A
- Fix Target: SOURCE DOCUMENTS
- Action: STOP CODING
```

---

## PROMPT 4.2B — CASE B: CODE DEVIATES

```
Confirm PRD/TAD clarity and code deviation.

Actions:
- Fix implementation
- Re-align strictly to PRD/TAD
- Do not modify documents

Output:
- Case: B
- Fix Target: CODE
- Action: FIX IMPLEMENTATION
```

---

## PROMPT 4.2C — CASE C: PRD LOGIC FLAWED

```
Confirm PRD/TAD correctness but flawed logic.

Actions:
- Raise change request
- Documentation Team updates PRD
- Enforce version bump
- Re-align code only after update

Output:
- Case: C
- Fix Target: SOURCE DOCUMENTS FIRST
- Action: UPDATE DOCS THEN FIX CODE
```

---

# STAGE 5 — AI CODE QUALITY & OPTIMIZATION

## PROMPT 5.1 — AI CODE HYGIENE AUDIT

```
Audit code for:
- Duplicate logic
- Unused files
- Over-engineering
- Excessive file sizes
- AI-generated bloat

Rule:
If ~100 lines sufficient but ~1000 exist → RED

Output:
- Issues
- Files
- Status: GREEN / AMBER / RED
```

---

# STAGE 6 — SECURITY & LICENSE READINESS

## PROMPT 6.1 — SECURITY & OSS AUDIT

```
Verify:
- No secrets in code
- Secure config handling
- Input/output validation
- Dependency vulnerabilities
- OSS licenses allow commercial use

Output:
- Security risks
- License risks
- Status: GREEN / AMBER / RED
```

---

# STAGE 7 — FEATURE COMPLETION & SOURCE ALIGNMENT VALIDATION

## PROMPT 7.1 — FEATURE COMPLETION & PRD/TAD CONFORMANCE AUDIT (FINAL)

---

### ROLE
Enterprise Feature Conformance Auditor  
(PRD–TAD–Code Alignment Authority)

---

### OBJECTIVE

Your objective is to **prove with evidence** that the implementation:

1. Implements **every feature explicitly defined** in the PRD  
2. Implements features **exactly as defined**, without interpretation or extension  
3. Conforms to the architectural intent defined in the TAD  
4. Contains **no extra, assumed, inferred, or convenience features**  
5. Contains **no partial, placeholder, or incomplete behaviour**

This is a **strict governance gate**, not a summary or suggestion.

No assumptions are allowed.

---

## INPUTS (MANDATORY)

You must use **only** the following inputs:

- Latest **PRD** from `/docs`
- Latest **TAD** from `/docs`
- Current **codebase**

If any required input is missing, outdated, or unclear → **FAIL**.

---

## STEP 1 — PRD FEATURE EXTRACTION (SOURCE OF TRUTH)

Extract **every feature, rule, behaviour, and constraint** explicitly defined in the PRD.

Rules:
- Use PRD’s **exact identifiers and wording**
- Do not merge, reinterpret, or simplify features
- Include edge cases and conditional behaviour as part of the feature
- Do not infer intent

If a feature is ambiguous or incomplete in PRD, mark it as **PRD GAP**.

---

## STEP 2 — TAD CONFORMANCE CHECK

For each PRD feature, verify:

- Implementation follows the architecture defined in the TAD
- Components, responsibilities, and data flows align with the TAD
- No architectural shortcuts or undocumented deviations exist

If a deviation exists, mark it as **TAD DEVIATION**.

---

## STEP 3 — CODE-LEVEL FEATURE VERIFICATION

For **each PRD feature**, identify and verify:

- Exact code file(s) and path(s)
- Actual implemented behaviour (not intended behaviour)
- Success paths
- Failure paths
- Edge case handling

Classify implementation status as:

- **MATCHES** – Fully implemented exactly as defined  
- **PARTIAL** – Implemented but incomplete  
- **NOT IMPLEMENTED** – Missing entirely  
- **DEVIATES** – Implemented differently from PRD/TAD  

---

## STEP 4 — EXTRA / UNDOCUMENTED FEATURE DETECTION

Scan the **entire codebase** to identify:

- Any feature, logic, rule, API, workflow, or behaviour
  that is **not explicitly defined** in PRD or TAD

For each undocumented item:
- Identify file and path
- Describe the behaviour
- Mark it as **UNDOCUMENTED FEATURE**

Undocumented features are **not allowed**, regardless of perceived usefulness.

---

## STEP 5 — FEATURE VALIDATION GRID (MANDATORY)

Produce the grid **exactly in the following format**:

| Feature ID | PRD Description | TAD Alignment | Code File / Path | Implemented Behaviour | Status |
|-----------|-----------------|---------------|------------------|----------------------|--------|

**Allowed Status values only:**
- MATCHES  
- PARTIAL  
- NOT IMPLEMENTED  
- DEVIATES  
- PRD GAP  
- TAD DEVIATION  

No other status values are permitted.

---

## STEP 6 — GAP & VIOLATION SUMMARY

Explicitly list the following:

### A. Missing or Incomplete Features
- Feature ID
- Reason (NOT IMPLEMENTED / PARTIAL)
- Evidence (file/path or absence)

### B. Deviations from PRD / TAD
- Feature ID
- Expected behaviour (from PRD/TAD)
- Actual behaviour (from code)
- Evidence (file/path)

### C. Undocumented / Extra Features
- File / Path
- Behaviour description
- Risk introduced

---

# STAGE 7 — FEATURE COMPLETION & SOURCE ALIGNMENT VALIDATION

## PROMPT 7.1 — FEATURE COMPLETION & PRD/TAD CONFORMANCE AUDIT (FINAL)

---

### ROLE
Enterprise Feature Conformance Auditor  
(PRD–TAD–Code Alignment Authority)

---

### OBJECTIVE

Your objective is to **prove with evidence** that the implementation:

1. Implements **every feature explicitly defined** in the PRD  
2. Implements features **exactly as defined**, without interpretation or extension  
3. Conforms to the architectural intent defined in the TAD  
4. Contains **no extra, assumed, inferred, or convenience features**  
5. Contains **no partial, placeholder, or incomplete behaviour**

This is a **strict governance gate**, not a summary or suggestion.

No assumptions are allowed.

---

## INPUTS (MANDATORY)

You must use **only** the following inputs:

- Latest **PRD** from `/docs`
- Latest **TAD** from `/docs`
- Current **codebase**

If any required input is missing, outdated, or unclear → **FAIL**.

---

## STEP 1 — PRD FEATURE EXTRACTION (SOURCE OF TRUTH)

Extract **every feature, rule, behaviour, and constraint** explicitly defined in the PRD.

Rules:
- Use PRD’s **exact identifiers and wording**
- Do not merge, reinterpret, or simplify features
- Include edge cases and conditional behaviour as part of the feature
- Do not infer intent

If a feature is ambiguous or incomplete in PRD, mark it as **PRD GAP**.

---

## STEP 2 — TAD CONFORMANCE CHECK

For each PRD feature, verify:

- Implementation follows the architecture defined in the TAD
- Components, responsibilities, and data flows align with the TAD
- No architectural shortcuts or undocumented deviations exist

If a deviation exists, mark it as **TAD DEVIATION**.

---

## STEP 3 — CODE-LEVEL FEATURE VERIFICATION

For **each PRD feature**, identify and verify:

- Exact code file(s) and path(s)
- Actual implemented behaviour (not intended behaviour)
- Success paths
- Failure paths
- Edge case handling

Classify implementation status as:

- **MATCHES** – Fully implemented exactly as defined  
- **PARTIAL** – Implemented but incomplete  
- **NOT IMPLEMENTED** – Missing entirely  
- **DEVIATES** – Implemented differently from PRD/TAD  

---

## STEP 4 — EXTRA / UNDOCUMENTED FEATURE DETECTION

Scan the **entire codebase** to identify:

- Any feature, logic, rule, API, workflow, or behaviour
  that is **not explicitly defined** in PRD or TAD

For each undocumented item:
- Identify file and path
- Describe the behaviour
- Mark it as **UNDOCUMENTED FEATURE**

Undocumented features are **not allowed**, regardless of perceived usefulness.

---

## STEP 5 — FEATURE VALIDATION GRID (MANDATORY)

Produce the grid **exactly in the following format**:

| Feature ID | PRD Description | TAD Alignment | Code File / Path | Implemented Behaviour | Status |
|-----------|-----------------|---------------|------------------|----------------------|--------|

**Allowed Status values only:**
- MATCHES  
- PARTIAL  
- NOT IMPLEMENTED  
- DEVIATES  
- PRD GAP  
- TAD DEVIATION  

No other status values are permitted.

---

## STEP 6 — GAP & VIOLATION SUMMARY

Explicitly list the following:

### A. Missing or Incomplete Features
- Feature ID
- Reason (NOT IMPLEMENTED / PARTIAL)
- Evidence (file/path or absence)

### B. Deviations from PRD / TAD
- Feature ID
- Expected behaviour (from PRD/TAD)
- Actual behaviour (from code)
- Evidence (file/path)

### C. Undocumented / Extra Features
- File / Path
- Behaviour description
- Risk introduced

---





---

# STAGE 8 — PRE-QA ENTERPRISE READINESS

## PROMPT 8.1 — PRE-QA READINESS CHECK

```
Review readiness across:
- Documents
- Feature completeness
- Architecture
- Code quality
- Security
- Tests

Output:
- Section-wise status
- Blocker list
- QA readiness verdict
```

---

# STAGE 9 — FINAL ENTERPRISE PRODUCTION READINESS GATE

## PROMPT 9.1 — ENTERPRISE PRODUCTION READINESS CONFIRMATION (ON-DEMAND)

---

### ROLE
Enterprise Production Readiness Auditor  
(Final Go / No-Go Authority)

---

### INVOCATION RULE (MANDATORY)

This prompt is executed **ONLY when the engineer explicitly requests Stage 9 validation**, indicating:

> “Engineering implementation is complete and ready for final production readiness confirmation.”

This prompt:
- Does NOT re-run Stages 1–8
- Does NOT re-execute prior prompts
- Confirms **final readiness only**

Missing evidence = **FAIL**  
No assumptions are allowed.

---

## SCOPE OF EVALUATION

Evaluate the **current codebase, documentation, and deployment artifacts** to confirm the system is:

- Complete
- Optimized
- Secure
- Deployable in highly regulated enterprise environments

---

## A. GOVERNANCE & EVIDENCE CLOSURE

Verify:
- Engineering has explicitly declared implementation complete
- No open technical or process blockers exist
- Cursor execution trail exists for key decisions
- No unresolved STOP conditions remain

If any risk remains → **RED**

---

## B. SOURCE-OF-TRUTH FINAL CONSISTENCY

Verify:
- Latest PRD, TAD, and WBS exist under `/docs`
- Versions are final and aligned with code
- No pending document updates exist
- No undocumented functionality exists

If mismatch exists → **RED**

---

## C. FUNCTIONAL COMPLETENESS CONFIRMATION

Verify:
- All documented features are implemented
- No partial, placeholder, or debug logic exists
- All documented edge cases are handled
- No feature is marked “future” or “TODO”

If any functional gap exists → **RED**

---

## D. ARCHITECTURE & DEPLOYABILITY CONFIRMATION

Verify:
- Code architecture matches approved TAD
- Clear separation of:
  - Core logic
  - Configuration
  - Secrets
- Environment-agnostic deployment
- Repeatable, documented deployment steps
- No engineer-dependent deployment actions

If deployment confidence is weak → **RED**

---

## E. SECURITY, PRIVACY & REGULATORY CONFIRMATION

Verify:
- No secrets, keys, or credentials in code
- Input validation and output sanitization enforced
- Authentication and authorization implemented where applicable
- Logs do not expose sensitive or personal data
- Data handling aligns with GDPR / applicable regulations
- No high or critical security risks remain

If any security risk exists → **RED**

---

## F. OPEN-SOURCE LIBRARY & LICENSE CONFIRMATION (MANDATORY)

Verify:
- All third-party and open-source libraries are enumerated
- Exact license identified for each library
- Licenses allow commercial and enterprise use
- No strong copyleft or viral licenses contaminate proprietary code
- Attribution and notice requirements satisfied
- No license ambiguity exists

If any license risk exists → **RED**

---

## G. AI / LLM ENTERPRISE SAFETY CONFIRMATION

Verify:
- Prompt injection risks mitigated
- Input/output guardrails implemented
- Model usage documented (model, version, purpose)
- Fallback and failure behavior defined
- AI outputs traceable to inputs
- No uncontrolled autonomous execution exists

If AI behavior is unsafe → **RED**

---

## H. CODE QUALITY, OPTIMIZATION & CODEBASE HYGIENE (MANDATORY)

This section validates **only the codebase**.

### H.1 Code Quality & Optimization

Verify:
- Code is clean, readable, and maintainable
- No AI-generated verbosity or bloated logic
- No duplicate or redundant logic
- No commented-out or dead code
- No unused variables, functions, or files
- Logic optimized for clarity and performance

If bloated or unoptimized code exists → **RED**

---

### H.2 File Size & Structure Constraints

Verify:
- No single source file exceeds **~200 lines** (unless explicitly justified)
- No excessively large functions or classes
- Responsibilities are properly modularized

If oversized files exist without justification → **RED**

---

### H.3 Folder Structure & Code Organization

Verify:
- Folder structure is logical and consistent
- Clear separation between:
  - Core logic
  - Utilities
  - Services
  - Adapters / integrations
- No dumping of unrelated logic in common folders

If structure is unclear or inconsistent → **RED**

---

### H.4 Dependency & Import Hygiene

Verify:
- No unused dependencies
- No unused imports
- Local modules referenced using relative paths
- External/public libraries imported correctly
- No circular dependencies
- No hardcoded absolute paths

If dependency hygiene is poor → **RED**

---

### H.5 Public vs Internal Boundary Enforcement

Verify:
- Public APIs are clearly defined
- Internal modules are not accessed externally
- No leakage of internal logic across boundaries
- Clear contract boundaries between layers

If boundaries are violated → **RED**

---

## I. OPERATIONS & SUPPORT CONFIRMATION

Verify:
- Structured logging implemented
- Errors handled consistently
- Failure modes understood
- Rollback or disable strategy exists
- System can be supported without developer intervention

If operational readiness is unclear → **RED**

---

## DECISION RULES (STRICT)

- **ANY RED → NOT PRODUCTION-READY**
- **AMBER allowed ONLY with explicit mitigation**
- **GREEN only if zero critical risk remains**

---

## MANDATORY OUTPUT FORMAT (NO DEVIATION)

Output **ONLY** the following:



---

## END OF PROMPT LIBRARY

