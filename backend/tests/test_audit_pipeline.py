"""Tests for audit interaction pipeline."""

import asyncio
from unittest.mock import MagicMock

from services.audit_pipeline.helpers import run_interaction_pipeline
from services.audit_pipeline.models import AuditStageSpec, StageContext
from services.audit_pipeline.pipeline import AuditPipeline
from services.audit_pipeline.presets import build_launch_interaction_specs
from services.audit_stage_timing import AuditStageTimer


def test_pipeline_runs_enabled_stages_and_skips_disabled():
    async def _run():
        timer = AuditStageTimer()
        pipeline = AuditPipeline(timer)
        engine = MagicMock()
        ctx = StageContext(url="https://example.com", engine=engine, audit_logger=None)

        async def _alpha(_ctx):
            return "ok"

        specs = [
            AuditStageSpec(
                name="alpha",
                enabled=lambda _ctx: True,
                run=_alpha,
                interaction_count_fn=lambda _v: 1,
            ),
            AuditStageSpec(
                name="beta",
                enabled=lambda _ctx: False,
                run=_alpha,
            ),
        ]

        results = await pipeline.run(ctx, specs)

        assert results["alpha"].value == "ok"
        assert results["beta"].skipped is True
        assert len(timer.entries) == 2
        assert timer.entries[0]["stage"] == "alpha"
        assert timer.entries[1]["status"] == "skipped"

    asyncio.run(_run())


def test_build_launch_specs_has_core_stages():
    engine = MagicMock()
    engine.audit_logger = MagicMock()
    engine.interaction_scope_runner = None
    names = [spec.name for spec in build_launch_interaction_specs(engine)]
    assert names == [
        "discovery",
        "hover_probe",
        "cta_tracking",
        "form_tracking",
        "scroll_depth",
        "interaction_probes",
        "internal_search",
    ]


def test_run_interaction_pipeline_wires_engine_timer():
    async def _run():
        engine = MagicMock()
        engine.audit_logger = MagicMock()
        engine.audit_session_id = "sess-1"
        engine.base_url = "https://example.com"
        engine.audit_type = "launch"
        engine._stage_timer = None
        engine._init_stage_timer = MagicMock(
            side_effect=lambda: setattr(engine, "_stage_timer", AuditStageTimer())
        )

        async def _discovery(_ctx):
            return ["item"]

        specs = [
            AuditStageSpec(
                name="discovery",
                enabled=lambda _ctx: True,
                run=_discovery,
            )
        ]

        def _specs_builder(_engine):
            return specs

        results, pipeline = await run_interaction_pipeline(
            engine,
            "https://example.com/page",
            engine.audit_logger,
            _specs_builder,
        )

        assert pipeline.get_value(results, "discovery") == ["item"]

    asyncio.run(_run())
