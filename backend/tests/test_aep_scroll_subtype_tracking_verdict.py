"""F4 — Scroll Interactions subtype keys verdict from AEP tracking evidence, not DOM alone.

Covers the audit-wizard rows "Scroll Interactions → Horizontal scroll / Infinite scroll /
Sticky scroll / Scroll reveal animation / Parallax scroll" (fix plan F4): previously these
PASSed on DOM behavior with no tracking capture at all; in aep_websdk mode the DOM scan is
only the trigger and the verdict comes from captured /ee interaction XDM.
"""

from types import SimpleNamespace

from core.interaction.scroll_probes.scroll_subtype_probes import _apply_aep_tracking_verdict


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


def test_pattern_present_without_tracking_fails():
    """Behavior alone can no longer PASS: pattern exercised + zero AEP calls = FAIL."""
    out = _apply_aep_tracking_verdict(
        _scenario("PASS"), SimpleNamespace(interaction_count=0, beacons=[])
    )
    assert out["status"] == "FAIL"
    assert out["tracking_count"] == 0
    assert "NO AEP" in out["details"] or "no aep" in out["details"].lower()


def test_pattern_present_with_tracking_passes():
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data=(
                    '{"events":[{"xdm":{"eventType":"web.webinteraction.scroll",'
                    '"web":{"webInteraction":{"name":"H-25%"}}}}]}'
                ),
            )
        ]
    )
    out = _apply_aep_tracking_verdict(_scenario("PASS"), capture)
    assert out["status"] == "PASS"
    assert out["tracking_count"] >= 1


def test_sticky_pattern_present_with_plain_scroll_passes():
    """Non-horizontal subtypes still Accurate on any web.webinteraction.scroll."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.scroll"}}]}',
            )
        ]
    )
    s = _scenario("PASS")
    s["interaction_filter_key"] = "sticky_scroll"
    s["scenario_id"] = "sticky_scroll_tracking"
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "PASS"


def test_horizontal_scroll_vertical_scrolled_downgrades_to_warn():
    """Plain vertical 25% must NOT Accurate horizontal_scroll — need H-*%."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.scroll","web":{"webInteraction":{"name":"25%"}}}}]}',
            )
        ]
    )
    s = _scenario("PASS")
    s["debug"] = {"vertical_scrolled": True}
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "FAIL"
    assert "H-25%" in out["details"] or "horizontal" in out["details"].lower()


def test_horizontal_scroll_plain_percent_never_passes():
    """Even without vertical_scrolled, vertical depth name must not Accurate horizontal."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.scroll","web":{"webInteraction":{"name":"50%"}}}}]}',
            )
        ]
    )
    s = _scenario("PASS")
    s["debug"] = {"vertical_scrolled": False}
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "FAIL"


def test_horizontal_scroll_h_milestone_passes_even_if_vertical_scrolled():
    """Dedicated horizontal heal stamps H-25%… — that is enough for Accurate."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data=(
                    '{"events":[{"xdm":{"eventType":"web.webinteraction.scroll",'
                    '"web":{"webInteraction":{"name":"H-50%"}}}}]}'
                ),
            )
        ]
    )
    s = _scenario("PASS")
    s["debug"] = {"vertical_scrolled": True}
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "PASS"
    assert "horizontal" in out["details"].lower() or "H-" in out["details"]


