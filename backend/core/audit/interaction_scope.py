"""Interaction scope runner — maps filter keys to engine gates for pre-audit gating."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set

from core.audit.interaction_filter_service import get_audit_interaction_filters
from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key

_POPUP_FAMILY_PROBE_KEYS = frozenset({"modal_interaction", "alert_popup"})

# Known engine gate ids (see Module 4 in filter_implementation.md)
GATE_INFRASTRUCTURE = "infrastructure_audit"
GATE_FORM_TRACKING = "form_tracking"
GATE_SCROLL_DEPTH = "scroll_depth"
GATE_INTERNAL_SEARCH = "internal_search"
GATE_CTA_TRACKING = "cta_tracking"
GATE_HOVER_PROBE = "hover_probe"
GATE_DROPDOWN_PROBE = "dropdown_probe"
GATE_LOCATION_PROBE = "location_probe"
GATE_CLICK_TO_TOP_PROBE = "click_to_top_probe"
GATE_IMAGE_CLICK_PROBE = "image_click_probe"
GATE_NAVIGATION_PROBE = "navigation_probe"
GATE_INPUT_PROBE = "input_probe"
GATE_SELECTION_PROBE = "selection_probe"
GATE_POPUP_OVERLAY_PROBE = "popup_overlay_probe"
GATE_HERO_MEDIA_PROBE = "hero_media_probe"
GATE_FEEDBACK_PROBE = "feedback_probe"
GATE_AUTH_PROBE = "auth_probe"
GATE_GESTURE_PROBE = "gesture_probe"

ALL_INTERACTION_GATES = {
    GATE_INFRASTRUCTURE,
    GATE_FORM_TRACKING,
    GATE_SCROLL_DEPTH,
    GATE_INTERNAL_SEARCH,
    GATE_CTA_TRACKING,
    GATE_HOVER_PROBE,
    GATE_DROPDOWN_PROBE,
    GATE_LOCATION_PROBE,
    GATE_CLICK_TO_TOP_PROBE,
    GATE_IMAGE_CLICK_PROBE,
    GATE_NAVIGATION_PROBE,
    GATE_INPUT_PROBE,
    GATE_SELECTION_PROBE,
    GATE_POPUP_OVERLAY_PROBE,
    GATE_HERO_MEDIA_PROBE,
    GATE_FEEDBACK_PROBE,
    GATE_AUTH_PROBE,
    GATE_GESTURE_PROBE,
}

_PROBE_ENGINE_GATES = {
    GATE_DROPDOWN_PROBE,
    GATE_LOCATION_PROBE,
    GATE_CLICK_TO_TOP_PROBE,
    GATE_HOVER_PROBE,
    GATE_IMAGE_CLICK_PROBE,
    GATE_NAVIGATION_PROBE,
    GATE_INPUT_PROBE,
    GATE_SELECTION_PROBE,
    GATE_POPUP_OVERLAY_PROBE,
    GATE_HERO_MEDIA_PROBE,
    GATE_FEEDBACK_PROBE,
    GATE_AUTH_PROBE,
    GATE_GESTURE_PROBE,
}


def hero_media_probe_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when hero/media subtype probes should run."""
    return gate_enabled(runner, GATE_HERO_MEDIA_PROBE, audit_logger)


def feedback_probe_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when feedback subtype probes should run."""
    return gate_enabled(runner, GATE_FEEDBACK_PROBE, audit_logger)


def auth_probe_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when authentication subtype probes should run."""
    return gate_enabled(runner, GATE_AUTH_PROBE, audit_logger)


