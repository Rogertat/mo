"""CDP action planning and execution for Phase 5."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Actionability:
    allowed: bool
    reason: str = ""
    timeout_seconds: float = 10.0


def evaluate_actionability(control: Dict[str, Any]) -> Actionability:
    visible = bool(control.get("visible", True))
    enabled = bool(control.get("enabled", True))
    stable = bool(control.get("stable", True))
    unobscured = bool(control.get("hit_target_ok", True))
    if not visible:
        return Actionability(False, "not_visible")
    if not enabled:
        return Actionability(False, "disabled")
    if not stable:
        return Actionability(False, "unstable_bounding_box")
    if not unobscured:
        return Actionability(False, "overlay_intercept")
    return Actionability(True, timeout_seconds=float(control.get("timeout_seconds") or 10.0))


def synthesize_form_value(control: Dict[str, Any], provided: Optional[str] = None) -> str:
    if provided is not None:
        return str(provided)
    input_type = str(control.get("input_type") or "text").strip().lower()
    if input_type == "email":
        return "test@example.com"
    if input_type == "tel":
        return "+10000000000"
    if input_type == "search":
        return "analytics test"
    return "test-value"


def build_action_plan(control: Dict[str, Any], *, action: str, value: Optional[str] = None) -> Dict[str, Any]:
    actionability = evaluate_actionability(control)
    plan = {
        "action": str(action or "").strip().lower(),
        "target_selector": str(control.get("selector") or ""),
        "scroll_into_view": True,
        "timeout_seconds": actionability.timeout_seconds,
        "actionability": {
            "allowed": actionability.allowed,
            "reason": actionability.reason,
        },
    }
    if plan["action"] in {"fill", "type", "submit", "fill_submit", "form"}:
        plan["value"] = synthesize_form_value(control, provided=value)
    return plan


async def probe_dom_actionability(tab: Any, selector: str) -> Actionability:
    """Live DOM actionability probe via CDP evaluate (visibility/enabled/bbox/hit)."""
    if not selector:
        return Actionability(False, "missing_selector")
    import json

    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return {{ ok: false, reason: "not_found" }};
      const style = window.getComputedStyle(el);
      const rect = el.getBoundingClientRect();
      const visible = style.visibility !== 'hidden'
        && style.display !== 'none'
        && rect.width > 0
        && rect.height > 0;
      const enabled = !(el.disabled === true || el.getAttribute('aria-disabled') === 'true');
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const top = document.elementFromPoint(cx, cy);
      const hit = !top || top === el || el.contains(top);
      return {{
        ok: visible && enabled && hit,
        reason: !visible ? 'not_visible' : (!enabled ? 'disabled' : (!hit ? 'overlay_intercept' : '')),
        visible, enabled, hit_target_ok: hit,
        width: rect.width, height: rect.height
      }};
    }})()
    """
    try:
        result = await tab.evaluate(script)
    except Exception as exc:
        logger.debug("probe_dom_actionability failed for %s: %s", selector, exc)
        return Actionability(False, "probe_failed")
    if not isinstance(result, dict):
        return Actionability(False, "probe_invalid")
    if result.get("ok"):
        return Actionability(True)
    return Actionability(False, str(result.get("reason") or "not_actionable"))


