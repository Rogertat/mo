"""Helpers to describe popup/new-tab target changes for CDP actions."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional, Set


def snapshot_target_ids(targets: Iterable[Dict[str, Any]]) -> Set[str]:
    return {
        str(target.get("target_id") or "").strip()
        for target in targets
        if str(target.get("target_id") or "").strip()
    }


def detect_new_targets(before: Iterable[Dict[str, Any]], after: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    before_ids = snapshot_target_ids(before)
    new_targets = [
        target
        for target in after
        if str(target.get("target_id") or "").strip() not in before_ids
    ]
    return {
        "new_target_count": len(new_targets),
        "new_targets": new_targets,
        "popup_opened": len(new_targets) > 0,
    }


def handle_post_click_targets(
    before: Iterable[Dict[str, Any]],
    after: Iterable[Dict[str, Any]],
) -> Dict[str, Any]:
    """Normalize post-click target deltas for journey / action callers.

    Returns detect_new_targets fields plus attach guidance. Full Target.attachToTarget
    wiring stays with the caller until a stable browser-level handle is available.
    """
    delta = detect_new_targets(before, after)
    return {
        **delta,
        "attach_recommended": bool(delta.get("popup_opened")),
        # TODO(Phase 5): attach/activate new page targets via CDP Target.attachToTarget
        # when the browser supervisor exposes a list_targets + attach API on the lease.
        "attach_status": "pending_supervisor_wire",
    }


async def capture_and_detect_new_targets(
    *,
    list_targets: Callable[[], Awaitable[List[Dict[str, Any]]]],
    action_coro: Awaitable[Any],
) -> tuple[Any, Dict[str, Any]]:
    """Run an action between target snapshots and return (action_result, target_delta).

    Used by journey_executor for click_nav steps. Safe when list_targets returns [].
    """
    before: List[Dict[str, Any]] = []
    try:
        before = list(await list_targets() or [])
    except Exception:
        before = []
    result = await action_coro
    after: List[Dict[str, Any]] = []
    try:
        after = list(await list_targets() or [])
    except Exception:
        after = []
    return result, handle_post_click_targets(before, after)


async def list_targets_from_tab(tab: Any) -> List[Dict[str, Any]]:
    """Best-effort target listing from a nodriver tab/browser handle.

    Returns an empty list when the runtime does not expose Target.getTargets.
    """
    browser = getattr(tab, "browser", None) or getattr(tab, "_browser", None)
    if browser is None:
        return []
    try:
        from nodriver import cdp

        infos = await browser.connection.send(cdp.target.get_targets())
        out: List[Dict[str, Any]] = []
        for info in infos or []:
            target_id = str(getattr(info, "target_id", "") or getattr(info, "targetId", "") or "")
            if not target_id:
                continue
            out.append(
                {
                    "target_id": target_id,
                    "url": str(getattr(info, "url", "") or ""),
                    "type": str(getattr(info, "type_", None) or getattr(info, "type", "") or ""),
                    "title": str(getattr(info, "title", "") or ""),
                }
            )
        return out
    except Exception:
        return []
