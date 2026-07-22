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


def _is_environment_block(reason: str) -> bool:
    text = str(reason or "").lower()
    return any(marker in text for marker in _ENVIRONMENT_BLOCK_MARKERS)


def _normalize_event_name(raw: Any) -> str:
    return str(raw or "").strip().lower()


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
        return names

    if not isinstance(expected_contract, dict):
        return names

    for key in ("expected_events", "event_names", "events"):
        for item in expected_contract.get(key) or []:
            add(item)

    heal_ctx = expected_contract.get("heal_context")
    if isinstance(heal_ctx, dict):
        for item in heal_ctx.get("event_names") or []:
            add(item)

    manifest = expected_contract.get("manifest") or expected_contract.get("deploy_manifest")
    if isinstance(manifest, dict):
        for item in manifest.get("event_names") or []:
            add(item)

    for row in expected_contract.get("rows") or expected_contract.get("heal_rows") or []:
        if isinstance(row, dict):
            add(row.get("datalayer_event_name") or row.get("event_name") or row.get("en"))

    heal_plan = expected_contract.get("heal_plan")
    if isinstance(heal_plan, dict):
        for item in heal_plan.get("event_names") or []:
            add(item)
        for row in heal_plan.get("rows") or []:
            if isinstance(row, dict):
                add(row.get("datalayer_event_name") or row.get("event_name"))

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

        # Reuse validation service rules for presence / page_view / forms.
        validator = GtmValidationService()
        web_map = normalize_gtm_web_data_payload({target_url: page_cell})
        cell = web_map.get(target_url) or page_cell
        validator._run_validation({target_url: cell})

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
        missing_expected = [
            name
            for name in expected_events
            if _normalize_event_name(name) not in ga4_lower
            and _normalize_event_name(name) not in dl_events
        ]

        presence = _has_gtm_presence(cell if isinstance(cell, dict) else {})
        issues = list(validator.negative_log)
        if missing_expected:
            for name in missing_expected:
                issues.append(
                    {
                        "url": target_url,
                        "issue": f"Expected event '{name}' not seen in g/collect or dataLayer",
                    }
                )

        evidence = {
            "gtm_present": presence,
            "ga4_event_names": ga4_names,
            "observed_events": observed,
            "expected_events": expected_events,
            "missing_expected_events": missing_expected,
            "ga4_hit_count": len(
                (cell.get("ga4_events") or cell.get("ga4_hits") or [])
                if isinstance(cell, dict)
                else []
            ),
            "data_layer_items": len(data_layer),
            "issues": issues,
        }

        if not presence:
            return {
                "status": "failed",
                "reason": "gtm_or_ga4_not_detected",
                "url": target_url,
                "evidence": evidence,
            }
        if issues:
            return {
                "status": "failed",
                "reason": "proof_checks_failed",
                "url": target_url,
                "evidence": evidence,
            }
        return {
            "status": "passed",
            "reason": "g_collect_and_datalayer_ok",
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

        return await self._collect_page(url)

    async def _collect_page(self, url: str) -> Dict[str, Any]:
        """Collect one page via GtmDataLayerService (Playwright + g/collect intercept)."""
        service = self._data_layer_service
        if service is None:
            from core.platform.gtm.data_layer import GtmDataLayerService

            service = GtmDataLayerService(headless=self._headless)

        if hasattr(service, "collect_page"):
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
