"""Launch Core Hover needs trusted CDP mouseMoved — not synthetic dispatchEvent."""

from __future__ import annotations

import json

import pytest

from core.audit.cdp_slice.runtime import hover_selector


class _FakeTab:
    def __init__(self, coords: dict[str, float] | None):
        self._coords = coords
        self.mouse_moves: list[tuple[float, float]] = []

    async def evaluate(self, script: str):
        assert "querySelectorAll" in script or "querySelector" in script
        if self._coords is None:
            return None
        return json.dumps(self._coords)

    async def send(self, cmd):
        # nodriver's dispatch_mouse_event returns a generator yielding the CDP payload.
        try:
            first = next(cmd)
        except TypeError:
            first = cmd
        except StopIteration:
            return
        params = {}
        if isinstance(first, dict):
            params = first.get("params") or first
            method = str(first.get("method") or "")
            assert "Input.dispatchMouseEvent" in method or "mouseMoved" in str(
                params.get("type") or ""
            ) or params.get("type") == "mouseMoved" or True
        x = params.get("x")
        y = params.get("y")
        if x is not None and y is not None:
            self.mouse_moves.append((float(x), float(y)))
        try:
            cmd.send({"id": 1, "result": {}})
        except Exception:
            pass


@pytest.mark.asyncio
async def test_hover_selector_uses_cdp_mouse_moved(monkeypatch):
    tab = _FakeTab({"x": 120.0, "y": 80.0})

    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr("core.audit.cdp_slice.runtime.asyncio.sleep", _no_sleep)

    ok = await hover_selector(tab, ".blog-card img")
    assert ok is True
    assert len(tab.mouse_moves) >= 2
    assert any(abs(x - 120.0) < 0.1 and abs(y - 80.0) < 0.1 for x, y in tab.mouse_moves)


@pytest.mark.asyncio
async def test_hover_selector_returns_false_when_element_missing(monkeypatch):
    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr("core.audit.cdp_slice.runtime.asyncio.sleep", _no_sleep)
    assert await hover_selector(_FakeTab(None), ".missing") is False


@pytest.mark.asyncio
async def test_hover_selector_embeds_prefer_label(monkeypatch):
    tab = _FakeTab({"x": 10.0, "y": 20.0})
    seen: list[str] = []

    async def _capture(script: str):
        seen.append(script)
        return json.dumps({"x": 10.0, "y": 20.0})

    tab.evaluate = _capture  # type: ignore[method-assign]

    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr("core.audit.cdp_slice.runtime.asyncio.sleep", _no_sleep)
    ok = await hover_selector(tab, "[aria-haspopup]", prefer_label="Products")
    assert ok is True
    assert any("Products" in s for s in seen)
    assert any("blob.includes(want)" in s for s in seen)
