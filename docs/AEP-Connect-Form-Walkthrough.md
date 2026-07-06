# Connect AEP Web SDK for Auto Heal — exact field-by-field values (demo org)

Saved 2026-07-05 at the user's request so the connect dialog can be filled without asking.
Credential = the working demo-org kit (Suhail's Postman collection; see
`AEP-Implementation-Credentials-Checklist.md` for provenance). Demo org ONLY — never use
main-org credentials here.

**ALWAYS present these to the user in exactly this order, ONE FIELD PER LINE (user rule,
2026-07-05 — never compress several fields into one line):**

Dialog page 1:
- Client ID: `b514d98737f6466193b483a7e146c0c6`
- Client Secret: `p8e-Whcvy0PPKXOXUBdpHbDhFlmR-drfPaNk`
- Scope: `cjm.suppression_service.client.delete,cjm.suppression_service.client.all,openid,session,AdobeID,read_organizations,additional_info.projectedProductContext`
- → Next

Dialog page 2:
- Org ID: `65B229AE5ED637A00A495E96@AdobeOrg`
- Company ID: `CO463924284f9642be86b17566dd1bec9e`
- Property type: **Use existing property**
- Property: **sandboxprovision - Demo System - Xerago (web-enablement)** (`PRfad223143a5841d89265b36e0960a9eb`)
- Sandbox: `xerago3`
- Schema: **Web Events Schema - Postman API** (long list — search; never skip)
- Publish environment: **development — launch-02d543d81593-development.min.js** (the property has THREE dev envs — match `02d543d81593`)
- Datastream: **development — e18ceda4-508b-48ad-b717-9695d206f467**
- Report suites: leave ALL empty
- → Save

Fill top to bottom; do not save until every field below is set.

| Dialog field | Value |
|---|---|
| Client ID | `b514d98737f6466193b483a7e146c0c6` |
| Client Secret | `p8e-Whcvy0PPKXOXUBdpHbDhFlmR-drfPaNk` |
| Scope | `cjm.suppression_service.client.delete,cjm.suppression_service.client.all,openid,session,AdobeID,read_organizations,additional_info.projectedProductContext` |
| Organization ID (IMS Org) | `65B229AE5ED637A00A495E96@AdobeOrg` |
| Company ID | `CO463924284f9642be86b17566dd1bec9e` |
| Property type | **Use existing property** (never "Create new" for a heal) |
| Property | `PRfad223143a5841d89265b36e0960a9eb` — "sandboxprovision - Demo System - Xerago (web-enablement)" |
| AEP Sandbox Name | `xerago3` |
| Schema ⚠️ | **Web Events Schema - Postman API** (long list — search/scroll; skipping it makes the deploy fail with `invalid-settings: schema … id, version`) |
| Publish environment | `development — launch-02d543d81593-development.min.js` (match `02d543d81593`; the property has THREE dev envs) |
| Datastream | `e18ceda4-508b-48ad-b717-9695d206f467` |
| Report suites (dev/staging/prod) | leave ALL EMPTY — empty routes the deploy down the AEP path |

Known dialog issues (fix batch recorded in `AEP-AutoHeal-PerIssue-Heal-Rollback-Plan.md`):
secret field masked, "websdkconf is saved" raw message, wrong default property type, no
required-field validation before Configure.
