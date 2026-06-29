import asyncio

import os
import sys

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


class _PrintAuditLogger:
    """Minimal logger implementation for local CLI runs (no DB/websocket)."""

    def __init__(self, audit_session_id: str = "local"):
        self.audit_session_id = audit_session_id

    def info(self, *args, **kwargs):
        print("INFO", *args, flush=True)

    def debug(self, *args, **kwargs):
        print("DEBUG", *args, flush=True)

    def warning(self, *args, **kwargs):
        print("WARN", *args, flush=True)

    def error(self, *args, **kwargs):
        print("ERROR", *args, flush=True)


async def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.embedur.ai/"
    logger = _PrintAuditLogger()
    eng = AdvancedAnalyticsAuditEngine(None, audit_type="gtm")
    res = await eng.run_comprehensive_audit(url, logger, audit_session_id="local")

    print("\n--- All scenario results ---", flush=True)
    for s in res.get("scenario_results", []):
        print(
            s.get("scenario_id"),
            s.get("status"),
            s.get("evidence"),
            flush=True,
        )

    cta_tech = (res.get("technical_details") or {}).get("cta_tracking_analysis")
    if cta_tech:
        print(f"\n--- CTA Tracking Summary ---", flush=True)
        print(f"  Total interactions: {cta_tech.get('total_interactions', 0)}", flush=True)
        print(f"  Successful:         {cta_tech.get('successful_interactions', 0)}", flush=True)
        print(f"  Failed:             {cta_tech.get('failed_interactions', 0)}", flush=True)
        print(f"  Success rate:       {cta_tech.get('success_rate', 0):.1f}%", flush=True)


if __name__ == "__main__":
    asyncio.run(main())


