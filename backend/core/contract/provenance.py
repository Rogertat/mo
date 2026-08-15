"""Contract provenance primitives for evidence-driven Auto Heal."""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit


CONTRACT_SCHEMA_VERSION = 1
DERIVATION_POLICY_VERSION = "launch-contract-v1"
CONTRACT_SOURCES = frozenset(
    {
        "site_observed",
        "define_goals",
        "approved_injected",
        "blueprint_structural",
        "legacy_unverified",
    }
)
_SENSITIVE_KEY_RE = re.compile(
    r"password|passwd|secret|token|authorization|cookie|email|phone|ssn|"
    r"credit.?card|account.?number",
    re.IGNORECASE,
)


def sanitize_capture_value(
    value: Any,
    *,
    max_depth: int = 8,
    max_items: int = 100,
    max_string_length: int = 4000,
    _depth: int = 0,
    _seen: Optional[set[int]] = None,
) -> Any:
    """Return a bounded JSON-safe evidence value with obvious secrets/PII removed."""
    if _depth > max_depth:
        return "[TRUNCATED_DEPTH]"
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        if len(value) > max_string_length:
            return f"{value[:max_string_length]}[TRUNCATED]"
        return value
    seen = _seen if _seen is not None else set()
    identity = id(value)
    if identity in seen:
        return "[CIRCULAR]"
    if isinstance(value, Mapping):
        seen.add(identity)
        result = {}
        for key, item in list(value.items())[:max_items]:
            field = str(key)
            result[field] = (
                "[REDACTED]"
                if _SENSITIVE_KEY_RE.search(field)
                else sanitize_capture_value(
                    item,
                    max_depth=max_depth,
                    max_items=max_items,
                    max_string_length=max_string_length,
                    _depth=_depth + 1,
                    _seen=seen,
                )
            )
        seen.discard(identity)
        return result
    if isinstance(value, (list, tuple)):
        seen.add(identity)
        result = [
            sanitize_capture_value(
                item,
                max_depth=max_depth,
                max_items=max_items,
                max_string_length=max_string_length,
                _depth=_depth + 1,
                _seen=seen,
            )
            for item in value[:max_items]
        ]
        seen.discard(identity)
        return result
    return str(value)[:max_string_length]


def canonical_payload_json(payload: Mapping[str, Any]) -> str:
    """Return the stable JSON representation used for evidence hashing."""
    if not isinstance(payload, Mapping):
        raise TypeError("contract payload must be a mapping")
    return json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def payload_hash(payload: Mapping[str, Any]) -> str:
    """Hash a payload after canonicalization."""
    canonical = canonical_payload_json(payload).encode("utf-8")
    return f"sha256:{hashlib.sha256(canonical).hexdigest()}"


