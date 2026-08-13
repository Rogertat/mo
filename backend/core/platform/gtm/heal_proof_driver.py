"""GTM proof driver for the heal loop (Phase 3.2 — architecture §13.2).

Uses ``GtmDataLayerService`` (g/collect + dataLayer capture) and
``GtmValidationService`` rules to verify post-heal tracking on a URL.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

CollectorFn = Callable[[str, Dict[str, Any]], Awaitable[Dict[str, Any]]]

_ENVIRONMENT_BLOCK_MARKERS = (
    "consent",
    "cookie",
    "bot",
    "captcha",
    "auth",
    "login",
    "blocked",
    "permission",
    "access denied",
)

# Events a passive page collect can reasonably observe without driving clicks/forms.
_PAGE_LOAD_PROVABLE_MARKERS = (
    "page_view",
    "pageview",
    "page_load",
    "pageload",
    "gtm.js",
    "gtm.load",
    "gtm.dom",
    "user_engagement",
)


def _is_environment_block(reason: str) -> bool:
    text = str(reason or "").lower()
    return any(marker in text for marker in _ENVIRONMENT_BLOCK_MARKERS)


def _normalize_event_name(raw: Any) -> str:
    return str(raw or "").strip().lower()


def _is_heal_proof_contract(expected_contract: Any) -> bool:
    if not isinstance(expected_contract, dict):
        return False
    flow = str(expected_contract.get("flow") or "").strip().lower()
    if flow in {"gtm_heal", "gtm"}:
        return True
    if isinstance(expected_contract.get("heal_context"), dict):
        return True
    if expected_contract.get("heal_rows") or expected_contract.get("row_keys"):
        return True
    return False


def _is_page_load_provable_event(name: str) -> bool:
    """True when a passive ``collect_page`` visit can observe this event."""
    norm = _normalize_event_name(name)
    if not norm:
        return False
    try:
        from core.platform.gtm.ga4_collect_utils import (
            is_ga4_baseline_event_name,
            is_ga4_click_proof_event_name,
        )

        if is_ga4_baseline_event_name(norm):
            return True
        if is_ga4_click_proof_event_name(norm):
            return False
    except Exception:  # noqa: BLE001
        pass
    if any(marker in norm for marker in _PAGE_LOAD_PROVABLE_MARKERS):
        return True
    # Forms / leads / purchases need interaction — not page-load only.
    if any(
        token in norm
        for token in (
            "form",
            "submit",
            "click",
            "cta",
            "purchase",
            "add_to_cart",
            "lead",
            "search",
        )
    ):
        return False
    # Unknown custom events: do not hard-require on passive collect.
    return False


def _is_gesture_event_name(name: str) -> bool:
    """True when the expected GA4/dataLayer event is a swipe/drag/pinch heal."""
    norm = _normalize_event_name(name)
    if not norm:
        return False
    try:
        from core.platform.gtm.ga4_collect_utils import GTM_GESTURE_INTERACTION_FILTER_KEYS

        if norm in GTM_GESTURE_INTERACTION_FILTER_KEYS:
            return True
    except Exception:  # noqa: BLE001
        pass
    return any(
        token in norm
        for token in (
            "swipe",
            "gesture",
            "drag_and_drop",
            "pinch_zoom",
            "pull_to_refresh",
            "long_press",
        )
    )


def _iter_heal_rows(expected_contract: Any) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not isinstance(expected_contract, dict):
        return rows

    def _extend(raw: Any) -> None:
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    rows.append(item)

    _extend(expected_contract.get("heal_rows") or expected_contract.get("rows"))
    heal_ctx = expected_contract.get("heal_context")
    if isinstance(heal_ctx, dict):
        _extend(heal_ctx.get("heal_rows") or heal_ctx.get("rows"))
    return rows


def _contract_needs_gesture_drive(expected_contract: Any) -> bool:
    if any(_is_gesture_event_name(name) for name in _expected_event_names(expected_contract)):
        return True
    for row in _iter_heal_rows(expected_contract):
        key = str(row.get("interaction_filter_key") or "").strip().lower()
        if _is_gesture_event_name(key):
            return True
        scenario = str(row.get("scenario_id") or "").strip().lower()
        if any(token in scenario for token in ("swipe", "gesture", "pinch_zoom", "long_press")):
            return True
    if isinstance(expected_contract, dict):
        for source in (
            expected_contract.get("scenario_ids") or [],
            (expected_contract.get("heal_context") or {}).get("scenario_ids") or []
            if isinstance(expected_contract.get("heal_context"), dict)
            else [],
        ):
            for scenario_id in source:
                text = str(scenario_id or "").strip().lower()
                if any(token in text for token in ("swipe", "gesture", "pinch_zoom", "long_press")):
                    return True
    return False


def _known_interaction_filter_keys() -> Set[str]:
    try:
        from core.audit.interaction_filter_defaults import default_filter_keys

        return {
            str(item.get("key") or "").strip().lower()
            for item in default_filter_keys()
            if str(item.get("key") or "").strip()
        }
    except Exception:
        return set()


def _needs_proof_drive(name: str) -> bool:
    """True when post-heal proof must exercise the page (not a passive page_view)."""
    norm = _normalize_event_name(name)
    if not norm:
        return False
    if norm in {"page_load", "pageload", "page_view", "pageview", "gtm.js", "gtm.load", "gtm.dom"}:
        return False
    known = _known_interaction_filter_keys()
    if known:
        return norm in known
    return True


def _proof_actions_from_contract(expected_contract: Any) -> List[str]:
    """Filter keys the live GTM collect should drive (not generic event names)."""
    actions: List[str] = []
    seen: Set[str] = set()

    def add(raw: Any) -> None:
        key = _normalize_event_name(raw)
        if not key or key in seen or not _needs_proof_drive(key):
            return
        seen.add(key)
        actions.append(key)

    from core.heal.launch.core.proof_drivers.registry import filter_key_from_heal_row

    for row in _iter_heal_rows(expected_contract):
        add(filter_key_from_heal_row(row if isinstance(row, dict) else {}))
        contract = row.get("expected_contract") if isinstance(row, dict) else None
        if isinstance(contract, dict):
            add(contract.get("interaction_filter_key"))
            add(filter_key_from_heal_row(contract))
        add(row.get("datalayer_event_name") or row.get("event_name") if isinstance(row, dict) else "")
    for name in _expected_event_names(expected_contract):
        add(name)
    if not actions and _contract_needs_gesture_drive(expected_contract):
        add("swipe")
    return actions


def _gesture_selector_from_contract(expected_contract: Any) -> str:
    for row in _iter_heal_rows(expected_contract):
        selector = str(row.get("element_selector") or "").strip()
        if selector:
            return selector
        element = row.get("element_context") or row.get("element_metadata") or {}
        if isinstance(element, dict):
            selector = str(
                element.get("selector")
                or element.get("css_selector")
                or element.get("element_selector")
                or ""
            ).strip()
            if selector:
                return selector
    return ""


def _expected_event_names(expected_contract: Any) -> List[str]:
    """Pull expected GA4 / dataLayer event names from heal config / plan / rows."""
    names: List[str] = []
    seen: Set[str] = set()

    def add(raw: Any) -> None:
        text = str(raw or "").strip()
        if not text:
            return
        key = text.lower()
        if key in seen:
            return
        seen.add(key)
        names.append(text)

    if isinstance(expected_contract, list):
        for row in expected_contract:
            if isinstance(row, dict):
                add(row.get("datalayer_event_name") or row.get("event_name") or row.get("en"))
    elif isinstance(expected_contract, dict):
        # Prefer explicit expected_events / heal rows over full catalog lists.
        for item in expected_contract.get("expected_events") or []:
            add(item)

        heal_ctx = expected_contract.get("heal_context")
        if isinstance(heal_ctx, dict):
            for row in heal_ctx.get("heal_rows") or []:
                if isinstance(row, dict):
                    contract = row.get("expected_contract")
                    if isinstance(contract, dict):
                        add(contract.get("datalayer_event_name") or contract.get("event_name"))
                    add(row.get("datalayer_event_name") or row.get("event_name"))
            for item in heal_ctx.get("event_names") or []:
                add(item)

        for row in expected_contract.get("rows") or expected_contract.get("heal_rows") or []:
            if isinstance(row, dict):
                contract = row.get("expected_contract")
                if isinstance(contract, dict):
                    add(contract.get("datalayer_event_name") or contract.get("event_name"))
                add(row.get("datalayer_event_name") or row.get("event_name") or row.get("en"))

        heal_plan = expected_contract.get("heal_plan")
        if isinstance(heal_plan, dict):
            for item in heal_plan.get("event_names") or []:
                add(item)
            for row in heal_plan.get("rows") or []:
                if isinstance(row, dict):
                    add(row.get("datalayer_event_name") or row.get("event_name"))

        # Only fall back to top-level / manifest event_names when nothing else was found
        # AND this is not a heal proof (heal proofs must not require the full catalog).
        if not names and not _is_heal_proof_contract(expected_contract):
            for key in ("event_names", "events"):
                for item in expected_contract.get(key) or []:
                    add(item)
            manifest = expected_contract.get("manifest") or expected_contract.get("deploy_manifest")
            if isinstance(manifest, dict):
                for item in manifest.get("event_names") or []:
                    add(item)

    return names


def _page_cell_from_contract(expected_contract: Any, url: str) -> Optional[Dict[str, Any]]:
    if not isinstance(expected_contract, dict):
        return None
    page_data = expected_contract.get("page_data") or expected_contract.get("web_data")
    if isinstance(page_data, dict):
        # Already a single-page cell.
        if "ga4_events" in page_data or "data_layer" in page_data or "detected" in page_data:
            return dict(page_data)
        # URL-keyed crawl map.
        if url and url in page_data and isinstance(page_data[url], dict):
            return dict(page_data[url])
        pages = page_data.get("pages")
        if isinstance(pages, list):
            for page in pages:
                if not isinstance(page, dict):
                    continue
                page_url = str(page.get("url") or page.get("page_url") or "").strip()
                if not url or page_url == url:
                    return dict(page)
    return None


class GtmProofDriver:
    """IProofDriver concrete for GTM — verifies dataLayer + GA4 ``g/collect`` hits."""

    def __init__(
        self,
        *,
        collector: Optional[CollectorFn] = None,
        data_layer_service: Any = None,
        headless: bool = True,
    ) -> None:
        self._collector = collector
        self._data_layer_service = data_layer_service
        self._headless = headless

    async def verify(self, url: str, expected_contract: Any) -> dict:
        target_url = str(url or "").strip()
        cfg = expected_contract if isinstance(expected_contract, dict) else {}
        if not target_url:
            target_url = str(
                cfg.get("url")
                or cfg.get("heal_url")
                or (cfg.get("heal_context") or {}).get("heal_url")
                or ""
            ).strip()
        if not target_url:
            return {
                "status": "unverifiable",
                "reason": "missing_url",
                "url": "",
            }

        try:
            page_cell = await self._resolve_page_cell(target_url, cfg, expected_contract)
        except Exception as exc:  # noqa: BLE001
            logger.warning("GTM proof collect failed for %s: %s", target_url, exc)
            reason = f"collect_failed: {exc}"
            status = "unverifiable" if _is_environment_block(reason) else "failed"
            return {
                "status": status,
                "reason": reason,
                "url": target_url,
                "evidence": {},
            }

        if not isinstance(page_cell, dict):
            return {
                "status": "failed",
                "reason": "no_page_data",
                "url": target_url,
                "evidence": {},
            }

        from core.platform.gtm.proof_driver import (
            GtmValidationService,
            _get_ga4_event_names,
            _has_gtm_presence,
            normalize_gtm_web_data_payload,
        )

        heal_proof = _is_heal_proof_contract(expected_contract)

        web_map = normalize_gtm_web_data_payload({target_url: page_cell})
        cell = web_map.get(target_url) or page_cell
        ga4_names = _get_ga4_event_names(cell if isinstance(cell, dict) else {})
        ga4_lower = {_normalize_event_name(n) for n in ga4_names}
        data_layer = cell.get("data_layer") if isinstance(cell, dict) else []
        if not isinstance(data_layer, list):
            data_layer = []
        dl_events = {
            _normalize_event_name(item.get("event") or item.get("eventName"))
            for item in data_layer
            if isinstance(item, dict)
        }
        observed = sorted(ga4_lower | {e for e in dl_events if e})

        expected_events = _expected_event_names(expected_contract)
        # Injected page_data cannot drive clicks. Live collect drives the healed
        # interaction (hamburger, swipe, hover, …) so those events ARE required.
        page_data_injected = _page_cell_from_contract(expected_contract, target_url) is not None
        if heal_proof and not page_data_injected:
            required_events = list(expected_events)
            if not required_events:
                required_events = list(_proof_actions_from_contract(expected_contract))
            skipped_interaction_events: List[str] = []
        elif heal_proof:
            required_events = [
                name for name in expected_events if _is_page_load_provable_event(name)
            ]
            skipped_interaction_events = [
                name for name in expected_events if not _is_page_load_provable_event(name)
            ]
            driven_events = [
                name
                for name in skipped_interaction_events
                if _is_gesture_event_name(name)
                or _normalize_event_name(name)
                in {_normalize_event_name(item) for item in observed}
            ]
            if driven_events:
                required_events = list(required_events) + driven_events
                skipped_interaction_events = [
                    name
                    for name in skipped_interaction_events
                    if _normalize_event_name(name)
                    not in {_normalize_event_name(item) for item in driven_events}
                ]
            elif _contract_needs_gesture_drive(expected_contract) and not any(
                _is_gesture_event_name(name) for name in required_events
            ):
                required_events = list(required_events) + ["swipe"]
        else:
            required_events = list(expected_events)
            skipped_interaction_events = []
        # Network-signal-only: GA4 g/collect is mandatory; dataLayer is diagnostic only.
        missing_expected = [
            name
            for name in required_events
            if _normalize_event_name(name) not in ga4_lower
        ]

        presence = _has_gtm_presence(cell if isinstance(cell, dict) else {})
        issues: List[Dict[str, Any]] = []
        if not heal_proof:
            # Full audit-style checks only for non-heal callers.
            validator = GtmValidationService()
            validator._run_validation({target_url: cell})
            issues = list(validator.negative_log)
        if missing_expected:
            for name in missing_expected:
                issues.append(
                    {
                        "url": target_url,
                        "issue": f"Expected event '{name}' not seen in g/collect",
                    }
                )

        evidence = {
            "gtm_present": presence,
            "ga4_event_names": ga4_names,
            "observed_events": observed,
            "expected_events": expected_events,
            "required_events": required_events,
            "skipped_interaction_events": skipped_interaction_events,
            "missing_expected_events": missing_expected,
            "ga4_hit_count": len(
                (cell.get("ga4_events") or cell.get("ga4_hits") or [])
                if isinstance(cell, dict)
                else []
            ),
            "data_layer_items": len(data_layer),
            "issues": issues,
            "heal_proof": heal_proof,
        }

        if not presence:
            return {
                "status": "failed",
                "reason": "gtm_or_ga4_not_detected",
                "url": target_url,
                "evidence": evidence,
            }
        if missing_expected:
            return {
                "status": "failed",
                "reason": "proof_checks_failed",
                "url": target_url,
                "evidence": evidence,
            }
        if issues and not heal_proof:
            return {
                "status": "failed",
                "reason": "proof_checks_failed",
                "url": target_url,
                "evidence": evidence,
            }
        reason = "g_collect_and_datalayer_ok"
        if heal_proof and skipped_interaction_events and not required_events:
            # Presence alone is not proof of click/form heals (Phase 5.4 / 6.1).
            return {
                "status": "unverifiable",
                "reason": "interaction_events_not_provable_via_page_collect",
                "url": target_url,
                "evidence": evidence,
            }
        return {
            "status": "passed",
            "reason": reason,
            "url": target_url,
            "evidence": evidence,
        }

    async def _resolve_page_cell(
        self,
        url: str,
        cfg: Dict[str, Any],
        expected_contract: Any,
    ) -> Dict[str, Any]:
        injected = _page_cell_from_contract(expected_contract, url)
        if injected is not None:
            return injected

        collector = cfg.get("collector") or self._collector
        if collector is not None:
            result = await collector(url, cfg)
            if isinstance(result, dict):
                return result

        return await self._collect_page(url, expected_contract=expected_contract)

    async def _collect_page(
        self, url: str, expected_contract: Any = None
    ) -> Dict[str, Any]:
        """Collect one page via GtmDataLayerService (CDP/nodriver + g/collect intercept)."""
        service = self._data_layer_service
        if service is None:
            from core.platform.gtm.data_layer import GtmDataLayerService

            service = GtmDataLayerService(headless=self._headless)

        proof_actions = _proof_actions_from_contract(expected_contract)
        gesture_selector = _gesture_selector_from_contract(expected_contract)

        if hasattr(service, "collect_page"):
            try:
                cell = await service.collect_page(
                    url,
                    proof_actions=proof_actions,
                    gesture_selector=gesture_selector,
                )
            except TypeError:
                cell = await service.collect_page(url)
            return cell if isinstance(cell, dict) else {}

        # Fallback: full extract, then pick the target URL (or first page).
        _total, _scanned, web_data = await service.extract_data_layers(url)
        if isinstance(web_data, str):
            try:
                web_data = json.loads(web_data)
            except json.JSONDecodeError:
                web_data = {}
        if not isinstance(web_data, dict):
            return {}
        from core.platform.gtm.proof_driver import normalize_gtm_web_data_payload

        normalized = normalize_gtm_web_data_payload(web_data)
        if url in normalized and isinstance(normalized[url], dict):
            return dict(normalized[url])
        for key, value in normalized.items():
            if key.startswith("__"):
                continue
            if isinstance(value, dict):
                return dict(value)
        return {}
