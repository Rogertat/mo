"""Classify an Adobe Experience Platform Edge Network response as ACCEPTED / REJECTED / UNKNOWN.

This is the "delivery receipt" for a Web SDK beacon. Today the audit and the heal runtime-proof
decide PASS/FAIL purely from the OUTBOUND request body (was a ``web.webinteraction.linkClicks``
event sent?). That proves we *sent* tracking, not that Adobe *accepted* it — so a heal can be
scored PASS on a beacon the Edge rejected (bad datastream, consent block, malformed XDM). This
module reads the Edge server's reply and turns "we sent it" into "Adobe received and accepted it".

Response shape (verified live, read-only, 2026-07-01 on mlb.com + usbank.com): a fetch-based
``/ee/.../v{N}/interact`` returns HTTP 200 with a JSON body whose ``handle`` array carries an
``identity:result`` entry (plus ``locationHint:result`` / ``state:store``) when the event was
accepted and the visitor recognised; healthy sites carry no ``errors``. A rejection is an HTTP
>= 400 status or a non-empty ``errors`` array. A fire-and-forget ``navigator.sendBeacon``
``/collect`` returns 204 with no readable body -> UNKNOWN.

DESIGN RULE (non-degrading): an unreadable / absent reply is **UNKNOWN**, never REJECTED. Only a
reply we can positively read as a rejection is REJECTED. This guarantees the receipt-check can
only *catch* a real rejection or *confirm* success — it can never invent a new failure (which
would turn a genuinely-tracked interaction into a false alarm on the fire-and-forget path).

The module is pure (no browser, no I/O) so it is fully unit-testable; the Playwright seam that
feeds it ``status`` + ``body`` lives in ``services.aep_heal_proof_driver``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, List, Optional

# Verdict constants (kept as plain strings for easy logging / UI parity).
ACCEPTED = "ACCEPTED"
REJECTED = "REJECTED"
UNKNOWN = "UNKNOWN"


@dataclass
class EdgeVerdict:
    """Outcome of reading one Edge Network response.

    ``verdict``            — ACCEPTED / REJECTED / UNKNOWN (see module docstring).
    ``identity_confirmed`` — True iff the reply carried an ``identity:result`` handle (strongest
                             signal the visitor was recognised and stitched to a profile).
    ``status``             — HTTP status if known, else None.
    ``reason``             — short machine-ish string for evidence/logging.
    """

    verdict: str
    identity_confirmed: bool = False
    status: Optional[int] = None
    reason: str = ""

    @property
    def rejected(self) -> bool:
        return self.verdict == REJECTED

    @property
    def accepted(self) -> bool:
        return self.verdict == ACCEPTED


def _coerce_body(body: Any) -> Optional[dict]:
    """Best-effort parse of a response body (dict / JSON str / JSON bytes) into a dict, else None."""
    if body is None:
        return None
    if isinstance(body, dict):
        return body
    if isinstance(body, (bytes, bytearray)):
        try:
            body = body.decode("utf-8", errors="ignore")
        except Exception:
            return None
    if isinstance(body, str):
        if not body.strip():
            return None
        try:
            parsed = json.loads(body)
        except (ValueError, TypeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def identity_result_present(body: Any) -> bool:
    """True if the Edge reply's ``handle`` array contains an ``identity:result`` entry."""
    parsed = _coerce_body(body)
    if not parsed:
        return False
    handles = parsed.get("handle")
    if not isinstance(handles, list):
        return False
    for h in handles:
        if isinstance(h, dict) and "identity" in str(h.get("type") or "").lower():
            return True
    return False


def response_errors(body: Any) -> List[Any]:
    """The Edge reply's ``errors`` array (empty if none). ``warnings`` are NOT treated as errors."""
    parsed = _coerce_body(body)
    if not parsed:
        return []
    errors = parsed.get("errors")
    return list(errors) if isinstance(errors, list) and errors else []


def classify_edge_response(status: Optional[int], body: Any) -> EdgeVerdict:
    """Classify one Edge Network response into an :class:`EdgeVerdict`.

    Rules (in priority order):
      1. ``status >= 400``                      -> REJECTED (reason ``http_<status>``)
      2. non-empty ``errors`` array in body     -> REJECTED (reason ``edge_errors``)
      3. readable body, no errors               -> ACCEPTED (identity_confirmed from handle)
      4. everything else (no status, no body,
         2xx with empty body e.g. /collect 204) -> UNKNOWN  (never a failure)
    """
    status_int: Optional[int]
    try:
        status_int = int(status) if status is not None else None
    except (TypeError, ValueError):
        status_int = None

    if status_int is not None and status_int >= 400:
        return EdgeVerdict(REJECTED, identity_confirmed=False, status=status_int,
                           reason=f"http_{status_int}")

    parsed = _coerce_body(body)
    if parsed is not None:
        if response_errors(parsed):
            return EdgeVerdict(REJECTED, identity_confirmed=False, status=status_int,
                               reason="edge_errors")
        identity = identity_result_present(parsed)
        return EdgeVerdict(ACCEPTED, identity_confirmed=identity, status=status_int,
                           reason="identity_result" if identity else "accepted_no_identity")

    # No readable body: a >= 400 was already handled above, so this is a 2xx/None with no receipt
    # to read (typically a sendBeacon /collect 204). Uncertain -> UNKNOWN, never a failure.
    return EdgeVerdict(UNKNOWN, identity_confirmed=False, status=status_int, reason="no_body")


def summarize_edge_responses(responses: List[dict]) -> dict:
    """Fold a list of ``{"status","body"}`` captures into an attempt-level receipt summary.

    Returns a dict of booleans the runtime-proof attaches as evidence:
      ``seen``               — at least one AEP Edge response was captured
      ``any_rejected``       — at least one response read as REJECTED
      ``any_accepted``       — at least one response read as ACCEPTED
      ``identity_confirmed`` — at least one ACCEPTED response carried an identity result
    """
    seen = any_rejected = any_accepted = identity = False
    for r in responses or []:
        if not isinstance(r, dict):
            continue
        seen = True
        verdict = classify_edge_response(r.get("status"), r.get("body"))
        if verdict.rejected:
            any_rejected = True
        elif verdict.accepted:
            any_accepted = True
            if verdict.identity_confirmed:
                identity = True
    return {
        "seen": seen,
        "any_rejected": any_rejected,
        "any_accepted": any_accepted,
        "identity_confirmed": identity,
    }
