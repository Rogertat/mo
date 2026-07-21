"""Plugin registry for interaction discovery collectors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, List, Optional, Sequence, Set

from core.interaction.discovery.collectors.button_collector import (
    collect_button_candidates,
)
from core.interaction.discovery.collectors.form_collector import (
    collect_form_candidates,
)
from core.interaction.discovery.collectors.hover_subtype_collector import (
    collect_hover_subtype_candidates,
)
from core.interaction.discovery.collectors.image_link_collector import (
    collect_image_link_candidates,
)
from core.interaction.discovery.collectors.link_collector import (
    collect_link_candidates,
)
from core.interaction.discovery.collectors.scroll_signal_collector import (
    collect_scroll_signal_candidates,
)
from core.interaction.discovery.collectors.search_collector import (
    collect_search_candidates,
)
from core.interaction.discovery.models import RawInteractionCandidate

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

# Filter keys each collector can produce. Used to skip irrelevant DOM scans when
# the audit is scoped to a subset of interactions.
COLLECTOR_OUTPUT_KEYS: Dict[str, frozenset[str]] = {
    "link": frozenset(
        {
            "text_link",
            "logo_home",
            "click_phone",
            "click_whatsapp",
            "card_click",
            "hero_banner",
            "cta",
            "image_click",
            "click_to_top",
            "navigation",
            "nav_click",
        }
    ),
    "button": frozenset(
        {
            "button_click",
            "cta",
            "popup",
            "card_click",
            "hero_banner",
            "click_to_top",
        }
    ),
    "image_link": frozenset({"image_click", "card_click"}),
    "hover_subtype": frozenset(
        {
            "hover",
            "hover_animation",
            "hover_tooltip",
            "hover_dropdown",
            "hover_zoom",
        }
    ),
    "scroll_signal": frozenset(
        {
            "horizontal_scroll",
            "infinite_scroll",
            "sticky_scroll",
            "scroll_reveal_animation",
            "parallax_scroll",
            "scroll_depth",
        }
    ),
    "form": frozenset({"form", "form_submit", "form_start"}),
    "search": frozenset({"search", "internal_search"}),
}


def collectors_for_names(
    names: Optional[Sequence[str]] = None,
) -> List[InteractionCollector]:
    """Resolve collectors by name.

    ``None`` means "run all collectors"; an empty list means "run none"
    (e.g. infrastructure-only scopes like ``page_load`` need no DOM scans).
    """
    order = list(DEFAULT_COLLECTOR_ORDER) if names is None else list(names)
    collectors: List[InteractionCollector] = []
    for name in order:
        collector = COLLECTOR_REGISTRY.get(name)
        if collector is not None:
            collectors.append(collector)
    return collectors


def collector_names_for_scope(
    interaction_scope: Optional[Sequence[str]],
) -> Optional[List[str]]:
    """Return collector names needed for ``interaction_scope``, or None for all.

    Unscoped / empty scope keeps the full default order. Scoped audits only run
    collectors that can emit at least one selected filter key (e.g. skip form /
    search / hover when those keys are not selected).
    """
    if not interaction_scope:
        return None

    allowed: Set[str] = {
        str(key).strip().lower()
        for key in interaction_scope
        if str(key or "").strip()
    }
    if not allowed:
        return None

    selected: List[str] = []
    for name in DEFAULT_COLLECTOR_ORDER:
        outputs = COLLECTOR_OUTPUT_KEYS.get(name) or frozenset()
        if outputs.intersection(allowed):
            selected.append(name)
    return selected


def collectors_for_scope(
    interaction_scope: Optional[Sequence[str]],
) -> List[InteractionCollector]:
    """Resolve collectors for a scoped (or unscoped) audit."""
    return collectors_for_names(collector_names_for_scope(interaction_scope))


async def collect_all_candidates(
    page,
    *,
    page_url: str,
    project_config: Optional[dict] = None,
    collector_names: Optional[Sequence[str]] = None,
    interaction_scope: Optional[Sequence[str]] = None,
    audit_logger=None,
) -> List[RawInteractionCandidate]:
    """Run registered collectors and merge candidate lists."""
    from core.interaction.crawl_logging import (
        element_crawl_sample,
        log_collector_crawl,
    )

    names = collector_names
    if names is None and interaction_scope is not None:
        names = collector_names_for_scope(interaction_scope)

    candidates: List[RawInteractionCandidate] = []
    for collector in collectors_for_names(names):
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
