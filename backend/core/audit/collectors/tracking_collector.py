"""Unified Tracking Collector drain for Playwright and CDP.

Correlates in-page tracking API evidence (data layer pushes, ``_satellite.track``,
``alloy(...)`` calls) for a capture window. Network beacons stay separate in
``beacon_capture`` / CDP network buckets — this module does not dedupe against
network (call-site vs delivery are complementary).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from core.audit.alloy_hook import ALLOY_CAPTURE_GLOBAL, ALLOY_SEQUENCE_GLOBAL

# Shared with data_layer_hook.py — keep names stable for heal/proof consumers.
_HEAL_CAPTURE_ENTRIES = "__healProofCaptureEntries"
_HEAL_CAPTURE_SEQUENCE = "__healProofCaptureSequence"
_HEAL_PUSHES = "__healProofPushes"


@dataclass
class TrackingWindowMark:
    """Cursor taken at evidence-window open."""

    capture_sequence: int = 0
    alloy_sequence: int = 0
    push_count: int = 0

    @classmethod
    def from_mapping(cls, raw: Any) -> "TrackingWindowMark":
        if not isinstance(raw, Mapping):
            return cls()
        return cls(
            capture_sequence=int(raw.get("capture_sequence") or 0),
            alloy_sequence=int(raw.get("alloy_sequence") or 0),
            push_count=int(raw.get("push_count") or 0),
        )


@dataclass
class TrackingCapture:
    """Tracking API evidence observed inside one evidence window."""

    pushes: List[Dict[str, Any]] = field(default_factory=list)
    satellite_tracks: List[Dict[str, Any]] = field(default_factory=list)
    alloy_calls: List[Dict[str, Any]] = field(default_factory=list)
    mark: TrackingWindowMark = field(default_factory=TrackingWindowMark)
    end_capture_sequence: int = 0
    end_alloy_sequence: int = 0

    @property
    def push_count(self) -> int:
        return len(self.pushes)

    @property
    def alloy_call_count(self) -> int:
        return len(self.alloy_calls)

    @property
    def satellite_track_count(self) -> int:
        return len(self.satellite_tracks)

    def to_evidence_dict(self, *, max_items: int = 25) -> Dict[str, Any]:
        """Compact dict safe to embed on CDP ``evidence_window`` / scenario rows."""
        cap = max(0, int(max_items))
        return {
            "push_count": self.push_count,
            "satellite_track_count": self.satellite_track_count,
            "alloy_call_count": self.alloy_call_count,
            "mark": asdict(self.mark),
            "end_capture_sequence": self.end_capture_sequence,
            "end_alloy_sequence": self.end_alloy_sequence,
            "pushes": list(self.pushes[:cap]),
            "satellite_tracks": list(self.satellite_tracks[:cap]),
            "alloy_calls": list(self.alloy_calls[:cap]),
        }


_MARK_JS = f"""
() => ({{
  capture_sequence: Number(window.{_HEAL_CAPTURE_SEQUENCE} || 0),
  alloy_sequence: Number(window.{ALLOY_SEQUENCE_GLOBAL} || 0),
  push_count: (window.{_HEAL_PUSHES} && window.{_HEAL_PUSHES}.length) || 0,
}})
"""

_DRAIN_JS = f"""
(mark) => {{
  const m = mark || {{}};
  const seqFloor = Number(m.capture_sequence || 0);
  const alloyFloor = Number(m.alloy_sequence || 0);
  const entries = Array.isArray(window.{_HEAL_CAPTURE_ENTRIES})
    ? window.{_HEAL_CAPTURE_ENTRIES}
    : [];
  const filtered = entries.filter((entry) => {{
    if (!entry || typeof entry !== "object") return false;
    if (entry.capture_kind === "existing") return false;
    return Number(entry.index || -1) >= seqFloor;
  }});
  const alloy = Array.isArray(window.{ALLOY_CAPTURE_GLOBAL})
    ? window.{ALLOY_CAPTURE_GLOBAL}
    : [];
  const alloyFiltered = alloy.filter((entry) => {{
    if (!entry || typeof entry !== "object") return false;
    return Number(entry.index || -1) >= alloyFloor;
  }});
  return {{
    entries: filtered,
    alloy_calls: alloyFiltered,
    end_capture_sequence: Number(window.{_HEAL_CAPTURE_SEQUENCE} || 0),
    end_alloy_sequence: Number(window.{ALLOY_SEQUENCE_GLOBAL} || 0),
  }};
}}
"""

_RESYNC_JS = """
() => {
  if (typeof window.__healProofResyncLayers === "function") {
    window.__healProofResyncLayers();
  }
  if (typeof window.__xdrAlloyResync === "function") {
    window.__xdrAlloyResync();
  }
  return true;
}
"""


def _split_entries(entries: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    pushes: List[Dict[str, Any]] = []
    satellite: List[Dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        namespace = str(entry.get("namespace") or "")
        kind = str(entry.get("capture_kind") or "")
        row = dict(entry)
        if namespace == "_satellite.track" or kind == "track":
            satellite.append(row)
        else:
            pushes.append(row)
    return pushes, satellite


def tracking_capture_from_drain_payload(
    payload: Any,
    *,
    mark: Optional[TrackingWindowMark] = None,
) -> TrackingCapture:
    """Build TrackingCapture from evaluate / JSON drain payload."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {}
    if not isinstance(payload, Mapping):
        payload = {}
    entries_raw = payload.get("entries") or []
    alloy_raw = payload.get("alloy_calls") or []
    entries = [dict(e) for e in entries_raw if isinstance(e, dict)]
    alloy_calls = [dict(e) for e in alloy_raw if isinstance(e, dict)]
    pushes, satellite = _split_entries(entries)
    return TrackingCapture(
        pushes=pushes,
        satellite_tracks=satellite,
        alloy_calls=alloy_calls,
        mark=mark or TrackingWindowMark(),
        end_capture_sequence=int(payload.get("end_capture_sequence") or 0),
        end_alloy_sequence=int(payload.get("end_alloy_sequence") or 0),
    )


