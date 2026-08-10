"""Read-only AEP Web SDK heal preview — Implementation Plan Phase 4 "Preview first" (WBS 10.1/10.2).

Shows exactly what an Auto Heal run would do to the connected property BEFORE anything is
written to Adobe: the same pure plan the deploy consumes (``plan.build_aep_heal_plan``),
enriched with create-vs-reuse facts gathered through read-only Reactor lookups
(``find_websdk_extension`` / ``find_xdm_data_element``) and the stored heal manifest
(rule names an earlier heal already deployed).

Two hard guarantees:

* **Writes nothing** — every Reactor call goes through :class:`ReadOnlyTagsClient`, which
  raises on any method that is not an explicit read; the preview endpoint never stamps
  config status either.
* **No drift** — :func:`plan_fingerprint` hashes the plan's deploy-relevant content. The
  trigger endpoint recomputes the plan from the same inputs, rejects the run with 409 when
  the fingerprint the UI echoes back no longer matches, and threads the verified plan object
  into the deploy — so the plan applied IS the plan that was shown.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

from core.platform.aep_websdk.rules import CLICK_NAME_DATA_ELEMENT, CLICK_NAME_TOKEN
from core.platform.aep_websdk.rules import SCROLL_PERCENT_DATA_ELEMENT, SCROLL_PERCENT_TOKEN
from core.platform.aep_websdk.rules import SEARCH_TERM_DATA_ELEMENT, SEARCH_TERM_TOKEN

# The plan keys that define what a deploy will do. scenario_ids records the user's selection;
# fixes/skipped/grouped are its resolution. Nothing else in the plan dict affects Adobe.
_FINGERPRINT_KEYS = ("fixes", "skipped_scenarios", "grouped_scenarios", "scenario_ids")


def plan_fingerprint(heal_plan: Optional[Dict[str, Any]]) -> str:
    """Stable sha256 over the plan's deploy-relevant content (canonical JSON, sorted keys)."""
    payload = {key: (heal_plan or {}).get(key) for key in _FINGERPRINT_KEYS}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ReadOnlyTagsClient:
    """Structural write-guard for previews: only ``find_*`` lookups reach the real client.

    Any other method — create/build/delete/correct/disable/restore/... — raises instead of
    delegating, so "the preview writes nothing to Adobe" holds even if preview code changes.
    """

    def __init__(self, inner: Any):
        self._inner = inner

    @property
    def is_mock(self) -> bool:
        return bool(getattr(self._inner, "is_mock", False))

    @property
    def mode(self) -> str:
        """Read-only metadata (live vs mock) — safe to expose; not a Reactor write."""
        return str(getattr(self._inner, "mode", "") or "")

    def __getattr__(self, name: str) -> Any:
        if name.startswith("find_"):
            return getattr(self._inner, name)
        raise RuntimeError(
            f"heal preview is read-only: refusing tags client call '{name}'"
        )


