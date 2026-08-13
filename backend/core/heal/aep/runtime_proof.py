"""AEP Web SDK heal runtime-proof — closed-loop verification for healed interactions.

This is the AEP counterpart to ``services.runtime_proof_runner`` (the generic Launch/GTM
proof from the Dynamic Fix Guide). It proves that, after a heal deploys an alloy
``sendEvent`` rule, the Web SDK event **actually fires on the live page** — not that the
SDK merely works.

Why AEP needs its own proof module: the Adobe Analytics proof matches a correlation value
carried in an AppMeasurement ``eVar``. The Web SDK has no eVars. The heal correlation id is
instead carried in a **tenant-namespaced XDM field** (``xdm._{tenant}.healCorrelationId`` —
see Adobe's XDM tenant-namespace docs) and is matched inside the captured Edge Network
``/ee/.../v2/interact`` request body.

VERIFY-SPEC (parity with Dynamic Fix Guide §VERIFY-SPEC / runtime_proof_runner):

  * **Network signal mandatory.** Matched Edge ``/interact`` event attempts gate PASS.
  * **Correlation id optional.** ``healCorrelationId`` is recorded as evidence but does
    not block PASS when the expected event fired on the network.
  * **Retries.** Up to ``max_attempts`` (default 3) attempts per row, ``retry_delay_s``
    (default 1.5s) apart; tolerates Edge beacon jitter.
  * **PASS**  = ``>= pass_threshold`` (default 2) attempts matched the expected event.
  * **LOW_CONFIDENCE** = the event matched at least once but below ``pass_threshold``.
  * **FAIL** = the expected event never fired.
  * **Negative control.** An interaction the heal did NOT touch must not start firing as a
    side effect.

The runner is transport-agnostic: an async ``driver`` callable performs the real DOM
interaction + Edge beacon capture and returns the captured beacons. Tests inject a scripted
fake driver (no Playwright); production injects a Playwright driver built on
``aep_websdk_audit_engine``. The module itself is pure logic and imports no browser.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

logger = logging.getLogger(__name__)

# Per-row proof status (string values match services.runtime_proof_runner for UI parity).
PASS = "PASS"
LOW_CONFIDENCE = "LOW_CONFIDENCE"
FAIL = "FAIL"

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_RETRY_DELAY_S = 1.5
PASS_THRESHOLD = 2

# The Web SDK has no eVar; the heal correlation id rides in xdm._{tenant}.healCorrelationId.
CORRELATION_FIELD = "healCorrelationId"

# Driver contract (async): invoked once per attempt with the row plus
# ``_correlation_id`` / ``_attempt`` / ``url``. ``run`` reads ``beacons`` (a list of
# ``{"url": ..., "post_data": ...}``); ``run_negative_control`` reads ``fired_filters``
# (a list of interaction_filter_key strings observed firing during a control pass).
ProofDriver = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


# --------------------------------------------------------------------------- #
# Pure helpers (independently unit-testable)
# --------------------------------------------------------------------------- #
def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()


def event_type_of(xdm: Dict[str, Any]) -> str:
    """Normalized (lowercased) XDM ``eventType``."""
    if not isinstance(xdm, dict):
        return ""
    return _normalize(xdm.get("eventType"))


def extract_correlation_id(
    xdm: Dict[str, Any], *, field_name: str = CORRELATION_FIELD
) -> Optional[str]:
    """Pull the heal correlation id out of an XDM event, or ``None``.

    Scans every tenant-namespace object (a top-level key beginning with ``_``, e.g.
    ``_xerago``) for ``field_name``, then falls back to a top-level field (for custom
    eventType implementations that place it at the root).
    """
    if not isinstance(xdm, dict):
        return None
    for key, value in xdm.items():
        if isinstance(key, str) and key.startswith("_") and isinstance(value, dict):
            found = value.get(field_name)
            if found:
                return str(found)
    top = xdm.get(field_name)
    return str(top) if top else None


def _xdm_events_from_post(post_data: Any) -> List[Dict[str, Any]]:
    """Raw ``xdm`` dicts from an Edge POST body (handles the ``events[]`` array and a
    top-level ``xdm``). Unlike ``aep_xdm_utils.parse_aep_post_data`` this keeps the RAW xdm
    so tenant-namespaced correlation fields survive."""
    if not post_data:
        return []
    try:
        payload = json.loads(post_data) if isinstance(post_data, (str, bytes, bytearray)) else post_data
    except (json.JSONDecodeError, TypeError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    out: List[Dict[str, Any]] = []
    events = payload.get("events")
    if isinstance(events, list):
        for ev in events:
            if isinstance(ev, dict) and isinstance(ev.get("xdm"), dict):
                out.append(ev["xdm"])
    if isinstance(payload.get("xdm"), dict):
        out.append(payload["xdm"])
    return out


def iter_xdm_events(beacon: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Raw XDM event dicts from a captured Edge beacon; ``[]`` for non-AEP urls."""
    if not isinstance(beacon, dict):
        return []
    url = beacon.get("url") or beacon.get("request_url") or beacon.get("requestUrl") or ""
    if not is_aep_tracking_url(url):
        return []
    post = beacon.get("post_data") or beacon.get("postData") or beacon.get("body") or ""
    return _xdm_events_from_post(post)


