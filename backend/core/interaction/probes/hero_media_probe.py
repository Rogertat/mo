"""Media interaction probes (carousel, video, image zoom, lightbox, gallery)."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    restore_page_if_navigated,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

HERO_MEDIA_SUBTYPE_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "carousel_slider": (
        # Container-scoped rungs (2026-07-13 live INFO): real arrows say aria-label
        # "Next slide"/"Previous slide" and carry classes like "…-arrow" — the exact
        # [aria-label='Next'] and class*='next' rungs matched none of them. Scoping to a
        # carousel/slider ancestor keeps pagination's "Next page" buttons out.
        ".swiper-button-next, .slick-next, [aria-label='Next'], "
        "[data-slide='next'], [class*='carousel'] button[class*='next' i], "
        "[class*='carousel' i] button[aria-label*='next' i], "
        "[class*='slider' i] button[aria-label*='next' i], "
        "[class*='carousel' i] button[class*='arrow' i]"
    ),
    "video_play_pause": (
        "video, .video-player, [class*='video-player'], "
        "iframe[src*='youtube'], iframe[src*='vimeo']"
    ),
    "image_zoom": (
        "[class*='zoom']:not([class*='zoom-on-hover']), [data-zoom], "
        "button[aria-label*='zoom' i], .zoom-trigger"
    ),
    "lightbox_interaction": (
        "[data-lightbox], .lightbox, [class*='photoswipe'], "
        "[class*='featherlight'], a[rel='lightbox']"
    ),
    "gallery_interaction": (
        ".gallery a, .gallery img, [data-gallery] a, "
        "[data-gallery] img, [class*='masonry'] a"
    ),
}

_SCENARIO_IDS = {
    "carousel_slider": "carousel_slider_tracking",
    "video_play_pause": "video_play_pause_tracking",
    "image_zoom": "image_zoom_tracking",
    "lightbox_interaction": "lightbox_interaction_tracking",
    "gallery_interaction": "gallery_interaction_tracking",
}

InteractBuilder = Callable[[Any, str], Callable[[], Awaitable[None]]]


async def _probe_control(
    page,
    *,
    subtype_key: str,
    label: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    interact,
    extra_evidence: Optional[List[str]] = None,
) -> Dict[str, Any]:
    evidence = [f"Control: {label}", f"Subtype: {subtype_key}", f"Selector: {selector}"]
    if extra_evidence:
        evidence.extend(extra_evidence)

    return await evaluate_probe_interaction(
        page,
        interact,
        scenario_id=_SCENARIO_IDS.get(subtype_key, "hero_media_tracking"),
        scenario_title=f"{subtype_key.replace('_', ' ').title()} Tracking",
        interaction_filter_key=subtype_key,
        element={"text": label, "control_label": label},
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        interaction_kind=subtype_key,
        control_label=label,
        evidence_lines=evidence,
        audit_logger=audit_logger,
        log_label=label,
    )


async def _run_selector_subtype(
    page,
    *,
    subtype_key: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    build_interact: InteractBuilder,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        url_before = page.url
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            # Media controls are usually text-free images, so derive the human label the
            # SAME way the click-name resolver names their beacons (nearest actionable
            # ancestor, text → aria-label/title → own img alt → child img alt). With the
            # old inner_text/aria-only chain every zoom/lightbox/gallery row fell back to
            # "img media control" and no PASS could ever be attributed to its control
            # (live 2026-07-13: beacons carried the right names, rows carried the fallback).
            control_label = (
                (
                    await control.evaluate(
                        "el => {"
                        " let owner = el;"
                        " if (el.closest) {"
                        "   const c = el.closest('a,button,[role=\"button\"],select,"
                        "[role=\"tab\"],[aria-haspopup],[aria-expanded],input');"
                        "   if (c) owner = c;"
                        " }"
                        " let t = (owner.textContent || '').replace(/\\s+/g, ' ').trim();"
                        " if (!t && owner.getAttribute) t = owner.getAttribute('aria-label')"
                        " || owner.getAttribute('title') || '';"
                        " if (!t && owner.tagName === 'IMG' && owner.getAttribute)"
                        " t = owner.getAttribute('alt') || '';"
                        " if (!t && owner.querySelector) {"
                        "   const img = owner.querySelector('img[alt]');"
                        "   if (img) t = img.getAttribute('alt') || '';"
                        " }"
                        " return t;"
                        "}"
                    )
                    or ""
                ).strip()
                or f"{tag} media control"
            )
            # F7: bring the control into view BEFORE the capture window opens, so a
            # site scroll beacon fired by this scroll can't contaminate the evidence
            await scroll_control_into_view_if_needed(control, timeout=3000)
            interact = build_interact(control, tag)
            scenarios.append(
                await _probe_control(
                    page,
                    subtype_key=subtype_key,
                    label=control_label[:80] or subtype_key,
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=interact,
                    extra_evidence=[f"Tag: {tag}"],
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Hero media probe failed for %s index %s: %s", subtype_key, index, exc)
            continue
        finally:
            # lightbox/gallery anchors navigate when no script intercepts them — restore so
            # the remaining candidates stay probeable (fix plan F5)
            await restore_page_if_navigated(page, url_before)

    return scenarios


def hero_media_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    return subtype_keys_for_scope(HERO_MEDIA_SUBTYPE_KEYS, scope_runner)


async def run_hero_media_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Run media subtype probes gated by interaction_scope."""
    if page is None:
        return []

    subtypes = hero_media_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in HERO_MEDIA_SUBTYPE_KEYS}

    def _click_interact(target, _tag=""):
        async def _action() -> None:
            await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    def _video_interact(target, tag=""):
        async def _action() -> None:
            if tag == "video":
                await target.evaluate(
                    """el => {
                        if (el.paused) { el.play().catch(() => {}); }
                        else { el.pause(); }
                    }"""
                )
            else:
                await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(500)
            except Exception:
                pass

        return _action

    def _lightbox_interact(target, _tag=""):
        async def _action() -> None:
            await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(500)
            except Exception:
                pass
            close = page.locator(
                "[aria-label*='close' i], .lightbox-close, .pswp__button--close, "
                "[class*='lightbox'] [class*='close']"
            ).first
            try:
                if await close.is_visible():
                    await close.click(timeout=2000)
            except Exception:
                try:
                    await page.keyboard.press("Escape")
                except Exception:
                    pass

        return _action

    subtype_runners = {
        "carousel_slider": lambda: _run_selector_subtype(
            page,
            subtype_key="carousel_slider",
            selector=_SUBTYPE_SELECTORS["carousel_slider"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
        ),
        "video_play_pause": lambda: _run_selector_subtype(
            page,
            subtype_key="video_play_pause",
            selector=_SUBTYPE_SELECTORS["video_play_pause"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_video_interact,
        ),
        "image_zoom": lambda: _run_selector_subtype(
            page,
            subtype_key="image_zoom",
            selector=_SUBTYPE_SELECTORS["image_zoom"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
        ),
        "lightbox_interaction": lambda: _run_selector_subtype(
            page,
            subtype_key="lightbox_interaction",
            selector=_SUBTYPE_SELECTORS["lightbox_interaction"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_lightbox_interact,
        ),
        "gallery_interaction": lambda: _run_selector_subtype(
            page,
            subtype_key="gallery_interaction",
            selector=_SUBTYPE_SELECTORS["gallery_interaction"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_lightbox_interact,
        ),
    }

    for subtype_key in sorted(subtypes):
        runner = subtype_runners.get(subtype_key)
        if not runner:
            continue
        rows = await runner()
        scenarios.extend(rows)
        probed_counts[subtype_key] = len(rows)

    await log_subtype_probe_crawls(
        audit_logger,
        page,
        subtype_keys=HERO_MEDIA_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )
    return scenarios
