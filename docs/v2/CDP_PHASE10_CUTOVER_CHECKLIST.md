# CDP Phase 10 cutover checklist

**Status:** Prep only — default browser engine remains unchanged.  
**Do not** set production `AUDIT_BROWSER_ENGINE=nodriver` globally until Phase 7–9 exit gates pass.

Related: `docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md` (Phase 10), `env_cdp_browser_canary_percent()` in `backend/env_defaults.py`.

---

## Preconditions

- [ ] Phase 5 interaction/journey parity accepted (no silent omissions; safety blocks hold)
- [ ] Phase 6 completeness + ExactValidation gates green on canary projects
- [ ] Phase 7 50 / 200 / 800 measured benchmark runs recorded (not synthetic SLA fills)
- [ ] Phase 8 Page Scan + Phase 9 Tag Scan UI/acceptance signed
- [ ] Redis/Celery HA, progress bridge, and rollback runbook reviewed
- [ ] Frontend Playwright E2E suite still green (do **not** remove `@playwright/test`)

---

## Canary percentage steps (`CDP_BROWSER_CANARY_PERCENT`)

Sticky project hashing via `project_in_cdp_browser_canary(project_id)`. Default **0** = no canary traffic.

| Step | Percent | Scope | Hold criteria before next step |
|------|---------|-------|--------------------------------|
| 0 | `0` (default) | None | Prep complete |
| 1 | Internal / selected projects | Explicit allow-list or staging | Success, completeness, parity OK for ≥1 soak window |
| 2 | `10` | ~10% of projects (sticky hash) | Scan success, completeness, evidence parity, crash rate within agreed ops thresholds |
| 3 | `50` | Half of projects | Same monitors; support incident rate acceptable |
| 4 | `100` | All projects | Soak period complete; Playwright backend retirement scheduled |

Set:

```bash
# Examples only — do not enable in production without sign-off
export CDP_BROWSER_CANARY_PERCENT=10
# later:
export CDP_BROWSER_CANARY_PERCENT=50
# finally:
export CDP_BROWSER_CANARY_PERCENT=100
```

Engine switch wiring that **consumes** this helper is intentionally deferred; raising the percent alone must not change behaviour until cutover code paths are enabled.

---

## Monitor during each step

- Scan success / failure rates
- `completeness_status` distribution (never treat non-terminal as `complete`)
- Evidence / beacon parity vs Phase 0 baseline
- Page duration p50/p95
- Worker / browser crashes and RSS
- Customer-site load / rate-limit signals
- Support incidents

---

## Rollback

1. Set `CDP_BROWSER_CANARY_PERCENT=0` immediately.
2. Ensure default engine remains Playwright (or prior known-good) for all projects.
3. Leave Redis frontiers / durable orch flags unchanged unless they are the failure source.
4. Capture failing audit session IDs and coverage summaries for triage.
5. Do **not** remove Playwright from backend requirements until after the agreed soak and explicit Phase 10-S3 sign-off.

---

## Explicit non-goals for this prep doc

- Changing the default browser engine to nodriver
- Removing backend Playwright imports
- Filling benchmark JSON with invented SLA numbers