# Plain-language "fires when" phrases per recipe trigger — rendered directly in the preview
# dialog, so keep them free of Launch/Reactor jargon.
_TRIGGER_PHRASES: Dict[str, str] = {
    "click": "a visitor clicks a button or link",
    "pageload": "a page finishes loading",
    "submit": "a visitor submits a form",
    "scroll": "a visitor reaches 25%, 50%, 75%, or 100% scroll depth",
    "horizontalscroll": (
        "a visitor horizontally scrolls a product strip "
        "(#product-scroll / .horizontal-scroll-track) to 25%, 50%, 75%, or 100%"
    ),
    "mouseover": "a visitor rests the mouse on a highlighted element",
    "focus": "a visitor starts filling a form field",
    "change": "a visitor edits a form field",
    "formview": "a form first comes into view",
    "formabandon": "a visitor leaves a form without submitting it",
    "dropdown": "a visitor opens a dropdown or menu",
    "location": "a visitor uses a location / branch-finder control",
    "errormessage": "an error message appears on screen",
    "successmessage": "a success message appears on screen",
    "login": "a visitor clicks the log-in button",
    "signup": "a visitor clicks the sign-up button",
    "forgotpassword": "a visitor starts the forgot-password flow",
    "sociallogin": "a visitor clicks a social-login button",
    "filterselect": "a visitor applies a filter",
    "sortselect": "a visitor changes the sort order",
    "checkboxchange": "a visitor ticks or unticks a checkbox",
    "radiochange": "a visitor picks a radio-button option",
    "modalclick": "a visitor clicks a button inside a dialog",
    "popupclick": "a visitor opens a pop-up or modal",
    "carouselclick": "a visitor uses the carousel controls",
    "mediaplay": "a visitor plays a video",
    "tabclick": "a visitor switches tabs",
    "multiselectchange": "a visitor changes a multi-select list",
    "drawerclick": "a visitor opens the side drawer",
    "hamburgerclick": "a visitor opens the hamburger menu",
    "menuclick": "a visitor clicks a menu navigation link",
    "breadcrumbclick": "a visitor clicks a breadcrumb link",
    "paginationclick": "a visitor clicks a pagination control",
    "sidebarclick": "a visitor clicks a sidebar navigation link",
    "anchorclick": "a visitor clicks an in-page anchor link",
    "gestureswipe": "a visitor swipes on a carousel or swipe surface",
    "gesturedrag": "a visitor starts dragging a draggable control",
    "gesturepinch": "a visitor pinch-zooms a map or image viewer",
    "gesturepull": "a visitor pulls to refresh",
    "gesturelongpress": "a visitor long-presses a control",
    "fileupload": "a visitor chooses a file to upload",
    "popupimpression": "a popup is shown to the visitor",
    "overlayimpression": "a full-screen overlay is shown to the visitor",
}


def _fires_when(fix: Dict[str, Any]) -> str:
    label = str(fix.get("control_label") or "").strip()
    section = str(fix.get("section_heading") or "").strip()
    category = str(fix.get("interaction_category") or "").strip()
    if label and section and section.lower() != label.lower():
        if category:
            return f"a visitor uses the “{label}” {category.lower()} control in “{section}”"
        return f"a visitor interacts with the “{label}” control in “{section}”"
    if label:
        return f"a visitor interacts with the “{label}” element"
    return _TRIGGER_PHRASES.get(
        str(fix.get("trigger") or "").strip().lower(),
        "the selected interaction happens",
    )


def _active_manifest_rule_names(manifest: Optional[Dict[str, Any]]) -> set:
    """Rule names a previous heal created and never rolled back — run_aep_heal_fix skips these.

    ``created`` is a FLAT LIST in the canonical manifest (§13.5, develop's step3 refactor);
    older manifests nest it as ``{"rules": [...]}``. Reading it as a dict crashed the whole
    preview with "'list' object has no attribute 'get'" on any config whose last heal was
    written by the refactored backend (found live 2026-07-14) — so normalize, exactly as
    run_aep_heal_fix and the rollback path do.
    """
    from core.heal.manifest import as_nested_buckets

    rules = as_nested_buckets(manifest or {}, field="created", platform="aep_websdk").get("rules")
    names = {
        str(r.get("name") or "").strip()
        for r in (rules or [])
        if isinstance(r, dict) and not r.get("rolled_back")
    }
    names.discard("")
    return names


async def _find_data_element_id(tags_client: Any, property_id: str, name: str) -> str:
    finder = getattr(tags_client, "find_xdm_data_element", None)
    if not callable(finder):
        return ""
    try:
        found = await finder(property_id, name)
    except Exception:  # noqa: BLE001 — a lookup hiccup must not kill the preview
        return ""
    return str((found or {}).get("data_element_id") or "").strip()


