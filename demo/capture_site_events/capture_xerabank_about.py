#!/usr/bin/env python3
"""
Demo: capture adobeDataLayer / dataLayer events + heal extract fields.

Reuses the same Playwright init hook as the audit backend
(core.audit.data_layer_hook.AUDIT_DATA_LAYER_HOOK_SCRIPT).

Phases:
  page_load | click | dropdown | form

Also writes a heal-oriented extract (element_context + observed pushes +
contract sketch) under ./logs/

Usage:

  cd backend
  python ../demo/capture_site_events/capture_xerabank_about.py \\
    --url https://xerabank.xerago.com/contact.html \\
    --phases form,dropdown
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_DIR = SCRIPT_DIR / "logs"
REPO_ROOT = SCRIPT_DIR.parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

DEFAULT_URL = "https://xerabank.xerago.com/about.html"

# Same noise families the heal observed-contract path skips.
_GTM_NOISE = frozenset({"gtm.js", "gtm.dom", "gtm.load", "gtm.scrollDepth", "gtm.click"})
_SCROLL_NOISE = frozenset({"scrollinteraction", "scrolldepth", "scroll", "scroll_depth"})
_PAGE_NOISE = frozenset({"pageload", "pageview", "page_view"})

_PHASE_ALLOW: Dict[str, Set[str]] = {
    "form": {
        "formstart",
        "form_start",
        "formload",
        "form_load",
        "formsubmit",
        "form_submit",
        "formcomplete",
        "form_complete",
        "formvalidationerror",
        "inputinteraction",
    },
    "dropdown": {"inputinteraction", "clickinteraction"},
    "click": {"clickinteraction", "internalcampaignclick", "cta_click", "click"},
    "page_load": {"pageload", "pageview", "page_view"},
}

_DESCRIBE_ELEMENT_JS = """(el) => {
  if (!el) return null;
  const absXPath = (node) => {
    if (!node || node.nodeType !== 1) return "";
    if (node.id) return `//*[@id="${node.id}"]`;
    const parts = [];
    while (node && node.nodeType === 1 && node !== document.body) {
      let ix = 1;
      let sib = node.previousElementSibling;
      while (sib) {
        if (sib.tagName === node.tagName) ix += 1;
        sib = sib.previousElementSibling;
      }
      parts.unshift(node.tagName.toLowerCase() + `[${ix}]`);
      node = node.parentElement;
    }
    return "/" + parts.join("/");
  };
  const cssPath = (node) => {
    if (!node || node.nodeType !== 1) return "";
    if (node.id) return `#${CSS.escape(node.id)}`;
    const name = (node.getAttribute("name") || "").trim();
    const tag = node.tagName.toLowerCase();
    if (name) return `${tag}[name="${name}"]`;
    const type = (node.getAttribute("type") || "").trim();
    if (type && (tag === "input" || tag === "button")) {
      const cls = (node.className && typeof node.className === "string")
        ? "." + node.className.trim().split(/\\s+/).slice(0, 2).join(".")
        : "";
      return `${tag}[type="${type}"]${cls}`;
    }
    const parts = [];
    let cur = node;
    let depth = 0;
    while (cur && cur.nodeType === 1 && depth < 5 && cur !== document.body) {
      let part = cur.tagName.toLowerCase();
      if (cur.id) {
        parts.unshift(`#${CSS.escape(cur.id)}`);
        break;
      }
      const cls = (cur.className && typeof cur.className === "string")
        ? cur.className.trim().split(/\\s+/).filter(Boolean).slice(0, 2)
        : [];
      if (cls.length) part += "." + cls.map((c) => CSS.escape(c)).join(".");
      const parent = cur.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter(
          (c) => c.tagName === cur.tagName
        );
        if (same.length > 1) {
          part += `:nth-of-type(${same.indexOf(cur) + 1})`;
        }
      }
      parts.unshift(part);
      cur = parent;
      depth += 1;
    }
    return parts.join(" > ");
  };
  const text = ((el.innerText || el.textContent || "") + "").replace(/\\s+/g, " ").trim().slice(0, 120);
  const form = el.closest ? el.closest("form") : null;
  return {
    tag_name: (el.tagName || "").toLowerCase(),
    tag: (el.tagName || "").toLowerCase(),
    id: el.id || "",
    name: el.getAttribute("name") || "",
    type: el.getAttribute("type") || "",
    href: el.getAttribute("href") || "",
    class: (typeof el.className === "string" ? el.className : "") || "",
    text: text,
    control_label: el.getAttribute("aria-label") || text,
    placeholder: el.getAttribute("placeholder") || "",
    aria_label: el.getAttribute("aria-label") || "",
    aria_expanded: el.getAttribute("aria-expanded"),
    aria_haspopup: el.getAttribute("aria-haspopup") || "",
    role: el.getAttribute("role") || "",
    selector: cssPath(el),
    xpath: absXPath(el),
    form_name: form ? (form.getAttribute("name") || form.id || "") : "",
    form_id: form ? (form.id || "") : "",
    form_selector: form ? cssPath(form) : "",
  };
}"""


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _event_name(payload: Any) -> str:
    if not isinstance(payload, dict):
        return type(payload).__name__
    for key in ("event", "eventName", "name", "type"):
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return "(no event key)"


def _norm_event(name: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "", str(name or "").lower())


def _classify_bucket(event_name: str, phase: str) -> str:
    name = _norm_event(event_name)
    if phase == "dropdown":
        return "dropdown"
    if name in _PAGE_NOISE or "pageload" in name or "pageview" in name:
        return "page_load"
    if name in _SCROLL_NOISE or "scroll" in name:
        return "scroll"
    if "form" in name or name == "inputinteraction":
        return "form" if phase != "dropdown" else "dropdown"
    if "click" in name or "campaign" in name or "cta" in name:
        return "click"
    return phase


def _is_noise_for_phase(event_name: str, phase: str) -> bool:
    n = _norm_event(event_name)
    if n in {_norm_event(x) for x in _GTM_NOISE}:
        return True
    if phase in {"form", "dropdown", "click"} and (
        n in _SCROLL_NOISE or n in _PAGE_NOISE or "scroll" in n
    ):
        return True
    allow = _PHASE_ALLOW.get(phase)
    if not allow:
        return False
    # inputInteraction is allowed for form+dropdown; keep only allowlist when filtering
    return n not in allow and not any(a in n for a in allow)


def _leaf_paths(obj: Any, prefix: str = "") -> List[str]:
    paths: List[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "event":
                continue
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, (dict, list)):
                paths.extend(_leaf_paths(value, path))
            else:
                paths.append(path)
    elif isinstance(obj, list) and obj:
        paths.extend(_leaf_paths(obj[0], f"{prefix}[0]" if prefix else "[0]"))
    return paths


def _infer_trigger(phase: str, payload: Dict[str, Any], element: Dict[str, Any]) -> str:
    if phase == "page_load":
        return "pageload"
    if phase == "form":
        action = ""
        if isinstance(payload.get("input"), dict):
            action = str(payload["input"].get("action") or "").lower()
        if _norm_event(_event_name(payload)) in {"formsubmit", "form_submit"}:
            return "submit"
        if action in {"focus", "blur", "change", "input"}:
            return action if action != "input" else "change"
        tag = str(element.get("tag_name") or "").lower()
        if tag == "select":
            return "change"
        return "focus"
    if phase == "dropdown":
        tag = str(element.get("tag_name") or "").lower()
        return "change" if tag == "select" else "click"
    if phase == "click":
        return "click"
    return "click"


def _filter_key_for_phase(phase: str, element: Dict[str, Any], payload: Dict[str, Any]) -> str:
    if phase == "form":
        return "form"
    if phase == "dropdown":
        return "dropdown"
    if phase == "page_load":
        return "page_load"
    href = str(element.get("href") or "").lower()
    if href.startswith("tel:"):
        return "click_phone"
    if "wa.me" in href or "whatsapp" in href:
        return "click_whatsapp"
    subtype = ""
    if isinstance(payload.get("input"), dict):
        subtype = str(payload["input"].get("subtype") or "").lower()
    if "dropdown" in subtype:
        return "dropdown"
    return "button_click"


def _scenario_hint(filter_key: str) -> str:
    return {
        "form": "form_tracking_contact",
        "dropdown": "dropdown_menu_tracking",
        "page_load": "page_load_tracking",
        "click_phone": "click_to_phone_tracking",
        "click_whatsapp": "click_to_whatsapp_tracking",
        "button_click": "button_click_tracking",
    }.get(filter_key, f"{filter_key}_tracking")


async def _describe_element(handle) -> Dict[str, Any]:
    try:
        raw = await handle.evaluate(_DESCRIBE_ELEMENT_JS)
        return dict(raw or {})
    except Exception as exc:
        return {"_describe_error": str(exc)}


async def _read_pushes(page) -> List[Any]:
    try:
        raw = await page.evaluate(
            """() => {
              if (typeof window.__healProofResyncLayers === "function") {
                window.__healProofResyncLayers();
              }
              return Array.isArray(window.__healProofPushes)
                ? JSON.parse(JSON.stringify(window.__healProofPushes))
                : [];
            }"""
        )
        return list(raw or [])
    except Exception as exc:
        return [{"_read_error": str(exc)}]


async def _snapshot_new_pushes(page, before_count: int) -> List[Any]:
    after = await _read_pushes(page)
    if len(after) <= before_count:
        return []
    return after[before_count:]


def _append_records(
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    *,
    page_url: str,
    phase: str,
    action: str,
    pushes: List[Any],
    element_context: Optional[Dict[str, Any]] = None,
    filter_noise: bool = True,
) -> Tuple[int, int]:
    """Append phased records + one heal extract per action. Returns (kept, dropped)."""
    element = dict(element_context or {})
    kept_payloads: List[Dict[str, Any]] = []
    dropped = 0
    for idx, payload in enumerate(pushes, start=1):
        name = _event_name(payload)
        if filter_noise and phase in {"form", "dropdown", "click"} and _is_noise_for_phase(name, phase):
            dropped += 1
            continue
        payload_dict = payload if isinstance(payload, dict) else {"value": payload}
        records.append(
            {
                "seq": len(records) + 1,
                "phase": phase,
                "bucket": _classify_bucket(name, phase),
                "action": action,
                "push_index_in_action": idx,
                "event": name,
                "payload": payload_dict,
                "element_context": element,
            }
        )
        kept_payloads.append(payload_dict)

    if not kept_payloads and not pushes:
        return 0, dropped

    primary = next(
        (p for p in kept_payloads if _event_name(p) not in _GTM_NOISE),
        kept_payloads[0] if kept_payloads else None,
    )
    if primary is None:
        # Still emit extract shell so missing pushes are visible
        filter_key = _filter_key_for_phase(phase, element, {})
        heal_extracts.append(
            {
                "page_url": page_url,
                "interaction_filter_key": filter_key,
                "scenario_id": _scenario_hint(filter_key),
                "gap_code": "needs_audit",
                "status": "no_matching_push",
                "event_trigger_type": _infer_trigger(phase, {}, element),
                "datalayer_event_name": "",
                "beacon_type": "link",
                "element_context": element,
                "observed_pushes": [],
                "noise_pushes_dropped": dropped,
                "expected_datalayer_push": None,
                "required_field_paths": [],
                "heal_ready": False,
                "heal_ready_missing": [
                    "observed_push",
                    "datalayer_event_name",
                    "gap_code_from_audit",
                    "launch_deploy_target",
                ],
                "action": action,
                "phase": phase,
            }
        )
        return 0, dropped

    filter_key = _filter_key_for_phase(phase, element, primary)
    event_name = _event_name(primary)
    required = _leaf_paths(primary)
    missing = []
    if not element.get("selector"):
        missing.append("element_context.selector")
    if not event_name:
        missing.append("datalayer_event_name")
    missing.append("gap_code_from_audit")
    missing.append("launch_deploy_target")

    heal_extracts.append(
        {
            "page_url": page_url,
            "interaction_filter_key": filter_key,
            "scenario_id": _scenario_hint(filter_key),
            "gap_code": "needs_audit",
            "status": "observed_only",
            "event_trigger_type": _infer_trigger(phase, primary, element),
            "datalayer_event_name": event_name,
            "beacon_type": "page" if phase == "page_load" else "link",
            "element_context": element,
            "observed_pushes": kept_payloads,
            "noise_pushes_dropped": dropped,
            "expected_datalayer_push": primary,
            "required_field_paths": required,
            "expected_contract_sketch": {
                "interaction_filter_key": filter_key,
                "platform": "adobe_launch",
                "datalayer_event_name": event_name,
                "datalayer_root": next(
                    (k for k in ("input", "form", "clickInteraction", "scroll", "pageInfo") if k in primary),
                    "",
                ),
                "event_trigger_type": _infer_trigger(phase, primary, element),
                "beacon_type": "page" if phase == "page_load" else "link",
                "required_field_paths": required,
                "expected_datalayer_push": primary,
                "scenario_id": _scenario_hint(filter_key),
            },
            "heal_ready": False,
            "heal_ready_missing": missing,
            "action": action,
            "phase": phase,
        }
    )
    return len(kept_payloads), dropped


async def _goto_quiet(page, url: str, log_lines: List[str]) -> None:
    log_lines.append(f"[nav] goto {url} (settle only; not recorded as a phase)")
    await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    await page.wait_for_timeout(2000)


async def _phase_page_load(
    page,
    url: str,
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    log_lines: List[str],
    *,
    filter_noise: bool,
) -> None:
    log_lines.append(f"[page_load] goto {url}")
    before = len(await _read_pushes(page))
    await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    await page.wait_for_timeout(2500)
    pushes = await _snapshot_new_pushes(page, before)
    kept, dropped = _append_records(
        records,
        heal_extracts,
        page_url=url,
        phase="page_load",
        action="navigation",
        pushes=pushes,
        element_context={"selector": "body", "tag_name": "body", "text": "page"},
        filter_noise=False,
    )
    log_lines.append(f"[page_load] kept {kept} push(es), dropped_noise={dropped}")


async def _phase_dropdown(
    page,
    url: str,
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    log_lines: List[str],
    *,
    max_dropdowns: int = 8,
    filter_noise: bool = True,
) -> None:
    interacted = 0

    selects = await page.query_selector_all("select:visible")
    for sel in selects:
        if interacted >= max_dropdowns:
            break
        try:
            element = await _describe_element(sel)
            name = element.get("name") or element.get("id") or element.get("aria_label") or "select"
            options = await sel.query_selector_all("option")
            if len(options) < 2:
                continue
            before = len(await _read_pushes(page))
            log_lines.append(
                f"[dropdown] native <select> {name!r} selector={element.get('selector')!r}"
            )
            await sel.select_option(index=1)
            await page.wait_for_timeout(1200)
            pushes = await _snapshot_new_pushes(page, before)
            kept, dropped = _append_records(
                records,
                heal_extracts,
                page_url=url,
                phase="dropdown",
                action=f"select:{name}",
                pushes=pushes,
                element_context=element,
                filter_noise=filter_noise,
            )
            log_lines.append(
                f"[dropdown] kept {kept} push(es) for select {name!r} (dropped_noise={dropped})"
            )
            interacted += 1
        except Exception as exc:
            log_lines.append(f"[dropdown] select skipped ({exc})")

    toggle_selectors = [
        "[aria-haspopup='true']:visible",
        "[aria-expanded]:visible",
        "details > summary:visible",
        "button:visible",
        "[role='button']:visible",
        ".dropdown-toggle:visible",
        "nav li > a:visible",
    ]
    seen = set()
    for sel in toggle_selectors:
        if interacted >= max_dropdowns:
            break
        try:
            handles = await page.query_selector_all(sel)
        except Exception:
            continue
        for handle in handles:
            if interacted >= max_dropdowns:
                break
            try:
                element = await _describe_element(handle)
                label = (
                    str(element.get("text") or "").strip()
                    or str(element.get("aria_label") or "").strip()
                    or "(unnamed)"
                )
                label = " ".join(label.split())[:80]
                if not label or label in seen:
                    continue
                label_l = label.lower()
                aria_popup = str(element.get("aria_haspopup") or "").strip()
                aria_exp = element.get("aria_expanded")
                looks_dropdown = bool(aria_popup) or aria_exp is not None
                looks_dropdown = looks_dropdown or label.endswith("?")
                looks_dropdown = looks_dropdown or any(
                    token in label_l
                    for token in ("product", "help", "support", "menu", "dropdown", "more", "account")
                )
                if not looks_dropdown:
                    continue
                href = str(element.get("href") or "").strip().lower()
                if href.startswith("http") or href.endswith(".html") or href in {"/", "/index.html"}:
                    if href and not href.startswith("#"):
                        continue
                box = await handle.bounding_box()
                if not box:
                    continue
                seen.add(label)
                before = len(await _read_pushes(page))
                log_lines.append(
                    f"[dropdown] toggle {label!r} selector={element.get('selector')!r}"
                )
                await handle.click(timeout=5_000, force=False)
                await page.wait_for_timeout(1200)
                try:
                    await handle.click(timeout=3_000, force=False)
                    await page.wait_for_timeout(800)
                except Exception:
                    pass
                pushes = await _snapshot_new_pushes(page, before)
                kept, dropped = _append_records(
                    records,
                    heal_extracts,
                    page_url=url,
                    phase="dropdown",
                    action=f"toggle:{label}",
                    pushes=pushes,
                    element_context=element,
                    filter_noise=filter_noise,
                )
                log_lines.append(
                    f"[dropdown] kept {kept} push(es) for {label!r} (dropped_noise={dropped})"
                )
                interacted += 1
            except Exception as exc:
                log_lines.append(f"[dropdown] toggle skipped ({exc})")

    if interacted == 0:
        log_lines.append("[dropdown] no dropdown controls found")


async def _phase_clicks(
    page,
    url: str,
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    log_lines: List[str],
    max_clicks: int,
    *,
    filter_noise: bool,
) -> None:
    selectors = [
        "a[href^='tel:']:visible",
        "a[href*='wa.me']:visible",
        "a[href*='whatsapp']:visible",
        "a[href^='#']:visible",
        "button:visible",
        "[role='button']:visible",
        ".btn:visible",
        "nav a:visible",
        "a[href]:visible",
    ]
    handles = []
    for sel in selectors:
        try:
            handles.extend(await page.query_selector_all(sel))
        except Exception:
            continue

    seen = set()
    clicked = 0
    start_url = page.url
    for handle in handles:
        if clicked >= max_clicks:
            break
        try:
            element = await _describe_element(handle)
            href = str(element.get("href") or "").strip()
            label = (
                str(element.get("text") or "").strip()
                or str(element.get("aria_label") or "").strip()
                or href
                or "(unnamed)"
            )
            label = " ".join(label.split())[:80]
            if not label or label in seen:
                continue
            href_l = href.lower()
            label_l = label.lower()
            if any(token in label_l for token in ("home", "logo")) and href_l in {
                "/",
                "/index.html",
                "index.html",
            }:
                continue
            box = await handle.bounding_box()
            if not box:
                continue
            seen.add(label)
            before = len(await _read_pushes(page))
            log_lines.append(
                f"[click] #{clicked + 1} -> {label!r} selector={element.get('selector')!r}"
            )
            await handle.click(timeout=5_000, force=False)
            await page.wait_for_timeout(1500)
            pushes = await _snapshot_new_pushes(page, before)
            kept, dropped = _append_records(
                records,
                heal_extracts,
                page_url=url,
                phase="click",
                action=f"click:{label}",
                pushes=pushes,
                element_context=element,
                filter_noise=filter_noise,
            )
            log_lines.append(
                f"[click] kept {kept} push(es) for {label!r} (dropped_noise={dropped})"
            )
            clicked += 1
            if page.url != start_url:
                log_lines.append(f"[click] navigated to {page.url}; returning to start URL")
                await page.goto(start_url, wait_until="domcontentloaded", timeout=90_000)
                await page.wait_for_timeout(1200)
                start_url = page.url
        except Exception as exc:
            log_lines.append(f"[click] skipped ({exc})")
            continue

    if clicked == 0:
        log_lines.append("[click] no clickable controls found")


async def _phase_form(
    page,
    url: str,
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    log_lines: List[str],
    *,
    return_url: str,
    filter_noise: bool,
) -> None:
    if return_url.rstrip("/") not in (page.url or "").rstrip("/"):
        log_lines.append(f"[form] returning to {return_url} from {page.url}")
        before_nav = len(await _read_pushes(page))
        await page.goto(return_url, wait_until="domcontentloaded", timeout=90_000)
        await page.wait_for_timeout(1500)
        _ = await _snapshot_new_pushes(page, before_nav)

    form = await page.query_selector("form:visible")
    if not form:
        search = await page.query_selector(
            "input[type='search']:visible, input[name*='search' i]:visible, "
            "input[placeholder*='search' i]:visible"
        )
        if not search:
            log_lines.append("[form] no visible form/search input on page")
            return
        element = await _describe_element(search)
        before = len(await _read_pushes(page))
        log_lines.append(f"[form] search input selector={element.get('selector')!r}")
        await search.click()
        await search.fill("demo")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(2000)
        pushes = await _snapshot_new_pushes(page, before)
        kept, dropped = _append_records(
            records,
            heal_extracts,
            page_url=url,
            phase="form",
            action="search_input",
            pushes=pushes,
            element_context=element,
            filter_noise=filter_noise,
        )
        log_lines.append(f"[form] kept {kept} push(es) (dropped_noise={dropped})")
        return

    form_ctx = await _describe_element(form)
    log_lines.append(
        f"[form] form selector={form_ctx.get('selector')!r} name={form_ctx.get('name') or form_ctx.get('id')!r}"
    )
    inputs = await form.query_selector_all(
        "input:not([type='hidden']):not([type='submit']):not([type='button']), textarea, select"
    )
    for inp in inputs[:6]:
        try:
            element = await _describe_element(inp)
            # Attach parent form selectors for heal scoping
            element["form_selector"] = form_ctx.get("selector") or element.get("form_selector")
            element["form_name"] = form_ctx.get("name") or form_ctx.get("id") or element.get("form_name")
            tag = str(element.get("tag_name") or "").lower()
            itype = str(element.get("type") or "").lower()
            field = element.get("name") or element.get("id") or tag
            before = len(await _read_pushes(page))
            log_lines.append(f"[form] field {field!r} selector={element.get('selector')!r}")
            if tag == "select":
                options = await inp.query_selector_all("option")
                if len(options) > 1:
                    await inp.select_option(index=1)
            elif itype in {"checkbox", "radio"}:
                await inp.check(force=True)
            else:
                await inp.click()
                await inp.fill("demo@example.com" if "email" in str(field).lower() else "demo")
            await page.wait_for_timeout(600)
            pushes = await _snapshot_new_pushes(page, before)
            kept, dropped = _append_records(
                records,
                heal_extracts,
                page_url=url,
                phase="form",
                action=f"field:{field}",
                pushes=pushes,
                element_context=element,
                filter_noise=filter_noise,
            )
            log_lines.append(
                f"[form] field {field!r} kept {kept} push(es) (dropped_noise={dropped})"
            )
        except Exception as exc:
            log_lines.append(f"[form] field skip ({exc})")

    submit = await form.query_selector(
        "button[type='submit'], input[type='submit'], button:not([type]), .btn"
    )
    if submit:
        try:
            element = await _describe_element(submit)
            element["form_selector"] = form_ctx.get("selector") or ""
            before = len(await _read_pushes(page))
            log_lines.append(f"[form] submit selector={element.get('selector')!r}")
            await submit.click(timeout=5_000)
            await page.wait_for_timeout(2000)
            pushes = await _snapshot_new_pushes(page, before)
            kept, dropped = _append_records(
                records,
                heal_extracts,
                page_url=url,
                phase="form",
                action="submit",
                pushes=pushes,
                element_context=element,
                filter_noise=filter_noise,
            )
            log_lines.append(f"[form] submit kept {kept} push(es) (dropped_noise={dropped})")
        except Exception as exc:
            log_lines.append(f"[form] submit click failed ({exc})")


def _page_slug(url: str) -> str:
    try:
        path = url.rstrip("/").split("/")[-1] or "page"
        return path.replace(".html", "").replace(".", "_") or "page"
    except Exception:
        return "page"


def _write_logs(
    *,
    url: str,
    records: List[Dict[str, Any]],
    heal_extracts: List[Dict[str, Any]],
    log_lines: List[str],
    all_pushes: List[Any],
    phases: List[str],
) -> Dict[str, Path]:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _utc_stamp()
    phase_tag = "-".join(phases) if phases else "all"
    base = f"xerabank_{_page_slug(url)}_{phase_tag}_{stamp}"

    schema = {
        "description": "Minimum fields to attempt Adobe Launch auto-heal for one interaction",
        "fields": [
            "page_url",
            "interaction_filter_key",
            "scenario_id",
            "gap_code",
            "event_trigger_type",
            "datalayer_event_name",
            "beacon_type",
            "element_context.selector",
            "element_context.tag_name",
            "element_context.name|id|text",
            "expected_datalayer_push",
            "required_field_paths",
            "launch_deploy_target (NOT captured here — needs project/Launch config)",
        ],
    }

    summary = {
        "url": url,
        "phases": phases,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_hook_pushes": len(all_pushes),
        "total_phased_records": len(records),
        "total_heal_extracts": len(heal_extracts),
        "by_bucket": {},
        "by_phase": {},
        "unique_events": sorted({r["event"] for r in records}),
        "heal_extract_schema": schema,
        "heal_extracts": heal_extracts,
        "records": records,
        "all_hook_pushes": all_pushes,
    }
    for row in records:
        summary["by_bucket"][row["bucket"]] = summary["by_bucket"].get(row["bucket"], 0) + 1
        summary["by_phase"][row["phase"]] = summary["by_phase"].get(row["phase"], 0) + 1

    json_path = LOG_DIR / f"{base}.json"
    extract_path = LOG_DIR / f"{base}_heal_extract.json"
    txt_path = LOG_DIR / f"{base}.log"

    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    extract_path.write_text(
        json.dumps(
            {
                "url": url,
                "captured_at_utc": summary["captured_at_utc"],
                "schema": schema,
                "extracts": heal_extracts,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    lines = [
        f"URL: {url}",
        f"Captured at (UTC): {summary['captured_at_utc']}",
        f"Total hook pushes: {summary['total_hook_pushes']}",
        f"Phased records (noise filtered for form/dropdown/click): {summary['total_phased_records']}",
        f"Heal extracts: {summary['total_heal_extracts']}",
        f"By phase: {json.dumps(summary['by_phase'])}",
        f"By bucket: {json.dumps(summary['by_bucket'])}",
        f"Unique events: {', '.join(summary['unique_events']) or '(none)'}",
        "",
        "=== HEAL EXTRACT SCHEMA (what auto-heal needs) ===",
        json.dumps(schema, indent=2),
        "",
        "=== RUN LOG ===",
        *log_lines,
        "",
        "=== HEAL EXTRACTS ===",
    ]
    for idx, extract in enumerate(heal_extracts, start=1):
        lines.append(f"--- extract #{idx} phase={extract.get('phase')} action={extract.get('action')} ---")
        lines.append(
            f"filter_key={extract.get('interaction_filter_key')} "
            f"event={extract.get('datalayer_event_name')} "
            f"trigger={extract.get('event_trigger_type')} "
            f"heal_ready={extract.get('heal_ready')} "
            f"missing={extract.get('heal_ready_missing')}"
        )
        lines.append("element_context:")
        lines.append(json.dumps(extract.get("element_context") or {}, ensure_ascii=False, indent=2))
        lines.append("expected_datalayer_push:")
        lines.append(json.dumps(extract.get("expected_datalayer_push"), ensure_ascii=False, indent=2))
        lines.append("")

    lines.append("=== PHASED EVENTS (filtered) ===")
    for row in records:
        lines.append(
            f"#{row['seq']:03d} phase={row['phase']:<10} bucket={row['bucket']:<10} "
            f"event={row['event']} action={row['action']}"
        )
        lines.append("element_context:")
        lines.append(json.dumps(row.get("element_context") or {}, ensure_ascii=False, indent=2))
        lines.append(json.dumps(row["payload"], ensure_ascii=False, indent=2))
        lines.append("")

    lines.append("=== ALL HOOK PUSHES (raw — includes page/scroll noise) ===")
    for idx, payload in enumerate(all_pushes, start=1):
        lines.append(f"--- push #{idx} event={_event_name(payload)} ---")
        lines.append(json.dumps(payload, ensure_ascii=False, indent=2))
        lines.append("")

    txt_path.write_text("\n".join(lines), encoding="utf-8")
    return {"json": json_path, "log": txt_path, "heal_extract": extract_path}


async def run(
    url: str,
    headed: bool,
    max_clicks: int,
    phases: List[str],
    max_dropdowns: int,
    filter_noise: bool,
) -> int:
    log_lines: List[str] = []
    records: List[Dict[str, Any]] = []
    heal_extracts: List[Dict[str, Any]] = []
    wanted = {p.strip().lower() for p in phases if p.strip()}

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=not headed)
        context = await browser.new_context(ignore_https_errors=True)
        await context.add_init_script(AUDIT_DATA_LAYER_HOOK_SCRIPT)
        page = await context.new_page()

        log_lines.append("Installed AUDIT_DATA_LAYER_HOOK_SCRIPT (same as backend audit)")
        log_lines.append(f"Phases requested: {sorted(wanted)}")
        log_lines.append(f"filter_noise={filter_noise}")

        if "page_load" in wanted:
            await _phase_page_load(
                page, url, records, heal_extracts, log_lines, filter_noise=filter_noise
            )
        else:
            await _goto_quiet(page, url, log_lines)

        if "click" in wanted:
            await _phase_clicks(
                page,
                url,
                records,
                heal_extracts,
                log_lines,
                max_clicks=max_clicks,
                filter_noise=filter_noise,
            )
        if "dropdown" in wanted:
            await _phase_dropdown(
                page,
                url,
                records,
                heal_extracts,
                log_lines,
                max_dropdowns=max_dropdowns,
                filter_noise=filter_noise,
            )
        if "form" in wanted:
            await _phase_form(
                page,
                url,
                records,
                heal_extracts,
                log_lines,
                return_url=url,
                filter_noise=filter_noise,
            )

        all_pushes = await _read_pushes(page)
        paths = _write_logs(
            url=url,
            records=records,
            heal_extracts=heal_extracts,
            log_lines=log_lines,
            all_pushes=all_pushes,
            phases=sorted(wanted),
        )
        await browser.close()

    print("Capture complete.")
    print(f"  URL : {url}")
    print(f"  Phases: {sorted(wanted)}")
    print(f"  JSON: {paths['json']}")
    print(f"  LOG : {paths['log']}")
    print(f"  HEAL: {paths['heal_extract']}")
    print(f"  Phased events: {len(records)}")
    print(f"  Heal extracts: {len(heal_extracts)}")
    print(f"  Raw hook pushes: {len(all_pushes)}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Demo capture + heal extract for xerabank")
    parser.add_argument("--url", default=DEFAULT_URL, help="Page URL to open")
    parser.add_argument("--headed", action="store_true", help="Show browser window")
    parser.add_argument("--max-clicks", type=int, default=5, help="Max click interactions")
    parser.add_argument("--max-dropdowns", type=int, default=8, help="Max dropdown interactions")
    parser.add_argument(
        "--phases",
        default="page_load,click,form",
        help="Comma list: page_load,click,dropdown,form",
    )
    parser.add_argument(
        "--keep-noise",
        action="store_true",
        help="Keep scroll/page/gtm pushes inside form/dropdown/click phases",
    )
    args = parser.parse_args(argv)
    phases = [p.strip() for p in str(args.phases).split(",") if p.strip()]
    return asyncio.run(
        run(
            url=args.url,
            headed=args.headed,
            max_clicks=args.max_clicks,
            phases=phases,
            max_dropdowns=args.max_dropdowns,
            filter_noise=not args.keep_noise,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
