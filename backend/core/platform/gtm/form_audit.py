"""Playwright helpers and scenario builders for GTM form lifecycle audits."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from core.platform.gtm.form_events import (
    GTM_FORM_PHASE_COMPLETE,
    GTM_FORM_PHASE_LOAD,
    GTM_FORM_PHASE_START,
    GTM_FORM_PHASE_VALIDATION,
    GTM_FORM_PHASE_CANONICAL_EVENT,
    GTM_FORM_SCENARIO_IDS,
    detect_form_phase_in_hits,
    extract_ga4_form_label,
    find_form_phase_events,
    first_form_phase_event_name,
)
from core.interaction.probes.tracking_wait import wait_until_tracking


LABEL_EL_EL_TAGNAME = "el => el.tagName"

FORM_GA4_WAIT_MS = 10000
FORM_GA4_WAIT_STEP_MS = 200


async def gtm_submit_form(form) -> None:
    """Click a visible submit control or call requestSubmit/submit on the form."""
    submit = form.locator(
        "button[type='submit'], input[type='submit'], button:not([type])"
    )
    try:
        if await submit.count() > 0:
            first = submit.first
            if await first.is_visible(timeout=1000):
                await first.click(timeout=3000)
                return
    except Exception:
        pass
    try:
        await form.evaluate(
            """(el) => {
              if (typeof el.requestSubmit === 'function') el.requestSubmit();
              else el.submit();
            }"""
        )
    except Exception:
        pass


async def gtm_fill_form_for_complete(form) -> None:
    """Fill visible inputs with benign test values so a valid submit can fire."""
    fields = form.locator(
        "input:not([type='hidden']):not([type='submit']):not([type='button']), "
        "textarea, select"
    )
    count = await fields.count()
    for index in range(count):
        field = fields.nth(index)
        try:
            if not await field.is_visible(timeout=500) or await field.is_disabled():
                continue
            tag = ((await field.evaluate(LABEL_EL_EL_TAGNAME)) or "").lower()
            ftype = ((await field.get_attribute("type")) or "").lower()
            if tag == "select":
                try:
                    await field.select_option(index=1)
                except Exception:
                    await field.select_option(index=0)
            elif ftype == "email":
                await field.fill("audit@example.com")
            elif ftype in {"tel", "phone"}:
                await field.fill("5551234567")
            elif ftype == "checkbox":
                try:
                    if not await field.is_checked():
                        await field.check()
                except Exception:
                    await field.click()
            elif ftype == "radio":
                try:
                    if not await field.is_checked():
                        await field.check()
                except Exception:
                    await field.click()
            elif ftype == "number":
                await field.fill("42")
            elif tag == "textarea":
                await field.fill("Automated audit test message.")
            else:
                await field.fill("Audit Test User")
        except Exception:
            continue


async def gtm_wait_for_ga4(
    page,
    wait_ms: int = FORM_GA4_WAIT_MS,
    *,
    hits_accessor: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    phase: Optional[str] = None,
    step_ms: int = FORM_GA4_WAIT_STEP_MS,
) -> None:
    """Wait up to ``wait_ms`` for GA4 traffic after a form action.

    When ``hits_accessor`` + ``phase`` are provided, early-exits once
    ``detect_form_phase_in_hits`` finds the expected event (same idea as GTM CTA).
    """
    max_seconds = max(0.0, float(wait_ms) / 1000.0)
    step_seconds = max(0.05, float(step_ms) / 1000.0)

    if hits_accessor is not None and phase:
        def _seen() -> bool:
            try:
                hits = hits_accessor() or []
            except Exception:
                hits = []
            return detect_form_phase_in_hits(list(hits), phase)

        await wait_until_tracking(
            _seen,
            max_seconds=max_seconds,
            step_seconds=step_seconds,
        )
    else:
        # Blind settle (legacy callers); still capped at wait_ms.
        await wait_until_tracking(
            lambda: False,
            max_seconds=max_seconds,
            step_seconds=step_seconds,
        )

    try:
        await page.wait_for_load_state("networkidle", timeout=3000)
    except Exception:
        pass


def build_gtm_form_phase_scenario(
    *,
    phase: str,
    page_label: str,
    detected: bool,
    evidence: List[str],
    details_extra: str = "",
    forms_detected: int = 0,
) -> Dict[str, Any]:
    """Build one GTM form lifecycle scenario row."""
    scenario_id = GTM_FORM_SCENARIO_IDS.get(phase, f"gtm_form_{phase}")
    canonical = GTM_FORM_PHASE_CANONICAL_EVENT.get(phase, phase)
    titles = {
        GTM_FORM_PHASE_LOAD: "GA4 formLoad detected",
        GTM_FORM_PHASE_START: "GA4 formStart detected",
        GTM_FORM_PHASE_VALIDATION: "GA4 formValidationError detected",
        GTM_FORM_PHASE_COMPLETE: "GA4 formComplete / formSubmitted detected",
    }
    recommendations = {
        GTM_FORM_PHASE_LOAD: (
            "Form load is tracked; ensure it fires for each visible lead/contact form on page load."
            if detected
            else "Configure GTM/GA4 to fire formLoad when a form is present on the page."
        ),
        GTM_FORM_PHASE_START: (
            "Form start is tracked; ensure it fires consistently across lead/important forms."
            if detected
            else "Configure GTM/GA4 to fire formStart on first interaction (focus/input/change)."
        ),
        GTM_FORM_PHASE_VALIDATION: (
            "Form validation errors are tracked in GA4."
            if detected
            else "Configure GTM/GA4 to fire formValidationError when required fields fail validation on submit."
        ),
        GTM_FORM_PHASE_COMPLETE: (
            "Successful form completion/submit is tracked in GA4."
            if detected
            else "Configure GTM/GA4 to fire formComplete or formSubmitted after a successful submission."
        ),
    }
    status = "PASS" if detected else "FAIL"
    base_detail = (
        f"[{page_label}] GA4 {canonical} was detected."
        if detected
        else f"[{page_label}] No GA4 {canonical} was detected."
    )
    if details_extra:
        base_detail = f"{base_detail} {details_extra}".strip()

    row: Dict[str, Any] = {
        "scenario_id": scenario_id,
        "scenario_title": titles.get(phase, f"GA4 {canonical} detected"),
        "status": status,
        "evidence": evidence,
        "details": base_detail,
        "recommendation": recommendations.get(phase, ""),
        "interaction_filter_key": "form",
    }
    if not detected:
        row["reason_code"] = "no_tracking_request"
        row["miss_reason"] = base_detail
    if forms_detected:
        row["element_metadata"] = {"forms_detected": forms_detected, "phase": canonical}
    return row


async def simulate_form_start_on_field(
    form,
    first_field,
    page,
    *,
    hits_accessor: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    phase: Optional[str] = None,
) -> None:
    """Simulate first-field interaction to trigger formStart."""
    try:
        await first_field.click(timeout=2000)
    except Exception:
        await first_field.focus()

    try:
        tag = ((await first_field.evaluate(LABEL_EL_EL_TAGNAME)) or "").lower()
    except Exception:
        tag = ""
    ftype = ""
    try:
        ftype = ((await first_field.get_attribute("type")) or "").lower()
    except Exception:
        ftype = ""

    try:
        if tag == "select":
            try:
                await first_field.select_option(index=1)
            except Exception:
                await first_field.select_option(index=0)
        elif ftype in {"checkbox", "radio"}:
            try:
                if not await first_field.is_checked():
                    await first_field.check()
                else:
                    await first_field.uncheck()
                    await first_field.check()
            except Exception:
                await first_field.click()
        else:
            await first_field.type("test", delay=80)
    except Exception:
        pass

    try:
        fields = form.locator(
            "input:not([type='hidden']):not([type='submit']):not([type='button']), "
            "textarea, select"
        )
        if await fields.count() >= 2:
            fld2 = fields.nth(1)
            if await fld2.is_visible(timeout=800) and not await fld2.is_disabled():
                await fld2.click(timeout=2000)
                t2 = ((await fld2.get_attribute("type")) or "").lower()
                tag2 = ((await fld2.evaluate(LABEL_EL_EL_TAGNAME)) or "").lower()
                if tag2 == "select":
                    try:
                        await fld2.select_option(index=1)
                    except Exception:
                        await fld2.select_option(index=0)
                elif t2 in {"checkbox", "radio"}:
                    try:
                        if not await fld2.is_checked():
                            await fld2.check()
                    except Exception:
                        await fld2.click()
                else:
                    await fld2.type("audit@example.com", delay=60)
    except Exception:
        pass

    await gtm_wait_for_ga4(
        page,
        hits_accessor=hits_accessor,
        phase=phase or GTM_FORM_PHASE_START,
    )
