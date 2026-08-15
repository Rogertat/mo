# Screen: GTM OAuth Callback (`/deploy/gtm-oauth-callback`)

**Page:** `frontend/app/auto-tag/gtm-oauth-callback/page.tsx`  
**Also routed as:** legacy `/auto-tag/gtm-oauth-callback` → redirects here  
**API:** `POST {AUTOTAG_API}/gtm/oauth/exchange` `{ code, state, redirect_uri }`  
**Session keys:** `gtm_oauth_return_project_id`, `gtm_oauth_return_audit_url`, `gtm_oauth_return_integration`, `gtm_oauth_pending_result`

> Thin bridge page after Google consent. Exchanges the OAuth `code` for a refresh token, stashes it in `sessionStorage`, strips query params, then returns the user to Audit resume, Configuration integrations, or Deploy Configure.

---

## Branch tree

```
GTM OAuth Callback `/deploy/gtm-oauth-callback?code=&state=`
├── 0. Read query + session return context
├── 1. Google error (`?error=`)
├── 2. Missing code/state/return context
├── 3. Reuse existing pending OAuth result (idempotent)
├── 4. Exchange code → refresh_token
└── 5. Navigate resume target
    ├── Audit return URL (+ GTM connect resume param)
    ├── Configuration integrations (`?openGtmConnect=1`)
    └── Deploy configure `/deploy/configure/{projectId}`
```

---

## 0. Read query + session return context

### Flow

```
UI: mount
  → code, state, error from URL
  → return project id / audit URL / integration flag from sessionStorage
  → redirect_uri = origin + /deploy/gtm-oauth-callback
```

### Test cases (how it must work)

- Callback must only run in the browser after Google redirects with query params.
- Return destination must come from session keys set **before** OAuth start (configure / audit / integrations).
- Without a prior OAuth start context, the page must not invent a project id.

---

## 1. Google error

### Flow

```
UI: ?error=… (& error_description)
  → show “Google OAuth error: …”
  → clear return project / integration session keys
  → do not call exchange
```

### Test cases (how it must work)

- User denial/cancel at Google must show a clear error and must not store a refresh token.
- Return session keys for project/integration must be cleared so a later accidental resume is not half-authenticated.
- Audit return URL handling on error should not navigate as success (user stays on callback with message, or can manually go back).

---

## 2. Missing OAuth data or session

### Flow

```
UI: missing code or state
  OR missing both valid returnProjectId and integration flag
  → message: Missing OAuth data or session…
  → clear return project / integration keys
```

### Test cases (how it must work)

- Opening the callback URL cold (no code, no session) must fail closed with guidance to retry from configure.
- Integration-only flow may omit project id if `gtm_oauth_return_integration=1` was set; otherwise project id is required.
- Must not call `/gtm/oauth/exchange` without code+state.

---

## 3. Reuse existing pending OAuth result (idempotent)

### Flow

```
UI: if gtm_oauth_pending_result already has matching refresh_token
     for same project_id OR integration flag
  → skip exchange
  → clear return keys
  → strip query from URL
  → navigateAfterOAuth()
Also: module-level inflight promise prevents Strict Mode double exchange
```

### Test cases (how it must work)

- React Strict Mode double-mount must not exchange the same authorization code twice.
- If pending result already matches this project/integration, callback must resume immediately without another exchange.
- Stale pending result for a **different** project must not be reused; exchange continues for the current context.

---

## 4. Exchange code → refresh_token

### Flow

```
UI: POST /gtm/oauth/exchange { code, state, redirect_uri }
  → auth headers required
Backend: validate state; exchange with Google; return refresh_token (+ related fields)
DB: may persist OAuth state/client secrets server-side; token returned to client for configure save
UI success:
  → sessionStorage gtm_oauth_pending_result =
       { project_id, refresh_token } OR { integration: true, refresh_token }
  → clear return project/integration keys
  → history.replaceState to strip ?code&state from URL
  → navigateAfterOAuth()
UI failure:
  → show exchange error message
  → clear return project key
```

### Test cases (how it must work)

- Successful exchange must store a pending refresh token the configure/integrations UI can consume.
- Response without `refresh_token` must be treated as failure (no silent navigate as connected).
- Failed exchange must show the server/detail error and must not navigate to configure as if OAuth succeeded.
- After success, `code`/`state` must be removed from the browser URL (no token leakage via history/share).
- `redirect_uri` used in exchange must exactly match the URI used at OAuth start.

---

## 5. Navigate resume target

### Flow

```
Priority:
  1) gtm_oauth_return_audit_url → navigate that URL + GTM connect resume param
  2) gtm_oauth_return_integration → /configuration/integrations?openGtmConnect=1
  3) else → /deploy/configure/{returnProjectId}
All with replace: true
```

### Test cases (how it must work)

- Audit-originated OAuth must return to the same audit results URL with connect-resume so the heal connect dialog can continue.
- Integrations-hub OAuth must reopen GTM connect on Configuration (`openGtmConnect=1`).
- Configure-originated OAuth must land on `/deploy/configure/{projectId}` with pending token ready for step-2 hydrate.
- Navigation must use `replace` so the callback page is not left in history as a dead-end Back target with a consumed code.

---

## Cross-cutting

### Test cases (how it must work)

- This screen is not a settings UI — only a status message while exchanging/redirecting.
- Pending OAuth result must be consumed/cleared by the destination configure/connect flow after apply (destination responsibility; callback only writes it).
- Auth headers must be present on exchange; unauthenticated exchange must fail visibly, not partially connect.