def _beacons_from_capture(captured: Any) -> List[Dict[str, Any]]:
    if isinstance(captured, dict):
        beacons = captured.get("beacons")
        return [b for b in beacons if isinstance(b, dict)] if isinstance(beacons, list) else []
    if isinstance(captured, list):
        return [b for b in captured if isinstance(b, dict)]
    return []


def xdm_matches_event(xdm: Dict[str, Any], expected_event_type: str) -> bool:
    """Does this XDM event satisfy the expected ``eventType``?

    Primary match is exact (case-insensitive) eventType. Because the heal models several
    non-standard interactions (scroll, form, hover) as ``web.webInteraction`` events with
    custom extensible-enum eventType strings, a webInteraction expectation also accepts any
    event that carries ``web.webInteraction`` and whose eventType is empty or itself in the
    ``web.webinteraction.*`` family — but never a pageView or commerce event.
    """
    expected = _normalize(expected_event_type)
    if not expected:
        return False
    actual = event_type_of(xdm)
    if actual and actual == expected:
        return True
    if expected.startswith("web.webinteraction"):
        web = (xdm.get("web") if isinstance(xdm, dict) else None) or {}
        if isinstance(web, dict) and isinstance(web.get("webInteraction"), dict):
            if not actual or actual.startswith("web.webinteraction"):
                return True
    return False


def _classify(passed_attempts: int, correlation_seen: bool, *, pass_threshold: int) -> str:
    """Network-signal-only: matched /interact event attempts gate PASS.

    ``correlation_seen`` (healCorrelationId) remains diagnostic / optional and does
    not block verification when the Edge network event fired.
    """
    del correlation_seen
    if passed_attempts >= pass_threshold:
        return PASS
    if passed_attempts >= 1:
        return LOW_CONFIDENCE
    return FAIL


# --------------------------------------------------------------------------- #
# Result data structures (parity with services.runtime_proof_runner)
# --------------------------------------------------------------------------- #
@dataclass
class AepProofAttempt:
    attempt_index: int
    beacon_count: int = 0
    event_count: int = 0
    matched_event: bool = False
    has_correlation_id: bool = False
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    # Fix 1 — Edge Network 'delivery receipt' (from core.aep_edge_response.summarize_edge_responses).
    # Recorded as evidence always; only factored into PASS/FAIL when edge_validation is on.
    edge_receipt_seen: bool = False
    edge_accepted: bool = False
    edge_rejected: bool = False
    identity_confirmed: bool = False


