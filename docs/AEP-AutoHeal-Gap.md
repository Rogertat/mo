# AEP Auto-Heal — Gap & Build Plan

_Date: 2026-06-29_

## In plain words (read this first)

A website's Adobe tracking is **not** written in the website's own code. It's a set of
**rules stored inside Adobe**. The website just loads those rules from Adobe. So to fix
broken tracking, **nobody touches the website** — you change the rules **inside Adobe**
and click **publish**, and the live site immediately starts using the fixed rules.

**Auto-heal** = the system does that automatically: it logs into Adobe, changes the
broken rule, and publishes it.

- **Adobe Analytics / Launch auto-heal** → built and mature.
- **AEP (Web SDK) auto-heal** → detection works, but the actual *fixing* is mostly **not built yet**.

---

## 1. How the fix is applied

### Adobe Analytics / Launch (already built)
- Creates/updates **rules, data elements, and the extension** in the Launch property via the Reactor API.
- Adds them to a **Library → builds → publishes** to an environment (dev/staging/prod).
- Publishing is what makes the corrected tracking go live. → **"deploys inside Adobe and fixes the issue."**
- Code anchors: `validate_launch_publish_readiness`, `launch_library_publishing_state`,
  `collect_heal_publish_resource_ids`, `publish_launch_library_to_staging`,
  rollback in `services/adobe_rollback_service.py`.

### AEP Web SDK — where the fix would happen
AEP config lives in **two places**, and the fix location depends on the issue:

| Surface | What lives there | Fixed via | Status |
|---|---|---|---|
| **Adobe Launch (Tags)** | Web SDK (alloy) extension, `sendEvent` rules, XDM data elements | Reactor API (same as Analytics heal) | ✅ works live |
| **AEP Platform** | schema, dataset, datastream (routing) | Platform API | ⚠️ entitlement-gated (403), mock-only |

**Most AEP issues are runtime behavior** (is alloy loaded? is `/ee` firing? duplicate events?
button/form/scroll tracked? XDM correct?) → fixed in **Adobe Launch**, the **same place and
same publish mechanism** as Analytics heal. Only datastream/schema issues need the Platform side.

Examples:
- *Button click not sent to AEP* → add a `sendEvent` rule in Launch → publish.
- *Duplicate AEP events* → fix the rule(s) double-firing `sendEvent` → publish.
- *Missing / invalid XDM fields* → fix the XDM data element/rule → publish.
- *Wrong datastream routing* → fix the datastream on the **AEP Platform** (needs entitlement).

---

## 2. What's left to build (to reach Analytics/Launch parity)

1. **Fix recipes for each AEP issue** *(biggest gap)* — ~25 AEP issues are detected, but only
   ~1–2 have a heal recipe. For each healable AEP signal, define (in the DB-backed
   `HealInteractionMappings`) the interaction it maps to and what Web SDK rule/data-element
   change fixes it. Classify each as *rule-fixable* vs *Platform-config* vs *manual-only*.
2. **Web SDK fix generators** — produce the correct **alloy `sendEvent` rule + XDM data element**
   for a given issue (distinct from the Analytics `/b/ss/` generators). The setup versions exist
   (`websdk_rules`, `websdk_extension`) — adapt into targeted single-issue fixes.
3. **Live apply wiring** — the applier in `deploy_fix.apply_single_fix` is currently
   **mock / "live-deferred."** Wire it to the real path: write the Web SDK change via Reactor →
   build → publish. Publish machinery already exists (`build_and_publish_websdk` →
   `publish_launch_library_to_staging`). Gate with `TAGS_MODE=live` + a test property.
4. **AEP Platform-side fixes** — for datastream/schema issues: needs the **AEP entitlement**
   (the 403 unblocker) and the Platform write calls **validated live** (currently spec-based, never run).
5. **Rollback parity** — confirm `adobe_rollback_service` covers Web SDK rule/data-element heals
   (and any Platform change) so an AEP fix can be undone like an Analytics one.
6. **Preview/diff** — make `build_fix_preview` show a meaningful before/after for Web SDK changes.
7. **UI wiring** — ensure each detected AEP issue row offers **"Auto Heal Now"** under the AEP
   Web SDK platform (the *Connect with AEP Web SDK* + *Auto Heal Now* UI already exists — it just
   needs the recipes behind it).
8. **Tests + first live validation** — mock tests per recipe, then one supervised live run on a
   **throwaway test property** (alloy/datastream payload shapes have never been validated live).

---

## Current state summary

| Step in the goal | Ready? |
|---|---|
| Detect the site uses AEP | ✅ |
| Find the AEP issues | ✅ (~25 checks) |
| **Auto-heal the AEP issues** | ⚠️ partial (≈1–2 recipes), mock-only, never run live |

## Guardrails
- **Never** deploy/heal against the **25 live client properties**.
- AEP writes stay **mock** until the API key is **AEP-entitled**.
- Use a **throwaway test property** for the first live heal, and **validate** that first run.
