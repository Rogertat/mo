"""Per-stage timing inside a single URL audit run."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, TypeVar

T = TypeVar("T")


class AuditStageTimer:
    """Collect duration metrics for audit sub-stages (discovery, CTA, scroll, …)."""

    def __init__(self) -> None:
        self._entries: List[Dict[str, Any]] = []

    def reset(self) -> None:
        self._entries = []

    @property
    def entries(self) -> List[Dict[str, Any]]:
        return list(self._entries)

    async def run(
        self,
        stage: str,
        coro: Awaitable[T],
        *,
        interaction_count: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> T:
        start = time.perf_counter()
        status = "completed"
        try:
            return await coro
        except Exception:
            status = "failed"
            raise
        finally:
            self._record(stage, start, status, interaction_count, extra)

    def record_sync(
        self,
        stage: str,
        start: float,
        *,
        status: str = "completed",
        interaction_count: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._record(stage, start, status, interaction_count, extra)

    def skip(self, stage: str, *, reason: str = "not_scoped") -> None:
        self._entries.append(
            {
                "stage": stage,
                "duration_ms": 0.0,
                "status": "skipped",
                "reason": reason,
            }
        )

    def _record(
        self,
        stage: str,
        start: float,
        status: str,
        interaction_count: Optional[int],
        extra: Optional[Dict[str, Any]],
    ) -> None:
        entry: Dict[str, Any] = {
            "stage": stage,
            "duration_ms": round(max(0.0, (time.perf_counter() - start) * 1000.0), 2),
            "status": status,
        }
        if interaction_count is not None:
            entry["interaction_count"] = interaction_count
        if extra:
            entry.update(extra)
        self._entries.append(entry)

    def build_payload(self) -> Dict[str, Any]:
        total_ms = round(
            sum(
                float(entry.get("duration_ms") or 0.0)
                for entry in self._entries
                if entry.get("status") != "skipped"
            ),
            2,
        )
        return {
            "stage_timings": list(self._entries),
            "stage_timings_total_ms": total_ms,
        }

    def log_summary(self, audit_logger: Any, url: str) -> None:
        if not self._entries:
            return
        parts = [
            f"{entry['stage']}={entry.get('duration_ms', 0)}ms"
            for entry in self._entries
            if entry.get("status") != "skipped"
        ]
        total = self.build_payload().get("stage_timings_total_ms", 0)
        message = f"PERF url={url} {' '.join(parts)} total={total}ms"
        if audit_logger is not None:
            audit_logger.info(message)

    def set_last_interaction_count(self, count: int) -> None:
        if self._entries:
            self._entries[-1]["interaction_count"] = count


async def run_optional_stage(
    timer: AuditStageTimer,
    stage: str,
    enabled: bool,
    factory: Callable[[], Awaitable[T]],
    *,
    interaction_count_fn: Optional[Callable[[T], Optional[int]]] = None,
) -> Optional[T]:
    """Run a stage when enabled; record skip otherwise."""
    if not enabled:
        timer.skip(stage)
        return None
    result = await timer.run(stage, factory())
    if interaction_count_fn is not None and result is not None:
        count = interaction_count_fn(result)
        if count is not None:
            timer.set_last_interaction_count(count)
    return result
