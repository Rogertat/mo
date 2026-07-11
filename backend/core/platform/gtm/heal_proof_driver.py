"""GTM proof wrapper for the heal loop (Step 2.4)."""

from __future__ import annotations

from typing import Any


class GtmProofDriver:
    """IProofDriver placeholder for GTM heal verification until Step 3.2."""

    async def verify(self, url: str, expected_contract: Any) -> dict:
        _ = expected_contract
        return {
            "status": "not_implemented",
            "reason": "GTM proof in heal loop lands in Step 3.2",
            "url": url,
        }
