"""Bridge profile proof drivers to RuntimeProofRunner."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT as DATA_LAYER_HOOK_SCRIPT
from core.heal.launch.core.proof_drivers.registry import (
    get_proof_driver_key_for_row,
    perform_proof_interaction,
    resolve_proof_driver_key,
)
from core.heal.launch.core.proof_evidence import (
    evaluate_adobe_page_view_proof_evidence,
    evaluate_negative_control_evidence,
    evaluate_proof_driver_evidence,
    row_uses_page_view_audit_proof,
)
from core.heal.launch.core.runtime_proof import (
    SS_BEACON_PATH_RE,
    normalize_heal_proof_url,
)
from core.proof.runner import ProofDriver

logger = logging.getLogger(__name__)

PageFactory = Callable[[], Awaitable[Any]]


class ProfileProofDriver:
    """
    RuntimeProofRunner driver that dispatches by ``proof_driver_key``.

    When no Playwright page is supplied, returns empty evidence (FAIL) unless
    the row carries ``_mock_evidence`` for unit tests.
    """

    def __init__(
        self,
        page: Any = None,
        *,
        page_factory: Optional[PageFactory] = None,
    ) -> None:
        self._page = page
        self._page_factory = page_factory

    async def __call__(self, row: Dict[str, Any]) -> Dict[str, Any]:
        mock = row.get("_mock_evidence")
        if isinstance(mock, dict):
            return dict(mock)

        page = self._page
        owns_page = False
        if page is None and self._page_factory is not None:
            page = await self._page_factory()
            owns_page = True

        if page is None:
            return {
                "beacon_count": 0,
                "matched_event_name": False,
                "has_correlation_id": False,
                "samples": [],
                "control_fired": False,
            }

        try:
            return await self._run_with_page(page, row)
        finally:
            if owns_page:
                try:
                    await page.close()
                except Exception:  # noqa: BLE001
                    logger.debug("failed to close proof page", exc_info=True)

    async def _run_with_page(self, page: Any, row: Dict[str, Any]) -> Dict[str, Any]:
        url = normalize_heal_proof_url(row.get("source_url") or row.get("url"))
        correlation_id = str(row.get("_correlation_id") or "")
        is_control = bool(row.get("_control"))
        driver_key = get_proof_driver_key_for_row(row)
        wait_ms = proof_wait_ms_for_row(row)
        datalayer_event_name = str(row.get("datalayer_event_name") or "")
        event_id = row.get("event_id")

        if not url:
            return {
                "beacon_count": 0,
                "matched_event_name": False,
                "has_correlation_id": False,
                "samples": [],
                "control_fired": False,
            }

        beacon_urls: List[str] = []

        def on_request(request) -> None:
            req_url = str(request.url or "")
            if SS_BEACON_PATH_RE.search(req_url) and req_url not in beacon_urls:
                beacon_urls.append(req_url)

        page.on("request", on_request)
        await page.add_init_script(DATA_LAYER_HOOK_SCRIPT)

        from core.heal.launch.core.proof_drivers.registry import filter_key_from_heal_row

        context = {
            "source_url": url,
            "scenario_id": row.get("scenario_id"),
            "element_context": row.get("element_context")
            or row.get("element_metadata")
            or {},
            "element_selector": (
                (row.get("element_metadata") or {}).get("element_selector")
                if isinstance(row.get("element_metadata"), dict)
                else None
            )
            or row.get("element_selector"),
            "interaction_filter_key": filter_key_from_heal_row(row)
            or row.get("interaction_filter_key"),
            "datalayer_event_name": datalayer_event_name,
        }

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(1000)
            await perform_proof_interaction(
                page,
                driver_key,
                context,
                negative_control=is_control,
            )
            await page.wait_for_timeout(wait_ms)
        except Exception as exc:  # noqa: BLE001
            logger.warning("proof interaction failed for %s: %s", row.get("row_key"), exc)
            return {
                "beacon_count": 0,
                "matched_event_name": False,
                "has_correlation_id": False,
                "samples": [],
                "control_fired": False,
            }

        if is_control:
            return evaluate_negative_control_evidence(
                beacon_urls,
                datalayer_event_name=datalayer_event_name,
                event_id=event_id,
            )

        if row_uses_page_view_audit_proof(row):
            return evaluate_adobe_page_view_proof_evidence(
                beacon_urls,
                correlation_id=correlation_id,
            )

        data_layer_pushes: List[Any] = []
        try:
            pushes = await page.evaluate("() => window.__healProofPushes || []")
            if isinstance(pushes, list):
                data_layer_pushes = pushes
        except Exception:  # noqa: BLE001
            logger.debug("proof could not read data-layer pushes", exc_info=True)

        return evaluate_proof_driver_evidence(
            beacon_urls,
            correlation_id=correlation_id,
            datalayer_event_name=datalayer_event_name,
            event_id=event_id,
            data_layer_pushes=data_layer_pushes,
            heal_correlation_field=str(row.get("heal_correlation_field") or ""),
        )


def create_profile_proof_driver(
    page: Any = None,
    *,
    page_factory: Optional[PageFactory] = None,
) -> ProofDriver:
    """Factory for a ProfileProofDriver compatible with RuntimeProofRunner."""
    driver = ProfileProofDriver(page=page, page_factory=page_factory)
    return driver.__call__


def proof_wait_ms_for_row(row: Dict[str, Any]) -> int:
    """Read proof_wait_ms from row or resolve from interaction profile."""
    explicit = row.get("proof_wait_ms")
    if explicit is not None:
        wait = int(explicit)
    else:
        try:
            from core.heal.launch.interactions.registry import get_profile_for_row

            wait = get_profile_for_row(row).proof_wait_ms
        except (KeyError, ValueError):
            wait = 500
    driver = get_proof_driver_key_for_row(row)
    if driver == "gesture":
        return max(wait, 1200)
    if driver != "page_load":
        return max(wait, 1500)
    return wait


__all__ = [
    "ProfileProofDriver",
    "create_profile_proof_driver",
    "get_proof_driver_key_for_row",
    "proof_wait_ms_for_row",
    "resolve_proof_driver_key",
]
