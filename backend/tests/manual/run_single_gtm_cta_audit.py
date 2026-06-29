import asyncio
import json
import os
import re
import sys
from collections import Counter

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


class _PrintAuditLogger:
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
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    logger = _PrintAuditLogger()
    eng = AdvancedAnalyticsAuditEngine(None, audit_type="gtm")
    res = await eng.run_comprehensive_audit(url, logger, audit_session_id="local")

    ctas = [
        s
        for s in res.get("scenario_results", [])
        if (s.get("scenario_id") or "").startswith("gtm_cta_")
    ]
    print("\n--- CTA scenarios ---")
    print("CTA scenarios:", len(ctas))

    texts = []
    for s in ctas:
        ev0 = (s.get("evidence") or [""])[0]
        m = re.search(r'CTA\s+"([^"]+)"', ev0)
        if m:
            texts.append(m.group(1))

    dup = [t for t, c in Counter(texts).items() if c > 1]
    print("Duplicate CTA texts:", dup)

    if out_path:
        payload = {
            "url": url,
            "gtm_cta_scenarios": ctas,
            "scenario_results_total": len(res.get("scenario_results") or []),
        }
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print("Wrote", out_path)


if __name__ == "__main__":
    asyncio.run(main())