async def execute_cdp_action(
    tab: Any,
    plan: Dict[str, Any],
    *,
    page_url: str = "",
    skip_actionability_probe: bool = False,
    list_targets: Optional[Any] = None,
) -> Dict[str, Any]:
    """Execute one CDP action plan and return a structured result.

    ``list_targets`` is an optional async callable ``() -> list[dict]`` used after
    ``click_nav`` to detect popup/new-tab targets via ``target_manager``. When
    omitted, click_nav still runs; callers such as journey_executor may wrap with
    ``capture_and_detect_new_targets`` instead.
    """
    from core.audit.cdp_slice import runtime as cdp_runtime

    action = str(plan.get("action") or "").strip().lower()
    selector = str(plan.get("target_selector") or plan.get("selector") or "").strip()
    value = plan.get("value")
    timeout = float(plan.get("timeout_seconds") or 10.0)
    action_id = str(plan.get("action_id") or "")

    static = plan.get("actionability") or {}
    if isinstance(static, dict) and static.get("allowed") is False:
        return {
            "ok": False,
            "reason": str(static.get("reason") or "not_actionable"),
            "action": action,
            "selector": selector,
            "action_id": action_id,
            "attempted": False,
        }

    if not skip_actionability_probe and selector and action not in {"page_load", "scroll", "scroll_h"}:
        live = await probe_dom_actionability(tab, selector)
        if not live.allowed:
            return {
                "ok": False,
                "reason": live.reason or "not_actionable",
                "action": action,
                "selector": selector,
                "action_id": action_id,
                "attempted": False,
            }

    targets_before: Optional[list] = None
    if action == "click_nav" and callable(list_targets):
        try:
            targets_before = list(await list_targets() or [])
        except Exception:
            targets_before = []

    async def _run() -> bool:
        if action in ("click", "click_nav", "click_to_top"):
            if action == "click_to_top":
                await cdp_runtime.bounded_scroll(tab, steps=4)
            ok = await cdp_runtime.click_selector(tab, selector)
            if action == "click_nav" and page_url:
                await asyncio.sleep(0.4)
                await cdp_runtime.restore_url_if_needed(tab, page_url)
            return ok
        if action == "hover":
            return await cdp_runtime.hover_selector(tab, selector)
        if action in {"fill", "type"}:
            fill_value = str(value if value is not None else synthesize_form_value({"input_type": "text"}))
            if "otp" in selector.lower() and value is None:
                fill_value = "1"
            return await cdp_runtime.fill_selector(tab, selector, fill_value)
        if action == "fill_submit":
            fill_value = str(value if value is not None else "audit query")
            return await cdp_runtime.fill_and_submit(tab, selector, fill_value)
        if action in {"form", "submit"}:
            return await cdp_runtime.form_engage(tab, selector)
        if action == "observe":
            return await cdp_runtime.observe_selector(tab, selector)
        if action == "video":
            return await cdp_runtime.video_play(tab, selector)
        if action == "scroll":
            await cdp_runtime.bounded_scroll(tab)
            return True
        if action == "scroll_h":
            return await cdp_runtime.horizontal_scroll(tab, selector)
        if action == "file":
            from pathlib import Path
            import tempfile

            path = Path(tempfile.gettempdir()) / "cdp_audit_upload.txt"
            if not path.exists():
                path.write_text("cdp audit upload\n", encoding="utf-8")
            return await cdp_runtime.set_file_input(tab, selector, str(path))
        if action.startswith("gesture_"):
            return await cdp_runtime.run_gesture(tab, action, selector)
        if action == "page_load":
            return True
        if action == "navigate":
            target = str(value or selector or "").strip()
            if not target:
                return False
            await tab.get(target)
            return True
        return False

    try:
        ok = await asyncio.wait_for(_run(), timeout=max(0.5, timeout))
    except asyncio.TimeoutError:
        return {
            "ok": False,
            "reason": "action_timeout",
            "action": action,
            "selector": selector,
            "action_id": action_id,
            "attempted": True,
        }
    except Exception as exc:
        logger.debug("execute_cdp_action failed action=%s selector=%s: %s", action, selector, exc)
        return {
            "ok": False,
            "reason": f"action_error:{type(exc).__name__}",
            "action": action,
            "selector": selector,
            "action_id": action_id,
            "attempted": True,
            "error": str(exc)[:200],
        }

    result: Dict[str, Any] = {
        "ok": bool(ok),
        "reason": "" if ok else "action_failed",
        "action": action,
        "selector": selector,
        "action_id": action_id,
        "attempted": True,
        "value_used": value if action in {"fill", "type", "fill_submit", "navigate"} else None,
    }

    # After click_nav, detect new targets when a lister is available.
    # Full attach/activate remains TODO until supervisor exposes Target.attachToTarget.
    if action == "click_nav" and callable(list_targets) and targets_before is not None:
        try:
            from core.interaction.cdp.target_manager import handle_post_click_targets

            after = list(await list_targets() or [])
            result["target_delta"] = handle_post_click_targets(targets_before, after)
        except Exception as exc:
            logger.debug("post-click target detection skipped: %s", exc)
            result["target_delta"] = {
                "popup_opened": False,
                "new_target_count": 0,
                "attach_status": "detection_failed",
            }

    return result

