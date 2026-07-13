"""Authentication interaction probes (login, signup, password toggle, OTP, forgot, social)."""

from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

AUTH_SUBTYPE_KEYS = frozenset(
    {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "login": "form:has(input[type='password'])",
    "signup": (
        "form:has(input[type='password']):has(input[name*='name' i], input[id*='name' i], "
        "input[name*='register' i], input[autocomplete='name']), "
        "form[id*='regist' i]:has(input[type='password']), "
        "form[class*='regist' i]:has(input[type='password']), "
        "form[id*='signup' i]:has(input[type='password'])"
    ),
    "password_toggle": (
        "button[aria-label*='password' i], [class*='password-toggle'], "
        "[class*='show-password'], [class*='hide-password']"
    ),
    "otp_verification": (
        "input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], "
        "input[name*='otp' i], input[id*='otp' i], [class*='otp'] input"
    ),
    "forgot_password": (
        "a[href*='forgot' i], button:has-text('Forgot'), "
        "a:has-text('Forgot password'), a:has-text('Forgot Password')"
    ),
    "social_login": (
        "button[aria-label*='Google' i], button[aria-label*='Facebook' i], "
        "button[aria-label*='Apple' i], [class*='social-login'], "
        "a[href*='oauth'], button:has-text('Continue with')"
    ),
}

_SCENARIO_IDS = {
    "login": "login_tracking",
    "signup": "signup_tracking",
    "password_toggle": "password_toggle_tracking",
    "otp_verification": "otp_verification_tracking",
    "forgot_password": "forgot_password_tracking",
    "social_login": "social_login_tracking",
}

_SIGNUP_HINT = re.compile(r"\b(sign\s*up|register|create\s*account|join)\b", re.I)
_LOGIN_HINT = re.compile(r"\b(log\s*in|sign\s*in)\b", re.I)

InteractBuilder = Callable[[Any, str], Callable[[], Awaitable[None]]]


def is_signup_form_label(text: str) -> bool:
    """Return True when form context text suggests registration."""
    return bool(_SIGNUP_HINT.search(text or ""))


def is_login_form_label(text: str) -> bool:
    """Return True when form context text suggests login."""
    return bool(_LOGIN_HINT.search(text or ""))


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
        scenario_id=_SCENARIO_IDS.get(subtype_key, "auth_tracking"),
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
    label_resolver=None,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} auth control"
            if label_resolver:
                resolved = await label_resolver(control, control_label)
                if resolved is None:
                    continue
                control_label = resolved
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
            logger.debug("Auth probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


def auth_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    return subtype_keys_for_scope(AUTH_SUBTYPE_KEYS, scope_runner)


async def run_auth_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Run authentication subtype probes gated by interaction_scope."""
    if page is None:
        return []

    subtypes = auth_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in AUTH_SUBTYPE_KEYS}

    async def _login_label_resolver(control, default_label: str) -> Optional[str]:
        context = await control.evaluate(
            """el => {
                const form = el.closest('form');
                const text = (form ? form.innerText : el.innerText) || '';
                return text.slice(0, 200);
            }"""
        )
        if is_signup_form_label(str(context or "")):
            return None
        return default_label or "Login form"

    async def _signup_label_resolver(control, default_label: str) -> Optional[str]:
        context = await control.evaluate(
            """el => {
                const form = el.closest('form');
                const text = (form ? form.innerText : el.innerText) || '';
                return text.slice(0, 200);
            }"""
        )
        text = str(context or "")
        if is_signup_form_label(text) or "name" in text.lower():
            return default_label or "Signup form"
        return None

    def _form_focus_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            field = target.locator(
                "input[type='email'], input[type='text'], input[type='password']"
            ).first
            try:
                if await field.is_visible():
                    await field.focus(timeout=3000)
                    return
            except Exception:
                pass
            await target.click(timeout=3000)

        return _action

    def _form_submit_interact(target, _tag=""):
        """Click the form's submit control with the actual submission suppressed.

        Ground truth (docs/aep-interaction-call-log/, 2026-07-12): real-world auth tracking
        fires web.webinteraction.linkClicks on the submit CLICK — field focus fires nothing,
        even on Adobe's own Luma demo. Credentials are never typed, and a one-shot capture
        preventDefault stops any empty POST from reaching the site's auth endpoint while the
        site's click/submit handlers and alloy's automatic click collection still run.
        """

        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            try:
                await target.evaluate(
                    "form => form.addEventListener("
                    "'submit', e => e.preventDefault(), {capture: true, once: true})"
                )
            except Exception:
                pass
            submit = target.locator("button[type='submit'], input[type='submit']").first
            try:
                if await submit.is_visible():
                    await submit.click(timeout=3000)
                    return
            except Exception:
                pass
            await target.click(timeout=3000)

        return _action

    def _click_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    def _password_toggle_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            pwd = page.locator("input[type='password']").first
            type_before = None
            try:
                if await pwd.is_visible():
                    type_before = await pwd.get_attribute("type")
            except Exception:
                pass
            await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(300)
            except Exception:
                pass
            if type_before:
                try:
                    type_after = await pwd.get_attribute("type")
                    if type_after == type_before:
                        await target.click(timeout=3000)
                except Exception:
                    pass

        return _action

    def _otp_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.focus(timeout=3000)
            await target.fill("1", timeout=3000)
            try:
                await page.wait_for_timeout(300)
            except Exception:
                pass
            # OTP VERIFICATION is the submit step, not the typing: after entering a digit,
            # click the verify control so click-shaped contracts (and click rules) can
            # fire. focus/fill stays first — Launch/GTM contracts assert the focus phase.
            # Only the button is clicked; digits never leave the page (2026-07-13
            # backlog-13 alignment).
            try:
                verify = page.locator(
                    "button[id*='verify' i], button[class*='verify' i], "
                    "button[id*='otp' i], [class*='otp' i] button, "
                    "form[id*='otp' i] [type='submit']"
                ).first
                if await verify.is_visible():
                    await verify.click(timeout=3000)
            except Exception:
                pass

        return _action

    subtype_runners = {
        "login": lambda: _run_selector_subtype(
            page,
            subtype_key="login",
            selector=_SUBTYPE_SELECTORS["login"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_form_submit_interact,
            label_resolver=_login_label_resolver,
        ),
        "signup": lambda: _run_selector_subtype(
            page,
            subtype_key="signup",
            selector=_SUBTYPE_SELECTORS["signup"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_form_submit_interact,
            label_resolver=_signup_label_resolver,
        ),
        "password_toggle": lambda: _run_selector_subtype(
            page,
            subtype_key="password_toggle",
            selector=_SUBTYPE_SELECTORS["password_toggle"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_password_toggle_interact,
        ),
        "otp_verification": lambda: _run_selector_subtype(
            page,
            subtype_key="otp_verification",
            selector=_SUBTYPE_SELECTORS["otp_verification"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_otp_interact,
        ),
        "forgot_password": lambda: _run_selector_subtype(
            page,
            subtype_key="forgot_password",
            selector=_SUBTYPE_SELECTORS["forgot_password"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
        ),
        "social_login": lambda: _run_selector_subtype(
            page,
            subtype_key="social_login",
            selector=_SUBTYPE_SELECTORS["social_login"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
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
        subtype_keys=AUTH_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )
    return scenarios
