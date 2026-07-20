"""Adobe Launch scroll subtype verdict from /b/ss/ pev2 scroll evidence, not DOM alone."""

from types import SimpleNamespace

from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult
from core.interaction.scroll_probes.scroll_subtype_probes import (
    _apply_adobe_launch_tracking_verdict,
    _count_adobe_launch_scroll_beacons,
)


def _scenario(status="PASS", details="Horizontal scroll containers=1, scrolled=1"):
    return {
        "scenario_id": "horizontal_scroll_tracking",
        "scenario_title": "Horizontal Scroll Tracking",
        "status": status,
        "details": details,
        "evidence": ["containers=1"],
        "recommendation": "Verify scroll/interaction analytics fire for this pattern.",
        "interaction_filter_key": "horizontal_scroll",
        "debug": {},
    }


def _aa_beacon(pev2: str, *, url="https://metrics.example.com/b/ss/rsid/1") -> CapturedBeacon:
    return CapturedBeacon(url=f"{url}?pev2={pev2.replace(' ', '%20')}&pe=lnk_o")


def test_count_adobe_launch_scroll_beacons():
    capture = CaptureResult(
        beacons=[
            _aa_beacon("scroll 75"),
            _aa_beacon("page view", url="https://metrics.example.com/b/ss/rsid/2"),
            CapturedBeacon(url="https://edge.adobedc.net/ee/v1/interact", post_data="{}"),
        ]
    )
    aa, pev2 = _count_adobe_launch_scroll_beacons(capture)
    assert aa == 2
    assert pev2 == 1


def test_pattern_present_without_tracking_fails():
    out = _apply_adobe_launch_tracking_verdict(
        _scenario("PASS"), CaptureResult(beacons=[])
    )
    assert out["status"] == "FAIL"
    assert out["adobe_analytics_scroll_pev2_count"] == 0
    assert "NO Adobe" in out["details"] or "no adobe" in out["details"].lower()


def test_pattern_present_with_pev2_scroll_passes():
    capture = CaptureResult(beacons=[_aa_beacon("scroll 50")])
    out = _apply_adobe_launch_tracking_verdict(_scenario("PASS"), capture)
    assert out["status"] == "PASS"
    assert out["adobe_analytics_scroll_pev2_count"] == 1
    assert "pev2 scroll" in out["details"].lower()


def test_b_ss_without_scroll_pev2_fails():
    capture = CaptureResult(beacons=[_aa_beacon("page view")])
    out = _apply_adobe_launch_tracking_verdict(_scenario("PASS"), capture)
    assert out["status"] == "FAIL"
    assert out["adobe_analytics_scroll_count"] == 1
    assert out["adobe_analytics_scroll_pev2_count"] == 0
    assert "no beacon had pev2" in out["details"].lower()


def test_pattern_absent_stays_info_even_with_scroll_beacon():
    capture = CaptureResult(beacons=[_aa_beacon("scroll 75")])
    out = _apply_adobe_launch_tracking_verdict(
        _scenario("INFO", "Sticky/fixed candidates=0"),
        capture,
    )
    assert out["status"] == "INFO"
    assert "not present" in out["details"].lower()


def test_weak_pattern_without_tracking_fails():
    out = _apply_adobe_launch_tracking_verdict(
        _scenario("WARN"), CaptureResult(beacons=[])
    )
    assert out["status"] == "FAIL"


def test_adobe_launch_mode_reloads_page_before_each_subtype(monkeypatch):
    import asyncio

    import core.interaction.probes.beacon_capture as beacon_capture
    from core.interaction.scroll_probes.scroll_subtype_probes import run_scroll_subtype_audits

    class FakePage:
        def __init__(self):
            self.goto_calls = []

        async def goto(self, url, **kwargs):
            self.goto_calls.append(url)

        async def evaluate(self, script, *args):
            return {}

    async def fake_capture(page, action, **kwargs):
        await action()
        return SimpleNamespace(interaction_count=0, beacons=[], datalayer_pushes=[])

    monkeypatch.setattr(beacon_capture, "capture_tracking_during", fake_capture)
    monkeypatch.setattr(asyncio, "sleep", lambda *_: _instant())

    page = FakePage()
    keys = {"horizontal_scroll", "sticky_scroll", "parallax_scroll"}
    scenarios = asyncio.new_event_loop().run_until_complete(
        run_scroll_subtype_audits(
            page, url="https://bench.local/x.html", subtype_keys=keys, audit_mode="adobe_launch"
        )
    )
    assert len(page.goto_calls) == len(keys)
    assert all(u == "https://bench.local/x.html" for u in page.goto_calls)
    assert {s["interaction_filter_key"] for s in scenarios} == keys


async def _instant():
    return None
