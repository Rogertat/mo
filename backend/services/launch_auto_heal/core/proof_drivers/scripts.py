"""Playwright page interaction scripts per coarse heal bucket."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from services.launch_auto_heal.core.scenario_registry import parse_form_tracking_scenario

InteractionFn = Callable[[Any, Dict[str, Any]], Awaitable[None]]


async def page_load_interaction(page, context: Dict[str, Any]) -> None:
    """Reload the page to capture pageload beacons."""
    await page.reload(wait_until="domcontentloaded", timeout=45000)


async def click_interaction(page, context: Dict[str, Any]) -> None:
    element = context.get("element_context") or {}
    selector = str(element.get("placement_id") or element.get("selector") or "").strip()
    if selector:
        await page.click(selector, timeout=5000)
        return
    await page.evaluate(
        """
        () => {
          const candidates = Array.from(
            document.querySelectorAll('button, a[href], [role="button"], input[type="submit"]')
          );
          const target = candidates.find((el) => {
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
          });
          if (target) target.click();
        }
        """
    )


async def scroll_interaction(page, context: Dict[str, Any]) -> None:
    await page.evaluate(
        """
        async () => {
          const maxScroll = Math.max(
            document.body.scrollHeight,
            document.documentElement.scrollHeight
          ) - window.innerHeight;
          for (const pct of [0.25, 0.5, 0.75, 1.0]) {
            window.scrollTo({ top: Math.max(0, maxScroll * pct), behavior: 'auto' });
            await new Promise((r) => setTimeout(r, 400));
          }
        }
        """
    )


async def form_interaction(page, context: Dict[str, Any]) -> None:
    scenario_id = str(context.get("scenario_id") or "")
    parsed = parse_form_tracking_scenario(scenario_id) or {}
    phase = str(parsed.get("phase_key") or parsed.get("phase") or "formstart").lower()
    if phase in {"formsubmit", "submit"}:
        await page.evaluate(
            """
            () => {
              const form = document.querySelector('form');
              if (!form) return;
              const submit = form.querySelector('[type="submit"], button:not([type="button"])');
              if (submit) submit.click();
            }
            """
        )
        return
    await page.evaluate(
        """
        () => {
          const form = document.querySelector('form');
          if (!form) return;
          const el = form.querySelector(
            'input:not([type="hidden"]):not([type="submit"]),textarea,select'
          );
          if (!el) return;
          el.focus();
          el.dispatchEvent(new Event('focus', { bubbles: true }));
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        """
    )


async def search_interaction(page, context: Dict[str, Any]) -> None:
    await page.evaluate(
        """
        () => {
          const input = document.querySelector(
            'input[type="search"], input[name*="search" i], input[id*="search" i], ' +
            'input[placeholder*="search" i], input[aria-label*="search" i]'
          );
          if (!input) return;
          input.focus();
          input.value = 'heal proof query';
          input.dispatchEvent(new Event('input', { bubbles: true }));
          const form = input.closest('form');
          if (form) {
            const submit = form.querySelector('[type="submit"], button:not([type="button"])');
            if (submit) {
              submit.click();
              return;
            }
            form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
            return;
          }
          input.dispatchEvent(
            new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', bubbles: true })
          );
        }
        """
    )


async def hover_interaction(page, context: Dict[str, Any]) -> None:
    element = context.get("element_context") or {}
    selector = str(element.get("placement_id") or element.get("selector") or "").strip()
    if selector:
        await page.hover(selector, timeout=5000)
        return
    await page.evaluate(
        """
        () => {
          const candidates = Array.from(
            document.querySelectorAll('a[href], button, [role="button"], [title], img')
          );
          const target = candidates.find((el) => {
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
          });
          if (!target) return;
          target.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
          target.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
        }
        """
    )


async def video_interaction(page, context: Dict[str, Any]) -> None:
    await page.evaluate(
        """
        () => {
          const video = document.querySelector('video');
          if (video) {
            video.play().catch(() => {});
            return;
          }
          const playBtn = document.querySelector(
            '[aria-label*="play" i], [class*="play" i], button[data-action="play"], .play-button'
          );
          if (playBtn) playBtn.click();
        }
        """
    )


async def neutral_scroll_interaction(page, context: Dict[str, Any]) -> None:
    """Minimal scroll for negative-control checks — must not trigger row-specific events."""
    await page.evaluate("() => window.scrollTo(0, Math.min(200, document.body.scrollHeight * 0.1))")
