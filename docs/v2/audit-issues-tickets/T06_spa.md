# T06 — Audit results differ by website implementation (SPA vs WordPress etc.)

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Runtime CDP path depends on render, SPA routes, consent, bounded beacon waits, DOM-based classification. Expected, not a parity bug vs static HTML.

## Work

- Harden consent handling + bounded waits in CDP slice ([cdp_slice/runner.py](../../../backend/core/audit/cdp_slice/runner.py), waits) for SPA route/render and delayed tags — minimal, config-driven wait/consent only.
- Ensure discovery BFS waits for SPA readiness enough to enqueue real routes (small, existing knobs).
- Document expected variance vs Tag Scan (artifact) in [THREE_SCAN_SYSTEM_COMPREHENSIVE.md](../THREE_SCAN_SYSTEM_COMPREHENSIVE.md) cross-link.

## Definition of done

- Same audit config on SPA fixture/canary yields stable page_load + key interactions when consent/wait knobs are set.
- Docs state Deep/Page are runtime/SPA-aware; variance is by design.

## Proof of done

- Before/after screenshots of scenario counts on an SPA canary (or experiment fixtures promoted in T14).
- DB: `interaction_filter_key` and beacon evidence rows for SPA routes discovered post-render.

### Verified evidence (2026-08-07)

| Check | Result |
|-------|--------|
| Consent before/after (fixture logic) | `test_consent_gated_accept_recollect_path_logic`: CMP block → `WARN` / `consent`; after accept+recollect + beacon → `PASS` |
| SPA route discovery readiness | `test_bfs_uses_readiness_before_link_extract`: BFS calls `wait_for_page_readiness(max_s=AUDIT_DISCOVERY_READINESS_MAX_S)` before link extract (not fixed sleep) |
| SPA fixture + beacon shape | `page_spa_route.html` fires virtual `/b/ss/` page views on `pushState` (`/products`, `/checkout`); `test_spa_route_changes_drained_from_page_state` + optional Playwright live fixture |
| Env knobs wired | `test_t06_spa_consent_wait_knobs.py`: `AUDIT_PAGE_READINESS_MAX_S`, `AUDIT_DISCOVERY_READINESS_MAX_S`, `AUDIT_CDP_BEACON_WAIT_SECONDS`, `AUDIT_CONSENT_RECOLLECT`, `AUDIT_CONSENT_DISMISS_TIMEOUT_S` |
| Docs | [THREE_SCAN_SYSTEM_COMPREHENSIVE.md](../THREE_SCAN_SYSTEM_COMPREHENSIVE.md) § Expected runtime variance; [cdp_slice/README.md](../../../backend/core/audit/cdp_slice/README.md) § Consent / SPA timing (T06) |
| Pytest gate | `pytest tests/test_t06_spa_consent_wait_knobs.py tests/test_consent_spa_integration.py -o addopts=` → **12 passed** (2026-08-07) |

### Live runtime canary (primary) — audit `1015`

AEP Web SDK Page Scan on Citi SG. Use this for UI screenshot + log + DB proof of stable `page_load` with beacon evidence.

