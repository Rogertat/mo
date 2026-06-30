#!/usr/bin/env python3
"""One-off end-to-end quick scan against a URL (no DB session)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

backend_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_dir))

from services.quick_scan.runner import run_quick_scan_in_thread  # noqa: E402


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "https://xerabank.xerago.com"
    print(f"Starting e2e quick scan: {url}")
    t0 = time.time()
    results = run_quick_scan_in_thread(url, None)
    wall = time.time() - t0

    print(f"Wall time: {wall:.1f}s")
    print(f"scan_duration_seconds: {results.get('scan_duration_seconds')}")
    flags = {
        k: results.get(k)
        for k in (
            "success",
            "launch_container_detected",
            "gtm_detected",
            "ga_detected",
            "websdk_detected",
            "adobe_beacons_detected",
            "tealium_detected",
            "beacon_count",
        )
    }
    print("Flags:", json.dumps(flags, indent=2))
    print("timing_breakdown:", json.dumps(results.get("timing_breakdown", {}), indent=2))
    js = results.get("js_objects", {})
    print(
        "js_objects:",
        json.dumps(
            {k: js.get(k) for k in ("hasSatellite", "hasAppMeasurement", "hasDataLayer", "hasGoogleTagManager", "hasGtag")},
            indent=2,
        ),
    )


if __name__ == "__main__":
    main()