def gesture_probe_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when gesture subtype probes should run."""
    return gate_enabled(runner, GATE_GESTURE_PROBE, audit_logger)


def _active_filter_keys(session=None):
    filters = get_audit_interaction_filters(session)
    return [item for item in filters.filter_keys if item.is_active]


def _scope_keys_for_gate(engine_gate: str, session=None) -> frozenset[str]:
    gate = str(engine_gate or "").strip()
    return frozenset(
        item.key
        for item in _active_filter_keys(session)
        if (item.engine_gate or "").strip() == gate
    )


def _heavy_cta_scope_keys(session=None) -> frozenset[str]:
    return frozenset(
        item.key
        for item in _active_filter_keys(session)
        if (item.execution_profile or "").strip() == "heavy"
    )


def _probe_scope_keys(session=None) -> frozenset[str]:
    return frozenset(
        item.key
        for item in _active_filter_keys(session)
        if (
            (item.engine_gate or "").strip() in _PROBE_ENGINE_GATES
            or (
                (item.execution_profile or "").strip() == "light"
                and (item.engine_gate or "").strip() == GATE_CTA_TRACKING
            )
        )
    )


def _filter_key_to_gate(session=None) -> Dict[str, str]:
    return {
        item.key: str(item.engine_gate or "").strip()
        for item in _active_filter_keys(session)
        if (item.engine_gate or "").strip()
    }


def scoped_cta_filter_keys(
    runner: Optional["InteractionScopeRunner"],
    session=None,
) -> Optional[List[str]]:
    """When scope restricts CTA keys, return them for inventory filtering."""
    if not runner or not runner.is_scoped:
        return None
    cta_keys = _scope_keys_for_gate(GATE_CTA_TRACKING, session)
    scoped = sorted(set(runner.interaction_scope or []) & set(cta_keys))
    return scoped or None


def scoped_hover_subtype_keys(
    runner: Optional["InteractionScopeRunner"],
) -> Optional[Set[str]]:
    _HOVER_SUBTYPES = {
        "hover_animation",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
    }
    if not runner or not runner.is_scoped:
        return None
    scoped = set(runner.interaction_scope or []) & _HOVER_SUBTYPES
    return scoped if scoped else None


def should_run_generic_hover(
    runner: Optional["InteractionScopeRunner"],
) -> bool:
    if not runner or not runner.is_scoped:
        return True
    return "hover" in set(runner.interaction_scope or [])


def scope_includes_key(
    runner: Optional["InteractionScopeRunner"],
    key: str,
) -> bool:
    """Return True when the scope includes a specific filter key (or scope is unrestricted)."""
    if not runner or not runner.is_scoped:
        return True
    target = str(key or "").strip()
    if not target:
        return False
    return target in set(runner.interaction_scope or [])


def scope_includes_any_key(
    runner: Optional["InteractionScopeRunner"],
    keys: Set[str] | frozenset,
) -> bool:
    """Return True when scope includes at least one of the given filter keys."""
    if not runner or not runner.is_scoped:
        return True
    scope_keys = set(runner.interaction_scope or [])
    return bool(scope_keys.intersection(keys))


def scope_keys_include_gate(
    interaction_scope: Optional[Sequence[str]],
    engine_gate: str,
    session=None,
) -> bool:
    """Return True when a scope list includes at least one active key for engine_gate."""
    if not interaction_scope:
        return False
    gate_keys = _scope_keys_for_gate(engine_gate, session)
    scope = {str(key or "").strip() for key in interaction_scope if str(key or "").strip()}
    if engine_gate == GATE_INFRASTRUCTURE and scope.intersection({"page_load"}):
        return True
    return bool(scope.intersection(gate_keys))


def scope_is_exclusively_infrastructure(
    interaction_scope: Optional[Sequence[str]],
    session=None,
) -> bool:
    """Return True when every scoped key is a page-load / infrastructure interaction."""
    if not interaction_scope:
        return False
    scope = [str(key or "").strip() for key in interaction_scope if str(key or "").strip()]
    if not scope:
        return False
    infra_keys = set(_scope_keys_for_gate(GATE_INFRASTRUCTURE, session))
    infra_keys.add("page_load")
    return all(key in infra_keys for key in scope)


def scope_includes_gate(
    runner: Optional["InteractionScopeRunner"],
    engine_gate: str,
    session=None,
) -> bool:
    return scope_includes_any_key(runner, _scope_keys_for_gate(engine_gate, session))


def validate_interaction_scope_keys(
    interaction_scope: Optional[List[str]],
    session=None,
) -> List[str]:
    """Return normalized scope keys; raise ValueError when unknown keys are present."""
    if not interaction_scope:
        return []
    filters = get_audit_interaction_filters(session)
    active = {item.key for item in filters.filter_keys if item.is_active}
    normalized: List[str] = []
    unknown: List[str] = []
    for raw in interaction_scope:
        key = normalize_legacy_click_filter_key(str(raw or "").strip())
        if not key:
            continue
        if key not in active:
            unknown.append(key)
        elif key not in normalized:
            normalized.append(key)
    if unknown:
        raise ValueError(
            f"Unknown or inactive interaction_scope keys: {', '.join(sorted(unknown))}"
        )
    return normalized


def validate_interaction_scope_for_audit_type(
    interaction_scope: List[str],
    audit_type: str,
    session=None,
) -> None:
    """Raise ValueError when scope keys are not supported on the target platform."""
    if not interaction_scope:
        return
    from core.audit.diagnosis_capabilities import get_diagnosis_capabilities

    caps = get_diagnosis_capabilities(audit_type, session=session)
    supported = set(caps.get("supported_interaction_keys") or [])
    unsupported = sorted(key for key in interaction_scope if key not in supported)
    if unsupported:
        platform = caps.get("audit_type") or audit_type
        raise ValueError(
            "interaction_scope keys not supported for "
            f"audit_type '{platform}': {', '.join(unsupported)}"
        )


def engine_gates_for_scope(
    interaction_scope: Optional[List[str]],
    session=None,
) -> Optional[Set[str]]:
    """Return engine gates to run, or None when all gates should run."""
    if interaction_scope is None:
        return None
    if len(interaction_scope) == 0:
        return set()

    key_to_gate = _filter_key_to_gate(session)
    gates: Set[str] = set()
    normalized_scope = {
        normalize_legacy_click_filter_key(key) or str(key or "").strip()
        for key in interaction_scope
    }
    for key in normalized_scope:
        gate = key_to_gate.get(key)
        if gate:
            gates.add(gate)
    if "popup" in normalized_scope:
        gates.add(GATE_POPUP_OVERLAY_PROBE)
    return gates


class InteractionScopeRunner:
    """Tracks which engine gates run or skip for an audit session."""

    def __init__(
        self,
        interaction_scope: Optional[List[str]] = None,
        session=None,
    ) -> None:
        self.interaction_scope = list(interaction_scope or [])
        self._session = session
        self._gates_to_run = engine_gates_for_scope(
            self.interaction_scope if self.interaction_scope else None,
            session=session,
        )
        self.ran_engines: List[str] = []
        self.skipped_engines: List[str] = []

    @property
    def is_scoped(self) -> bool:
        return self._gates_to_run is not None

    def should_run(self, engine_gate: str) -> bool:
        gate = str(engine_gate or "").strip()
        if not gate:
            return True
        if self._gates_to_run is None:
            return True
        return gate in self._gates_to_run

    def record_run(self, engine_gate: str) -> None:
        gate = str(engine_gate or "").strip()
        if gate and gate not in self.ran_engines:
            self.ran_engines.append(gate)

    def record_skip(self, engine_gate: str) -> None:
        gate = str(engine_gate or "").strip()
        if gate and gate not in self.skipped_engines:
            self.skipped_engines.append(gate)

    def to_metadata(self) -> dict:
        return {
            "interaction_scope": self.interaction_scope or None,
            "ran_engines": list(self.ran_engines),
            "skipped_engines": list(self.skipped_engines),
        }


def infrastructure_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    """Return True when page-load / infrastructure scenarios should run and be emitted."""
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_INFRASTRUCTURE, audit_logger)
    if scope_includes_gate(runner, GATE_INFRASTRUCTURE, session):
        runner.record_run(GATE_INFRASTRUCTURE)
        return True
    runner.record_skip(GATE_INFRASTRUCTURE)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping infrastructure audit (no '{GATE_INFRASTRUCTURE}' keys in interaction_scope)"
        )
    return False


def full_cta_tracking_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when the full CTA click engine should run (not phone/WhatsApp probes alone)."""
    heavy_keys = _heavy_cta_scope_keys()
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_CTA_TRACKING, audit_logger)
    if scope_includes_any_key(runner, heavy_keys):
        runner.record_run(GATE_CTA_TRACKING)
        return True
    runner.record_skip(GATE_CTA_TRACKING)
    if audit_logger is not None:
        audit_logger.info(
            "Skipping full CTA tracking engine "
            f"(none of {sorted(heavy_keys)} in interaction_scope)"
        )
    return False