def test_infinite_scroll_vertical_percent_is_mistracked():
    """Plain vertical 25%/50% must NOT Accurate infinite_scroll — need load-more contract."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.scroll","web":{"webInteraction":{"name":"50%"}}}}]}',
            )
        ]
    )
    s = _scenario("PASS", "Page height before=4000, after=4200")
    s["interaction_filter_key"] = "infinite_scroll"
    s["scenario_id"] = "infinite_scroll_tracking"
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "WARN"
    assert "vertical scroll depth" in out["details"].lower()
    assert "100%" in out["details"] or "50%" in out["details"]


def test_infinite_scroll_inherited_vertical_is_mistracked():
    s = _scenario("PASS", "Page height before=4000, after=4200")
    s["interaction_filter_key"] = "infinite_scroll"
    s["scenario_id"] = "infinite_scroll_tracking"
    vert = {
        "vertical_scroll_present": True,
        "websdk_scroll_count": 3,
        "websdk_scroll_milestones_summary": "25%, 50%, 75%",
    }
    out = _apply_aep_tracking_verdict(
        s,
        SimpleNamespace(interaction_count=0, beacons=[]),
        vertical_scroll_evidence=vert,
    )
    assert out["status"] == "WARN"
    assert "vertical scroll depth" in out["details"].lower()


def test_infinite_scroll_batch_milestone_passes():
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data=(
                    '{"events":[{"xdm":{"eventType":"web.webinteraction.scroll",'
                    '"web":{"webInteraction":{"name":"infiniteScroll batch-2"}}}}]}'
                ),
            )
        ]
    )
    s = _scenario("PASS", "Page height before=4000, after=4200")
    s["interaction_filter_key"] = "infinite_scroll"
    s["scenario_id"] = "infinite_scroll_tracking"
    out = _apply_aep_tracking_verdict(s, capture)
    assert out["status"] == "PASS"
    assert "infinite-scroll" in out["details"].lower()


def test_pattern_absent_stays_info_even_with_tracking():
    """No pattern on the page → Not Present; stray vertical scroll /ee must not Accurate it."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.scroll"}}]}',
            )
        ]
    )
    out = _apply_aep_tracking_verdict(
        _scenario("INFO", "Sticky/fixed candidates=0"),
        capture,
    )
    assert out["status"] == "INFO"
    assert "not present" in out["details"].lower()


def test_weak_pattern_without_tracking_fails():
    out = _apply_aep_tracking_verdict(_scenario("WARN"), SimpleNamespace(interaction_count=0, beacons=[]))
    assert out["status"] == "FAIL"