def verify_payload_hash(payload: Mapping[str, Any], expected_hash: str) -> bool:
    expected = str(expected_hash or "").strip().lower()
    return bool(expected) and payload_hash(payload).lower() == expected


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_route_scope(url: str) -> str:
    """Normalize a URL to the origin and route fields relevant to staleness."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    if not parsed.scheme or not parsed.netloc:
        return raw.rstrip("/").lower() or "/"
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"


def legacy_provenance() -> Dict[str, Any]:
    """Compatibility marker for contracts created before provenance existed."""
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "contract_source": "legacy_unverified",
        "derivation_policy_version": DERIVATION_POLICY_VERSION,
        "publish_authorized": False,
        "warnings": ["missing_verifiable_provenance"],
    }


def build_define_goals_provenance(
    *,
    audit_id: Any = None,
    audit_session_id: str = "",
    scenario_id: str = "",
    row_key: str = "",
    source_url: str = "",
    interaction_filter_key: str = "",
    metric_name: str = "",
    metric_selection_key: str = "",
) -> Dict[str, Any]:
    """Provenance for contracts derived from saved / auto-selected Define Goals metrics."""
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "contract_source": "define_goals",
        "derivation_policy_version": DERIVATION_POLICY_VERSION,
        "publish_authorized": False,
        "audit_id": audit_id,
        "audit_session_id": str(audit_session_id or "").strip() or None,
        "scenario_id": str(scenario_id or "").strip() or None,
        "row_key": str(row_key or "").strip() or None,
        "source_url": str(source_url or "").strip() or None,
        "interaction_filter_key": str(interaction_filter_key or "").strip() or None,
        "metric_name": str(metric_name or "").strip() or None,
        "metric_selection_key": str(metric_selection_key or "").strip() or None,
        "captured_at": utc_now_iso(),
    }


def build_blueprint_structural_provenance(
    *,
    audit_id: Any = None,
    audit_session_id: str = "",
    scenario_id: str = "",
    row_key: str = "",
    source_url: str = "",
    interaction_filter_key: str = "",
) -> Dict[str, Any]:
    """Provenance for contracts invented from the tracking blueprint at heal time.

    Publish still requires Auto Heal confirmation (same gate as define_goals).
    """
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "contract_source": "blueprint_structural",
        "derivation_policy_version": DERIVATION_POLICY_VERSION,
        "publish_authorized": False,
        "audit_id": audit_id,
        "audit_session_id": str(audit_session_id or "").strip() or None,
        "scenario_id": str(scenario_id or "").strip() or None,
        "row_key": str(row_key or "").strip() or None,
        "source_url": str(source_url or "").strip() or None,
        "interaction_filter_key": str(interaction_filter_key or "").strip() or None,
        "captured_at": utc_now_iso(),
    }


def normalize_provenance(value: Any) -> Dict[str, Any]:
    """Read provenance without upgrading unverifiable legacy data."""
    if not isinstance(value, dict):
        return legacy_provenance()
    result = dict(value)
    source = str(result.get("contract_source") or "").strip()
    if source not in CONTRACT_SOURCES:
        return legacy_provenance()
    result.setdefault("schema_version", CONTRACT_SCHEMA_VERSION)
    result.setdefault("derivation_policy_version", DERIVATION_POLICY_VERSION)
    if source == "site_observed":
        required = (
            "audit_session_id",
            "audit_id",
            "scenario_id",
            "row_key",
            "discovery_id",
            "source_url",
            "interaction_filter_key",
            "captured_at",
            "data_layer_namespace",
            "capture_window",
            "payload_hash",
        )
        missing = [key for key in required if result.get(key) in (None, "", {})]
        window = result.get("capture_window")
        if isinstance(window, dict):
            for key in (
                "before_count",
                "after_count",
                "start_monotonic_ms",
                "end_monotonic_ms",
            ):
                if window.get(key) is None:
                    missing.append(f"capture_window.{key}")
        result["publish_authorized"] = not missing
        if missing:
            result["contract_source"] = "legacy_unverified"
            result["publish_authorized"] = False
            result["warnings"] = [f"missing_provenance:{key}" for key in missing]
    return result


def build_site_observed_provenance(
    *,
    payload: Mapping[str, Any],
    audit_session_id: str,
    scenario_id: str,
    source_url: str,
    interaction_filter_key: str,
    data_layer_namespace: str,
    capture_window: Mapping[str, Any],
    audit_id: Any = None,
    row_key: str = "",
    discovery_id: str = "",
    captured_at: str = "",
    candidate_evidence: Optional[list[Dict[str, Any]]] = None,
    selection: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build provenance only when the minimum interaction evidence is present."""
    provenance = {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "contract_source": "site_observed",
        "audit_session_id": str(audit_session_id or "").strip(),
        "audit_id": audit_id,
        "scenario_id": str(scenario_id or "").strip(),
        "row_key": str(row_key or "").strip(),
        "discovery_id": str(discovery_id or "").strip(),
        "source_url": str(source_url or "").strip(),
        "interaction_filter_key": str(interaction_filter_key or "").strip(),
        "captured_at": str(captured_at or "").strip() or utc_now_iso(),
        "data_layer_namespace": str(data_layer_namespace or "").strip(),
        "capture_window": dict(capture_window or {}),
        "payload_hash": payload_hash(payload),
        "derivation_policy_version": DERIVATION_POLICY_VERSION,
        "candidate_evidence": list(candidate_evidence or []),
        "selection": dict(selection or {}),
    }
    return normalize_provenance(provenance)