def form_tracking_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_FORM_TRACKING, audit_logger)
    if scope_includes_gate(runner, GATE_FORM_TRACKING, session):
        runner.record_run(GATE_FORM_TRACKING)
        return True
    runner.record_skip(GATE_FORM_TRACKING)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping form tracking (no '{GATE_FORM_TRACKING}' keys in interaction_scope)"
        )
    return False


def scroll_depth_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_SCROLL_DEPTH, audit_logger)
    if scope_includes_gate(runner, GATE_SCROLL_DEPTH, session):
        runner.record_run(GATE_SCROLL_DEPTH)
        return True
    runner.record_skip(GATE_SCROLL_DEPTH)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping scroll depth (no '{GATE_SCROLL_DEPTH}' keys in interaction_scope)"
        )
    return False


def internal_search_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_INTERNAL_SEARCH, audit_logger)
    if scope_includes_gate(runner, GATE_INTERNAL_SEARCH, session):
        runner.record_run(GATE_INTERNAL_SEARCH)
        return True
    runner.record_skip(GATE_INTERNAL_SEARCH)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping internal search (no '{GATE_INTERNAL_SEARCH}' keys in interaction_scope)"
        )
    return False


def hover_probe_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when the hover probe gate is in scope."""
    return gate_enabled(runner, GATE_HOVER_PROBE, audit_logger)


def interaction_probes_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    """Return True when any targeted interaction probe should run."""
    probe_keys = _probe_scope_keys(session)
    key_to_gate = _filter_key_to_gate(session)
    if not runner or not runner.is_scoped:
        return True
    scope_keys = set(runner.interaction_scope or [])
    matched = scope_keys.intersection(probe_keys)
    if matched or "popup" in scope_keys:
        for probe_key in sorted(matched):
            gate = key_to_gate.get(probe_key)
            if gate:
                runner.record_run(gate)
        if "popup" in scope_keys:
            runner.record_run(GATE_POPUP_OVERLAY_PROBE)
        return True
    if audit_logger is not None:
        audit_logger.info(
            "Skipping interaction probes "
            f"(none of {sorted(probe_keys)} in interaction_scope)"
        )
    return False


def any_interaction_audit_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
    session=None,
) -> bool:
    """Return True when any interaction engine should run (no scope side effects)."""
    if not runner or not runner.is_scoped:
        return True
    if scope_includes_any_key(runner, _heavy_cta_scope_keys(session)):
        return True
    if scope_includes_gate(runner, GATE_FORM_TRACKING, session):
        return True
    if scope_includes_gate(runner, GATE_SCROLL_DEPTH, session):
        return True
    if scope_includes_gate(runner, GATE_INTERNAL_SEARCH, session):
        return True
    if scope_includes_any_key(runner, _probe_scope_keys(session)):
        return True
    return False


def gate_enabled(
    runner: Optional[InteractionScopeRunner],
    engine_gate: str,
    audit_logger=None,
) -> bool:
    """Return True when the engine gate should run for the current scope."""
    gate = str(engine_gate or "").strip()
    if not runner or not gate:
        return True
    if runner.should_run(gate):
        runner.record_run(gate)
        return True
    runner.record_skip(gate)
    if audit_logger is not None:
        audit_logger.info(f"Skipping engine gate '{gate}' (not in interaction_scope)")
    return False


CLICK_TRACKING_SCENARIO_IDS = frozenset(
    {
        "button_click_tracking",
        "aep_button_click_tracking",
        "aep_click_tracking_classified",
        "button_tracking_summary",
    }
)

CLICK_TRACKING_SCENARIO_PREFIXES = (
    "gtm_cta_",
    "aep_cta_",
)

SCROLL_TRACKING_SCENARIO_IDS = frozenset(
    {
        "scroll_depth_tracking",
        "aep_scroll_depth",
        "aep_scroll_depth_tracking",
    }
)

SCROLL_TRACKING_SCENARIO_PREFIXES: tuple[str, ...] = ()


def is_click_tracking_scenario_id(scenario_id: str) -> bool:
    """True for Adobe, GTM, and AEP click/CTA audit scenario rows."""
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return False
    if sid in CLICK_TRACKING_SCENARIO_IDS:
        return True
    return any(sid.startswith(prefix) for prefix in CLICK_TRACKING_SCENARIO_PREFIXES)


def is_scroll_tracking_scenario_id(scenario_id: str) -> bool:
    """True for Adobe, GTM, and AEP scroll-depth audit scenario rows."""
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return False
    if sid in SCROLL_TRACKING_SCENARIO_IDS:
        return True
    return any(sid.startswith(prefix) for prefix in SCROLL_TRACKING_SCENARIO_PREFIXES)


def should_emit_click_tracking_scenario(
    runner: Optional[InteractionScopeRunner],
) -> bool:
    """Return True when click/CTA summary scenarios should appear in audit output."""
    if not runner or not runner.is_scoped:
        return True
    return scope_includes_any_key(runner, _heavy_cta_scope_keys())


def should_emit_scroll_tracking_scenario(
    runner: Optional[InteractionScopeRunner],
    session=None,
) -> bool:
    """Return True when scroll depth scenarios should appear in audit output."""
    if not runner or not runner.is_scoped:
        return True
    return scope_includes_gate(runner, GATE_SCROLL_DEPTH, session)


GAP_CODE_INTERACTION_NOT_ON_PAGE = "interaction_not_on_page"
GAP_CODE_DISCOVERED_NOT_AUDITED = "discovered_not_audited"
SCOPED_MISSING_SCENARIO_ID_PREFIX = "scoped_interaction_not_found_"
LEGACY_AEP_MISSING_SCENARIO_ID_PREFIX = "aep_scoped_no_target_"


def _is_scoped_missing_interaction_scenario(scenario: Dict[str, Any]) -> bool:
    sid = str(scenario.get("scenario_id") or "").strip().lower()
    return sid.startswith(SCOPED_MISSING_SCENARIO_ID_PREFIX) or sid.startswith(
        LEGACY_AEP_MISSING_SCENARIO_ID_PREFIX
    )


def _covered_interaction_filter_keys_from_scenarios(
    scenarios: Sequence[Dict[str, Any]],
) -> set[str]:
    """Collect filter keys from scenario rows and element metadata signals."""
    covered: set[str] = set()
    for scenario in scenarios or []:
        if not isinstance(scenario, dict):
            continue
        fk = str(scenario.get("interaction_filter_key") or "").strip().lower()
        if fk:
            covered.add(fk)

        meta = scenario.get("element_metadata")
        if not isinstance(meta, dict):
            continue

        meta_key = str(meta.get("interaction_filter_key") or "").strip().lower()
        if meta_key:
            covered.add(meta_key)

        cls = str(meta.get("class") or "").lower()
        tag = str(meta.get("tag") or "").lower()
        link_kind = str(meta.get("link_kind") or "").strip().lower()
        interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
        placement = str(meta.get("placement_id") or "").strip().lower()

        if "team-card" in cls or placement == "card_listing" or str(meta.get("parent_container") or "").lower() == "card":
            covered.add("card_click")
        if link_kind == "text_link" or interaction_kind == "text_link":
            covered.add("text_link")
        if tag == "a" and placement in {"header_nav", "footer", "sidebar"}:
            covered.add("text_link")
        if link_kind == "image_click" or interaction_kind == "image_click":
            covered.add("image_click")
        if interaction_kind == "click_to_top" or link_kind == "click_to_top":
            covered.add("click_to_top")

    return covered


def _audited_interaction_filter_keys_from_scenarios(
    scenarios: Sequence[Dict[str, Any]],
) -> set[str]:
    """Keys with an explicit audit scenario row (used for scoped missing-interaction gaps).

    Metadata heuristics are intentionally excluded so a button_click row cannot suppress a
    separate card_click gap when card_click was in scope but never audited.

    Also includes ``probed_interaction_keys`` stamped by CTA summary rows when clicks ran
    but no per-subtype scenario was emitted (e.g. zero Adobe beacons → summary only).
    """
    covered: set[str] = set()
    for scenario in scenarios or []:
        if not isinstance(scenario, dict) or _is_scoped_missing_interaction_scenario(scenario):
            continue
        fk = str(scenario.get("interaction_filter_key") or "").strip().lower()
        if fk:
            covered.add(fk)
        probed = scenario.get("probed_interaction_keys")
        if isinstance(probed, (list, tuple, set)):
            for raw in probed:
                key = str(raw or "").strip().lower()
                if key and key != "cta":
                    covered.add(key)
    return covered


def _discovered_filter_keys_from_inventory(
    inventory: Optional[Sequence[Dict[str, Any]]],
) -> set[str]:
    """Collect interaction_filter_key values present in discovery inventory."""
    discovered: set[str] = set()
    for item in inventory or []:
        if not isinstance(item, dict):
            continue
        fk = str(item.get("interaction_filter_key") or "").strip().lower()
        if fk:
            discovered.add(fk)
            continue
        meta = item.get("element_metadata")
        if isinstance(meta, dict):
            kind = str(meta.get("interaction_kind") or "").strip().lower()
            if kind:
                discovered.add(kind)
    if discovered.intersection({"hover_dropdown", "dropdown"}):
        discovered.add("popup")
    return discovered


def emit_scoped_missing_interaction_rows(
    scenarios: Sequence[Dict[str, Any]],
    runner: Optional[InteractionScopeRunner],
    url: str,
    session=None,
    inventory: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Add INFO rows for scoped interaction types that produced no audit scenario on this page.

    Score-neutral (INFO). When discovery inventory shows the pattern was present but no
    audit scenario was emitted, the row is labeled discovered-not-audited rather than
    not-found-on-page.
    """
    if not runner or not runner.is_scoped:
        return []

    scope = [
        str(key or "").strip().lower()
        for key in (runner.interaction_scope or [])
        if str(key or "").strip()
    ]
    if not scope:
        return []

    covered = _audited_interaction_filter_keys_from_scenarios(scenarios)
    discovered = _discovered_filter_keys_from_inventory(inventory)

    from core.audit.interaction_filter_service import get_audit_interaction_filters

    filters = get_audit_interaction_filters(session)
    labels = {
        str(item.key or "").strip().lower(): str(item.label or item.key or "").strip()
        for item in filters.filter_keys
        if str(item.key or "").strip()
    }

    gaps: List[Dict[str, Any]] = []
    for key in scope:
        if key in covered:
            continue
        label = labels.get(key) or key.replace("_", " ").title()
        if key in discovered:
            gaps.append(
                {
                    "scenario_id": f"{SCOPED_MISSING_SCENARIO_ID_PREFIX}{key}",
                    "scenario_title": f"{label} — discovered but not audited",
                    "status": "INFO",
                    "interaction_filter_key": key,
                    "gap_code": GAP_CODE_DISCOVERED_NOT_AUDITED,
                    "category": "Interaction Tracking Audit",
                    "source_url": url,
                    "details": (
                        f"The audit discovered a '{label}' interaction pattern on this page "
                        "but could not complete the scroll probe for it, so tracking was not "
                        "verified in this run."
                    ),
                    "recommendation": (
                        "Re-run the audit or inspect scroll probe logs. This row is "
                        "informational and does not affect the score."
                    ),
                    "evidence": [
                        f"Interaction scope included '{key}' and discovery classified it on this page.",
                        "No audit scenario was emitted — the scroll probe did not complete for this subtype.",
                    ],
                }
            )
            continue
        gaps.append(
            {
                "scenario_id": f"{SCOPED_MISSING_SCENARIO_ID_PREFIX}{key}",
                "scenario_title": f"{label} — not found on page",
                "status": "INFO",
                "interaction_filter_key": key,
                "gap_code": GAP_CODE_INTERACTION_NOT_ON_PAGE,
                "category": "Interaction Tracking Audit",
                "source_url": url,
                "details": (
                    f"The audit looked for a '{label}' interaction on this page but found no "
                    "matching element to test, so tracking for it could not be verified here."
                ),
                "recommendation": (
                    "Verify this page actually contains the interaction, or audit a page that "
                    "does. This row is informational and does not affect the score."
                ),
                "evidence": [
                    f"Interaction scope included '{key}' but no audit scenario was emitted for this page.",
                    "The page exposed no control/behaviour the probe could exercise "
                    "(or discovery did not classify one).",
                ],
            }
        )
    return gaps


