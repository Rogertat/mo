"""Pluggable audit stage pipeline for interaction orchestration."""

from core.audit.pipeline.models import AuditStageSpec, StageContext, StageResult
from core.audit.pipeline.pipeline import AuditPipeline
from core.audit.pipeline.presets import (
    build_aep_interaction_specs,
    build_gtm_interaction_specs,
    build_launch_interaction_specs,
)

__all__ = [
    "AuditPipeline",
    "AuditStageSpec",
    "StageContext",
    "StageResult",
    "build_aep_interaction_specs",
    "build_gtm_interaction_specs",
    "build_launch_interaction_specs",
]