def test_non_scroll_interaction_during_pattern_is_dark():
    """Link-click /ee during sticky exercise is not scroll tracking → Dark."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult

    capture = CaptureResult(
        beacons=[
            CapturedBeacon(
                url="https://edge.adobedc.net/ee/v1/interact",
                post_data='{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks","web":{"webInteraction":{"linkClicks":{"value":1}}}}}]}',
            )
        ]
    )
    out = _apply_aep_tracking_verdict(_scenario("PASS"), capture)
    assert out["status"] == "FAIL"
    assert "not as web.webinteraction.scroll" in out["details"]


def test_parallax_inherits_vertical_scroll_when_main_audit_captured():
    """Parallax shares vertical scroll depth — main audit evidence is enough for Accurate."""
    s = _scenario("PASS", "Parallax candidates=1, transform_changed=1")
    s["interaction_filter_key"] = "parallax_scroll"
    s["scenario_id"] = "parallax_scroll_tracking"
    vert = {
        "vertical_scroll_present": True,
        "websdk_scroll_count": 2,
        "websdk_scroll_milestones_summary": "25%, 50%",
    }
    out = _apply_aep_tracking_verdict(
        s,
        SimpleNamespace(interaction_count=0, beacons=[]),
        vertical_scroll_evidence=vert,
    )
    assert out["status"] == "PASS"
    assert "vertical scroll" in out["details"].lower()
    assert "Inherited vertical scroll" in out["evidence"][-1]


def test_parallax_without_vertical_evidence_still_fails():
    s = _scenario("PASS", "Parallax candidates=1, transform_changed=1")
    s["interaction_filter_key"] = "parallax_scroll"
    s["scenario_id"] = "parallax_scroll_tracking"
    out = _apply_aep_tracking_verdict(
        s, SimpleNamespace(interaction_count=0, beacons=[])
    )
    assert out["status"] == "FAIL"


def test_parallax_absent_stays_info_without_vertical_inheritance():
    vert = {"vertical_scroll_present": True, "websdk_scroll_count": 3}
    out = _apply_aep_tracking_verdict(
        _scenario("INFO", "Parallax candidates=0"),
        SimpleNamespace(interaction_count=0, beacons=[]),
        vertical_scroll_evidence=vert,
    )
    assert out["status"] == "INFO"


def test_aep_mode_reloads_page_before_each_subtype(monkeypatch):
    """Live-found 2026-07-12 (scroll closure run): deployed scroll rules fire once per
    pageview (frequency=firstEntry), so five subtype probes sharing one page load starve
    every window after the first. In aep_websdk mode each subtype must get a fresh
    navigation before its capture window opens."""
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
        return SimpleNamespace(interaction_count=1, beacons=[], datalayer_pushes=[])

    monkeypatch.setattr(beacon_capture, "capture_tracking_during", fake_capture)
    monkeypatch.setattr(asyncio, "sleep", lambda *_: _instant())

    page = FakePage()
    keys = {"horizontal_scroll", "sticky_scroll", "parallax_scroll"}
    scenarios = asyncio.new_event_loop().run_until_complete(
        run_scroll_subtype_audits(
            page, url="https://bench.local/x.html", subtype_keys=keys, audit_mode="aep_websdk"
        )
    )
    assert len(page.goto_calls) == len(keys)  # one fresh navigation per subtype
    assert all(u == "https://bench.local/x.html" for u in page.goto_calls)
    assert {s["interaction_filter_key"] for s in scenarios} == keys


def test_vertical_patterns_do_not_finish_at_page_bottom(monkeypatch):
    """Bottom depth scroll was removed: it false-PASSed sticky/reveal/parallax via vertical
    scroll-depth /ee. Accurate subtypes must capture web.webinteraction.scroll themselves."""
    import asyncio

    import core.interaction.probes.beacon_capture as beacon_capture
    from core.interaction.scroll_probes.scroll_subtype_probes import run_scroll_subtype_audits

    class FakePage:
        def __init__(self, subtype_key: str):
            self.subtype_key = subtype_key
            self.evaluate_scripts = []

        async def goto(self, url, **kwargs):
            pass

        async def evaluate(self, script, *args):
            self.evaluate_scripts.append(str(script))
            key = self.subtype_key
            if key == "sticky_scroll":
                return {"count": 1, "stuck": 1, "before": [], "after": []}
            if key == "scroll_reveal_animation":
                return {"candidates": 1, "revealed": 1}
            if key == "parallax_scroll":
                return {"candidates": 1, "samples": [{"changed": True}]}
            if key == "horizontal_scroll":
                return {"containers": 1, "scrolled": 1}
            return {}

    async def fake_capture(page, action, **kwargs):
        await action()
        return SimpleNamespace(interaction_count=0, beacons=[], datalayer_pushes=[])

    monkeypatch.setattr(beacon_capture, "capture_tracking_during", fake_capture)
    monkeypatch.setattr(asyncio, "sleep", lambda *_: _instant())

    def bottom_scrolls(page):
        return [s for s in page.evaluate_scripts
                if "scrollTo(0, document.body.scrollHeight)" in s]

    for key in (
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
        "horizontal_scroll",
    ):
        page = FakePage(key)
        asyncio.new_event_loop().run_until_complete(
            run_scroll_subtype_audits(
                page, url="https://bench.local/x.html", subtype_keys={key},
                audit_mode="aep_websdk",
            )
        )
        assert len(bottom_scrolls(page)) == 0, key


async def _instant():
    return None


def test_horizontal_without_dedicated_section_is_info():
    """Hero carousels on inner pages must not surface horizontal_scroll as present."""
    import asyncio

    from core.interaction.scroll_probes.scroll_subtype_probes import _audit_horizontal_scroll

    class FakePage:
        async def evaluate(self, script, *args):
            return {
                "containers": 0,
                "scrolled": 0,
                "selector_hits": 0,
                "vertical_scrolled": False,
                "dedicated_present": False,
            }

    scenario = asyncio.new_event_loop().run_until_complete(_audit_horizontal_scroll(FakePage()))
    assert scenario["status"] == "INFO"
    assert scenario["interaction_filter_key"] == "horizontal_scroll"


def test_horizontal_with_dedicated_section_but_no_movement_is_warn():
    import asyncio

    from core.interaction.scroll_probes.scroll_subtype_probes import _audit_horizontal_scroll

    class FakePage:
        async def evaluate(self, script, *args):
            return {
                "containers": 2,
                "scrolled": 0,
                "selector_hits": 1,
                "vertical_scrolled": False,
                "dedicated_present": True,
            }

    scenario = asyncio.new_event_loop().run_until_complete(_audit_horizontal_scroll(FakePage()))
    assert scenario["status"] == "WARN"


def test_sticky_probe_uses_depth_fraction_scroll(monkeypatch):
    """Tall home pages need ~28% scroll to hit the same depth beacon as shorter pages."""
    import asyncio

    import core.interaction.probes.beacon_capture as beacon_capture
    from core.interaction.scroll_probes.scroll_subtype_probes import run_scroll_subtype_audits

    class FakePage:
        def __init__(self):
            self.evaluate_scripts = []

        async def goto(self, url, **kwargs):
            pass

        async def evaluate(self, script, *args):
            self.evaluate_scripts.append(str(script))
            return {"count": 1, "stuck": 1, "before": [], "after": [], "scroll_target": 1400}

    async def fake_capture(page, action, **kwargs):
        await action()
        return SimpleNamespace(interaction_count=0, beacons=[], datalayer_pushes=[])

    monkeypatch.setattr(beacon_capture, "capture_tracking_during", fake_capture)
    monkeypatch.setattr(asyncio, "sleep", lambda *_: _instant())

    page = FakePage()
    asyncio.new_event_loop().run_until_complete(
        run_scroll_subtype_audits(
            page, url="https://bench.local/index.html", subtype_keys={"sticky_scroll"},
            audit_mode="aep_websdk",
        )
    )
    sticky_script = page.evaluate_scripts[0]
    assert "scrollTo" in sticky_script
    assert "0.28" in sticky_script


def test_parallax_probe_uses_depth_fraction_scroll(monkeypatch):
    """Parallax exercise must scroll deep enough for vertical milestones in-window."""
    import asyncio

    import core.interaction.probes.beacon_capture as beacon_capture
    from core.interaction.scroll_probes.scroll_subtype_probes import run_scroll_subtype_audits

    class FakePage:
        def __init__(self):
            self.evaluate_scripts = []

        async def goto(self, url, **kwargs):
            pass

        async def evaluate(self, script, *args):
            self.evaluate_scripts.append(str(script))
            return {"candidates": 1, "samples": [{"changed": True}], "scroll_target": 1400}

    async def fake_capture(page, action, **kwargs):
        await action()
        return SimpleNamespace(interaction_count=0, beacons=[], datalayer_pushes=[])

    monkeypatch.setattr(beacon_capture, "capture_tracking_during", fake_capture)
    monkeypatch.setattr(asyncio, "sleep", lambda *_: _instant())

    page = FakePage()
    asyncio.new_event_loop().run_until_complete(
        run_scroll_subtype_audits(
            page,
            url="https://bench.local/index.html",
            subtype_keys={"parallax_scroll"},
            audit_mode="aep_websdk",
            vertical_scroll_evidence={"vertical_scroll_present": True, "websdk_scroll_count": 1},
        )
    )
    parallax_script = page.evaluate_scripts[0]
    assert "scrollTo" in parallax_script
    assert "0.28" in parallax_script
    assert "scrollBy(0, 300)" not in parallax_script
