import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading

from core.quick_scan import runner


def test_concurrent_scans_share_persistent_worker_loop(monkeypatch):
    runner.shutdown_quick_scan_worker()
    loop_ids = []
    thread_ids = []

    class FakeScanner:
        async def scan(self, scan_url, scan_session_id):
            loop_ids.append(id(asyncio.get_running_loop()))
            thread_ids.append(threading.get_ident())
            await asyncio.sleep(0.01)
            return {"url": scan_url, "session": scan_session_id}

    monkeypatch.setattr(runner, "QuickAnalyticsScanService", FakeScanner)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    runner.run_quick_scan_in_thread,
                    f"https://example.com/{index}",
                    f"scan-{index}",
                )
                for index in range(2)
            ]
            results = [future.result() for future in futures]

        assert len(set(loop_ids)) == 1
        assert len(set(thread_ids)) == 1
        assert {result["session"] for result in results} == {
            "scan-0",
            "scan-1",
        }
    finally:
        runner.shutdown_quick_scan_worker()
