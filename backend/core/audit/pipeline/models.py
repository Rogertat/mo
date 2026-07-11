"""Data models for the audit interaction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional


@dataclass
class StageContext:
    """Runtime context shared across interaction audit stages."""

    url: str
    engine: Any
    audit_logger: Any
    base_url: Optional[str] = None
    audit_session_id: Optional[str] = None
    audit_type: str = "launch"


@dataclass
class StageResult:
    """Outcome of one pipeline stage."""

    stage: str
    value: Any = None
    skipped: bool = False
    skip_reason: str = "not_scoped"
    failed: bool = False


@dataclass
class AuditStageSpec:
    """Declarative stage: scope gate, runner, optional hooks."""

    name: str
    enabled: Callable[[StageContext], bool]
    run: Callable[[StageContext], Awaitable[Any]]
    interaction_count_fn: Optional[Callable[[Any], Optional[int]]] = None
    after_run: Optional[Callable[[StageContext, Any], Awaitable[None]]] = None