def evaluate_staleness(
    provenance: Any,
    *,
    audit_id: Any = None,
    source_url: Optional[str] = None,
    discovery_id: Optional[str] = None,
    selector: Optional[str] = None,
    data_layer_namespace: Optional[str] = None,
    schema_version: int = CONTRACT_SCHEMA_VERSION,
    derivation_policy_version: str = DERIVATION_POLICY_VERSION,
) -> Dict[str, Any]:
    """Return a deterministic stale-evidence decision and all mismatch reasons."""
    normalized = normalize_provenance(provenance)
    reasons = []
    if normalized.get("contract_source") != "site_observed":
        reasons.append("unverified_contract_source")
    if audit_id is not None and normalized.get("audit_id") != audit_id:
        reasons.append("audit_revision_changed")
    if source_url is not None and normalize_route_scope(
        str(normalized.get("source_url") or "")
    ) != normalize_route_scope(source_url):
        reasons.append("source_route_changed")
    if discovery_id is not None and str(normalized.get("discovery_id") or "") != str(
        discovery_id or ""
    ):
        reasons.append("discovery_identity_changed")
    if selector is not None:
        captured_selector = str(
            normalized.get("selector")
            or (normalized.get("selection") or {}).get("selector")
            or ""
        )
        if captured_selector != str(selector or ""):
            reasons.append("selector_identity_changed")
    if data_layer_namespace is not None and str(
        normalized.get("data_layer_namespace") or ""
    ) != str(data_layer_namespace or ""):
        reasons.append("data_layer_namespace_changed")
    if normalized.get("schema_version") != schema_version:
        reasons.append("contract_schema_changed")
    if normalized.get("derivation_policy_version") != derivation_policy_version:
        reasons.append("derivation_policy_changed")
    expected_hash = str(normalized.get("payload_hash") or "")
    if not expected_hash:
        reasons.append("payload_hash_missing")
    return {
        "stale": bool(reasons),
        "publish_authorized": not reasons,
        "reasons": reasons,
    }


