# Overview & Improved Flow

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Next:** [Interaction Discovery Engine](./02-Interaction-Discovery-Engine.md)

---

## 1. Executive summary

Accelerator XDR today excels at **finding and fixing broken tracking** when something already exists on the site or in Define Goals. It fails on **greenfield sites** where the crawler finds interactions but nobody has decided which event, data layer shape, or Adobe rule should apply.

This initiative adds **prescriptive tracking**: the system decides what **should** exist before audit comparison and heal deploy.

The result is an **improved end-to-end flow** that:

1. Works on sites with **zero** data layer, goals, and rules
2. Produces **actionable contracts** (not generic “implement tracking” messages)
3. **Unblocks auto-heal** without requiring industry KPI pre-configuration
4. Keeps **one source of truth** for audit, heal, deploy, and site integration snippets

---

## 2. Current flow (as implemented today)

### 2.1 Pipeline diagram

```mermaid
flowchart LR
    subgraph today [Current Flow]
        U1[User selects interaction_scope]
        C1[URL Crawler]
        E1[Audit Engines + Probes]
        Q1{"Any beacon fired?"}
        R1[Scenario PASS/FAIL]
        H1{Goals exist?}
        I1[Industry KPI auto-select]
        X1[Heal blocked]
        D1[autotag Deploy]

        U1 --> C1 --> E1 --> Q1 --> R1
        R1 --> H1
        H1 -->|yes| D1
        H1 -->|no| I1
        I1 -->|match| D1
        I1 -->|no match| X1
    end
```

### 2.2 What each step assumes

| Step | Assumption | Breaks when |
|------|------------|-------------|
| User selects scope | User knows which interaction types to test | New site; user guesses |
| Crawler | Pages are discoverable | OK — works |
| Probes click elements | Elements exist | OK — works |
| PASS/FAIL | `tracking_count > 0` means success | False PASS if wrong event/beacon |
| Heal | Define Goals or industry KPI has matching metric | Greenfield: no goals, no KPI match |
| Deploy | `datalayer_event_name` in goals | Never reached |

### 2.3 Concrete failure example

```html
<a href="tel:+911234567890">Call Us</a>
```

**Today:**

```text
1. phone_whatsapp_probe finds link, clicks, tracking_count = 0
2. Scenario: click_to_phone_tracking → FAIL
3. recommendation: "Implement analytics tracking for this interaction"
4. User clicks Auto Heal
5. healRowMatchesMetricSpec → no industry metric for Page Load–only industry
6. goals_auto_selectable: false → heal blocked
7. UI fallback may show generic internalcampaignClick (hardcoded, not subtype-specific)
```

**Missing:** Who decided `internalcampaignClick`? What fields? What beacon type? No structured answer.

---

## 3. Improved flow (target)

### 3.1 Pipeline diagram

```mermaid
flowchart TB
    subgraph improved [Improved Flow]
        U2[User runs audit discovery_mode=prescriptive]
        C2[URL Crawler]
        D2[Interaction Discovery]
        B2[Blueprint Registry]
        G2[Contract Generator]
        E2[Audit Engines — contract-aware]
        CMP[Contract Comparator]
        R2[Scenario + expected_contract + gap_code]
        H2{Goals cover rows?}
        I2[Industry KPI]
        GG[Goal Generator from contracts]
        DEP[autotag Deploy]
        SNIP[Site integration snippet]

        U2 --> C2 --> D2
        D2 --> G2
        B2 --> G2
        G2 --> E2 --> CMP --> R2
        R2 --> H2
        H2 -->|yes| DEP
        H2 -->|no| I2
        I2 -->|no| GG --> DEP
        G2 --> SNIP
    end
```

### 3.2 Improvements over current flow

| Dimension | Current | Improved | Benefit |
|-----------|---------|----------|---------|
| **Discovery** | Implicit inside probes | Explicit inventory per page | Know what *should* be tracked before clicking |
| **Classification** | After scenario emit | At discovery time | Same taxonomy key drives audit + heal + blueprint |
| **Audit question** | “Did anything fire?” | “Did the **contract** match?” | Catches wrong event, wrong beacon type, missing fields |
| **FAIL detail** | Generic recommendation | `gap_code` + `expected_contract` JSON | Actionable fix |
| **Goal source** | Saved + industry only | + blueprint-generated | Greenfield heal unblocked |
| **Site guidance** | Hardcoded fallback in frontend | Registry-driven snippet | Subtype-specific, same as deploy |
| **Decision owner** | Nobody (scattered) | `tracking_blueprint_registry` | Scales to 50+ interaction types |
| **Re-audit** | Same ambiguous checks | Contract PASS proves full loop | Closed-loop verification |

### 3.3 Same failure example — improved

```text
1. Discovery: tel link → interaction_filter_key: click_phone, label: "Call Us"
2. Blueprint: click_phone + adobe_launch → internalcampaignClick, link beacon, internalCampaign.*
3. Contract: { event, internalCampaign: { category: "Phone Click", ctatext: "Call Us", ... } }
4. Probe: tracking_count = 0
5. Comparator: gap_code = missing_tracking
6. Scenario FAIL with expected_contract attached
7. Auto Heal → Goal Generator creates metric from contract
8. autotag deploys Launch rule (DL push → Set Variables → Send Beacon link)
9. Technical fix: exact adobeDataLayer.push for this element
10. Re-audit → PASS when site adds push + library published
```

