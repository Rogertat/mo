"""Playwright page interaction scripts per coarse heal bucket."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from core.heal.launch.core.scenario_registry import parse_form_tracking_scenario

InteractionFn = Callable[[Any, Dict[str, Any]], Awaitable[None]]


class MissingElementContextError(RuntimeError):
    """Raised when click/hover proof has no healed selector (Phase 5)."""

    reason = "missing_element_context"

    def __init__(self, message: str = "missing_element_context") -> None:
        super().__init__(message)


def _allow_generic_click() -> bool:
    try:
        from env_defaults import env_heal_proof_allow_generic_click

        return bool(env_heal_proof_allow_generic_click())
    except Exception:
        return False


def _allow_side_effects() -> bool:
    try:
        from env_defaults import env_heal_proof_allow_side_effects

        return bool(env_heal_proof_allow_side_effects())
    except Exception:
        return False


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


async def _trusted_selector_click(page, selector: str, *, label: str = "") -> bool:
    """Click via page.locator so Launch Core Click sees a trusted user gesture.

    Synthetic ``dispatchEvent(MouseEvent)`` often does **not** fire Adobe Launch
    Core Click rules (isTrusted=false). CDP ``el.click()`` / Playwright
    ``locator.click()`` match a real user gesture; heal proof uses CDP only.
    """
    selector = str(selector or "").strip()
    if not selector:
        return False
    label = str(label or "").strip()
    locator_fn = getattr(page, "locator", None)
    try:
        if callable(locator_fn):
            loc = locator_fn(selector)
            if label:
                filter_fn = getattr(loc, "filter", None)
                if callable(filter_fn):
                    try:
                        filtered = filter_fn(has_text=label)
                        count_fn = getattr(filtered, "count", None)
                        if callable(count_fn) and int(await count_fn()) > 0:
                            await filtered.first.click(
                                timeout=5000, force=True, prevent_navigation=True
                            )
                            return True
                    except Exception:  # noqa: BLE001
                        pass
            count_fn = getattr(loc, "count", None)
            if callable(count_fn) and int(await count_fn()) <= 0:
                return False
            await loc.first.click(timeout=5000, force=True, prevent_navigation=True)
            return True
        click_fn = getattr(page, "click", None)
        if callable(click_fn):
            await click_fn(selector, timeout=5000)
            return True
    except Exception:  # noqa: BLE001
        return False
    return False


async def gesture_interaction(page, context: Dict[str, Any]) -> None:
    """Replay a real swipe/drag so custom-code gesture heals fire during proof."""
    from core.heal.gesture_proof import perform_proof_gesture

    await perform_proof_gesture(page, context if isinstance(context, dict) else {})


async def click_interaction(page, context: Dict[str, Any]) -> None:
    scenario_id = str(context.get("scenario_id") or "").strip().lower()
    filter_key = str(context.get("interaction_filter_key") or "").strip().lower()
    element = context.get("element_context") or {}
    if not isinstance(element, dict):
        element = {}

    # Prefer heal-scoped CSS (auth/phone family selectors). Never treat placement_id
    # tokens like "card_listing" as querySelector targets.
    from core.heal.launch.core.launch_rule_scope import (
        is_feedback_impression_interaction,
        is_gesture_interaction,
        resolve_element_selector_for_heal,
    )

    if is_gesture_interaction(filter_key) or "swipe" in scenario_id:
        await gesture_interaction(page, context)
        return

    element_for_selector = {
        **element,
        "selector": str(
            context.get("element_selector")
            or element.get("selector")
            or element.get("css_selector")
            or element.get("element_selector")
            or ""
        ).strip(),
    }
    selector = resolve_element_selector_for_heal(filter_key, element_for_selector)
    label = str(
        element.get("control_label")
        or element.get("text")
        or element.get("aria_label")
        or ""
    ).strip()

    # Toast / status heals use enters-viewport: bring (or seed) the surface into view
    # instead of clicking — matching the "Comment submitted" appearance UX.
    if is_feedback_impression_interaction(filter_key) and selector:
        await page.evaluate(
            """
            (sel) => {
              let el = null;
              try { el = document.querySelector(sel); } catch (e) {}
              if (!el) {
                el = document.createElement('div');
                el.className = 'toast notification';
                el.setAttribute('role', 'status');
                el.setAttribute('aria-live', 'polite');
                el.textContent = 'Heal proof toast';
                el.style.cssText =
                  'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);'
                  + 'z-index:99999;padding:12px 16px;background:#0b3d91;color:#fff;';
                document.body.appendChild(el);
              } else {
                el.scrollIntoView({ block: 'center', inline: 'nearest' });
              }
            }
            """,
            selector,
        )
        wait_fn = getattr(page, "wait_for_timeout", None)
        if callable(wait_fn):
            await wait_fn(800)
        else:
            import asyncio

            await asyncio.sleep(0.8)
        return

    if selector:
        if await _trusted_selector_click(page, selector, label=label):
            return
        # Fallback for non-Playwright page adapters used in unit tests.
        clicked = await page.evaluate(
            """
            (sel) => {
              let all = [];
              try { all = Array.from(document.querySelectorAll(sel)); } catch (e) { return false; }
              const target = all.find((node) => {
                const r = node.getBoundingClientRect();
                const st = window.getComputedStyle(node);
                return r.width > 0 && r.height > 0 && st.display !== 'none' && st.visibility !== 'hidden';
              }) || all[0];
              if (!target) return false;
              target.scrollIntoView({ block: 'center', inline: 'nearest' });
              if (target.tagName === 'A') {
                target.addEventListener('click', (evt) => { evt.preventDefault(); }, { capture: true, once: true });
              }
              target.click();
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

    if _allow_generic_click():
        await page.evaluate(_GENERIC_CLICK_SCRIPT)
        return
    raise MissingElementContextError("missing_element_context")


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

    allow_commit = _allow_side_effects()
    if phase in {"formsubmit", "submit"}:
        await page.evaluate(
            """
            (allowCommit) => {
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
              if (!allowCommit) {
                form.addEventListener('submit', (e) => e.preventDefault(), { once: true });
                form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
                return;
              }
              const submit = form.querySelector('[type="submit"], button:not([type="button"])');
              if (submit) submit.click();
              else if (typeof form.requestSubmit === 'function') form.requestSubmit();
            }
            """,
            allow_commit,
        )
        return
    if phase in {"fielderror", "formvalidationerror", "validation"}:
        await page.evaluate(
            """
            (allowCommit) => {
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
              if (!allowCommit) {
                form.addEventListener('submit', (e) => e.preventDefault(), { once: true });
                form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
                return;
              }
              const submit = form.querySelector('[type="submit"], button:not([type="button"])');
              if (submit) submit.click();
              else if (typeof form.requestSubmit === 'function') form.requestSubmit();
            }
            """,
            allow_commit,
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
    allow_commit = _allow_side_effects()
    await page.evaluate(
        """
        (allowCommit) => {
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
            if (!allowCommit) {
              form.addEventListener('submit', (e) => e.preventDefault(), { once: true });
              form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
              return;
            }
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
        """,
        allow_commit,
    )


async def hover_interaction(page, context: Dict[str, Any]) -> None:
    """Hover the healed control with a trusted CDP mouse move.

    Prefer a live-DOM id / production selector, then the family CSS pattern.
    Family selectors like ``[aria-haspopup]`` make ``querySelector`` hit the *first*
    dropdown on the page — often not ``Products ▾`` — so Core Hover never fires and
    proof reports ``network_beacon: False`` even when a manual hover works.
    Pass ``prefer_label`` so CDP hover picks the audit control by text/aria.
    """
    element = context.get("element_context") or {}
    if not isinstance(element, dict):
        element = {}
    from core.heal.launch.core.launch_rule_scope import (
        element_id_selector,
        is_audit_stamp_selector,
        resolve_element_selector_for_heal,
    )

    filter_key = str(context.get("interaction_filter_key") or "").strip().lower()
    label = str(
        element.get("control_label")
        or element.get("text")
        or element.get("aria_label")
        or element.get("inner_text")
        or ""
    ).strip()
    # Strip decorative glyphs from audit labels (e.g. "Products ▾").
    label_for_match = (
        label.replace("▾", " ").replace("▼", " ").replace("▾", " ").strip()
    )
    label_for_match = " ".join(label_for_match.split()) or label

    specific = str(
        element.get("selector")
        or element.get("element_selector")
        or element.get("css_selector")
        or ""
    ).strip()
    if specific and is_audit_stamp_selector(specific):
        specific = ""

    id_sel = element_id_selector(element)
    family = resolve_element_selector_for_heal(
        filter_key,
        {
            **element,
            "selector": specific,
        },
    )
    selector = id_sel or specific or family
    if not selector:
        placement = str(element.get("placement_id") or "").strip()
        if placement.startswith(".") or placement.startswith("#") or " " in placement or "[" in placement:
            selector = placement

    if selector:
        try:
            await page.hover(selector, timeout=5000, prefer_label=label_for_match)
        except TypeError:
            await page.hover(selector, timeout=5000)
        return
    if _allow_generic_click():
        # Prefer page.hover (trusted CDP mouseMoved) — synthetic MouseEvent is isTrusted=false
        # and Launch Core Hover will not fire.
        generic = 'a[href], button, [role="button"], [title], img'
        hover_fn = getattr(page, "hover", None)
        if callable(hover_fn):
            try:
                await hover_fn(generic, timeout=5000, prefer_label=label_for_match)
                return
            except TypeError:
                try:
                    await hover_fn(generic, timeout=5000)
                    return
                except Exception:
                    pass
            except Exception:
                pass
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
        return
    raise MissingElementContextError("missing_element_context")


async def video_interaction(page, context: Dict[str, Any]) -> None:
    allow_commit = _allow_side_effects()
    await page.evaluate(
        """
        (allowCommit) => {
          const video = document.querySelector('video');
          if (video) {
            try { video.muted = true; } catch (e) {}
            const playPromise = video.play();
            if (playPromise && typeof playPromise.catch === 'function') {
              playPromise.catch(() => {});
            }
            if (!allowCommit) {
              setTimeout(() => { try { video.pause(); } catch (e) {} }, 250);
            }
            return;
          }
          if (!allowCommit) return;
          const playBtn = document.querySelector(
            '[aria-label*="play" i], [class*="play" i], button[data-action="play"], .play-button'
          );
          if (playBtn) playBtn.click();
        }
        """,
        allow_commit,
    )


async def neutral_scroll_interaction(page, context: Dict[str, Any]) -> None:
    """Minimal scroll for negative-control checks — must not trigger row-specific events."""
    await page.evaluate("() => window.scrollTo(0, Math.min(200, document.body.scrollHeight * 0.1))")
