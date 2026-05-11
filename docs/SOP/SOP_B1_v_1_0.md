# B1 – SOP (Training & Execution Version)
## Source-of-Truth Validation, Understanding & Alignment (AI Engineers)

**SOP Code:** XER-PROD-SOP-B1  
**Version:** 3.4 (Training + Execution Unified)  
**Effective Date:** Immediate  
**Applies To:** ALL AI Engineers  
**Execution Environment:** Cursor ONLY  

---

## 1. HOW THIS DOCUMENT MUST BE USED

This document serves **two purposes simultaneously**:

1. **Training Reference**  
   To understand *why* each step exists and *how* to apply it correctly.

2. **Execution SOP**  
   To be followed **strictly** during actual project work.

Once an engineer is onboarded, this SOP is **not optional** and **not advisory**.

---

## 2. CORE EXECUTION PRINCIPLE

> **PRD and TAD define the system.  
> Code only implements what is defined.**

- If documents are unclear → work must stop  
- If documents are clear → code must follow exactly  
- If outcomes are wrong → documents must be corrected first  

This SOP ensures **consistency, predictability, and controlled execution**.

---

## 3. MANDATORY EXECUTION ENVIRONMENT

All activities under this SOP **must be performed only inside Cursor**.

This includes:
- Loading PRD, TAD, WBS
- Validation
- Understanding
- Gap identification
- Conflict diagnosis
- Alignment decisions

Any activity outside Cursor is **invalid** under this SOP.

---

# STAGE 1 — SOURCE DOCUMENT PLACEMENT & INTEGRITY

## Why this stage exists

This stage ensures **every engineer works from the same verified source**.

It prevents:
- Parallel interpretations
- Outdated documents
- Local or shared copies
- Conflicting implementations

---

## What engineers must do

- Accept **only** Git/GitLab repository links
- Open documents **only inside Cursor**
- Verify placement under `/docs`
- Confirm exactly one PRD, one TAD, one WBS

If documents are received in any other format, they must be ignored.

---

## Mandatory validation (Master Prompt Library)

**Document:** *Xerago AI Engineering Prompt Library – Version 1.0*  

Execute inside Cursor:
- **Prompt 1.1** — Folder Structure & Single Version Enforcement  
- **Prompt 1.2** — Document Integrity Check  
- **Prompt 1.3** — Git / GitLab Source Verification  

If **any prompt returns FAIL**, development is blocked.

---

# STAGE 2 — PRD & TAD UNDERSTANDING (CLARITY STAGE)

## Why this stage exists

This stage ensures:
- Expectations are explicit
- No behaviour is assumed
- Missing logic is identified early
- Engineers do not fill gaps informally

**No coding is permitted in this stage.**

---

## Authority and ownership (NON-NEGOTIABLE)

### Authority Grid — PRD & TAD Ownership (FINAL)

| Role | Can Update PRD | Can Update TAD |
|-----|---------------|---------------|
| AI Engineer | No | No |
| Troubleshooter | No | No |
| Pod Lead | No | No |
| Product Owner | No | No |
| Scrum Master | No | No |
| Technical Architect | No | No |
| Documentation Team | Yes | Yes |
| BMAD Process | Required | Required |

**Rule:**  
AI Engineers never update PRD or TAD.  
They only raise gaps inside Cursor.

---

## How understanding must be done

Use the **Master Prompt Library**:

### PRD understanding
- **Prompt 3.1** — PRD Feature Decomposition  
- **Prompt 2.1** — PRD Readiness & Quality Validation  

### TAD understanding
- **Prompt 3.2** — TAD Architecture Walkthrough  

If any ambiguity or gap is detected:
1. Raise issue inside Cursor  
2. Documentation Team updates documents  
3. Version bump applied  
4. Restart from Stage 1  

---

# STAGE 3 — SOURCE vs IMPLEMENTATION ALIGNMENT (WHILE WORKING)

This stage applies **during active development**, not only at review time.

---

## Why this stage is critical while working

When behaviour is unexpected, the first question must be:

> **Is the issue in the documents or in the code?**

Skipping this step causes uncontrolled divergence and rework.

---

## Mandatory entry step (NO EXCEPTIONS)

Execute from the **Master Prompt Library**:

- **Prompt 4.1** — Source vs Implementation Entry Diagnosis  

This classifies the situation into **exactly one case**.

---

## Case A — Source Documents Unclear

### Why this matters
Unclear requirements lead to inconsistent implementations.

### What this means
- PRD ambiguous or incomplete  
- Missing edge cases  
- TAD gaps  

### What to do
1. Stop coding immediately  
2. Raise issue inside Cursor  
3. Notify Documentation Team  
4. Wait for updated PRD/TAD with version bump  

### Prompt to use
- **Prompt 4.2A** — Case A: Source Docs Unclear  

**Fix target:** PRD / TAD  
**Who acts:** Documentation Team  

---

## Case B — Source Documents Clear, Code Deviates

### Why this matters
Deviation creates undocumented behaviour.

### What this means
- PRD and TAD are clear  
- Code does not match them  

### What to do
1. Correct implementation  
2. Align strictly to PRD/TAD  
3. Do not modify documents  

### Prompt to use
- **Prompt 4.2B** — Case B: Code Deviates  

**Fix target:** Code  
**Who acts:** AI Engineer  

---

## Case C — Documents and Code Match, Outcome Incorrect

### Why this matters
Fixing code hides a design issue that will reappear.

### What this means
- Code matches PRD/TAD  
- Outcome is incorrect  
- Root cause is design logic  

### What to do
1. Raise change request inside Cursor  
2. Documentation Team updates PRD  
3. Version bump applied  
4. Update code only after document change  

### Prompt to use
- **Prompt 4.2C** — Case C: PRD Logic Flawed  

**Fix target:** PRD first  
**Who acts:** Documentation Team  

---

## Stage 3 Enforcement Rule

- Prompt 4.1 cannot be skipped  
- Cases cannot be chosen manually  
- Coding cannot continue after STOP condition  

Violation is a **process non-compliance**.

---

# WHY THIS MATTERS — PRACTICAL EXAMPLES

### Example 1: Missing edge case
PRD did not define retry behaviour.  
Different implementations emerged.  
Root cause: Case A not raised early.

### Example 2: Code workaround
Implementation adjusted without PRD update.  
Later changes reintroduced the issue.  
Root cause: Case C treated as Case B.

### Example 3: Non-Git document
A shared PDF was used instead of Git PRD.  
Implementation diverged.  
Root cause: Stage 1 violation.

---

## FINAL OPERATING PRINCIPLE

- Documents define intent  
- Prompts define execution  
- Engineers do not infer  
- Engineers escalate early and correctly  

---

**END OF TRAINING + EXECUTION SOP**
