# Screen: Onboarding (`/onboarding`)

**Page:** `frontend/app/onboarding/page.tsx`  
**Wizard:** `frontend/components/onboarding/onboarding-wizard.tsx`  
**Steps:** intro → account → platforms → review  
**State:** `frontend/lib/onboarding/state.ts` (step via `?step=`, account draft + selected integrations in `sessionStorage`, complete flag in `localStorage`)  
**Entry points:** Login “Sign up”, `/signup` redirect to `/onboarding?step=2`

**Verification (2026-08-04):** Code review + unit tests (`tests/lib/onboarding.test.ts`) + Playwright e2e (`e2e/onboarding.spec.ts`).

**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Onboarding `/onboarding?step=N`
├── 0. Step navigation (Back / Continue, URL step sync)
├── 1. Introduction (feature cards)
├── 2. Account Setup (org + work email OTP + password → signup)
├── 3. Platform Configuration
│   ├── 3a. Select platforms
│   └── 3b. Configure / Connect / Disconnect (Launch, GTM, AEP, generic)
├── 4. Review & Go to Dashboard
└── 5. Auth gate (steps 3–4 require session)
```

---

## 0. Step navigation

### Flow

```
UI: sticky footer Back / Continue
  → step stored in URL `?step=1|2|3|4` (replace)
  → step 3 has subview: select | configure (client state)
  → Continue labels change per step/subview
  → final Continue marks onboarding complete → navigate('/', replace)
```

### Test cases (how it must work)

- ✓ Opening `/onboarding` without `step` must start at Introduction (step 1). *(e2e)*
- ✓ Continue on step 1 must advance to Account Setup (`?step=2`). *(e2e)*
- ✓ Back must move one step earlier; on platform configure subview, Back must return to platform select first (not jump to account). *(e2e)*
- ✓ Invalid `?step=` values must fall back to step 1. *(unit parseStepFromSearch + e2e)*
- ✓ “Go to Dashboard” on Review must set onboarding complete and land on Home (`/`) with replace navigation. *(e2e)*
- ✓ While account submit is in progress, Continue must show a waiting state and not double-submit. *(e2e “Please wait…”)*

---

## 1. Introduction

### Flow

```
UI: OnboardingIntroStep
  → welcome copy + feature cards (Audit, Heal, Integrations, Schedule, Approvals, Dashboard)
  → no API calls
Continue → step 2
```

### Test cases (how it must work)

- ✓ Intro must present product capabilities without requiring authentication. *(e2e)*
- ✓ Continue must always be available and advance to Account Setup. *(e2e)*
- ✓ No account or integration APIs must be called on this step. *(intro-step has no fetches; e2e loads without auth/API)*

---

## 2. Account Setup (signup)

### Flow

```
UI: organization name, name, work email, Generate OTP, 6-digit OTP, password, confirm password
  → draft (org/name/email/otpSent) saved to sessionStorage while typing
  → Generate OTP:
       validate name + work email (block free/personal domains)
       → POST /api/signup/send-otp { email, name }
  → Continue / Create account & continue:
       validate all fields + matching passwords
       → POST /api/signup/submit
            { name, organization_name, domain_name(from email), email, otp, password }
Backend: create org/user, verify OTP, issue auth session (JWT + user)
DB: organization / user / OTP records; hashed password; role assignment (admin/first user as designed)
UI: persistAuthSession → advance to step 3
```

### Test cases (how it must work)

- ✓ Organization name, name, and work email are required before account creation. *(account-step validation; e2e hits field gates)*
- ✓ Personal/free email domains (Gmail, Yahoo, Outlook, Hotmail, etc.) must be rejected for both Generate OTP and submit. *(unit isAllowedOrganizationEmail + e2e)*
- ✓ Generate OTP without name or email must show a clear error and must not call the API. *(e2e)*
- ✓ Successful Generate OTP must mark OTP as sent and show confirmation that a code was sent. *(e2e)*
- ✓ Failed Generate OTP must keep the user on Account Setup with the server/error message. *(e2e)*
- ✓ Changing email after OTP was sent must clear the “OTP sent” state so the user is prompted to request a new code. *(e2e)*
- ✓ Submit must require a valid 6-digit OTP, password ≥ 8 characters, and matching confirm password. *(e2e)*
- ✓ Successful signup must authenticate the user (JWT stored) and move to Platform Configuration. *(e2e)*
- ✓ Failed signup (bad OTP, duplicate email, server error) must not advance and must not leave a partial logged-in state unless the server intentionally issued a session (fail closed on error response). *(e2e Invalid OTP → no authToken)*
- ✓ Account draft fields must survive refresh within the same browser session (sessionStorage), without storing password/OTP in the draft. *(unit + e2e)*

---

## 3. Platform Configuration

### Auth gate

- ✓ Steps 3+ require `getAuthToken()`. *(e2e deep-link)*
- ✓ Without auth, UI must block configuration and offer “Go to account setup”. *(e2e)*
- ✓ Continue must be disabled when auth is required but missing. *(e2e — Configure selected platforms / Go to Dashboard disabled)*

### 3a. Select platforms

### Flow

```
UI: load catalog + connections
  → GET integration catalog / connections (configuration-api)
  → default selected: adobe_launch, gtm, adobe_experience_platform (or restored session selection)
  → user toggles selected platform cards
  → selection saved to sessionStorage
