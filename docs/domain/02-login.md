# Screen: Login (`/login`)

**Page:** `frontend/app/login/page.tsx`  
**Component:** `frontend/components/new-login.tsx` (lazy-loaded; legacy `login.tsx` is not the active UI)  
**Auth helper:** `frontend/lib/auth.ts` (`persistAuthSession`, `getAuthToken`)

**Verification (2026-08-04):** Playwright e2e (`e2e/login.spec.ts`) against `new-login.tsx` with mocked `/api` (backend on `localhost:8000`). SSO fail-closed loop fixed (token handled once + `navigate` clears query).

**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Login `/login`
├── 0. Already authenticated → redirect home
├── 1. Email / password login (+ privacy policy + Remember me)
├── 2. Demo User OTP login (send OTP → verify OTP)
├── 3. SSO provider buttons (SAML / OIDC)
├── 4. SSO callback via `?session_token=` / `?sso_error=`
├── 5. Sign up → onboarding
└── 6. White-label branding (logo / background / product name)
```

---

## 0. Already authenticated → redirect home

### Flow

```
UI: mount Login
  → getAuthToken() from sessionStorage / localStorage
  → if JWT present → navigate('/')
```

### Test cases (how it must work)

- ✓ If a usable auth token already exists, opening `/login` must redirect to Home (`/`) without requiring another login. *(e2e)*
- ✓ If no token exists, the login form must remain visible. *(e2e)*

---

## 1. Email / password login

### Flow

```
UI: Email + Password form
  → inline validate email format and password length (≥ 8)
  → require Privacy Policy checkbox
  → optional Remember me
  → POST /api/login { email, password }
Backend: authenticate user credentials
  → issue access_token + user profile (id, name, email, role, …)
DB: read user record; validate password hash; may update last-login fields
UI: persistAuthSession(token, user, { rememberMe })
  → navigate('/')
```

### Test cases (how it must work)

- ✓ Empty email must show “Email is required”; invalid email format must show a clear validation message and must not call the API. *(e2e blur + submit)*
- ✓ Empty password must show “Password is required”; password shorter than 8 characters must be rejected client-side. *(e2e)*
- ✓ Submitting without accepting the Privacy Policy must block login and show an acknowledgment error (no API call). *(e2e)*
- ✓ Valid credentials must store the JWT/session and land the user on Home (`/`). *(e2e)*
- ✓ Invalid credentials must keep the user on Login and show the server error (or a safe “Invalid email or password” message) — no partial auth state. *(e2e)*
- ✓ Network/API failure must show a retryable login error and must not navigate away. *(e2e)*
- ✓ With **Remember me** checked, token/user must also be written to `localStorage` so the session survives browser restart. *(e2e)*
- ✓ Without **Remember me**, auth must live in `sessionStorage` only (localStorage auth keys cleared/not set). *(e2e valid credentials)*
- ✓ Password visibility toggle must only affect display; it must not change submitted credentials. *(e2e)*

---

## 2. Demo User OTP login

### Flow

```
UI: “Demo User Login OTP” → modal
Step A (email):
  → validate email
  → POST /api/login/send-otp { email }
  → advance to verify step
Step B (verify):
  → require 6-digit OTP
  → POST /api/login/verify-otp { email, otp }
Backend: generate/store OTP for eligible demo user → verify OTP → issue JWT
DB: user lookup; OTP store/consume (or equivalent); session/token issuance
UI: persistAuthSession → close modal → navigate('/')
```

### Test cases (how it must work)

- ✓ Opening OTP login must start on the email step with empty email/code and no stale error. *(e2e)*
- ✓ Invalid email must not call send-otp; user must see a validation message. *(e2e)*
- ✓ Successful send-otp must move to the verify step and allow entering a 6-digit code. *(e2e)*
- ✓ Failed send-otp must keep the user on the email step with the server/error message. *(e2e)*
- ✓ Non-6-digit OTP must be rejected client-side before verify-otp is called. *(e2e)*
- ✓ Successful verify-otp must authenticate the user the same way as password login (session persisted, navigate Home). *(e2e)*
- ✓ Failed/expired OTP must keep the modal open on verify and show an error; user must not be treated as logged in. *(e2e)*
- ✓ Closing the modal mid-flow must not leave a half-authenticated session. *(e2e Cancel)*

---

## 3. SSO provider buttons (SAML / OIDC)

### Flow

```
UI: lazy-load providers when SSO section is near viewport
  → GET /api/public/sso/providers
  → render provider buttons (active + connected only usable)
UI click:
  → SAML: redirect to configured SSO base URL (VITE_SSO_URL / env host heuristic)
  → non-SAML: redirect to provider.login_url (or SSO base fallback)
Backend: return provider catalog (id, protocol, is_active, is_connected, login_url, …)
DB: SSO provider / connection configuration tables (or env-backed catalog)
```

### Test cases (how it must work)

- ✓ Providers must load without blocking the password form (deferred / idle load is acceptable). *(e2e)*
- ✓ Inactive, disconnected, or OIDC providers missing `login_url` must not navigate away when clicked. *(e2e disabled button)*
- ✓ Active connected providers must redirect the browser to the correct IdP/login URL. *(e2e OIDC → login_url)*
- ✓ If the providers API fails, the UI must degrade gracefully (empty/no broken buttons), and password/OTP login must still work. *(e2e password still works; UI may show legacy SSO fallback button)*

---

## 4. SSO callback (`?session_token=` / `?sso_error=`)

### Flow

```
IdP redirects back to `/login?session_token=…` (or `?sso_error=…`)
UI:
  → on sso_error: show SSO failure message; clear query param
  → on session_token:
       stash token in sessionStorage
       → POST /api/sso/verify { token }
Backend: validate SSO session token → issue app JWT + user profile
DB: map IdP identity to local user (create/link as designed)
UI success:
  → persistAuthSession (requires access_token)
  → navigate('/', { replace: true })
UI failure:
  → clear session_token stash + query param
  → show error; stay on Login
```

### Test cases (how it must work)

- ✓ `sso_error` in the URL must show a clear SSO failure message and must not attempt verify. *(e2e)*
- ✓ Valid `session_token` that returns an `access_token` must log the user in and replace-navigate to Home (token removed from URL). *(e2e)*
- ✓ SSO verify success **without** `access_token` must fail closed: no app session, error shown, query cleaned. *(e2e; also fixed verify re-entry loop)*
- ✓ SSO verify HTTP/network failure must clear temporary session_token state and keep the user on Login with an error. *(e2e)*
- ✓ After success or failure, `session_token` must not remain visible in the browser URL. *(e2e)*

---

## 5. Sign up → onboarding

### Flow

```
UI: Sign up control
  → window.location / navigate to `/onboarding`
```

### Test cases (how it must work)

- ✓ Sign up must take the user to onboarding (account creation flow), not attempt login. *(e2e)*
- ✓ Unauthenticated users must be able to reach Sign up from Login. *(covered by Sign up e2e from /login)*

---

## 6. White-label branding

### Flow

```
UI: useWhiteLabel()
  → login_logo / logo asset, login_background, product/brand name
  → fall back to default TrueMeasure assets when white-label assets missing
```

### Test cases (how it must work)

- ✓ When white-label assets are configured, login logo/background/name must reflect the tenant branding. *(e2e brand/product name + logo alt)*
- ✓ When assets are missing, defaults must render so the page remains usable (no broken primary login UI). *(e2e TrueMeasure fallback)*