def emit_scoped_interaction_coverage_gaps(
    scenarios: Sequence[Dict[str, Any]],
    runner: Optional[InteractionScopeRunner],
    inventory: Optional[Sequence[Dict[str, Any]]],
    url: str,
    session=None,
) -> List[Dict[str, Any]]:
    """Backward-compatible alias for emit_scoped_missing_interaction_rows."""
    return emit_scoped_missing_interaction_rows(
        scenarios,
        runner,
        url,
        session=session,
        inventory=inventory,
    )


def filter_out_of_scope_interaction_scenarios(
    scenarios: Sequence[Dict[str, Any]],
    runner: Optional[InteractionScopeRunner],
    session=None,
    *,
    always_keep_scenario_ids: frozenset[str] | None = None,
) -> List[Dict[str, Any]]:
    """Drop scenario rows whose interaction_filter_key is not in the current scope."""
    if not runner or not runner.is_scoped:
        return list(scenarios)

    from core.audit.interaction_filter_service import get_audit_interaction_filters

    allowed = set(runner.interaction_scope or [])
    if "popup" in allowed:
        allowed.update(_POPUP_FAMILY_PROBE_KEYS)
    keep_ids = always_keep_scenario_ids or frozenset()
    filters = get_audit_interaction_filters(session)
    filtered: List[Dict[str, Any]] = []
    for scenario in scenarios:
        sid = str(scenario.get("scenario_id") or "").strip().lower()
        if sid and sid in keep_ids:
            filtered.append(scenario)
            continue
        key = str(scenario.get("interaction_filter_key") or "").strip()
        if not key:
            element_metadata = scenario.get("element_metadata")
            if not isinstance(element_metadata, dict):
                element_metadata = {}
            resolved = filters.resolve_filter_key(
                scenario_id=str(scenario.get("scenario_id") or ""),
                element_metadata=element_metadata,
            )
            if resolved:
                key = resolved
                scenario["interaction_filter_key"] = resolved
        if not key:
            continue
        if key in allowed:
            filtered.append(scenario)
    return filtered
