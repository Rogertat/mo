import asyncio

import os
import sys

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


class _PrintAuditLogger:
    """Minimal logger implementation for local CLI runs (no DB/websocket)."""

    def __init__(self, audit_session_id: str = "local"):
        self.audit_session_id = audit_session_id

    def info(self, *args, **kwargs):
        print("INFO", *args)

    def debug(self, *args, **kwargs):
        print("DEBUG", *args)

    def warning(self, *args, **kwargs):
        print("WARN", *args)

    def error(self, *args, **kwargs):
        print("ERROR", *args)


async def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.embedur.ai/"
    logger = _PrintAuditLogger()
    eng = AdvancedAnalyticsAuditEngine(None, audit_type="gtm")
    res = await eng.run_comprehensive_audit(url, logger, audit_session_id="local")

    print("\n--- Form-related scenarios ---")
    for s in res.get("scenario_results", []):
        if s.get("scenario_id") in (
            "gtm_form_start",
            "gtm_form_start_missing",
            "gtm_form_tracking",
            "gtm_form_submit_missing",
        ):
            print(
                s.get("scenario_id"),
                s.get("status"),
                s.get("evidence"),
            )


if __name__ == "__main__":
    asyncio.run(main())