@dataclass
class AepRowProofResult:
    row_key: str
    interaction_filter_key: Optional[str]
    scenario_id: Optional[str]
    expected_event_type: str
    status: str
    passed_attempts: int = 0
    attempts: List[AepProofAttempt] = field(default_factory=list)
    regression_detected: bool = False
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AepProofReport:
    correlation_id: str
    url: str
    rows: List[AepRowProofResult] = field(default_factory=list)
    datastream_id: Optional[str] = None

    @property
    def all_pass(self) -> bool:
        return bool(self.rows) and all(r.status == PASS for r in self.rows)

    def summary(self) -> Dict[str, int]:
        out = {PASS: 0, LOW_CONFIDENCE: 0, FAIL: 0}
        for r in self.rows:
            out[r.status] = out.get(r.status, 0) + 1
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "correlation_id": self.correlation_id,
            "url": self.url,
            "datastream_id": self.datastream_id,
            "summary": self.summary(),
            "all_pass": self.all_pass,
            "rows": [asdict(r) for r in self.rows],
        }


@dataclass
class AepNegativeControlReport:
    correlation_id: str
    url: str
    bleed_filters: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.bleed_filters

    def to_dict(self) -> Dict[str, Any]:
        return {
            "correlation_id": self.correlation_id,
            "url": self.url,
            "bleed_filters": list(self.bleed_filters),
            "ok": self.ok,
        }