def _selected_evidence_payload(provenance: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    evidence = provenance.get("candidate_evidence")
    if not isinstance(evidence, list):
        return None
    for candidate in evidence:
        if (
            isinstance(candidate, dict)
            and candidate.get("selected") is True
            and isinstance(candidate.get("payload"), dict)
        ):
            return dict(candidate["payload"])
    return None


def assess_contract_provenance(
    contract: Any,
    *,
    audit_id: Any = None,
    source_url: Optional[str] = None,
    discovery_id: Optional[str] = None,
    selector: Optional[str] = None,
    data_layer_namespace: Optional[str] = None,
    allow_legacy_exception: bool = False,
    define_goals_confirmed: bool = False,
) -> Dict[str, Any]:
    """Recompute contract trust; never trust a persisted publish_authorized flag."""
    payload = contract if isinstance(contract, dict) else {}
    provenance = normalize_provenance(
        payload.get("provenance") or payload.get("contract_provenance")
    )
    source = provenance.get("contract_source")
    reasons: List[str] = []

    if source == "site_observed":
        stale = evaluate_staleness(
            provenance,
            audit_id=audit_id,
            source_url=source_url,
            discovery_id=discovery_id,
            selector=selector,
            data_layer_namespace=data_layer_namespace,
        )
        reasons.extend(stale["reasons"])
        selected_payload = _selected_evidence_payload(provenance)
        if selected_payload is None:
            reasons.append("selected_evidence_missing")
        elif not verify_payload_hash(
            selected_payload,
            str(provenance.get("payload_hash") or ""),
        ):
            reasons.append("payload_hash_mismatch")
    elif source in {"define_goals", "approved_injected", "blueprint_structural"}:
        if not define_goals_confirmed:
            reasons.append("define_goals_confirmation_required")
    elif source == "legacy_unverified":
        if not (allow_legacy_exception or define_goals_confirmed):
            reasons.append("legacy_contract_publish_blocked")
    else:
        reasons.append("non_authoritative_contract_source")

    return {
        "contract_source": source,
        "publish_authorized": not reasons,
        "reasons": list(dict.fromkeys(reasons)),
        "provenance": provenance,
        "authorization_basis": (
            "site_observed_verified"
            if source == "site_observed" and not reasons
            else (
                "define_goals_confirmed"
                if define_goals_confirmed and not reasons
                else (
                    "legacy_feature_flag_exception"
                    if allow_legacy_exception and not reasons
                    else None
                )
            )
        ),
    }


def validate_heal_rows_for_publish(
    rows: Any,
    *,
    audit_id: Any = None,
    audit_session_id: str = "",
    allow_legacy_exception: bool = False,
    define_goals_confirmed: bool = False,
    define_goal_specs: Optional[List[Dict[str, Any]]] = None,
    platform: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Enrich legacy audit rows from retained evidence, then validate every contract.

    Order of contract resolution per row:
    1. Prefer ``site_observed`` enrichment from retained audit pushes.
    2. If still missing, stamp a ``define_goals`` contract from matched metric specs
       (auto-selected or saved Define Goals). Authorization still requires
       ``define_goals_confirmed`` (or legacy exception for legacy sources).
    3. If still missing, invent a ``blueprint_structural`` contract so Auto Heal can
       publish without saved Define Goals when the UI confirmed the selection.
    """
    from core.contract.goal_generator_from_observed import apply_site_observed_to_heal_row
    from core.heal.launch.core.contract_bridge import (
        ensure_expected_contract_on_heal_row,
        ensure_heal_row_inject_prerequisites,
        stamp_define_goals_contract_on_heal_row,
    )

    enriched_rows: List[Dict[str, Any]] = []
    decisions: List[Dict[str, Any]] = []
    for position, raw_row in enumerate(rows or []):
        if not isinstance(raw_row, dict):
            continue
        row = dict(raw_row)
        if audit_id is not None and not row.get("audit_id"):
            row["audit_id"] = audit_id
        if audit_session_id and not row.get("audit_session_id"):
            row["audit_session_id"] = audit_session_id
        contract = row.get("expected_contract")
        existing_provenance = normalize_provenance(
            (contract or {}).get("provenance")
            if isinstance(contract, dict)
            else row.get("contract_provenance")
        )
        if existing_provenance.get("contract_source") != "site_observed":
            row = apply_site_observed_to_heal_row(row)
            contract = row.get("expected_contract")

        if not isinstance(contract, dict) and define_goal_specs:
            row = stamp_define_goals_contract_on_heal_row(
                row,
                define_goal_specs,
                audit_id=audit_id,
                audit_session_id=audit_session_id,
            )
            contract = row.get("expected_contract")

        if not isinstance(contract, dict):
            row = ensure_expected_contract_on_heal_row(
                row,
                platform=platform,
            )
            contract = row.get("expected_contract")

        row = ensure_heal_row_inject_prerequisites(row)
        contract = row.get("expected_contract")

        element = row.get("element_metadata")
        element = element if isinstance(element, dict) else {}
        row_provenance = (
            (contract or {}).get("provenance")
            if isinstance(contract, dict)
            else row.get("contract_provenance")
        )
        namespace = None
        if isinstance(row_provenance, dict):
            namespace = row_provenance.get("data_layer_namespace")
        if isinstance(contract, dict):
            decision = assess_contract_provenance(
                contract,
                audit_id=audit_id,
                source_url=str(row.get("source_url") or "") or None,
                discovery_id=str(
                    row.get("discovery_id") or element.get("discovery_id") or ""
                )
                or None,
                selector=str(element.get("selector") or "") or None,
                data_layer_namespace=str(namespace or "") or None,
                allow_legacy_exception=allow_legacy_exception,
                define_goals_confirmed=define_goals_confirmed,
            )
        else:
            decision = {
                "contract_source": None,
                "publish_authorized": False,
                "reasons": ["expected_contract_missing"],
                "provenance": legacy_provenance(),
            }
        decision["row_index"] = position
        decision["row_key"] = str(row.get("row_key") or row.get("storage_key") or "")
        decision["scenario_id"] = str(row.get("scenario_id") or "")
        decisions.append(decision)
        enriched_rows.append(row)

    blockers = [decision for decision in decisions if not decision["publish_authorized"]]
    return enriched_rows, {
        "publish_authorized": bool(decisions) and not blockers,
        "decisions": decisions,
        "blockers": blockers,
    }


__all__ = [
    "CONTRACT_SCHEMA_VERSION",
    "CONTRACT_SOURCES",
    "DERIVATION_POLICY_VERSION",
    "build_blueprint_structural_provenance",
    "build_define_goals_provenance",
    "build_site_observed_provenance",
    "canonical_payload_json",
    "evaluate_staleness",
    "legacy_provenance",
    "normalize_provenance",
    "normalize_route_scope",
    "payload_hash",
    "sanitize_capture_value",
    "assess_contract_provenance",
    "validate_heal_rows_for_publish",
    "verify_payload_hash",
]