async def build_aep_heal_preview(
    tags_client: Any,
    *,
    heal_plan: Dict[str, Any],
    manifest: Optional[Dict[str, Any]] = None,
    property_id: str = "",
    environment: str = "staging",
    datastream_id: str = "",
    dataset_id: str = "",
    schema_id: str = "",
    aep_client: Any = None,
) -> Dict[str, Any]:
    """Assemble the full preview for ``heal_plan`` — read-only, mirrors run_aep_heal_fix's decisions.

    ``tags_client`` should be a :class:`ReadOnlyTagsClient`; only ``find_*`` lookups are used.
    """
    fixes: List[Dict[str, Any]] = list((heal_plan or {}).get("fixes") or [])
    already_active = _active_manifest_rule_names(manifest)

    # --- Extension: the heal only ever ATTACHES to the existing alloy extension.
    extension_id = ""
    try:
        extension = await tags_client.find_websdk_extension(property_id)
        extension_id = str((extension or {}).get("extension_id") or "")
    except Exception:  # noqa: BLE001 — surface as "not found" rather than a 500
        extension_id = ""
    extension_item = {
        "action": "reuse_existing" if extension_id else "missing",
        "extension_id": extension_id,
        "summary": (
            "Uses the Web SDK (alloy) extension already installed on the property — nothing new is installed."
            if extension_id
            else "No Web SDK (alloy) extension was found on the property — the heal cannot run until the property is connected (Save Configuration installs it)."
        ),
    }

    # --- Rules: create vs skip (a previous heal's active rule with the same name).
    rule_items: List[Dict[str, Any]] = []
    de_names_wanted: List[str] = []
    any_click_name_token = False
    any_scroll_percent_token = False
    any_search_term_token = False
    for fix in fixes:
        rule_name = str(fix.get("rule_name") or "").strip()
        if fix.get("fix_type") == "correct_firing":
            simulated = bool(getattr(tags_client, "is_mock", False))
            inner = getattr(tags_client, "_inner", tags_client)
            if getattr(inner, "mode", None) == "mock" or getattr(inner, "is_mock", False):
                simulated = True
            rule_items.append({
                "scenario_id": fix.get("scenario_id"),
                "recipe_id": fix.get("recipe_id"),
                "name": rule_name,
                "action": "correct_existing_rule",
                "trigger": fix.get("trigger") or "",
                "issue": fix.get("issue") or "",
                "simulated": simulated,
                "summary": (
                    f"[Simulated] Adjust the existing rule “{rule_name}” "
                    f"({str(fix.get('correction') or 'correct')} its firing) — no new rule is created."
                    if simulated
                    else (
                        f"Adjust the existing rule “{rule_name}” "
                        f"({str(fix.get('correction') or 'correct')} its firing) — no new rule is created."
                    )
                ),
            })
            continue
        if str(fix.get("web_interaction_name") or "") == CLICK_NAME_TOKEN:
            any_click_name_token = True
        if str(fix.get("web_interaction_name") or "") == SCROLL_PERCENT_TOKEN:
            any_scroll_percent_token = True
        if str(fix.get("web_interaction_name") or "") == SEARCH_TERM_TOKEN:
            any_search_term_token = True
        de_name = str(fix.get("data_element_name") or "").strip()
        if de_name and de_name not in de_names_wanted:
            de_names_wanted.append(de_name)
        if rule_name in already_active:
            rule_items.append({
                "scenario_id": fix.get("scenario_id"),
                "recipe_id": fix.get("recipe_id"),
                "name": rule_name,
                "action": "skip_already_healed",
                "trigger": fix.get("trigger") or "",
                "issue": fix.get("issue") or "",
                "summary": (
                    f"“{rule_name}” already exists from an earlier heal and is still active — it will be kept as-is, not deployed again."
                ),
            })
            continue
        rule_items.append({
            "scenario_id": fix.get("scenario_id"),
            "recipe_id": fix.get("recipe_id"),
            "name": rule_name,
            "action": "create",
            "trigger": fix.get("trigger") or "",
            "event_type": fix.get("event_type") or "",
            "control_label": str(fix.get("control_label") or ""),
            "section_heading": str(fix.get("section_heading") or ""),
            "interaction_category": str(fix.get("interaction_category") or ""),
            "issue": fix.get("issue") or "",
            "summary": (
                f"Add tracking rule “{rule_name}” — sends an event to Adobe when {_fires_when(fix)}."
                + (f" Fixes: {fix['issue']}." if fix.get("issue") else "")
            ),
        })

    manual_fixes: List[Dict[str, Any]] = list((heal_plan or {}).get("manual_fixes") or [])
    for fix in manual_fixes:
        if not isinstance(fix, dict):
            continue
        rule_name = str(fix.get("rule_name") or fix.get("recipe_id") or "existing rule").strip()
        rule_items.append({
            "scenario_id": fix.get("scenario_id"),
            "recipe_id": fix.get("recipe_id"),
            "name": rule_name,
            "action": "manual_fix_required",
            "trigger": fix.get("trigger") or "",
            "issue": fix.get("issue") or "",
            "summary": (
                f"Manual fix required — live Tier-2 firing correction for “{rule_name}” "
                f"({str(fix.get('correction') or 'correct')} duplicate/throttle firing) is not "
                f"available in this environment yet. Adjust the rule in Adobe Tags manually."
            ),
        })

    # --- Data elements: shared per recipe; adopt-by-name when an earlier heal owns the name.
    de_items: List[Dict[str, Any]] = []
    creating_rules = any(item["action"] == "create" for item in rule_items)
    if any_click_name_token and creating_rules and CLICK_NAME_DATA_ELEMENT not in de_names_wanted:
        de_names_wanted.append(CLICK_NAME_DATA_ELEMENT)
    if any_scroll_percent_token and creating_rules and SCROLL_PERCENT_DATA_ELEMENT not in de_names_wanted:
        de_names_wanted.append(SCROLL_PERCENT_DATA_ELEMENT)
    if any_search_term_token and creating_rules and SEARCH_TERM_DATA_ELEMENT not in de_names_wanted:
        de_names_wanted.append(SEARCH_TERM_DATA_ELEMENT)
    for de_name in de_names_wanted:
        existing_id = await _find_data_element_id(tags_client, property_id, de_name)
        if de_name == CLICK_NAME_DATA_ELEMENT:
            role = "a shared helper that captures the clicked control's name for the event"
        elif de_name == SCROLL_PERCENT_DATA_ELEMENT:
            role = "a shared helper that stamps scroll milestones (25%/50%/75%/100%) on the event"
        elif de_name == SEARCH_TERM_DATA_ELEMENT:
            role = "a shared helper that stamps the visitor's search query on the event"
        else:
            role = "the payload the new rule(s) send to Adobe"
        if existing_id:
            de_items.append({
                "name": de_name,
                "action": "reuse_existing",
                "data_element_id": existing_id,
                "summary": f"Reuse the existing data element “{de_name}” ({role}) — already on the property, nothing new is created.",
            })
        else:
            de_items.append({
                "name": de_name,
                "action": "create",
                "data_element_id": "",
                "summary": f"Create data element “{de_name}” — {role}.",
            })

    # --- Datastream binding (mirrors run_aep_heal_fix's needs_datastream_binding, read-only).
    from core.platform.aep_websdk.config import is_placeholder_datastream_id
    from core.platform.aep_websdk.execution_mode import (
        LIVE,
        SIMULATED,
        live_binding_blocked_reason,
        resolve_execution_mode,
    )

    execution_mode = resolve_execution_mode(aep_client=aep_client, tags_client=tags_client)
    real_datastream = bool(str(datastream_id or "").strip()) and not is_placeholder_datastream_id(
        datastream_id
    )
    will_bind = real_datastream and bool(str(dataset_id or "").strip())
    datastream_item: Dict[str, Any] = {
        "will_bind": will_bind,
        "datastream_id": str(datastream_id or ""),
        "dataset_id": str(dataset_id or ""),
        "schema_id": str(schema_id or ""),
        "mode": LIVE if will_bind and execution_mode == LIVE else (
            SIMULATED if will_bind else execution_mode
        ),
    }
    live_binding_error = live_binding_blocked_reason(
        aep_client=aep_client,
        datastream_id=datastream_id,
        dataset_id=dataset_id,
    )
    if live_binding_error:
        datastream_item["live_required_error"] = live_binding_error
        datastream_item["warning"] = True
    if will_bind:
        if execution_mode == SIMULATED:
            datastream_item["summary"] = (
                "[Simulated] Would point the property's datastream at the saved Web Event "
                "dataset and schema — binding runs in simulated mode until live AEP is connected."
            )
        else:
            datastream_item["summary"] = (
                "Points the property's datastream at the saved Web Event dataset and schema so the events land in the right place (no change if it is already bound)."
            )
    elif live_binding_error:
        datastream_item["summary"] = live_binding_error
    elif real_datastream and not str(dataset_id or "").strip():
        datastream_item["summary"] = (
            "The saved configuration has no Web Event dataset yet — running the heal would first create the dataset stack. Run Save Configuration beforehand to prepare it."
        )
        datastream_item["warning"] = True
    else:
        datastream_item["summary"] = "No datastream change (none saved on this configuration)."

    # --- Library publish.
    environment = str(environment or "staging").strip() or "staging"
    library_item = {
        "environment": environment,
        "summary": (
            f"Build and publish the {environment} library so the change goes live on the site."
            if creating_rules
            else "Nothing new to publish — the library is left untouched."
        ),
    }

    nothing_to_do = not any(
        item["action"] in ("create", "correct_existing_rule") for item in rule_items
    )

    created_rules = sum(1 for item in rule_items if item["action"] == "create")
    skipped_rules = sum(1 for item in rule_items if item["action"] == "skip_already_healed")
    corrected_rules = sum(1 for item in rule_items if item["action"] == "correct_existing_rule")
    manual_rules = sum(1 for item in rule_items if item["action"] == "manual_fix_required")
    created_des = sum(1 for item in de_items if item["action"] == "create")
    reused_des = sum(1 for item in de_items if item["action"] == "reuse_existing")
    headline_bits: List[str] = []
    if created_rules:
        headline_bits.append(f"{created_rules} new tracking rule{'s' if created_rules != 1 else ''}")
    if corrected_rules:
        headline_bits.append(f"{corrected_rules} existing rule{'s' if corrected_rules != 1 else ''} adjusted")
    if manual_rules:
        headline_bits.append(
            f"{manual_rules} item{'s' if manual_rules != 1 else ''} require manual fix in Adobe Tags"
        )
    if created_des:
        headline_bits.append(f"{created_des} new data element{'s' if created_des != 1 else ''}")
    if reused_des:
        headline_bits.append(f"{reused_des} reused data element{'s' if reused_des != 1 else ''}")
    if skipped_rules:
        headline_bits.append(f"{skipped_rules} already healed (kept as-is)")
    headline = (
        "This heal will make no changes — everything selected is either already healed or has no automatic fix."
        if nothing_to_do
        else "This heal will add: " + ", ".join(headline_bits) + ". Nothing changes until you confirm."
    )

    return {
        "flow": "aep_websdk_heal_preview",
        "mode": execution_mode,
        "live_binding_blocked": bool(live_binding_error),
        "preview_fingerprint": plan_fingerprint(heal_plan),
        "property_id": str(property_id or ""),
        "environment": environment,
        "nothing_to_do": nothing_to_do,
        "headline": headline,
        "extension": extension_item,
        "datastream_binding": datastream_item,
        "library": library_item,
        "rules": rule_items,
        "data_elements": de_items,
        "manual_fixes": manual_fixes,
        "tier2_gate": dict((heal_plan or {}).get("tier2_gate") or {}),
        "skipped_scenarios": list((heal_plan or {}).get("skipped_scenarios") or []),
        "grouped_scenarios": list((heal_plan or {}).get("grouped_scenarios") or []),
        "plan": heal_plan,
    }
