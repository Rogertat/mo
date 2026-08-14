"""Progressive discovery → page-ledger batching (overlap discover + scan).

While CDP BFS (or seed ingest) finds URLs, every N new URLs are enqueued to the
durable page ledger and ``scan_page`` workers are topped up so auditing starts
before discovery finishes.
"""

from __future__ import annotations

import logging
import os
from typing import Any, List, Optional, Sequence, Set

logger = logging.getLogger(__name__)

_DEFAULT_BATCH_SIZE = 10


def discovery_batch_size() -> int:
    """URLs per progressive handoff to the page-scan stage (default 10)."""
    raw = (os.getenv("AUDIT_DEEP_DISCOVERY_BATCH_SIZE") or "").strip()
    if not raw:
        return _DEFAULT_BATCH_SIZE
    try:
        return max(1, int(raw))
    except ValueError:
        return _DEFAULT_BATCH_SIZE


class DiscoveryBatchPublisher:
    """Buffer newly discovered URLs and flush to the ledger every ``batch_size``.

    Safe to call from the discovery worker thread; enqueue is idempotent by URL.
    """

    def __init__(
        self,
        *,
        audit_session_id: str,
        audit_id: int = 0,
        platforms: Optional[Sequence[str]] = None,
        interaction_scope: Optional[Sequence[str]] = None,
        batch_size: Optional[int] = None,
        top_up_fn: Optional[Any] = None,
    ) -> None:
        self.audit_session_id = str(audit_session_id)
        self.audit_id = int(audit_id or 0)
        self.platforms = list(platforms or [])
        self.interaction_scope = (
            list(interaction_scope) if interaction_scope is not None else None
        )
        self.batch_size = max(1, int(batch_size or discovery_batch_size()))
        self._top_up_fn = top_up_fn
        self._seen: Set[str] = set()
        self._pending: List[str] = []
        self.flushed_count = 0
        self.flush_events = 0
        self._scanning_started = False

    def offer(self, urls: Sequence[str]) -> int:
        """Accept newly discovered URLs; flush full batches immediately."""
        added_pending = 0
        for raw in urls:
            url = str(raw or "").strip()
            if not url or url in self._seen:
                continue
            self._seen.add(url)
            self._pending.append(url)
            added_pending += 1
        flushed = 0
        while len(self._pending) >= self.batch_size:
            batch = self._pending[: self.batch_size]
            del self._pending[: self.batch_size]
            flushed += self._flush(batch)
        return flushed

    def flush_remaining(self) -> int:
        """Enqueue any leftover URLs (end of discovery)."""
        if not self._pending:
            return 0
        batch = list(self._pending)
        self._pending.clear()
        return self._flush(batch)

    def _flush(self, batch: Sequence[str]) -> int:
        if not batch:
            return 0
        from core.audit.deep_scan.page_ledger import get_page_ledger
        from core.jobs.audit_task_config import load_audit_task_limits

        self._ensure_scanning_state()
        limits = load_audit_task_limits()
        ledger = get_page_ledger(
            self.audit_session_id,
            lease_ttl_seconds=limits.visibility_timeout,
        )
        added = int(ledger.enqueue_urls(list(batch)) or 0)
        self.flushed_count += added
        self.flush_events += 1
        if added > 0:
            self._top_up(added)
            logger.info(
                "discovery batch flushed session=%s batch=%s enqueued=%s "
                "total_flushed=%s events=%s",
                self.audit_session_id,
                len(batch),
                added,
                self.flushed_count,
                self.flush_events,
            )
        return added

    def _ensure_scanning_state(self) -> None:
        if self._scanning_started:
            return
        try:
            from core.audit.deep_scan.state_machine import (
                DISCOVERING,
                QUEUING_PAGES,
                SCANNING_PAGES,
                get_state_machine,
                persist_snapshot_to_redis,
            )

            machine = get_state_machine(self.audit_session_id)
            if machine.state == DISCOVERING:
                persist_snapshot_to_redis(
                    machine.transition(
                        SCANNING_PAGES,
                        fencing_token=machine.fencing_token,
                        reason="progressive_discovery_batch",
                    )
                )
            elif machine.state == QUEUING_PAGES:
                persist_snapshot_to_redis(
                    machine.transition(
                        SCANNING_PAGES,
                        fencing_token=machine.fencing_token,
                        reason="progressive_discovery_batch",
                    )
                )
            try:
                from core.audit.deep_scan.request_meta import stamp_durable_phase

                stamp_durable_phase(
                    audit_session_id=self.audit_session_id,
                    phase=SCANNING_PAGES,
                    audit_id=self.audit_id if self.audit_id else None,
                )
            except Exception:
                pass
            self._scanning_started = True
        except Exception as exc:
            logger.debug(
                "progressive scanning state skipped session=%s: %s",
                self.audit_session_id,
                exc,
            )

    def _top_up(self, max_new_tasks: int) -> None:
        if self.audit_id <= 0:
            return
        try:
            if self._top_up_fn is not None:
                self._top_up_fn(
                    self.audit_session_id,
                    self.audit_id,
                    platforms=self.platforms or None,
                    interaction_scope=self.interaction_scope,
                    max_new_tasks=max(1, int(max_new_tasks)),
                )
                return
            from core.jobs.audit_tasks import _top_up_page_dispatches

            _top_up_page_dispatches(
                self.audit_session_id,
                self.audit_id,
                platforms=self.platforms or None,
                interaction_scope=self.interaction_scope,
                max_new_tasks=max(1, int(max_new_tasks)),
            )
        except Exception as exc:
            logger.warning(
                "discovery batch top-up failed session=%s: %s",
                self.audit_session_id,
                exc,
            )