# --------------------------------------------------------------------------- #
# The runner
# --------------------------------------------------------------------------- #
class AepHealRuntimeProof:
    """Re-fires healed AEP interactions on the live page and proves the Web SDK event now
    fires with the heal correlation id. Mirrors ``services.runtime_proof_runner`` semantics."""

    def __init__(
        self,
        audit_logger: Any = None,
        *,
        correlation_field: str = CORRELATION_FIELD,
        default_max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        default_retry_delay_s: float = DEFAULT_RETRY_DELAY_S,
        pass_threshold: int = PASS_THRESHOLD,
        edge_validation: bool = False,
    ) -> None:
        self.audit_logger = audit_logger
        self.correlation_field = correlation_field
        self.default_max_attempts = max(1, int(default_max_attempts))
        self.default_retry_delay_s = max(0.0, float(default_retry_delay_s))
        self.pass_threshold = max(1, int(pass_threshold))
        # Fix 1: when True, a would-be PASS whose only readable Edge receipts were rejections is
        # downgraded to LOW_CONFIDENCE. Default False keeps behaviour byte-identical (receipt is
        # still recorded as evidence). The pure module stays browser-free; the caller
        # (verify_aep_heal) sets this from env_defaults.env_aep_edge_validation_enabled().
        self.edge_validation = bool(edge_validation)

    async def run(
        self,
        rows: List[Dict[str, Any]],
        *,
        url: str,
        correlation_id: str,
        driver: ProofDriver,
        max_attempts: Optional[int] = None,
        retry_delay_s: Optional[float] = None,
    ) -> AepProofReport:
        if not correlation_id:
            raise ValueError("correlation_id is required for AEP heal runtime proof")
        max_attempts = self.default_max_attempts if max_attempts is None else max(1, int(max_attempts))
        retry_delay_s = (
            self.default_retry_delay_s if retry_delay_s is None else max(0.0, float(retry_delay_s))
        )

        results: List[AepRowProofResult] = []
        for row in rows or []:
            results.append(
                await self._prove_row(
                    row,
                    url=url,
                    correlation_id=correlation_id,
                    driver=driver,
                    max_attempts=max_attempts,
                    retry_delay_s=retry_delay_s,
                )
            )
        report = AepProofReport(correlation_id=correlation_id, url=url, rows=results)
        self._log("aep_heal_runtime_proof", report.to_dict())
        return report

    async def _prove_row(
        self, row, *, url, correlation_id, driver, max_attempts, retry_delay_s
    ) -> AepRowProofResult:
        expected = _normalize(row.get("expected_event_type") or row.get("event_type"))
        row_key = str(row.get("row_key") or row.get("scenario_id") or "")
        attempts: List[AepProofAttempt] = []
        passed = 0
        correlation_seen = False
        for i in range(max_attempts):
            attempt = await self._one_attempt(
                i, row, url=url, correlation_id=correlation_id, driver=driver, expected=expected
            )
            attempts.append(attempt)
            if attempt.matched_event:
                passed += 1
            if attempt.has_correlation_id:
                correlation_seen = True
            if passed >= self.pass_threshold:
                break  # network /interact matched enough times
            if retry_delay_s > 0 and i < max_attempts - 1:
                await asyncio.sleep(retry_delay_s)
        status = _classify(passed, correlation_seen, pass_threshold=self.pass_threshold)
        note = ""
        # Fix 1 — Edge 'delivery receipt'. Only downgrade a would-be PASS when the ONLY readable
        # receipts across all attempts were rejections (HTTP >= 400 / errors) and we NEVER saw an
        # acceptance. An unreadable receipt (fire-and-forget /collect) leaves both flags False and
        # cannot downgrade — the 'unreadable != failure' rule, so this can never invent a failure.
        edge_rejected_any = any(a.edge_rejected for a in attempts)
        edge_accepted_any = any(a.edge_accepted for a in attempts)
        if (
            self.edge_validation
            and status == PASS
            and edge_rejected_any
            and not edge_accepted_any
        ):
            status = LOW_CONFIDENCE
            note = (
                "the Web SDK /interact event fired, but Adobe's Edge Network "
                "rejected the beacon (HTTP error or errors in the response) — the tracking pipe is "
                "not accepting the event; manual re-audit recommended"
            )
        if note:
            pass
        elif status == LOW_CONFIDENCE:
            note = (
                "the healed Web SDK /interact event fired fewer times than the pass "
                "threshold — retry/re-audit recommended"
            )
        elif status == FAIL:
            note = "the healed Web SDK event did not fire on the page"
        return AepRowProofResult(
            row_key=row_key,
            interaction_filter_key=row.get("interaction_filter_key"),
            scenario_id=row.get("scenario_id"),
            expected_event_type=expected,
            status=status,
            passed_attempts=passed,
            attempts=attempts,
            note=note,
        )

    async def _one_attempt(
        self, index, row, *, url, correlation_id, driver, expected
    ) -> AepProofAttempt:
        payload = {**row, "_correlation_id": correlation_id, "_attempt": index, "url": url}
        try:
            captured = await driver(payload)
        except Exception as exc:  # a flaky attempt must not crash the whole proof
            logger.warning("AEP proof driver error on attempt %s: %s", index, exc)
            return AepProofAttempt(attempt_index=index)
        beacons = _beacons_from_capture(captured)
        xdm_events: List[Dict[str, Any]] = []
        for beacon in beacons:
            xdm_events.extend(iter_xdm_events(beacon))
        if expected:
            matched = [x for x in xdm_events if xdm_matches_event(x, expected)]
            has_corr = any(
                extract_correlation_id(x, field_name=self.correlation_field) == correlation_id
                for x in matched
            )
            matched_event = bool(matched)
        else:
            # Tier-2 fallback: count correlated AEP events when there is no eventType.
            matched = [
                x
                for x in xdm_events
                if extract_correlation_id(x, field_name=self.correlation_field) == correlation_id
            ]
            has_corr = bool(matched)
            max_allowed = max(1, int(row.get("max_allowed_beacons") or 1))
            matched_event = has_corr and len(matched) <= max_allowed
        evidence = [
            {
                "eventType": event_type_of(x),
                "correlation_id": extract_correlation_id(x, field_name=self.correlation_field),
            }
            for x in matched
        ]
        edge = captured.get("edge_summary") if isinstance(captured, dict) else None
        edge = edge if isinstance(edge, dict) else {}
        return AepProofAttempt(
            attempt_index=index,
            beacon_count=len(beacons),
            event_count=len(xdm_events),
            matched_event=bool(matched_event),
            has_correlation_id=has_corr,
            evidence=evidence,
            edge_receipt_seen=bool(edge.get("seen")),
            edge_accepted=bool(edge.get("any_accepted")),
            edge_rejected=bool(edge.get("any_rejected")),
            identity_confirmed=bool(edge.get("identity_confirmed")),
        )

    async def run_negative_control(
        self,
        rows: List[Dict[str, Any]],
        *,
        url: str,
        correlation_id: str,
        driver: ProofDriver,
    ) -> AepNegativeControlReport:
        healed = {
            str(r.get("interaction_filter_key"))
            for r in (rows or [])
            if r.get("interaction_filter_key")
        }
        bleed: set = set()
        for row in rows or []:
            payload = {**row, "_correlation_id": correlation_id, "_control": True, "url": url}
            try:
                captured = await driver(payload)
            except Exception as exc:
                logger.warning("AEP negative-control driver error: %s", exc)
                continue
            fired = captured.get("fired_filters") or [] if isinstance(captured, dict) else []
            for f in fired:
                f = str(f or "").strip()
                if f and f not in healed:
                    bleed.add(f)
        report = AepNegativeControlReport(
            correlation_id=correlation_id, url=url, bleed_filters=sorted(bleed)
        )
        self._log("aep_heal_negative_control", report.to_dict())
        return report

    def _log(self, step: str, payload: Dict[str, Any]) -> None:
        logger_obj = self.audit_logger
        if logger_obj is None:
            return
        try:
            if hasattr(logger_obj, "log_verification_step"):
                logger_obj.log_verification_step(step, payload)
            elif callable(logger_obj):
                logger_obj(step, payload)
        except Exception as exc:  # logging must never break a proof
            logger.debug("AEP proof logging failed: %s", exc)


