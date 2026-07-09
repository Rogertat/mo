"""Preset interaction stage lists for Launch, GTM, and AEP audits."""

from __future__ import annotations

import asyncio
from typing import Any, List, Optional

from services.audit_interaction_scope import (
    form_tracking_enabled,
    full_cta_tracking_enabled,
    hover_probe_enabled,
    interaction_probes_enabled,
    internal_search_enabled,
    scroll_depth_enabled,
)
from services.audit_pipeline.models import AuditStageSpec, StageContext


def _scope_runner(engine) -> Any:
    return getattr(engine, "interaction_scope_runner", None)


async def _merge_data_layer(ctx: StageContext, _value: Any) -> None:
    # Optional hook: only the Analytics/Launch+GTM engine captures data-layer pushes
    # (window.__healProofPushes). The AEP Web SDK engine is XDM/event-based and does not
    # implement it, so guard defensively — calling it unconditionally crashed AEP audits.
    merge = getattr(ctx.engine, "_merge_data_layer_pushes_from_page", None)
    if merge is not None:
        await merge()


async def _merge_if_value(ctx: StageContext, value: Any) -> None:
    if value:
        merge = getattr(ctx.engine, "_merge_data_layer_pushes_from_page", None)
        if merge is not None:
            await merge()


def _discovery_count(value: Any) -> Optional[int]:
    if value:
        return len(value)
    return None


def _cta_count(value: Any) -> Optional[int]:
    if isinstance(value, dict):
        return int(value.get("total_interactions") or 0)
    return None


def _scenario_count(value: Any) -> Optional[int]:
    if value:
        return len(value)
    return None


async def _run_cta_with_timeout(ctx: StageContext) -> Any:
    """Run the engine's CTA analysis under a hard time bound (Fix 2). Used by BOTH the Launch and
    AEP presets — the AEP CTA stage previously ran unbounded, so a large/stalled page could hang the
    audit. Both engines expose ``CTA_ANALYSIS_TIMEOUT_SECONDS``."""
    engine = ctx.engine
    try:
        return await asyncio.wait_for(
            engine._run_cta_tracking_analysis(ctx.url),
            timeout=engine.CTA_ANALYSIS_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        if ctx.audit_logger:
            ctx.audit_logger.error(
                "CTA tracking analysis timed out after %s seconds for %s",
                engine.CTA_ANALYSIS_TIMEOUT_SECONDS,
                ctx.url,
            )
        return None


def _core_interaction_specs(
    engine,
    *,
    cta_run,
    form_run,
    scroll_run,
    probe_run,
    search_run,
    hover_run,
) -> List[AuditStageSpec]:
    scope = _scope_runner(engine)
    audit_logger = engine.audit_logger

    return [
        AuditStageSpec(
            name="discovery",
            enabled=lambda _ctx: True,
            run=lambda ctx: engine._run_interaction_discovery(
                ctx.url, ctx.audit_logger
            ),
            interaction_count_fn=_discovery_count,
        ),
        AuditStageSpec(
            name="hover_probe",
            enabled=lambda _ctx: hover_probe_enabled(scope, audit_logger),
            run=hover_run,
            interaction_count_fn=_scenario_count,
        ),
        AuditStageSpec(
            name="cta_tracking",
            enabled=lambda _ctx: full_cta_tracking_enabled(scope, audit_logger),
            run=cta_run,
            interaction_count_fn=_cta_count,
            after_run=_merge_if_value,
        ),
        AuditStageSpec(
            name="form_tracking",
            enabled=lambda _ctx: form_tracking_enabled(scope, audit_logger),
            run=form_run,
            after_run=_merge_if_value,
        ),
        AuditStageSpec(
            name="scroll_depth",
            enabled=lambda _ctx: scroll_depth_enabled(scope, audit_logger),
            run=scroll_run,
            after_run=_merge_if_value,
        ),
        AuditStageSpec(
            name="interaction_probes",
            enabled=lambda _ctx: interaction_probes_enabled(scope, audit_logger),
            run=probe_run,
            interaction_count_fn=_scenario_count,
        ),
        AuditStageSpec(
            name="internal_search",
            enabled=lambda _ctx: internal_search_enabled(scope, audit_logger),
            run=search_run,
        ),
    ]


def build_launch_interaction_specs(engine) -> List[AuditStageSpec]:
    return _core_interaction_specs(
        engine,
        hover_run=lambda ctx: engine._run_hover_probe(ctx.url),
        cta_run=_run_cta_with_timeout,
        form_run=lambda ctx: engine._run_form_tracking_analysis(ctx.url),
        scroll_run=lambda ctx: engine._run_scroll_depth_analysis(ctx.url),
        probe_run=lambda ctx: engine._run_interaction_probes(ctx.url),
        search_run=lambda ctx: engine._run_internal_search_probe(ctx.url),
    )


def build_aep_interaction_specs(engine) -> List[AuditStageSpec]:
    return _core_interaction_specs(
        engine,
        hover_run=lambda ctx: engine._run_hover_probe(ctx.url),
        cta_run=_run_cta_with_timeout,  # Fix 2: AEP CTA stage is now time-bounded like Launch
        form_run=lambda ctx: engine._run_form_tracking_analysis(ctx.url),
        scroll_run=lambda ctx: engine._run_scroll_depth_analysis(ctx.url),
        probe_run=lambda ctx: engine._run_interaction_probes(ctx.url),
        search_run=lambda ctx: engine._run_internal_search_probe(ctx.url),
    )


def build_gtm_interaction_specs(engine) -> List[AuditStageSpec]:
    """GTM order: form → CTA → scroll → probes → search."""
    scope = _scope_runner(engine)
    audit_logger = engine.audit_logger

    return [
        AuditStageSpec(
            name="discovery",
            enabled=lambda _ctx: True,
            run=lambda ctx: engine._run_interaction_discovery(
                ctx.url, ctx.audit_logger
            ),
            interaction_count_fn=_discovery_count,
        ),
        AuditStageSpec(
            name="hover_probe",
            enabled=lambda _ctx: hover_probe_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_hover_probe(ctx.url),
            interaction_count_fn=_scenario_count,
        ),
        AuditStageSpec(
            name="form_tracking",
            enabled=lambda _ctx: form_tracking_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_gtm_form_checks(ctx.url),
            after_run=_merge_data_layer,
        ),
        AuditStageSpec(
            name="interaction_probes",
            enabled=lambda _ctx: interaction_probes_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_interaction_probes(ctx.url),
            interaction_count_fn=_scenario_count,
        ),
        AuditStageSpec(
            name="cta_tracking",
            enabled=lambda _ctx: full_cta_tracking_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_gtm_cta_checks(ctx.url),
            interaction_count_fn=_scenario_count,
            after_run=_merge_data_layer,
        ),
        AuditStageSpec(
            name="scroll_depth",
            enabled=lambda _ctx: scroll_depth_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_scroll_depth_analysis(ctx.url),
            after_run=_merge_data_layer,
        ),
        AuditStageSpec(
            name="internal_search",
            enabled=lambda _ctx: internal_search_enabled(scope, audit_logger),
            run=lambda ctx: engine._run_internal_search_probe(ctx.url),
        ),
    ]
