"""Per-deployment session for Adobe Launch co-publish revision tracking and caching."""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, TypeVar

logger = logging.getLogger(__name__)

LAUNCH_COPUBLISH_REVISION_CONCURRENCY = 8

T = TypeVar("T")


async def gather_with_concurrency_limit(
    coroutines: List[Awaitable[T]],
    *,
    limit: int = LAUNCH_COPUBLISH_REVISION_CONCURRENCY,
) -> List[T]:
    """Run awaitables concurrently with a bounded semaphore."""
    if not coroutines:
        return []
    semaphore = asyncio.Semaphore(max(1, int(limit)))

    async def _run(coro: Awaitable[T]) -> T:
        async with semaphore:
            return await coro

    return list(await asyncio.gather(*[_run(coro) for coro in coroutines]))


@dataclass
class LaunchCoPublishSession:
    """
    In-memory registry for one prepare_launch_resources_for_library invocation.

    Keys are Reactor resource ids (head ids, extension refs) — instance-agnostic.
    """

    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    rule_revisions_by_head: Dict[str, str] = field(default_factory=dict)
    data_element_revisions_by_head: Dict[str, str] = field(default_factory=dict)
    extension_schedule_by_ref: Dict[str, str] = field(default_factory=dict)
    extension_scheduled_revision_by_head: Dict[str, str] = field(default_factory=dict)
    bumped_extension_heads: Set[str] = field(default_factory=set)

    def record_resource_revision(
        self,
        resource_type: str,
        head_id: str,
        revision_id: str,
    ) -> None:
        head_id = str(head_id or "").strip()
        revision_id = str(revision_id or "").strip()
        if not head_id or not revision_id:
            return
        if resource_type == "rules":
            self.rule_revisions_by_head[head_id] = revision_id
        elif resource_type == "data_elements":
            self.data_element_revisions_by_head[head_id] = revision_id
        logger.info(
            "Launch co-publish [%s] %s head=%s revision=%s action=recorded",
            self.session_id,
            resource_type,
            head_id,
            revision_id,
        )

    def get_resource_revision(self, resource_type: str, head_id: str) -> Optional[str]:
        head_id = str(head_id or "").strip()
        if not head_id:
            return None
        if resource_type == "rules":
            return self.rule_revisions_by_head.get(head_id)
        if resource_type == "data_elements":
            return self.data_element_revisions_by_head.get(head_id)
        return None

    def record_extension_schedule(
        self,
        *,
        extension_head: str,
        extension_ref: str,
        prior_revision_id: str,
        scheduled_revision_id: str,
    ) -> None:
        extension_head = str(extension_head or "").strip()
        extension_ref = str(extension_ref or "").strip()
        prior_revision_id = str(prior_revision_id or "").strip()
        scheduled_revision_id = str(scheduled_revision_id or "").strip()

        if extension_ref:
            self.extension_schedule_by_ref[extension_ref] = scheduled_revision_id
        if extension_head and scheduled_revision_id:
            self.extension_scheduled_revision_by_head[extension_head] = scheduled_revision_id

        dependency_changed = bool(
            extension_head
            and scheduled_revision_id
            and prior_revision_id
            and scheduled_revision_id != prior_revision_id
        )
        logger.info(
            "Launch co-publish [%s] extension head=%s ref=%s prior=%s scheduled=%s "
            "dependency_changed=%s",
            self.session_id,
            extension_head or extension_ref,
            extension_ref,
            prior_revision_id,
            scheduled_revision_id,
            dependency_changed,
        )
        if dependency_changed:
            self.bumped_extension_heads.add(extension_head)
            self._invalidate_dependent_resource_revisions(extension_head)

    def _invalidate_dependent_resource_revisions(self, extension_head: str) -> None:
        """Drop cached rule/DE revisions when an extension revision changes mid co-publish."""
        if not self.rule_revisions_by_head and not self.data_element_revisions_by_head:
            return
        logger.info(
            "Launch co-publish [%s] extension head=%s bumped; clearing %d rule and %d data element "
            "revision cache entries",
            self.session_id,
            extension_head,
            len(self.rule_revisions_by_head),
            len(self.data_element_revisions_by_head),
        )
        self.rule_revisions_by_head.clear()
        self.data_element_revisions_by_head.clear()

    def get_cached_extension_schedule(self, extension_ref: str) -> Optional[str]:
        return self.extension_schedule_by_ref.get(str(extension_ref or "").strip())

    def has_extension_schedule_cache(self, extension_ref: str) -> bool:
        return str(extension_ref or "").strip() in self.extension_schedule_by_ref

    async def resolve_extension_schedule(
        self,
        schedule_callable: Callable[..., Awaitable[str]],
        *args: Any,
        extension_ref: str,
        extension_head: str,
        prior_revision_id: str,
        **kwargs: Any,
    ) -> str:
        """Return cached extension schedule or invoke schedule_callable once per ref."""
        ref = str(extension_ref or "").strip()
        if self.has_extension_schedule_cache(ref):
            cached = self.get_cached_extension_schedule(ref) or ""
            logger.info(
                "Launch co-publish [%s] extension ref=%s action=cache_hit revision=%s",
                self.session_id,
                ref,
                cached,
            )
            return cached

        scheduled_revision_id = await schedule_callable(*args, **kwargs)
        self.record_extension_schedule(
            extension_head=extension_head,
            extension_ref=ref,
            prior_revision_id=prior_revision_id,
            scheduled_revision_id=scheduled_revision_id,
        )
        return scheduled_revision_id