# --------------------------------------------------------------------------- #
# Heal-plan → proof-rows bridge
# --------------------------------------------------------------------------- #
def proof_rows_from_heal_plan(heal_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Map a ``services.aep_heal_plan.build_aep_heal_plan`` result into runtime-proof rows.

    Tier-1 recipes verify by ``event_type`` presence. Tier-2 firing corrections
    (dedupe / throttle) fall back to a minimal count-based proof: no more than one
    correlated AEP beacon per attempt.
    """
    rows: List[Dict[str, Any]] = []
    for fix in (heal_plan or {}).get("fixes", []) or []:
        if not isinstance(fix, dict):
            continue
        event_type = fix.get("event_type")
        if not event_type:  # Tier-2 correct_firing has no event_type
            rows.append(
                {
                    "row_key": str(fix.get("scenario_id") or fix.get("recipe_id") or ""),
                    "scenario_id": fix.get("scenario_id"),
                    "recipe_id": fix.get("recipe_id"),
                    "interaction_filter_key": fix.get("recipe_id"),
                    "expected_event_type": "",
                    "max_allowed_beacons": 1,
                    "trigger": fix.get("trigger"),
                    "element_selector": fix.get("element_selector"),
                }
            )
            continue
        rows.append(
            {
                "row_key": str(fix.get("scenario_id") or fix.get("recipe_id") or ""),
                "scenario_id": fix.get("scenario_id"),
                "recipe_id": fix.get("recipe_id"),
                # Best-effort label; a registry lookup can resolve the true interaction_filter_key.
                "interaction_filter_key": fix.get("recipe_id"),
                "expected_event_type": event_type,
                "xdm_path": fix.get("xdm_path"),
                "trigger": fix.get("trigger"),
                "element_selector": fix.get("element_selector"),
            }
        )
    return rows
