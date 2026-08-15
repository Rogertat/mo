# Domain flow docs — index

UI → API → Backend → DB flow trees for each active screen, with **behavioral test cases** (how the function must work), not pytest/jest file names.

**Location:** `docs/domain/`  
**Source routes:** `frontend/src/App.tsx`

---

## How to read each doc

```
Screen
├── Function / step
│   ├── Flow (UI → API → Backend → DB)
│   └── Test cases (must-work rules in bullets)
```

---

## Screens

| # | Doc | Route | Summary |
|---|-----|-------|---------|
| 01 | [01-home-diagnose.md](./01-home-diagnose.md) | `/` | Domain Diagnose (Quick Scan), wizard handoff, delete project |
| 02 | [02-login.md](./02-login.md) | `/login` | Password, OTP, SSO, remember me |
| 03 | [03-onboarding.md](./03-onboarding.md) | `/onboarding` | Intro → signup OTP → platforms → review |
| 04 | [04-audit.md](./04-audit.md) | `/audit` | Dashboard, Tag/Page/Deep wizard, progress, results, heal/rollback |
| 05 | [05-audit-environments.md](./05-audit-environments.md) | `/audit/environments` | Prod/Dev/QA URLs, audit per env, download |
| 06 | [06-schedule.md](./06-schedule.md) | `/schedule` | Diagnose, create once/interval schedules, Beat runs |
| 07 | [07-audit-trends.md](./07-audit-trends.md) | `/audit-trends` | Periodic health / Johari charts (read-only) |
| 08 | [08-deploy-configure.md](./08-deploy-configure.md) | `/deploy/configure/:id` | Launch / AEP / GTM / Tealium save (+ connectOnly) |
| 09 | [09-deploy-process.md](./09-deploy-process.md) | `/deploy/process/:id` | Implementation poll, embed, AEP datastreams |
| 10 | [10-deploy-gtm-oauth-callback.md](./10-deploy-gtm-oauth-callback.md) | `/deploy/gtm-oauth-callback` | Google OAuth exchange + resume |
| 11 | [11-validate.md](./11-validate.md) | `/validate` | Validate dashboard, start sync/GTM validation |
| 12 | [12-validate-process.md](./12-validate-process.md) | `/validate/process/:id` | Lighter project logs/preview view |
| 13 | [13-validate-results.md](./13-validate-results.md) | `/validate/results` | Live logs, abort, rerun, report, status sync |
| 14 | [14-approvals.md](./14-approvals.md) | `/approvals` | Heal/rollback request queue, Approve & Run |
| 15 | [15-configuration-integrations.md](./15-configuration-integrations.md) | `/configuration/integrations` | Org Launch/GTM/AEP connect hub |
| 16 | [16-settings.md](./16-settings.md) | `/settings` | Users, proxy/pixel, heal maps, white-label, activity, password |
| 17 | [17-debug.md](./17-debug.md) | `/debug` | Health check, storage inspector |
| 18 | [18-not-found.md](./18-not-found.md) | `*` | 404 catch-all |

---

## Master branch (product journey)

```
Auth
├── Login / SSO / OTP
└── Onboarding (optional first-time)
Home
└── Diagnose → Audit wizard
Audit
├── Dashboard / Environments / Trends
├── Tag | Page | Deep scan → Progress → Results
├── Heal / Rollback → Approvals (if gated) or direct deploy
└── Schedule (Celery Beat)
Deploy
├── Configure (credentials)
├── GTM OAuth callback
└── Process (implementation)
Validate
├── Dashboard → Results (live)
└── Process (secondary)
Configuration & Settings
├── Integrations hub (org)
└── Settings (users, proxy, white-label, …)
Ops
├── Debug
└── Not found
```

---

## Redirect-only routes (not separate docs)

| Path | Goes to |
|------|---------|
| `/deploy` | `/audit` |
| `/define-goal`, `/xdr`, `/auto-tag` | `/audit` (or audit with project) |
| `/audit/controller` | `/schedule` |
| `/configuration` | `/configuration/integrations` |
| `/xrapper*` | `/validate*` |
| `/settings/white-labeling` | `/settings?tab=white_labeling` |
| Legacy `/auto-tag/configure|process|gtm-oauth-callback` | `/deploy/...` |