| Field | Value |
|-------|--------|
| UI | [Audit results](http://localhost:3000/audit?fromNewTab=true&projectId=765&auditSessionId=audit_8e5f7da7-14c5-4a2f-a6e7-b5beb28f1eab&auditId=1015&auditType=aep_websdk&skipLoading=true) |
| `project_id` / `audit_id` | `765` / `1015` |
| Session | `audit_8e5f7da7-14c5-4a2f-a6e7-b5beb28f1eab` |
| URL / type | `https://citibank.com.sg/` · `aep_websdk` · `page_scan_cdp` |
| Counts | **66** scenarios · **1 PASS** / 22 FAIL / 43 INFO · health_score `4` |
| `page_load` | **PASS** · `interaction_filter_key=page_load` · Edge interact `event_type=web.webpagedetails.pageViews` |
| Beacon rows | **4** scenarios with `/ee/.../interact` evidence (`page_load`, `scroll`, `sticky_scroll`, `parallax_scroll`) |

**Crawl logs (attach / cite):**

| Log | Path |
|-----|------|
| Summary | [`backend/logs/main/aep_crawl/2026-08-07_15-28-42_aep_websdk_8e5f7da7.txt`](../../../backend/logs/main/aep_crawl/2026-08-07_15-28-42_aep_websdk_8e5f7da7.txt) |
| Details | [`…_8e5f7da7_details.txt`](../../../backend/logs/main/aep_crawl/2026-08-07_15-28-42_aep_websdk_8e5f7da7_details.txt) |

Key log excerpts:

```text
discovered=23  ui_scenarios=66  mapped_ok=1  skipped=43  failed=22  warned=0  beacon_yes=4  beacon_no=19
[PASS/MAPPED] page_load | AEP Web SDK Page View | beacon=YES | id=cdp_aep_websdk_page_load

[MAPPED] status=PASS key=page_load "AEP Web SDK Page View" beacon=YES (matched_platform_beacon)
--- NETWORK_BEACONS ---
matched kind=web.webpagedetails.pageViews
url=https://adobedc.demdex.net/ee/v1/interact?configId=d74aaa85-…&requestId=098b919d-…
Scenarios : 66 total - 1 PASS / 22 FAIL / 0 WARN
```

**Stability pair (scenario-count before/after proxy):** same host + knobs, two Page Scans:

| Run | Session prefix | Rollup |
|-----|----------------|--------|
| 15:24 | `c1fdc60a` | `ui_scenarios=66` · `page_load` PASS · `beacon_yes=6` · 1 PASS / 21 FAIL |
| 15:28 | `8e5f7da7` (= audit **1015**) | `ui_scenarios=66` · `page_load` PASS · `beacon_yes=4` · 1 PASS / 22 FAIL |

Logs: `2026-08-07_15-24-32_aep_websdk_c1fdc60a.txt` (+ `_details.txt`).

**DB proof (correct column names):**

```sql
SELECT id, source_url, scenario_title, interaction_filter_key, status,
       LEFT(CAST(evidence AS CHAR), 280) AS evidence_preview
FROM analytics_presence_scenarios
WHERE audit_id = 1015
ORDER BY id;

-- page_load + beacon-shaped rows
SELECT id, interaction_filter_key, status, source_url,
       LEFT(CAST(evidence AS CHAR), 320) AS evidence_preview
FROM analytics_presence_scenarios
WHERE audit_id = 1015
  AND (
    interaction_filter_key = 'page_load'
    OR CAST(evidence AS CHAR) LIKE '%/interact%'
    OR CAST(evidence AS CHAR) LIKE '%demdex%'
  );
```

### Secondary canary — audit `1010` (weaker)

[Adobe Launch xerabank](http://localhost:3000/audit?fromNewTab=true&projectId=760&auditSessionId=audit_69c1be64-8c59-42ab-ba52-7a5a2d0b157a&auditId=1010&auditType=adobe_launch&skipLoading=true) — `projectId=760`, `auditId=1010`.  
Shows `interaction_filter_key` populated (72 scenarios) but **`page_load` FAIL** and almost no beacon evidence — do **not** use as primary PoD for stable `page_load`.

### Scope note (reviewers)

- Audit **1015** proves runtime CDP + bounded collection: stable scenario count, `page_load` PASS, `interaction_filter_key`, NETWORK_BEACONS / DB evidence.
- It is **Page 1/1** (single `source_url`); it does **not** by itself prove Deep BFS SPA routes enqueued post-render (`/products`, `/checkout`). That remains covered by fixture tests (`page_spa_route.html`, BFS readiness unit test) and fixture promotion under **T14**.

```env
# SPA canary profile
AUDIT_PAGE_READINESS_MAX_S=5
AUDIT_DISCOVERY_READINESS_MAX_S=5
AUDIT_CDP_BEACON_WAIT_SECONDS=4
AUDIT_CONSENT_DISMISS_TIMEOUT_S=3
AUDIT_CONSENT_RECOLLECT=true
```

## Implemented

- Config knobs in `env_defaults.py`: `AUDIT_PAGE_READINESS_MAX_S`, `AUDIT_DISCOVERY_READINESS_MAX_S`, `AUDIT_CONSENT_DISMISS_TIMEOUT_S` (plus existing beacon wait / consent recollect).
- CDP page path (`cdp_slice/runner.py`, `runtime.py`): readiness + consent dismiss timeouts are env-driven; post-accept recollect optional via `AUDIT_CONSENT_RECOLLECT`.
- Discovery BFS (`deep_scan/cdp_bfs_crawler.py`): replaced fixed short sleep with `wait_for_page_readiness` so SPA/client routes can appear before enqueue.
- Docs: expected Deep/Page vs Tag Scan variance by design; operator wait/consent knobs cross-linked.
- Fixtures: `page_spa_route.html`, `page_consent_gated.html`.
- Tests: `backend/tests/test_t06_spa_consent_wait_knobs.py`, `backend/tests/test_consent_spa_integration.py`.
