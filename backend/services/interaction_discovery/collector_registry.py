"""Plugin registry for interaction discovery collectors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, List, Optional, Sequence

from services.interaction_discovery.collectors.button_collector import (
    collect_button_candidates,
)
from services.interaction_discovery.collectors.form_collector import (
    collect_form_candidates,
)
from services.interaction_discovery.collectors.hover_subtype_collector import (
    collect_hover_subtype_candidates,
)
from services.interaction_discovery.collectors.image_link_collector import (
    collect_image_link_candidates,
)
from services.interaction_discovery.collectors.link_collector import (
    collect_link_candidates,
)
from services.interaction_discovery.collectors.scroll_signal_collector import (
    collect_scroll_signal_candidates,
)
from services.interaction_discovery.collectors.search_collector import (
    collect_search_candidates,
)
from services.interaction_discovery.models import RawInteractionCandidate

CollectFn = Callable[..., Awaitable[List[RawInteractionCandidate]]]


@dataclass(frozen=True)
class InteractionCollector:
    """One DOM collector registered for discovery."""

    name: str
    collect: CollectFn
    uses_project_config: bool = False


COLLECTOR_REGISTRY: Dict[str, InteractionCollector] = {
    "link": InteractionCollector(
        name="link",
        collect=collect_link_candidates,
        uses_project_config=True,
    ),
    "button": InteractionCollector(
        name="button",
        collect=collect_button_candidates,
    ),
    "form": InteractionCollector(
        name="form",
        collect=collect_form_candidates,
    ),
    "search": InteractionCollector(
        name="search",
        collect=collect_search_candidates,
    ),
    "image_link": InteractionCollector(
        name="image_link",
        collect=collect_image_link_candidates,
    ),
    "hover_subtype": InteractionCollector(
        name="hover_subtype",
        collect=collect_hover_subtype_candidates,
    ),
    "scroll_signal": InteractionCollector(
        name="scroll_signal",
        collect=collect_scroll_signal_candidates,
    ),
}

DEFAULT_COLLECTOR_ORDER: Sequence[str] = (
    "link",
    "button",
    "image_link",
    "hover_subtype",
    "scroll_signal",
    "form",
    "search",
)


def collectors_for_names(
    names: Optional[Sequence[str]] = None,
) -> List[InteractionCollector]:
    order = list(names or DEFAULT_COLLECTOR_ORDER)
    collectors: List[InteractionCollector] = []
    for name in order:
        collector = COLLECTOR_REGISTRY.get(name)
        if collector is not None:
            collectors.append(collector)
    return collectors


async def collect_all_candidates(
    page,
    *,
    page_url: str,
    project_config: Optional[dict] = None,
    collector_names: Optional[Sequence[str]] = None,
    audit_logger=None,
) -> List[RawInteractionCandidate]:
    """Run registered collectors and merge candidate lists."""
    from services.interaction_crawl_logging import (
        element_crawl_sample,
        log_collector_crawl,
    )

    candidates: List[RawInteractionCandidate] = []
    for collector in collectors_for_names(collector_names):
        kwargs = {"page_url": page_url}
        if collector.uses_project_config:
            kwargs["project_config"] = project_config
        batch = await collector.collect(page, **kwargs)
        if audit_logger:
            raw_samples = [
                {
                    "element": dict(c.element),
                    "element_metadata": dict(c.element_metadata),
                    "discovery_source": c.discovery_source,
                }
                for c in batch[:3]
            ]
            log_collector_crawl(
                audit_logger,
                url=page_url,
                collector_name=collector.name,
                candidate_count=len(batch),
                samples=[element_crawl_sample(s) for s in raw_samples],
            )
        candidates.extend(batch)
    return candidates
