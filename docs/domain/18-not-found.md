# Screen: Not Found (`*` catch-all)

**Page:** `frontend/app/not-found/page.tsx`  
**Route:** React Router `path: "*"` in `frontend/src/App.tsx` (any unmatched path)  
**APIs / DB:** none (page is static; layout may still run `AuthGuard` + public white-label fetch)

> Fallback UI when the URL does not match a known app route (or a legacy path that was not redirected).

**Verification (2026-08-05):** Code-path review of `not-found/page.tsx` + `App.tsx` routes + `AuthGuard` + `LayoutWrapper` / `usePreventBackNavigation`. Playwright e2e: `frontend/e2e/not-found.spec.ts` (404 card, CTAs, `/deploy` redirect, Browser Back, logged-out → `/login`). Back-nav gap fixed in `usePreventBackNavigation`.  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Not Found `*`
├── 0. Render 404 card
├── 1. Back to Dashboard (`/`)
└── 2. Go to Audit (`/audit`)
```

---

## 0. Render 404 card

### Flow

```
UI: unmatched route → lazy NotFoundPage
  → show 404 + “Page not found” + short description
  → no API calls from the page itself
```

### Test cases (how it must work)

- ✓ Navigating to an unknown path while authenticated (e.g. `/this-does-not-exist`) must show the 404 page (card with `404`, “Page not found”, description), not a blank shell or uncaught router error. *(e2e)*
- ✓ Known routes and explicit redirects (`/deploy` → `/audit`, `/xrapper` → `/validate`, etc.) must **not** land on 404. *(e2e `/deploy`; code for other redirects)*
- ✓ Page itself must not call authentication APIs; token check is layout-only (`AuthGuard` reads storage). *(code)*
- ✓ Unauthenticated visit to an unknown path must follow normal auth rules (`AuthGuard` → `/login`), not render 404 as a public page. *(e2e)*

---

## 1. Back to Dashboard

### Flow

```
UI: “Back to Dashboard” Link → `/`
```

### Test cases (how it must work)

- ✓ Click must navigate to Home / Diagnose (`/`) via client `Link`. *(e2e)*
- ✓ If the user is logged out and `/` is auth-gated by layout, normal auth redirect rules still apply after leaving 404. *(code: `AuthGuard` on `/`)*

---

## 2. Go to Audit

### Flow

```
UI: “Go to Audit” Link → `/audit`
```

### Test cases (how it must work)

- ✓ Click must navigate to the Audit dashboard via client `Link`. *(e2e)*
- ✓ Must not start an audit or mutate data (static navigation only). *(code: no API / no side effects)*

---

## Cross-cutting

### Test cases (how it must work)

- ✓ Browser Back from 404 should return to the previous history entry when the user navigated from an in-app link. *(e2e; hook only blocks Back onto `/login` / `/signup`)*
- ✓ Direct load of an unknown URL must still show 404 once the SPA shell loads (Vite/dev serves SPA fallback; deployed hosts must rewrite unknown paths to `index.html`). *(code: catch-all route; hosting rewrite is env config)*
- ✓ No database writes occur from this screen. *(code: static UI only)*
