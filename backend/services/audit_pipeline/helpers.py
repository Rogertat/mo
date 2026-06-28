"""Helpers to run the interaction pipeline from audit engines."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

from services.audit_pipeline.models import StageContext, StageResult
from services.audit_pipeline.pipeline import AuditPipeline


async def run_interaction_pipeline(
    engine,
    url: str,
    audit_logger,
    specs_builder: Callable[[Any], List],
) -> Tuple[Dict[str, StageResult], AuditPipeline]:
    if getattr(engine, "_stage_timer", None) is None:
        engine._init_stage_timer()

    pipeline = AuditPipeline(engine._stage_timer)
    ctx = StageContext(
        url=url,
        engine=engine,
        audit_logger=audit_logger,
        base_url=getattr(engine, "base_url", None),
        audit_session_id=getattr(engine, "audit_session_id", None),
        audit_type=getattr(engine, "audit_type", "launch"),
    )
    results = await pipeline.run(ctx, specs_builder(engine))
    return results, pipeline