Continue (select subview) → switch to configure subview
```

### Test cases (how it must work)

- ✓ Authenticated users must see available tag/platform catalog cards. *(e2e)*
- ✓ Default selection must include Launch, GTM, and AEP when no prior selection exists. *(e2e — 3 Selected badges)*
- ✓ Toggling platforms must persist selection for later Review. *(e2e deselect-all → Review “No platforms selected”)*
- ✓ User may continue with zero platforms selected (skip is allowed); Review must reflect “No platforms selected” / Skipped. *(e2e)*
- ✓ Continue from select must enter configure subview (“Configure selected platforms”), not jump to Review yet. *(e2e)*

### 3b. Configure / Connect / Disconnect

### Flow

```
UI: for each selected platform → Connect / Manage dialog
  → Launch: LaunchIntegrationConnectDialog
  → GTM: GtmIntegrationConnectDialog
  → AEP: AepIntegrationConnectDialog
  → other mapped integrations: IntegrationConnectDialog + form config
  → may prefetch existing credentials
Connect:
  → connectIntegration(id, credentials)
  → refresh connections/catalog
Disconnect:
  → disconnectIntegration(id)
  → clear local credential form values / refresh status
Backend: validate + store integration credentials/connection status
DB: integration connection rows / encrypted credentials (per configuration domain)
Continue (configure subview) → step 4 Review
```

### Test cases (how it must work)

- ✓ Connect for Launch/GTM/AEP must open the correct specialized dialog. *(e2e Launch dialog; GTM/AEP same branch in platform-step)*
- ✓ Successful connect must show Connected status after refresh and a success toast. *(code: onConnectMarketing → connectIntegration + toast + refreshConnectionState)*
- ✓ Failed connect must keep prior status and show an error toast; user remains on Platform step. *(code: catch → destructive toast; no step advance)*
- ✓ Disconnect must mark the integration no longer connected and allow reconnect later. *(code: onDisconnectMarketing)*
- ✓ Unsupported/unmapped marketing connect flows must show “not available yet” rather than a broken dialog. *(code: openMarketingDialog toast when INTEGRATION_NAME_TO_ID missing)*
- ✓ User must be able to Continue to Review even if some/all selected platforms are still Skipped/Pending (connections are optional during onboarding). *(e2e)*
- ✓ Back from configure must return to select without losing selected IDs. *(e2e)*

---

## 4. Review & Go to Dashboard

### Flow

```
UI: OnboardingReviewStep
  → show account summary (org, name, email, OTP verified, role)
  → show selected platforms with Connected / Pending / Skipped
  → load catalog + connections for live status
Continue “Go to Dashboard”:
  → markOnboardingComplete() (localStorage)
  → navigate('/', { replace: true })
```

### Test cases (how it must work)

- ✓ Review must show the created account identity (prefer authenticated user fields when present). *(e2e)*
- ✓ Each selected platform must display an accurate status: Connected, Pending (complete in Configuration), or Skipped. *(code statusLabel; e2e empty selection + Skipped path)*
- ✓ Unauthenticated access to Review must be blocked with a path back to Account Setup. *(e2e)*
- ✓ Go to Dashboard must mark onboarding complete and land on Home without leaving the user stuck on onboarding. *(e2e)*
- ✓ Completing onboarding without connecting platforms must still be allowed; user can finish connections later in Configuration. *(e2e)*

---

## 5. Cross-cutting auth / deep-link rules

### Test cases (how it must work)

- ✓ Deep-linking to `?step=3` or `?step=4` without a session must not expose connect/review data; must prompt account setup. *(e2e)*
- ✓ After successful signup in step 2, immediately advancing to step 3 must see auth as present (no false “create account first” flash that blocks Continue permanently). *(e2e signup → step 3 catalog)*
- ✓ `/signup` entry that opens `?step=2` must land on Account Setup ready for form entry. *(e2e)*

---

## E2E coverage (`frontend/e2e/onboarding.spec.ts`)

- ✓ Opens at Introduction when step missing
- ✓ Continue intro → Account Setup
- ✓ Invalid `?step=` → Introduction
- ✓ `/signup` → `?step=2`
- ✓ Free email / missing name blocked (no send-otp)
- ✓ Generate OTP success + email change clears sent state
- ✓ Failed Generate OTP stays on Account Setup
- ✓ Submit validation + failed signup (no JWT)
- ✓ Successful signup → auth + Platform Configuration (+ Please wait)
- ✓ Account draft survives refresh (no password)
- ✓ Deep-link step 3/4 without auth blocked
- ✓ Defaults Launch/GTM/AEP → configure → Back → skip → Review
- ✓ Launch connect dialog → Review → Go to Dashboard (complete flag)

**Unit:** `tests/lib/onboarding.test.ts` — email domain rules, step parse, draft/complete storage.

**Score this pass:** 41 ✓ · 0 ✗ (of 41 listed cases)
