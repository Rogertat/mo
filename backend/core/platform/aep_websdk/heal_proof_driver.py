"""AEP proof wrapper for the heal loop (Step 2.5).

Delegates to ``run_aep_heal_proof_for_config`` / ``verify_aep_heal`` without
rewriting those modules. Existing ``proof_driver.py`` remains the Step 1
re-export of low-level beacon drivers.
"""

from __future__ import annotations

from typing import Any


class AepProofDriver:
    """IProofDriver concrete for AEP Web SDK."""

    async def verify(self, url: str, expected_contract: Any) -> dict:
        """Verify AEP heal tracking.

        ``expected_contract`` may be:
          - completion_details dict (production route shape) → ``run_aep_heal_proof_for_config``
          - dict with ``heal_plan`` / ``proof_driver`` / rows → ``verify_aep_heal``
        """
        if not isinstance(expected_contract, dict):
            return {
                "status": "unverifiable",
                "reason": "expected_contract must be a completion or proof config dict",
                "url": url,
            }

        if expected_contract.get("heal_plan") is not None or expected_contract.get("flow") == "aep_websdk_heal":
            from core.heal.aep.proof_service import run_aep_heal_proof_for_config

            completion = dict(expected_contract)
            if url and not completion.get("heal_url"):
                completion["heal_url"] = url
            page_factory = completion.pop("page_factory", None)
            if page_factory is None:
                from core.heal.aep.proof_service import real_audit_page_factory

                page_factory = real_audit_page_factory
            return await run_aep_heal_proof_for_config(completion, page_factory=page_factory)

        page = expected_contract.get("page")
        if page is None:
            return {
                "status": "unverifiable",
                "reason": "page required for low-level verify_aep_heal; pass completion_details for production proof",
                "url": url,
            }

        from core.heal.aep.proof_driver import verify_aep_heal

        return await verify_aep_heal(
            page,
            expected_contract.get("heal_plan") or expected_contract,
            url=url,
            correlation_id=str(expected_contract.get("correlation_id") or ""),
            max_attempts=expected_contract.get("max_attempts"),
            retry_delay_s=expected_contract.get("retry_delay_s"),
        )
