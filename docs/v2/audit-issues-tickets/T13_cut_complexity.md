# T13 — Simple audit in `experiments/` vs unnecessary complexity in production

**Status:** Pending  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Production accrued duplicate saves, read-time repair, duplicate redispatch, dual JSON + page-collection paths.

## Work

- After T09–T12/T16: delete read-time repair; single redispatch; single scenario write path; prefer page_collections → finish flatten over legacy blob dual-write where safe.
- Do not delete Playwright stack in this ticket (doc: not mid-flight without checklist). Gate which scan types use CDP vs Playwright only.
- Leave Tag on `TagScanService`.

## Definition of done

- Checklist from facts “Unnecessary or high-cost additions” all addressed or explicitly deferred with owner.
- Import graph: no production use of experiment runners.

## Proof of done

- Written checklist with PR links for each removed duplication.
- Smoke: Page + Deep + Tag still green on fixtures.
