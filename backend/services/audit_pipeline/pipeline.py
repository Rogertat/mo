"""Run scoped interaction audit stages with unified timing."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

from services.audit_pipeline.models import AuditStageSpec, StageContext, StageResult
from services.audit_stage_timing import AuditStageTimer


class AuditPipeline:
    """Execute ordered audit stages with shared timing and skip recording."""

    def __init__(self, timer: AuditStageTimer) -> None:
        self._timer = timer

    @property
    def timer(self) -> AuditStageTimer:
        return self._timer

    async def run(
        self,
        ctx: StageContext,
        specs: Sequence[AuditStageSpec],
    ) -> Dict[str, StageResult]:
        results: Dict[str, StageResult] = {}

        for spec in specs:
            if not spec.enabled(ctx):
                self._timer.skip(spec.name)
                results[spec.name] = StageResult(
                    stage=spec.name,
                    skipped=True,
                )
                continue

            try:
                value = await self._timer.run(spec.name, spec.run(ctx))
            except Exception:
                results[spec.name] = StageResult(
                    stage=spec.name,
                    failed=True,
                )
                raise

            count = _interaction_count(spec, value)
            if count is not None:
                self._timer.set_last_interaction_count(count)

            if spec.after_run is not None:
                await spec.after_run(ctx, value)

            results[spec.name] = StageResult(stage=spec.name, value=value)

        return results

    def get_value(
        self,
        results: Dict[str, StageResult],
        stage: str,
        default: Optional[Any] = None,
    ) -> Any:
        entry = results.get(stage)
        if entry is None or entry.skipped:
            return default
        return entry.value


def _interaction_count(spec: AuditStageSpec, value: Any) -> Optional[int]:
    if spec.interaction_count_fn is None:
        return None
    try:
        return spec.interaction_count_fn(value)
    except Exception:
        return None
