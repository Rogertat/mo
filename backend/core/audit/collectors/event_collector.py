"""Event Collector — passive DOM event timeline drain + category expectations.

Phase 2 of the four-collector model. Does not change Network PASS/FAIL; attaches
exercise proof (``dom_events``) to evidence windows alongside Tracking Collector.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Set

from core.audit.event_hook import EVENT_CAPTURE_GLOBAL, EVENT_SEQUENCE_GLOBAL

# Taxonomy category_key → expected native event types (proof of exercise).
# Feedback is observe-only: empty set means Event Collector may stay empty.
EXPECTED_DOM_EVENTS_BY_CATEGORY: Dict[str, FrozenSet[str]] = {
    "page_lifecycle": frozenset(),  # optional; Tracking+Network primary
    "click": frozenset({"click"}),
    "hover": frozenset({"pointerenter", "mouseover", "mouseenter"}),
    "scroll": frozenset({"scroll"}),
    "input": frozenset({"input", "change", "focus", "blur"}),
    "selection": frozenset({"change", "click"}),
    "popup_overlay": frozenset({"click", "keydown"}),
    "navigation": frozenset({"click"}),
    "gesture": frozenset(
        {"touchstart", "touchend", "pointerdown", "pointerup", "click"}
    ),
    "media": frozenset({"click", "play", "pause"}),
    "feedback": frozenset(),  # observe-only
    "authentication": frozenset({"input", "change", "submit", "click"}),
}

# Fallback when filter_key maps to an unknown category.
_DEFAULT_EXPECTED = frozenset({"click", "change", "input", "scroll", "submit"})

# Common filter_key → taxonomy_category_key when registry is unavailable.
_FILTER_KEY_CATEGORY_FALLBACK: Dict[str, str] = {
    "page_load": "page_lifecycle",
    "button_click": "click",
    "text_link": "click",
    "logo_home": "click",
    "click_phone": "click",
    "click_whatsapp": "click",
    "click_to_top": "click",
    "card_click": "click",
    "image_click": "click",
    "cta": "click",
    "hero_banner": "media",
    "popup": "popup_overlay",
    "hover": "hover",
    "hover_animation": "hover",
    "hover_tooltip": "hover",
    "hover_dropdown": "hover",
    "hover_zoom": "hover",
    "scroll": "scroll",
    "horizontal_scroll": "scroll",
    "infinite_scroll": "scroll",
    "sticky_scroll": "scroll",
    "scroll_reveal_animation": "scroll",
    "parallax_scroll": "scroll",
    "text_input": "input",
    "search": "input",
    "form": "input",
    "checkbox_selection": "input",
    "radio_button_selection": "input",
    "date_picker": "input",
    "file_upload": "input",
    "otp_input": "input",
    "dropdown": "selection",
    "multi_select_dropdown": "selection",
    "tabs": "selection",
    "filters": "selection",
    "sort_selection": "selection",
    "category_selection": "selection",
    "location": "selection",
    "modal_interaction": "popup_overlay",
    "alert_popup": "popup_overlay",
    "tooltip": "popup_overlay",
    "side_drawer": "popup_overlay",
    "fullscreen_overlay": "popup_overlay",
    "menu_navigation": "navigation",
    "hamburger_menu": "navigation",
    "breadcrumb_navigation": "navigation",
    "pagination": "navigation",
    "sidebar_navigation": "navigation",
    "anchor_link_navigation": "navigation",
    "swipe": "gesture",
    "drag_and_drop": "gesture",
    "pinch_zoom": "gesture",
    "pull_to_refresh": "gesture",
    "long_press": "gesture",
    "carousel_slider": "media",
    "video_play_pause": "media",
    "image_zoom": "media",
    "lightbox_interaction": "media",
    "gallery_interaction": "media",
    "loading_indicators": "feedback",
    "progress_bars": "feedback",
    "success_messages": "feedback",
    "error_messages": "feedback",
    "toast_notifications": "feedback",
    "confirmation_dialogs": "feedback",
    "login": "authentication",
    "signup": "authentication",
    "password_toggle": "authentication",  # NOSONAR - interaction filter key, not a credential
    "otp_verification": "authentication",
    "forgot_password": "authentication",  # NOSONAR - interaction filter key, not a credential

    "social_login": "authentication",
}


@dataclass
class EventWindowMark:
    """Cursor taken at evidence-window open."""

    event_sequence: int = 0

    @classmethod
    def from_mapping(cls, raw: Any) -> "EventWindowMark":
        if not isinstance(raw, Mapping):
            return cls()
        return cls(event_sequence=int(raw.get("event_sequence") or 0))


@dataclass
class EventCapture:
    """DOM events observed inside one evidence window."""

    events: List[Dict[str, Any]] = field(default_factory=list)
    mark: EventWindowMark = field(default_factory=EventWindowMark)
    end_event_sequence: int = 0
    expected_types: List[str] = field(default_factory=list)
    matched_expected: bool = False
    miss_reason: str = ""

    @property
    def event_count(self) -> int:
        return len(self.events)

    def to_evidence_dict(self, *, max_items: int = 40) -> Dict[str, Any]:
        cap = max(0, int(max_items))
        types_seen = sorted(
            {
                str(e.get("type") or "").strip()
                for e in self.events
                if str(e.get("type") or "").strip()
            }
        )
        return {
            "event_count": self.event_count,
            "types_seen": types_seen,
            "expected_types": list(self.expected_types),
            "matched_expected": bool(self.matched_expected),
            "miss_reason": str(self.miss_reason or ""),
            "mark": asdict(self.mark),
            "end_event_sequence": self.end_event_sequence,
            "events": list(self.events[:cap]),
        }


_MARK_JS = f"""
() => ({{
  event_sequence: Number(window.{EVENT_SEQUENCE_GLOBAL} || 0),
}})
"""

_DRAIN_JS = f"""
(mark) => {{
  const m = mark || {{}};
  const floor = Number(m.event_sequence || 0);
  const events = Array.isArray(window.{EVENT_CAPTURE_GLOBAL})
    ? window.{EVENT_CAPTURE_GLOBAL}
    : [];
  const filtered = events.filter((entry) => {{
    if (!entry || typeof entry !== "object") return false;
    return Number(entry.index || -1) >= floor;
  }});
  return {{
    events: filtered,
    end_event_sequence: Number(window.{EVENT_SEQUENCE_GLOBAL} || 0),
  }};
}}
"""

_RESYNC_JS = """
() => {
  if (typeof window.__xdrEventCollectorResync === "function") {
    window.__xdrEventCollectorResync();
  }
  return true;
}
"""


def category_for_filter_key(filter_key: str) -> str:
    key = str(filter_key or "").strip().lower()
    if not key:
        return ""
    if key in _FILTER_KEY_CATEGORY_FALLBACK:
        return _FILTER_KEY_CATEGORY_FALLBACK[key]
    try:
        import json
        from pathlib import Path

        path = (
            Path(__file__).resolve().parents[2]
            / "constants"
            / "audit_interaction_registry.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data.get("filter_keys") or []:
            if not isinstance(row, dict):
                continue
            if str(row.get("key") or "").strip().lower() == key:
                return str(row.get("taxonomy_category_key") or "").strip().lower()
    except Exception:
        pass
    return ""


def expected_dom_events_for_category(category: str) -> FrozenSet[str]:
    cat = str(category or "").strip().lower()
    if cat in EXPECTED_DOM_EVENTS_BY_CATEGORY:
        return EXPECTED_DOM_EVENTS_BY_CATEGORY[cat]
    return _DEFAULT_EXPECTED


def expected_dom_events_for_filter_key(filter_key: str) -> FrozenSet[str]:
    return expected_dom_events_for_category(category_for_filter_key(filter_key))


def annotate_event_capture(
    capture: "EventCapture",
    *,
    filter_key: str = "",
    category: str = "",
    target_audit_uid: str = "",
    action_succeeded: Optional[bool] = None,
) -> EventCapture:
    """Set matched_expected / miss_reason from category expectations."""
    cat = str(category or "").strip().lower() or category_for_filter_key(filter_key)
    expected = expected_dom_events_for_category(cat)
    capture.expected_types = sorted(expected)

    events = list(capture.events)
    uid = str(target_audit_uid or "").strip()
    if uid:
        scoped = [
            e
            for e in events
            if str(e.get("targetAuditUid") or "").strip() == uid
        ]
        # If uid scoping yields nothing, keep full window (shadow / late stamp).
        if scoped:
            events = scoped

    types_seen: Set[str] = {
        str(e.get("type") or "").strip() for e in events if str(e.get("type") or "").strip()
    }

    if not expected:
        # Observe-only / page_load: never miss on empty DOM timeline.
        capture.matched_expected = True
        capture.miss_reason = ""
        return capture

    capture.matched_expected = bool(types_seen & set(expected))
    if capture.matched_expected:
        capture.miss_reason = ""
    elif action_succeeded is True:
        capture.miss_reason = "dom_event_unobservable"
    elif not types_seen:
        capture.miss_reason = "dom_event_missing"
    else:
        capture.miss_reason = (
            f"dom_event_mismatch; seen={sorted(types_seen)}; "
            f"expected={sorted(expected)}"
        )
    return capture


def event_capture_from_drain_payload(
    payload: Any,
    *,
    mark: Optional[EventWindowMark] = None,
    filter_key: str = "",
    category: str = "",
    target_audit_uid: str = "",
    action_succeeded: Optional[bool] = None,
) -> EventCapture:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {}
    if not isinstance(payload, Mapping):
        payload = {}
    raw_events = payload.get("events") or []
    events = [dict(e) for e in raw_events if isinstance(e, dict)]
    capture = EventCapture(
        events=events,
        mark=mark or EventWindowMark(),
        end_event_sequence=int(payload.get("end_event_sequence") or 0),
    )
    return annotate_event_capture(
        capture,
        filter_key=filter_key,
        category=category,
        target_audit_uid=target_audit_uid,
        action_succeeded=action_succeeded,
    )


class EventCollector:
    """Page/tab-facing drain API for Event Collector Phase 2."""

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
    async def mark_window_start(page: Any) -> EventWindowMark:
        await EventCollector.resync(page)
        try:
            raw = await page.evaluate(_MARK_JS)
        except Exception:
            return EventWindowMark()
        return EventWindowMark.from_mapping(raw)

    @staticmethod
    async def drain(
        page: Any,
        mark: Optional[EventWindowMark] = None,
        *,
        filter_key: str = "",
        category: str = "",
        target_audit_uid: str = "",
        action_succeeded: Optional[bool] = None,
    ) -> EventCapture:
        cursor = mark or EventWindowMark()
        await EventCollector.resync(page)
        try:
            raw = await page.evaluate(_DRAIN_JS, asdict(cursor))
        except TypeError:
            try:
                raw = await page.evaluate(
                    f"({_DRAIN_JS})({json.dumps(asdict(cursor))})"
                )
            except Exception:
                return annotate_event_capture(
                    EventCapture(mark=cursor),
                    filter_key=filter_key,
                    category=category,
                    target_audit_uid=target_audit_uid,
                    action_succeeded=action_succeeded,
                )
        except Exception:
            return annotate_event_capture(
                EventCapture(mark=cursor),
                filter_key=filter_key,
                category=category,
                target_audit_uid=target_audit_uid,
                action_succeeded=action_succeeded,
            )
        return event_capture_from_drain_payload(
            raw,
            mark=cursor,
            filter_key=filter_key,
            category=category,
            target_audit_uid=target_audit_uid,
            action_succeeded=action_succeeded,
        )

    @staticmethod
    async def mark_window_start_cdp(tab: Any) -> EventWindowMark:
        try:
            await tab.evaluate(_RESYNC_JS)
        except Exception:
            pass
        try:
            raw = await tab.evaluate(_MARK_JS)
        except Exception:
            return EventWindowMark()
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                raw = {}
        return EventWindowMark.from_mapping(raw)

    @staticmethod
    async def drain_cdp(
        tab: Any,
        mark: Optional[EventWindowMark] = None,
        *,
        filter_key: str = "",
        category: str = "",
        target_audit_uid: str = "",
        action_succeeded: Optional[bool] = None,
    ) -> EventCapture:
        cursor = mark or EventWindowMark()
        try:
            await tab.evaluate(_RESYNC_JS)
        except Exception:
            pass
        script = f"JSON.stringify(({_DRAIN_JS})({json.dumps(asdict(cursor))}))"
        try:
            raw = await tab.evaluate(script)
        except Exception:
            return annotate_event_capture(
                EventCapture(mark=cursor),
                filter_key=filter_key,
                category=category,
                target_audit_uid=target_audit_uid,
                action_succeeded=action_succeeded,
            )
        return event_capture_from_drain_payload(
            raw,
            mark=cursor,
            filter_key=filter_key,
            category=category,
            target_audit_uid=target_audit_uid,
            action_succeeded=action_succeeded,
        )


__all__ = [
    "EXPECTED_DOM_EVENTS_BY_CATEGORY",
    "EventCapture",
    "EventCollector",
    "EventWindowMark",
    "annotate_event_capture",
    "category_for_filter_key",
    "event_capture_from_drain_payload",
    "expected_dom_events_for_category",
    "expected_dom_events_for_filter_key",
]
