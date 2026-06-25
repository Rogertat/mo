"""Interaction scope runner — maps filter keys to engine gates for pre-audit gating."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Set

from services.audit_interaction_filter_service import get_audit_interaction_filters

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
}

# Filter keys that trigger the full-page CTA click engine (execution_profile=heavy).
# Kept as a thin alias for tests; runtime uses _heavy_cta_scope_keys() from DB.
FULL_CTA_TRACKING_KEYS = frozenset(
    {"cta", "text_link", "hero_banner", "popup", "logo_home"}
)

# Filter keys handled by interaction_probes (execution_profile=light probe gates).
# Kept as a thin alias for tests; runtime uses _probe_scope_keys() from DB.
INTERACTION_PROBE_KEYS = frozenset(
    {"click_phone", "click_whatsapp", "dropdown", "location", "click_to_top", "hover"}
)

KEY_PAGE_LOAD = "page_load"
KEY_FORM = "form"
KEY_SCROLL = "scroll"
KEY_SEARCH = "search"

_PROBE_ENGINE_GATES = {
    GATE_DROPDOWN_PROBE,
    GATE_LOCATION_PROBE,
    GATE_CLICK_TO_TOP_PROBE,
    GATE_HOVER_PROBE,
}


def _heavy_cta_scope_keys(session=None) -> frozenset[str]:
    filters = get_audit_interaction_filters(session)
    heavy = frozenset(
        item.key
        for item in filters.filter_keys
        if item.is_active and (item.execution_profile or "").strip() == "heavy"
    )
    return heavy or FULL_CTA_TRACKING_KEYS


def _probe_scope_keys(session=None) -> frozenset[str]:
    filters = get_audit_interaction_filters(session)
    probe_keys = frozenset(
        item.key
        for item in filters.filter_keys
        if item.is_active
        and (
            (item.engine_gate or "").strip() in _PROBE_ENGINE_GATES
            or (
                (item.execution_profile or "").strip() == "light"
                and (item.engine_gate or "").strip() == GATE_CTA_TRACKING
            )
        )
    )
    return probe_keys or INTERACTION_PROBE_KEYS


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
        key = str(raw or "").strip()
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


def engine_gates_for_scope(
    interaction_scope: Optional[List[str]],
    session=None,
) -> Optional[Set[str]]:
    """Return engine gates to run, or None when all gates should run."""
    if interaction_scope is None:
        return None
    if len(interaction_scope) == 0:
        return set()

    filters = get_audit_interaction_filters(session)
    key_to_gate = {
        item.key: str(item.engine_gate or "").strip()
        for item in filters.filter_keys
        if item.is_active
    }
    gates: Set[str] = set()
    for key in interaction_scope:
        gate = key_to_gate.get(key)
        if gate:
            gates.add(gate)
    return gates


class InteractionScopeRunner:
    """Tracks which engine gates run or skip for an audit session."""

    def __init__(
        self,
        interaction_scope: Optional[List[str]] = None,
        session=None,
    ) -> None:
        self.interaction_scope = list(interaction_scope or [])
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
) -> bool:
    """Return True when page-load / infrastructure scenarios should run and be emitted."""
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_INFRASTRUCTURE, audit_logger)
    if scope_includes_key(runner, KEY_PAGE_LOAD):
        runner.record_run(GATE_INFRASTRUCTURE)
        return True
    runner.record_skip(GATE_INFRASTRUCTURE)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping infrastructure audit ('{KEY_PAGE_LOAD}' not in interaction_scope)"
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
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_FORM_TRACKING, audit_logger)
    if scope_includes_key(runner, KEY_FORM):
        runner.record_run(GATE_FORM_TRACKING)
        return True
    runner.record_skip(GATE_FORM_TRACKING)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping form tracking ('{KEY_FORM}' not in interaction_scope)"
        )
    return False


def scroll_depth_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_SCROLL_DEPTH, audit_logger)
    if scope_includes_key(runner, KEY_SCROLL):
        runner.record_run(GATE_SCROLL_DEPTH)
        return True
    runner.record_skip(GATE_SCROLL_DEPTH)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping scroll depth ('{KEY_SCROLL}' not in interaction_scope)"
        )
    return False


def internal_search_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    if not runner or not runner.is_scoped:
        return gate_enabled(runner, GATE_INTERNAL_SEARCH, audit_logger)
    if scope_includes_key(runner, KEY_SEARCH):
        runner.record_run(GATE_INTERNAL_SEARCH)
        return True
    runner.record_skip(GATE_INTERNAL_SEARCH)
    if audit_logger is not None:
        audit_logger.info(
            f"Skipping internal search ('{KEY_SEARCH}' not in interaction_scope)"
        )
    return False


def interaction_probes_enabled(
    runner: Optional[InteractionScopeRunner],
    audit_logger=None,
) -> bool:
    """Return True when any targeted interaction probe should run."""
    probe_keys = _probe_scope_keys()
    if not runner or not runner.is_scoped:
        return True
    matched = set(runner.interaction_scope or []).intersection(probe_keys)
    if matched:
        for probe_key in sorted(matched):
            gate = {
                "click_phone": GATE_CTA_TRACKING,
                "click_whatsapp": GATE_CTA_TRACKING,
                "dropdown": GATE_DROPDOWN_PROBE,
                "location": GATE_LOCATION_PROBE,
                "click_to_top": GATE_CLICK_TO_TOP_PROBE,
                "hover": GATE_HOVER_PROBE,
            }.get(probe_key)
            if gate:
                runner.record_run(gate)
        return True
    if audit_logger is not None:
        audit_logger.info(
            "Skipping interaction probes "
            f"(none of {sorted(probe_keys)} in interaction_scope)"
        )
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
) -> bool:
    """Return True when scroll depth scenarios should appear in audit output."""
    if not runner or not runner.is_scoped:
        return True
    return scope_includes_key(runner, KEY_SCROLL)


def filter_out_of_scope_interaction_scenarios(
    scenarios: Sequence[Dict[str, Any]],
    runner: Optional[InteractionScopeRunner],
    session=None,
) -> List[Dict[str, Any]]:
    """Drop scenario rows whose interaction_filter_key is not in the current scope."""
    if not runner or not runner.is_scoped:
        return list(scenarios)

    from services.audit_interaction_filter_service import get_audit_interaction_filters

    allowed = set(runner.interaction_scope or [])
    filters = get_audit_interaction_filters(session)
    filtered: List[Dict[str, Any]] = []
    for scenario in scenarios:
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
