"""Read-only Adobe preflight probe (WBS 0.1).

Wraps the verified read-only connectivity check used to decide whether the AEP
integration can run live. It performs three independent read-only steps and
**never creates Adobe resources** and **never raises** — every step is captured
into a structured :class:`PreflightResult` so callers can branch on entitlement
without ``try/except``:

    1. IMS token                  (``authenticate``)                 -> ``ims``
    2. GET /companies             (Reactor / Adobe Tags)             -> ``reactor``
    3. GET schemaregistry/stats   (AEP Platform, sandbox-scoped)     -> ``platform`` + ``sandbox``

Consumers:
    * ``AEP_MODE=auto`` (WBS 0.3) -> ``RealAEPClient`` when ``aep_ready`` else ``MockAEPClient``.
    * Deploy banner (WBS 1.6)     -> "AEP not connected - cloud steps simulated" when not ``aep_ready``.

The current credential set returns HTTP 403 ("Api Key is invalid") on step 3,
so ``aep_ready`` is ``False`` today and ``auto`` resolves to the mock. Adding the
"Adobe Experience Platform API" entitlement flips this with no code change.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

try:  # pragma: no cover - import shim for both `backend.` and bare imports
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

logger = logging.getLogger(__name__)


class PreflightService(Protocol):
    """The subset of ``AutotagService`` the probe relies on (injectable for tests)."""

    async def authenticate(self, credentials: Any) -> str: ...

    async def list_reactor_companies(
        self, access_token: str, credentials: Any
    ) -> List[Dict[str, Any]]: ...

    async def get_aep_tenant_id(
        self, access_token: str, credentials: Any, sandbox_name: str
    ) -> str: ...


@dataclass
class PreflightCheck:
    """Outcome of a single read-only probe step."""

    ok: bool = False
    status_code: Optional[int] = None
    detail: str = ""


@dataclass
class PreflightResult:
    """Structured result of the read-only token -> Reactor -> Platform probe."""

    sandbox_name: str = ""
    ims: bool = False
    reactor: bool = False
    platform: bool = False
    sandbox: bool = False
    tenant_id: Optional[str] = None
    company_count: int = 0
    checks: Dict[str, PreflightCheck] = field(default_factory=dict)

    @property
    def aep_ready(self) -> bool:
        """True when live AEP cloud calls (schema/dataset/datastream) can run."""
        return self.ims and self.platform and self.sandbox

    @property
    def reactor_ready(self) -> bool:
        """True when live Tags/Launch (Reactor) calls can run."""
        return self.ims and self.reactor

    def to_dict(self) -> Dict[str, Any]:
        """JSON-serialisable view (for status endpoints / the deploy banner)."""
        return {
            "sandbox_name": self.sandbox_name,
            "ims": self.ims,
            "reactor": self.reactor,
            "platform": self.platform,
            "sandbox": self.sandbox,
            "tenant_id": self.tenant_id,
            "company_count": self.company_count,
            "aep_ready": self.aep_ready,
            "reactor_ready": self.reactor_ready,
            "checks": {name: vars(check) for name, check in self.checks.items()},
        }


def _describe_error(exc: Exception) -> Tuple[Optional[int], str]:
    """Extract (status_code, detail) from an exception (HTTPException-aware)."""
    status = getattr(exc, "status_code", None)
    detail = getattr(exc, "detail", None)
    if detail is None:
        detail = str(exc)
    try:
        status = int(status) if status is not None else None
    except (TypeError, ValueError):
        status = None
    return status, str(detail)


def _is_sandbox_specific(status: Optional[int], detail: str) -> bool:
    """Heuristic: a platform error that names the sandbox means the key IS entitled
    for Platform but the *sandbox* is missing/inaccessible (vs. a blanket 403)."""
    return status in (400, 403, 404) and "sandbox" in (detail or "").lower()


async def run_preflight(
    credentials: Any,
    sandbox_name: str,
    *,
    service: Optional[PreflightService] = None,
) -> PreflightResult:
    """Run the read-only token -> Reactor -> Platform check. Never raises.

    Args:
        credentials: ``AdobeCredentials`` (or anything the service methods accept).
        sandbox_name: AEP sandbox to scope the Platform stats call to.
        service: Injectable probe service; defaults to a fresh ``AutotagService``.
    """
    if service is None:
        from core.deploy.orchestrator import AutotagService  # lazy: autotag_main is heavy

        service = AutotagService()

    result = PreflightResult(sandbox_name=sandbox_name)

    # Step 1 - IMS token (a prerequisite for both downstream probes).
    access_token: Optional[str] = None
    try:
        access_token = await service.authenticate(credentials)
        result.ims = bool(access_token)
        result.checks["ims"] = PreflightCheck(
            ok=result.ims,
            status_code=200 if result.ims else None,
            detail="" if result.ims else "IMS response did not include an access token",
        )
    except Exception as exc:  # noqa: BLE001 - the probe must never raise
        status, detail = _describe_error(exc)
        result.checks["ims"] = PreflightCheck(ok=False, status_code=status, detail=detail)
        logger.info("Preflight IMS check failed (%s): %s", status, detail)

    if not access_token:
        # No token -> cannot probe Reactor or Platform. Return what we have.
        return result

    # Step 2 - Reactor /companies (Tags/Launch entitlement).
    try:
        companies = await service.list_reactor_companies(access_token, credentials)
        result.reactor = True
        result.company_count = len(companies or [])
        result.checks["reactor"] = PreflightCheck(ok=True, status_code=200, detail="")
    except Exception as exc:  # noqa: BLE001
        status, detail = _describe_error(exc)
        result.checks["reactor"] = PreflightCheck(ok=False, status_code=status, detail=detail)
        logger.info("Preflight Reactor check failed (%s): %s", status, detail)

    # Step 3 - AEP Platform schemaregistry/stats (sandbox-scoped via x-sandbox-name).
    try:
        tenant_id = await service.get_aep_tenant_id(access_token, credentials, sandbox_name)
        result.platform = True
        result.sandbox = True
        result.tenant_id = tenant_id
        result.checks["platform"] = PreflightCheck(ok=True, status_code=200, detail="")
    except Exception as exc:  # noqa: BLE001
        status, detail = _describe_error(exc)
        result.checks["platform"] = PreflightCheck(ok=False, status_code=status, detail=detail)
        if _is_sandbox_specific(status, detail):
            # Platform API is entitled; only the sandbox is unreachable.
            result.platform = True
            result.sandbox = False
        logger.info("Preflight Platform check failed (%s): %s", status, detail)

    return result


def preflight_banner_payload(result: PreflightResult) -> Dict[str, Any]:
    """Banner-ready summary for the deploy screen (WBS 1.6).

    When AEP is entitled -> a quiet "connected" state; otherwise the warning banner
    "AEP not connected - cloud steps simulated" with the plain-language reason +
    next action from the WBS 1.3 error mapping.
    """
    if result.aep_ready:
        return {
            "connected": True,
            "severity": "success",
            "title": "AEP connected",
            "message": "Adobe Experience Platform is connected - cloud steps run for real.",
            "next_action": "",
            "sandbox_name": result.sandbox_name,
        }

    from core.platform.launch.error_messages import humanize_adobe_error

    check = result.checks.get("platform")
    status = check.status_code if check else None
    detail = check.detail if check else ""
    friendly = humanize_adobe_error(
        status, detail, context="connecting to Adobe Experience Platform"
    )
    return {
        "connected": False,
        "severity": "warning",
        "title": "AEP not connected - cloud steps simulated",
        "message": friendly.message,
        "next_action": friendly.next_action,
        "sandbox_name": result.sandbox_name,
    }
