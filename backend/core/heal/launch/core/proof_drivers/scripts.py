"""Playwright page interaction scripts per coarse heal bucket."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from core.heal.launch.core.scenario_registry import parse_form_tracking_scenario

InteractionFn = Callable[[Any, Dict[str, Any]], Awaitable[None]]

_CLICK_PHONE_SCRIPT = """
() => {
  const links = Array.from(document.querySelectorAll('a[href^="tel:"], a[href*="tel:"]'));
  const target = links.find((el) => {
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  });
  if (!target) return false;
  target.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
  return true;
}
"""

_CLICK_WHATSAPP_SCRIPT = """
() => {
  const links = Array.from(document.querySelectorAll('a[href]'));
  const target = links.find((el) => {
    const href = String(el.getAttribute('href') || '').toLowerCase();
    if (!href.includes('whatsapp') && !href.includes('wa.me')) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  });
  if (!target) return false;
  target.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
  return true;
}
"""

_GENERIC_CLICK_SCRIPT = """
() => {
  const candidates = Array.from(
    document.querySelectorAll('button, a[href], [role="button"], input[type="submit"]')
  );
  const target = candidates.find((el) => {
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  });
  if (!target) return false;
  target.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
  return true;
}
"""


async def page_load_interaction(page, context: Dict[str, Any]) -> None:
    """Reload the page to capture pageload beacons."""
    await page.reload(wait_until="domcontentloaded", timeout=45000)


async def click_interaction(page, context: Dict[str, Any]) -> None:
    scenario_id = str(context.get("scenario_id") or "").strip().lower()
    filter_key = str(context.get("interaction_filter_key") or "").strip().lower()
    element = context.get("element_context") or {}
    if not isinstance(element, dict):
        element = {}

    # Prefer heal-scoped CSS (auth/phone family selectors). Never treat placement_id
    # tokens like "card_listing" as querySelector targets.
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    element_for_selector = {
        **element,
        "selector": str(
            context.get("element_selector")
            or element.get("selector")
            or element.get("element_selector")
            or ""
        ).strip(),
    }
    selector = resolve_element_selector_for_heal(filter_key, element_for_selector)

    if selector:
        clicked = await page.evaluate(
            """
            (sel) => {
              const all = Array.from(document.querySelectorAll(sel));
              const target = all.find((node) => {
                const r = node.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
              }) || all[0];
              if (!target) return false;
              target.dispatchEvent(
                new MouseEvent('click', { bubbles: true, cancelable: true, view: window })
              );
              return true;
            }
            """,
            selector,
        )
        if clicked:
            return

    if scenario_id == "click_to_phone_tracking" or filter_key == "click_phone":
        clicked = await page.evaluate(_CLICK_PHONE_SCRIPT)
        if clicked:
            return
    if scenario_id == "click_to_whatsapp_tracking" or filter_key == "click_whatsapp":
        clicked = await page.evaluate(_CLICK_WHATSAPP_SCRIPT)
        if clicked:
            return

    await page.evaluate(_GENERIC_CLICK_SCRIPT)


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
    filter_key = str(context.get("interaction_filter_key") or "").strip().lower()
    element_selector = str(context.get("element_selector") or "").strip()
    parsed = parse_form_tracking_scenario(scenario_id) or {}
    phase = str(parsed.get("phase_key") or parsed.get("phase") or "formstart").lower()

    # Input / selection-change: prefer family/element CSS and fire change (not form focus).
    input_keys = {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
        "sort_selection",
        "multi_select_dropdown",
    }
    if (
        filter_key in input_keys
        or any(tok in scenario_id for tok in input_keys)
        or "input" in str(context.get("category") or "").lower()
        or "selection" in str(context.get("category") or "").lower()
    ):
        from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

        meta = context.get("element_metadata")
        meta = meta if isinstance(meta, dict) else {}
        selector = element_selector or resolve_element_selector_for_heal(filter_key, meta)
        await page.evaluate(
            """
            (sel) => {
              const pick = () => {
                if (sel) {
                  try {
                    const hit = document.querySelector(sel);
                    if (hit) return hit;
                  } catch (e) {}
                }
                return document.querySelector(
                  'input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select'
                );
              };
              const el = pick();
              if (!el) return;
              if (el.type === 'checkbox' || el.type === 'radio') {
                el.checked = true;
              } else if (el.type === 'file') {
                // Do not set files (PII / browser security); still fire change for listeners.
              } else if (el.tagName === 'SELECT') {
                if (el.options && el.options.length > 1) el.selectedIndex = 1;
              } else if (!el.value) {
                el.value = el.type === 'email' ? 'test@example.com' : 'test';
              }
              el.dispatchEvent(new Event('input', { bubbles: true }));
              el.dispatchEvent(new Event('change', { bubbles: true }));
            }
            """,
            selector,
        )
        return

    if phase in {"formsubmit", "submit"}:
        await page.evaluate(
            """
            () => {
              const form = document.querySelector('form');
              if (!form) return;
              const inputs = form.querySelectorAll(
                'input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select'
              );
              inputs.forEach((input) => {
                if (input.type === 'email') input.value = 'test@example.com';
                else if (input.type === 'tel') input.value = '1234567890';
                else if (input.tagName === 'SELECT') {
                  if (input.options && input.options.length > 1) input.selectedIndex = 1;
                } else if (input.type === 'checkbox' || input.type === 'radio') {
                  input.checked = true;
                } else if (!input.value) {
                  input.value = 'test value';
                }
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
              });
              const submit = form.querySelector('[type="submit"], button:not([type="button"])');
              if (submit) submit.click();
              else if (typeof form.requestSubmit === 'function') form.requestSubmit();
            }
            """
        )
        return
    if phase in {"fielderror", "formvalidationerror", "validation"}:
        await page.evaluate(
            """
            () => {
              const form = document.querySelector('form');
              if (!form) return;
              const required = form.querySelectorAll(
                'input[required],textarea[required],select[required]'
              );
              const targets = required.length
                ? required
                : form.querySelectorAll(
                    'input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select'
                  );
              targets.forEach((el) => {
                if (el.type === 'checkbox' || el.type === 'radio') el.checked = false;
                else el.value = '';
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.dispatchEvent(new Event('invalid', { bubbles: true }));
              });
              const submit = form.querySelector('[type="submit"], button:not([type="button"])');
              if (submit) submit.click();
              else if (typeof form.requestSubmit === 'function') form.requestSubmit();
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
