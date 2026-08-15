# Q&A — Interaction UI metadata samples (all keys)

**Updated:** 2026-08-07  
**Full sample catalog:** [`docs/v2/INTERACTION_UI_METADATA_SAMPLES.md`](../../v2/INTERACTION_UI_METADATA_SAMPLES.md)

---

## Q1. Where do I see metadata in the UI?

Audit Results table → **Metadata** column (hover for full text). Built by `enrichAuditRow` from `element_metadata`.

## Q2. Is the log `--- METADATA ---` block the same as the UI?

No. Same underlying fields; UI is one-line prose (`cta is … section is …`), logs are a multi-line canonical block.

## Q3. Are all registry interactions listed?

Yes — **70** filter keys from `audit_interaction_registry.json` are listed with UI + log samples in the full catalog.

## Q4. Quick UI samples (common keys)

| Key | UI Metadata sample |
|-----|--------------------|
| `button_click` | `cta is Sign up section is Hero` |
| `card_click` | `cta is Apply Now section is Hero` |
| `tabs` | `tab is Loans section is Account Details` |
| `form` / form_* | `form is Contact Us section is Hero` |
| `search` | `cta is Site search section is Header` |
| `popup` | `cta is View Profile section is Arun Mehta` |
| `page_load` / `scroll` | `page is https://example.com/products` |
| key with no scoped rule + thin meta | `Not Applicable` |

See the full MD for every key.

