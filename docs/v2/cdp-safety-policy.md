# CDP Safety Policy

> **Status:** Phase 0 contract freeze (E0-S4)  
> **Policy version:** `cdp-safety-v1`  
> **Code:** `backend/core/interaction/cdp/safety_policy.py`, `backend/core/audit/scan_types.py`  
> **Audience:** Backend, QA, product, customer success

This document defines which customer-site interactions TrueMeasure may execute automatically during Deep Scan and Page Scan. Tag Scan does not execute page interactions and is out of scope for runtime safety classification.

---

## 1. Default posture

**Default-deny for destructive or state-changing actions.**

An analytics audit must never:

- complete a purchase or payment
- delete customer data
- log the user out
- subscribe or unsubscribe a user
- upload files
- change account settings
- navigate away from the audited domain without explicit approval
- follow `mailto:`, `tel:`, or `javascript:` links

Allowed without override:

- page load evidence collection
- vertical and horizontal scroll
- scroll-reveal animation observation
- safe CTA/link clicks that remain on-domain and pass the classifier

---

## 2. Blocked interaction classes

| Class | Examples | Reason code |
|-------|----------|-------------|
| Destructive | delete, remove, unsubscribe | `risky_text_or_href_token` |
| Commerce | checkout, purchase, buy now, payment | `risky_text_or_href_token` |
| Session | logout, sign out | `risky_text_or_href_token` |
| Account change | save, update account, change password, confirm | `risky_confirmation_token` |
| External navigation | off-domain `http(s)` links | `external_navigation` |
| Unsafe schemes | `mailto:`, `tel:`, `javascript:` | `blocked_href_scheme` |
| Downloads | `.pdf`, `.zip`, office documents | `download_document_link` |
| Unsafe inputs | `password`, `file` input types | `unsafe_input_type` |
| Unknown submit | submit with no visible label/context | `unknown_submit_action` |

---

## 3. Journey overrides

Explicit customer journeys may request risky actions **only** when all of the following hold:

1. `test_identity_reference` is present (never raw credentials in the request).
2. `allowed_domains` lists every domain the journey may touch.
3. The journey schema version is approved for the customer test environment.
4. The action is recorded in the coverage ledger with `disposition: skipped` or `allow_with_override`.

Page Scan supports at most **one** journey per request (enforced in `scan_types.py`).

---

## 4. Domain allowlists

| Scan type | Domain policy |
|-----------|---------------|
| Deep Scan | Same-domain discovery by default (`UrlPolicy.same_domain_only`); journeys must declare `allowed_domains` |
| Page Scan | Selected URLs must fall within journey `allowed_domains` when a journey is supplied |
| Tag Scan | N/A (no interaction execution) |

---

## 5. User-facing labels for safety skips

| Ledger reason | User-facing label |
|---------------|-------------------|
| Safety block | Not checked for safety |
| Policy limit | Could not check |
| Customer override approved | Checked (approved test context) |

Technical `reason_code` values belong in expandable details, not primary UI copy.

---

## 6. Versioning

- Policy version string: `cdp-safety-v1`
- Stored on interaction ledger rows as `safety_policy_version`
- Breaking policy changes require a new version and parity re-test (Phase 5 exit gate)

---

## 7. Phase 0 exit checklist

- [x] Blocked interaction classes documented
- [x] Domain allowlist rules documented
- [x] Journey override requirements documented
- [x] Code classifier exists (`classify_cdp_interaction_safety`)
- [x] Journey validation hooks in `scan_types.py`
- [x] Production Deep/Page path records safety skips in interaction DB (Phase 5)

---

*Prefer this document and `cdp-safety-v1` over ad-hoc skip logic when implementing Phases 5+.*