class TrackingCollector:
    """Page/tab-facing drain API for Tracking Collector Phase 1."""

    MARK_JS = _MARK_JS
    DRAIN_JS = _DRAIN_JS
    RESYNC_JS = _RESYNC_JS

    @staticmethod
    async def resync(page: Any) -> None:
        try:
            await page.evaluate(_RESYNC_JS)
        except Exception:
            return

    @staticmethod
    async def mark_window_start(page: Any) -> TrackingWindowMark:
        await TrackingCollector.resync(page)
        try:
            raw = await page.evaluate(_MARK_JS)
        except Exception:
            return TrackingWindowMark()
        return TrackingWindowMark.from_mapping(raw)

    @staticmethod
    async def drain(
        page: Any,
        mark: Optional[TrackingWindowMark] = None,
    ) -> TrackingCapture:
        cursor = mark or TrackingWindowMark()
        await TrackingCollector.resync(page)
        try:
            raw = await page.evaluate(_DRAIN_JS, asdict(cursor))
        except TypeError:
            # Some adapters only accept a single expression string.
            try:
                raw = await page.evaluate(
                    f"({_DRAIN_JS})({json.dumps(asdict(cursor))})"
                )
            except Exception:
                return TrackingCapture(mark=cursor)
        except Exception:
            return TrackingCapture(mark=cursor)
        return tracking_capture_from_drain_payload(raw, mark=cursor)

    @staticmethod
    async def mark_window_start_cdp(tab: Any) -> TrackingWindowMark:
        try:
            await tab.evaluate(_RESYNC_JS)
        except Exception:
            pass
        try:
            raw = await tab.evaluate(_MARK_JS)
        except Exception:
            return TrackingWindowMark()
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                raw = {}
        return TrackingWindowMark.from_mapping(raw)

    @staticmethod
    async def drain_cdp(
        tab: Any,
        mark: Optional[TrackingWindowMark] = None,
    ) -> TrackingCapture:
        cursor = mark or TrackingWindowMark()
        try:
            await tab.evaluate(_RESYNC_JS)
        except Exception:
            pass
        # Prefer stringify for nodriver evaluate quirks.
        script = (
            f"JSON.stringify(({_DRAIN_JS})({json.dumps(asdict(cursor))}))"
        )
        try:
            raw = await tab.evaluate(script)
        except Exception:
            return TrackingCapture(mark=cursor)
        return tracking_capture_from_drain_payload(raw, mark=cursor)


__all__ = [
    "TrackingCapture",
    "TrackingCollector",
    "TrackingWindowMark",
    "tracking_capture_from_drain_payload",
]