---

## 4. User journeys

### 4.1 Journey A — Greenfield marketing site

| Stage | User action | System behavior (improved) |
|-------|-------------|---------------------------|
| Configure | Select Launch audit, prescriptive discovery | Scope can still filter; discovery inventories all scoped types |
| Run | Start audit | Crawl → discover → prescribe → verify |
| Results | See FAIL rows | Each row shows **what should have fired** |
| Heal | Auto Heal selected rows | Goals auto-created from contracts |
| Deploy | Confirm | Launch rules created |
| Site team | Copy technical fix snippet | Exact push JSON from contract |
| Verify | Re-audit | Comparator PASS |

### 4.2 Journey B — Existing site, wrong beacon type

| Stage | Improved behavior |
|-------|-------------------|
| Discovery | Inventories CTA button |
| Contract | Expects `beacon_type: link` |
| Observed | Page beacon (`s.t`) on click |
| Result | `gap_code: wrong_beacon_type` (not generic FAIL) |
| Heal | Fixes Send Beacon type using existing goals or blueprint |

### 4.3 Journey C — Mature site with Define Goals

| Stage | Improved behavior |
|-------|-------------------|
| Discovery | Optional (`discovery_mode: off` or `inventory_only`) |
| Goals | Saved goals used first (unchanged priority) |
| Audit | Prescriptive mode adds field-level checks when enabled |
| Heal | Unchanged path when goals already match |

**Backward compatibility:** Improved flow is **opt-in** via `discovery_mode`. Legacy behavior remains default until rollout.

---

## 5. Layer comparison — what stays vs what’s new

```text
                    CURRENT                          IMPROVED
                    ───────                          ────────
Layer 0   URL Crawl (url_crawler.py)               SAME
Layer 1   —                                        NEW: Interaction Discovery
Layer 2   —                                        NEW: Blueprint + Contract Generator
Layer 3   InteractionScopeRunner + engines           EXTENDED: contract-aware probes
Layer 4   apply_interaction_filter_key               SAME (+ discovery_id link)
Layer 5   Scenario persistence                       EXTENDED: expected_contract, gap_code
Layer 6   Heal + industry KPI match                  EXTENDED: Goal Generator fallback
Layer 7   autotag deploy                             SAME
```

---

## 6. Relationship to Interaction Engine

The [Interaction Engine](../Interaction-Engine-Architecture.md) owns:

- Taxonomy (`audit_interaction_filter_keys`)
- Scope gating (`InteractionScopeRunner`)
- Probes and CTA engine
- Post-emit classification (`resolve_filter_key`)

**Tracking Discovery extends it** — does not replace it:

| Interaction Engine | Tracking Discovery |
|--------------------|--------------------|
| User picks `interaction_scope` | Discovery **suggests** inventory (future: auto-scope) |
| Classify after scenario emit | Classify at discovery **and** after emit (same rules) |
| FAIL = no beacon | FAIL = contract mismatch with `gap_code` |
| No prescription | Blueprint registry prescribes |

---

## 7. discovery_mode rollout

| Mode | When to use | Behavior |
|------|-------------|----------|
| `off` | Production default during migration | Identical to today |
| `inventory_only` | Phase 2 — debug inventory UI | Discover + contracts stored; legacy PASS/FAIL |
| `prescriptive` | Phase 3+ — full improved flow | Comparator drives status + gap codes |

---

## 8. Success metrics

| Metric | Current baseline | Target (improved) |
|--------|------------------|-------------------|
| Greenfield heal success rate | ~0% (blocked on goals) | >80% for MVP subtypes |
| FAIL rows with actionable contract | Low | 100% in prescriptive mode |
| False PASS (beacon but wrong type) | Possible | Eliminated for scoped contracts |
| Time to first deployable goal | Manual Define Goals | Auto from audit selection |
| Subtype-specific site snippets | Generic Click fallback | Per `interaction_filter_key` |

---

## 9. Non-goals (this initiative)

- Replacing industry KPI catalog
- Replacing autotag rule builder
- Auto-implementing site-side JavaScript (still guidance + snippet)
- ML-based interaction classification (rule-based + registry first)
- AEP full heal (orthogonal — see Interaction-Crawl-Heal-Gap-Fix-Guide)

---

## 10. Document navigation

| Topic | Document |
|-------|----------|
| DOM scan & classification | [02-Interaction-Discovery-Engine.md](./02-Interaction-Discovery-Engine.md) |
| Event/DL/beacon decisions | [03-Tracking-Blueprint-Registry.md](./03-Tracking-Blueprint-Registry.md) |
| Per-element contracts | [04-Tracking-Contract-Generator.md](./04-Tracking-Contract-Generator.md) |
| Audit comparison | [05-Prescriptive-Audit-Comparator.md](./05-Prescriptive-Audit-Comparator.md) |
| Build phases | [10-Implementation-Process.md](./10-Implementation-Process.md) |
