"""AEP heal preview fingerprint rollout controls (Release 3).

Stage A (default): missing ``preview_fingerprint`` is accepted for old clients,
but logged as a warning so operators can measure adoption.

Stage B: set ``AEP_HEAL_PREVIEW_REQUIRED=true`` so direct AEP apply rejects a
missing fingerprint. Approval replay (``deploy_request_id`` present) still
regenerates the plan server-side and does not require a frontend fingerprint.
"""

from __future__ import annotations

import os


def aep_heal_preview_required() -> bool:
    """True when Stage B enforcement is on (direct apply must send a fingerprint)."""
    raw = (os.environ.get("AEP_HEAL_PREVIEW_REQUIRED") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}
