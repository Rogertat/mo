"""GA4 / g/collect form lifecycle event matching for GTM form audits."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from core.platform.gtm.ga4_collect_utils import normalize_ga4_event_name


LABEL_FORM_START = "form start"

# Internal phase keys used by the audit engine and prescriptive enrichment.
GTM_FORM_PHASE_LOAD = "form_load"
GTM_FORM_PHASE_START = "form_start"
GTM_FORM_PHASE_VALIDATION = "form_validation_error"
GTM_FORM_PHASE_COMPLETE = "form_complete"

GTM_FORM_PHASES = (
    GTM_FORM_PHASE_LOAD,
    GTM_FORM_PHASE_START,
    GTM_FORM_PHASE_VALIDATION,
    GTM_FORM_PHASE_COMPLETE,
)

# Canonical GA4 ``en`` values (camelCase) shown in DevTools for Xerabank-style setups.
GTM_FORM_PHASE_CANONICAL_EVENT: Dict[str, str] = {
    GTM_FORM_PHASE_LOAD: "formLoad",
    GTM_FORM_PHASE_START: "formStart",
    GTM_FORM_PHASE_VALIDATION: "formValidationError",
    GTM_FORM_PHASE_COMPLETE: "formComplete",
}

GTM_FORM_SCENARIO_IDS: Dict[str, str] = {
    GTM_FORM_PHASE_LOAD: "gtm_form_load",
    GTM_FORM_PHASE_START: "gtm_form_start",
    GTM_FORM_PHASE_VALIDATION: "gtm_form_validation_error",
    GTM_FORM_PHASE_COMPLETE: "gtm_form_complete",
}

# Normalized aliases accepted per lifecycle phase.
_GTM_FORM_PHASE_ALIASES: Dict[str, frozenset[str]] = {
    GTM_FORM_PHASE_LOAD: frozenset(
        {
            "formload",
            "form_load",
            "form load",
        }
    ),
    GTM_FORM_PHASE_START: frozenset(
        {
            "formstart",
            "form_start",
            LABEL_FORM_START,
            "formbegin",
            "form_begin",
            "form begin",
            "forminteract",
            "form_interact",
            "form interact",
        }
    ),
    GTM_FORM_PHASE_VALIDATION: frozenset(
        {
            "formvalidationerror",
            "form_validation_error",
            "form validation error",
            "formerror",
            "form_error",
            "form error",
            "formfielderror",
            "form_field_error",
            # Adobe Launch / auditor phase names
            "fielderror",
            "field_error",
            "field error",
            "validationerror",
            "validation_error",
            "validation error",
        }
    ),
    GTM_FORM_PHASE_COMPLETE: frozenset(
        {
            "formcomplete",
            "form_complete",
            "form complete",
            "formsubmitted",
            "form_submitted",
            "form submitted",
            "formsubmit",
            "form_submit",
            "form submit",
        }
    ),
}


def _compact_event_name(raw: str) -> str:
    try:
        return re.sub(r"[\s_-]+", "", (raw or "").strip().lower())
    except Exception:
        return (raw or "").strip().lower()


def event_matches_gtm_form_phase(event_name: str, phase: str) -> bool:
    """Return True when a GA4 ``en`` value belongs to the given form lifecycle phase."""
    phase_key = str(phase or "").strip().lower()
    aliases = _GTM_FORM_PHASE_ALIASES.get(phase_key)
    if not aliases:
        return False

    raw = (event_name or "").strip()
    if not raw:
        return False

    norm = normalize_ga4_event_name(raw)
    compact = _compact_event_name(raw)

    if norm in aliases or compact in {_compact_event_name(a) for a in aliases}:
        return True

    if phase_key == GTM_FORM_PHASE_START:
        return "formstart" in compact and len(compact) <= 48

    return False


def event_matches_gtm_form_phase_with_params(
    event: Dict[str, Any],
    phase: str,
) -> bool:
    """Match form lifecycle phase using ``en`` and common ``ep.*`` fallbacks."""
    event_name = str(event.get("eventName") or event.get("en") or "").strip()
    if event_matches_gtm_form_phase(event_name, phase):
        return True

    if phase != GTM_FORM_PHASE_START:
        return False

    params = event.get("parameters") if isinstance(event.get("parameters"), dict) else {}
    try:
        ev_action = str(params.get("ep.event_action") or "").lower()
        ev_name = str(params.get("ep.event_name") or "").lower()
        ev_cat = str(params.get("ep.event_category") or "").lower()
        fc_l = str(
            params.get("ep.formCategory") or params.get("ep.form_category") or ""
        ).strip().lower()
        fn = str(params.get("ep.formName") or params.get("ep.form_name") or "").strip()
        if (
            LABEL_FORM_START in ev_action
            or LABEL_FORM_START in ev_name
            or ("lead form" in ev_cat and "start" in ev_action)
            or (fc_l in ("start", "started", "begin") and bool(fn))
        ):
            return True
    except Exception:
        pass
    return False


def find_form_phase_events(
    hits: List[Dict[str, Any]],
    phase: str,
) -> List[Dict[str, Any]]:
    """Return GA4 hit dicts that match the requested form lifecycle phase."""
    matched: List[Dict[str, Any]] = []
    for hit in hits or []:
        if isinstance(hit, dict) and event_matches_gtm_form_phase_with_params(hit, phase):
            matched.append(hit)
    return matched


def detect_form_phase_in_hits(hits: List[Dict[str, Any]], phase: str) -> bool:
    return bool(find_form_phase_events(hits, phase))


def first_form_phase_event_name(
    hits: List[Dict[str, Any]],
    phase: str,
) -> str:
    for hit in find_form_phase_events(hits, phase):
        name = str(hit.get("eventName") or hit.get("en") or "").strip()
        if name:
            return name
    return ""


def extract_ga4_form_label(event: Dict[str, Any]) -> str:
    """Prefer GA4 ep.formName / ep.event_label for naming the form."""
    try:
        params = event.get("parameters") or {}
        for key in ("ep.formName", "ep.form_name", "ep.event_label", "ep.event_name", "ep.form_id"):
            value = params.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    except Exception:
        pass
    return ""


def gtm_form_proof_event_names(pushes: List[Dict[str, Any]], phase: str) -> List[str]:
    """Observed GA4 event names that prove a form lifecycle phase fired."""
    names: List[str] = []
    for push in pushes or []:
        if not isinstance(push, dict):
            continue
        event_name = str(push.get("event") or "").strip()
        if event_name and event_matches_gtm_form_phase(event_name, phase):
            names.append(event_name)
    return names


def normalize_prescriptive_form_phase(phase: str) -> str:
    """Map UI / metadata phase strings to internal phase keys."""
    raw = str(phase or "").strip()
    compact = _compact_event_name(raw)
    mapping = {
        "formload": GTM_FORM_PHASE_LOAD,
        "formstart": GTM_FORM_PHASE_START,
        "formvalidationerror": GTM_FORM_PHASE_VALIDATION,
        "fielderror": GTM_FORM_PHASE_VALIDATION,
        "validationerror": GTM_FORM_PHASE_VALIDATION,
        "formerror": GTM_FORM_PHASE_VALIDATION,
        "formcomplete": GTM_FORM_PHASE_COMPLETE,
        "formsubmitted": GTM_FORM_PHASE_COMPLETE,
        "formsubmit": GTM_FORM_PHASE_COMPLETE,
    }
    if compact in mapping:
        return mapping[compact]
    if raw in GTM_FORM_PHASES:
        return raw
    return GTM_FORM_PHASE_START


def filter_form_phase_pushes(
    pushes: List[Dict[str, Any]],
    phase: str,
) -> List[Dict[str, Any]]:
    """Keep adobeDataLayer/dataLayer pushes that match a form lifecycle phase."""
    phase_key = normalize_prescriptive_form_phase(phase)
    matched: List[Dict[str, Any]] = []
    for push in pushes or []:
        if not isinstance(push, dict):
            continue
        event_name = str(push.get("event") or push.get("eventName") or "").strip()
        if event_name and event_matches_gtm_form_phase(event_name, phase_key):
            matched.append(dict(push))
    return matched
