# T07 — Audit results differ: simple HTML+CSS vs WordPress/CMS

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** CMS adds plugins, banners, delayed tags, wrapper DOM — changes what collector sees, when beacons fire, classification.

## Work

- CMS-oriented consent/banner selectors and slightly longer bounded beacon wait defaults for Page/Deep (env knobs, not hard-coded sprawl).
- Classification: rely on T09 single-source keys; avoid CMS-class-token false `hover_dropdown`.
- Fixture: simple static HTML vs CMS-like fixture with overlay + delayed beacon (from T14 fixtures).

## Definition of done

- Static fixture and CMS-like fixture both complete; differences explained by evidence (consent blocked vs delayed miss) not silent empty runs.
- Wrong early hover classification does not suppress CTA on CMS-like markup (ties to T09).

## Proof of done

- Two audit ids; DB screenshots of scenario rows side by side (simple vs CMS-like).
- Evidence fields showing consent/delay reasons when beacons missed.

## Implemented

- CMS CMP accept selectors + CookieYes/Complianz/CookieNotice vendor banners in `cdp_slice/runtime.py`.
- Post-accept miss stamps `blocked_reason` / `gap_code` / `finding_type` = `delayed_miss`.
- Fixtures: `page_simple_static.html`, `page_cms_like.html`, element `cms_wp_menu_cta.json`.
- CMS wait profile documented via env knobs in `cdp_slice/README.md` and THREE_SCAN doc.
- Tests: `backend/tests/test_t07_cms_consent_wait_fixtures.py`.
