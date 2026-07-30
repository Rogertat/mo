# CDP Architecture Decision Record (ADR)

> **Status:** GO for implementation, with explicit constraints  
> **Phase:** 0 / E0-S3  
> **Last updated:** 2026-07-30  
> **Supersedes:** `docs/cdp-architecture-decision-record.md` (root copy — prefer this v2 document)

---

## 1. Decision

**GO** — proceed with CDP/nodriver migration for Deep Scan and Page Scan.

**Constraints (non-negotiable until measured evidence says otherwise):**

1. The brief's **800-page / 40-minute** Deep Scan SLA is a **benchmark gate**, not a product promise.
2. Frontend Playwright remains **test-only** (E2E runner).
3. Durable Deep Scan requires **Redis + Celery** — in-process API execution is not the enterprise target.
4. Page Scan reuses the **same CDP page executor** as Deep Scan (no second interaction engine).
5. ExactValidation output must remain **audit-session scoped** (no shared global files).
6. Phase 1 must not start production cutover on a **NO-GO** ADR; revise scope instead.

---

## 2. Approved runtime topology

```text
API process (FastAPI)
  → ScanRouter (feature-flagged scan_type)
  → Celery orchestrator task (audit-orchestrator queue)
      → discovery task (audit-discovery) — CDP rendered BFS
      → page tasks (audit-page) — one browser context per page worker slot
      → aggregate task (audit-aggregate) — ledger merge + EV + gate
  → Redis progress bridge → in-process WebSocket manager
```

**Browser ownership:** one isolated Chromium context per page task; contexts closed after each page; browsers recycled on crash, page-count limit, or RSS threshold.

---

## 3. Compatibility matrix (pin before production cutover)

| Component | Approved starting pin | Notes |
|-----------|----------------------|-------|
| Python | 3.11+ | Match backend runtime |
| nodriver | `>=0.45` (requirements.txt) | Confirm license with legal before distribution |
| Chromium | Bundled with nodriver / system Chrome | Log version at worker startup |
| CDP protocol | Match Chromium major version | Validate on Windows dev + Linux prod-like |
| Redis | 6+ with AOF or RDB persistence | Required for durable orchestration |
| Celery | 5.x | Dedicated `audit_celery_app`, not deploy-recheck app |

**Spike evidence required before Phase 2 exit (record in benchmark JSON notes):**

| Spike | Status | Evidence location |
|-------|--------|-------------------|
| Browser startup/shutdown | PENDING | `docs/benchmarks/playwright-baseline.json` notes |
| Isolated contexts | PENDING | Phase 2 soak tests |
| OOPIF / cross-origin frame attachment | PENDING | `backend/experiments/cdp-arch/` |
| Popup / new-tab auto-attach | PENDING | Phase 2 integration tests |
| Redirects + POST-body capture | PENDING | Phase 2 collector tests |
| `sendBeacon` + fetch-keepalive capture | PENDING | Phase 2 collector tests |
| Authenticated proxy flow | PENDING | Phase 2 spike |
| Browser crash recovery | PENDING | Phase 2 supervisor tests |
| Linux production-like runtime | PENDING | Phase 7 acceptance |

---

## 4. Redis and Celery expectations

| Setting | Starting value | Rationale |
|---------|----------------|-----------|
| Task visibility timeout | 300s (configurable) | Page task hard limit 120s + buffer |
| Stale lease recovery | visibility timeout + 30s | Phase 0 default |
| Prefetch | 1 per worker | Avoid lease hoarding |
| Acknowledgement | after task completion | Late ack for durability |
| Progress key TTL | 24h | Reconnect + polling fallback |
| Outage behaviour | scans pause; no silent data loss | DB holds terminal states |

---

## 5. Capacity worksheet

### Formula

```text
required_active_page_slots =
    ceil((page_count × measured_p95_page_seconds × retry_factor) / available_scan_seconds)
```

Include discovery, queueing, aggregation, journey, and validation time — not page time alone.

### Workload classes (measure separately)

| Class | Pages | Target scan window | Status |
|-------|-------|-------------------|--------|
| Small | 50 | TBD from Phase 7 | PENDING |
| Medium | 200 | TBD from Phase 7 | PENDING |
| Enterprise | 800 | 40 minutes (provisional) | **NOT PROVEN** |

### Example (provisional — replace with Phase 0 baselines)

Assumptions from legacy Playwright reference (~61s p95 interaction-heavy page):

| Pages | p95 page (s) | Retry factor | Window (s) | Required slots @ 4 domain concurrency |
|-------|--------------|--------------|------------|---------------------------------------|
| 50 | 61 | 1.2 | 2400 | ceil(50×61×1.2/2400) = 2 |
| 200 | 61 | 1.2 | 2400 | ceil(200×61×1.2/2400) = 7 |
| 800 | 61 | 1.2 | 2400 | ceil(800×61×1.2/2400) = 25 |

At 4 domain-concurrent pages and 40 minutes for 800 pages, average page service time must be ~12s — **incompatible** with 61s p95 unless discovery pipelines with execution, concurrency is raised with customer approval, or SLA is revised.

**ADR conclusion:** 800-page / 40-minute target requires measured Phase 7 data or a revised customer-approved SLA.

---

## 6. Numeric acceptance thresholds (parity gates)

Approve or replace during Phase 0 review; used by shadow compare (Phase 2) and interaction parity (Phase 5).

| Metric | Threshold |
|--------|-----------|
| Beacon recall vs Playwright baseline | ≥ 99.5%; no missing mandatory beacon class |
| Data-layer required-field parity (golden fixtures) | 100% |
| Duplicate final writes | 0 |
| Browser crash rate (soak) | < 0.5% of page attempts |
| RSS growth over 500 contexts | bounded; define allowed MB increase in Phase 2 soak |
| Stale lease recovery | within visibility timeout + 30s |
| Customer-domain concurrency | 2–4 starting default |
| Deep Scan page failure gate | > 5% mandatory page failures → failed completeness |
| Page Scan page failure gate | > 50% declared URLs failed → failed completeness |

---

## 7. Nodriver licensing

- **Action required:** Confirm nodriver license and approved distribution model with legal before production distribution.
- **Interim:** nodriver is a development dependency behind `CDP_ENABLED` / `AUDIT_BROWSER_ENGINE=nodriver` flags.
- **Abstraction:** hide nodriver behind `cdp_client.py` / supervisor so the CDP client can be swapped without changing scan logic.

---

## 8. Known open limitations

1. Representative 800-page fixture benchmarking not yet captured.
2. Authenticated proxy, crash soak, and Linux production-like proof pending.
3. Final SLA publication waits for Phase 7 acceptance data.
4. Playwright remains production default until Phase 10 sign-off.

---

## 9. Phase 0 ADR exit checklist

- [x] GO/NO-GO decision documented
- [x] Capacity worksheet with formula and example
- [x] Numeric parity thresholds defined
- [x] Redis/Celery expectations documented
- [x] Compatibility matrix template created
- [ ] Spike evidence rows marked VERIFIED (pending Phase 2)
- [ ] Measured baselines in `playwright-baseline.json` (pending E0-S1 capture)

---

*Update spike status rows as evidence is captured. Do not mark Phase 2 exit complete until mandatory spikes are VERIFIED.*
