# 07 — Browser Resource Pool

**Priority:** P3  
**Status:** Quick Scan has pool; comprehensive audit shares browser per batch only  

---

## Current state

**Multi-URL batch** — one shared browser:

```730:746:backend/services/comprehensive_audit_service.py
                audit_logger.info("Launching single shared browser for all URLs...")
                shared_playwright = await async_playwright().start()
                shared_browser = await shared_playwright.chromium.launch(...)
                shared_context = None  # per-URL context in engine
```

**Quick Scan** — singleton pool with checkout/checkin:

```19:20:backend/services/quick_scan/browser_pool.py
class QuickScanBrowserPool:
    """Thread-safe lazy singleton Playwright + Chromium process."""
```

No equivalent pool for concurrent **audit sessions** (multiple users / parallel audits).

---

## Target

```text
AuditBrowserPool (N Chromium processes)
    ├── checkout() → Browser
    │     └── engine creates isolated context per URL
    └── checkin() → return to pool
```

Useful when:

- Multiple audits run simultaneously
- Worker processes share infrastructure
- Container memory limits require bounded browser count

---

## Implementation sketch

Extend or mirror `quick_scan/browser_pool.py`:

```python
class AuditBrowserPool:
    max_browsers: int = 3
    async def acquire(self) -> Browser: ...
    async def release(self, browser: Browser) -> None: ...
```

Wire into `comprehensive_audit_service.create_comprehensive_audit()` and standalone audit entry points.

---

## Related

- [01-browser-reuse.md](./01-browser-reuse.md)
- [Quick-Scan-Architecture.md](../Quick-Scan-Architecture.md)
