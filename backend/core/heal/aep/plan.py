"""Goal-driven AEP Web SDK heal plan — map detected ``aep_*`` scenarios to targeted fixes.

Mirrors the role of ``services.adobe_heal_plan.build_adobe_deploy_plan`` for the Analytics/
Launch path, but produces **Web SDK** fixes (an alloy ``sendEvent`` rule + an XDM data element)
instead of Analytics ``/b/ss/`` beacon rules. Pure logic — no Adobe calls — so it is fully
unit-testable.

Reference recipe: ``aep_button_click_tracking``. Additional Tier-1 recipes (form, scroll,
search, page view, commerce) are added here as data entries — the apply/publish pipeline is
recipe-agnostic, so fanning out is mostly data, not code.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# Recipe registry: detected scenario id -> the Web SDK fix to deploy.
#   xdm_path           : the XDM field the data element targets.
#   event_type         : the XDM eventType the sendEvent sets.
#   trigger            : the Launch rule event that fires the sendEvent ("click" / "pageload").
#   data_element_name  : name of the XDM data element to create.
#   rule_name          : name of the Web SDK rule to create.
# XDM paths / eventTypes / triggers below are aligned with the codebase's existing AEP Web SDK
# blueprint (services/tracking_blueprint_defaults.py:_aep_tracking_blueprint_rows) and verified
# against Adobe's official XDM docs:
#   Web Interaction (linkClicks): experienceleague.adobe.com/.../xdm/data-types/web-interaction
#   Web Page Details (pageViews): experienceleague.adobe.com/.../xdm/data-types/webpage-details
#   Commerce (productViews/...):  experienceleague.adobe.com/.../xdm/data-types/commerce
#   Internal Site Search (term):  experienceleague.adobe.com/.../xdm/data-types/internal-site-search
# Standard, base-schema interactions: click, page view, commerce. Form / scroll have NO standard
# XDM eventType, so they are modeled as web.webInteraction events with custom eventType strings
# (eventType is an extensible enum) — matching the existing blueprint. Field shapes + Core trigger
# delegate ids are best-effort to spec and NOT yet live-validated (no test property).
AEP_HEAL_RECIPES: Dict[str, Dict[str, Any]] = {
    "aep_button_click_tracking": {
        "issue": "Button / CTA clicks not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.linkClicks",
        "trigger": "click",
        "data_element_name": "AEP Heal - Link Clicks XDM",
        "rule_name": "AEP Heal - Button Click sendEvent",
    },
    "aep_page_view": {
        "issue": "Page views not sent to AEP",
        "xdm_path": "web.webPageDetails.pageViews",
        "event_type": "web.webpagedetails.pageViews",
        "trigger": "pageload",
        "data_element_name": "AEP Heal - Page View XDM",
        "rule_name": "AEP Heal - Page View sendEvent",
    },
    "aep_form_submit_classified": {
        "issue": "Form submits not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.formSubmit",
        "web_interaction_type": "other",
        "web_interaction_name": "Form submit",
        "trigger": "submit",
        "data_element_name": "AEP Heal - Form Submit XDM",
        "rule_name": "AEP Heal - Form Submit sendEvent",
    },
    "aep_form_start_tracking": {
        "issue": "Form-start interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.formStart",
        "web_interaction_type": "other",
        "web_interaction_name": "Form start",
        # Uses the REAL Core focus event (core::events::focus — live-verified 2026-07-05; the
        # earlier "Core has no focus event" belief was wrong), scoped to form fields. See
        # websdk_rules.event_delegate_for_trigger / default_event_settings("focus"). Caveat:
        # fires per field focus (no once-per-form frequency on Core focus) — documented.
        "trigger": "focus",
        "data_element_name": "AEP Heal - Form Start XDM",
        "rule_name": "AEP Heal - Form Start sendEvent",
    },
    # Form phases 3-5 — parity with the mature Adobe/Analytics heal, which models the 5 phases
    # start / submit / field-error / form-load / form-abandon. Each rides the linkClicks metric with
    # a DISTINCT eventType + type="other" + name, so it stays separable from real clicks in reporting.
    # field-error uses Core's native `change` event; form-load uses `entersViewport` scoped to a form
    # (fires when a form is seen). form-abandon has NO native Core event (Core lacks blur/beforeunload,
    # like focus) — it's a best-effort placeholder mapped to a scoped click and WILL need the site's
    # data layer / custom code for true abandon detection; flagged for live validation.
    "aep_form_field_error_tracking": {
        "issue": "Form field-validation errors not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.formError",
        "web_interaction_type": "other",
        "web_interaction_name": "Form field error",
        "trigger": "change",
        # The doorman (item 4, 2026-07-05): without it the change trigger fires on EVERY
        # field edit and every normal visitor counts as an "error" — mistracked data by
        # design. The custom-code condition (core::conditions::custom-code, live-verified)
        # lets the event through ONLY when the changed field is actually invalid.
        "condition_source": (
            "return !!(event && event.element && event.element.willValidate && "
            "!event.element.checkValidity());"
        ),
        "data_element_name": "AEP Heal - Form Field Error XDM",
        "rule_name": "AEP Heal - Form Field Error sendEvent",
    },
    "aep_form_load_tracking": {
        "issue": "Form-load / form-view interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.formView",
        "web_interaction_type": "other",
        "web_interaction_name": "Form view",
        "trigger": "formview",
        "data_element_name": "AEP Heal - Form View XDM",
        "rule_name": "AEP Heal - Form View sendEvent",
    },
    "aep_form_abandon_tracking": {
        "issue": "Form-abandon interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.formAbandon",
        "web_interaction_type": "other",
        "web_interaction_name": "Form abandon",
        # Item 6 (2026-07-05): HONEST abandon via a custom-code EVENT (live-verified delegate)
        # whose source tracks started(input)/submitted(submit) per form and fires trigger()
        # on pagehide/beforeunload only when started && !submitted. Replaces the old
        # blur/click approximation that over-fired on every field exit. Delivery-at-unload
        # is the documented risk — validated live.
        "trigger": "formabandon",
        "data_element_name": "AEP Heal - Form Abandon XDM",
        "rule_name": "AEP Heal - Form Abandon sendEvent",
    },
    # Internal search has no standard XDM event, so (per Plan §4.1) model it as a link-click
    # interaction with its own eventType + type="other" + a descriptive name — a valid, standard shape
    # the Edge accepts. (The old `siteSearch.term` / `search` shape was non-standard XDM and would
    # likely be dropped.) Capturing the actual search TERM dynamically (into web.webInteraction.name or
    # a tenant field) is a follow-up: it needs a value data element, and a dedicated term dimension
    # would need a schema field (Tier-3, entitlement-gated).
    "aep_internal_search_classified": {
        "issue": "Internal site search not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.internalSearch",
        "web_interaction_type": "other",
        "web_interaction_name": "Internal search",
        "trigger": "submit",
        "data_element_name": "AEP Heal - Site Search XDM",
        "rule_name": "AEP Heal - Internal Search sendEvent",
    },
    "aep_scroll_depth": {
        "issue": "Scroll depth not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.scroll",
        "web_interaction_type": "other",
        "web_interaction_name": "Scroll depth",
        "trigger": "scroll",
        "data_element_name": "AEP Heal - Scroll Depth XDM",
        "rule_name": "AEP Heal - Scroll Depth sendEvent",
    },
    "aep_commerce_events_classified": {
        "issue": "Commerce events (product view / cart / purchase) not sent to AEP",
        "xdm_path": "commerce.productViews",
        "event_type": "commerce.productViews",
        "trigger": "pageload",
        "data_element_name": "AEP Heal - Commerce XDM",
        "rule_name": "AEP Heal - Commerce sendEvent",
    },
    # Hover has no native XDM event, so its value rides on the linkClicks metric — but it must NOT
    # look like a real click in reporting. So hover gets its OWN eventType ("web.webinteraction.hover",
    # like scroll/form above) AND web.webInteraction.type="other" — the XDM analog of Adobe Analytics'
    # pe=o "other" link — plus a descriptive name. Both are standard Web-Details fields (no schema
    # change). A fully separate hover metric/dimension would need a schema field (Tier-3, gated).
    "aep_hover_tracking": {
        "issue": "Hover interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.hover",
        "web_interaction_type": "other",
        "web_interaction_name": "Hover interaction",
        "trigger": "mouseover",
        "data_element_name": "AEP Heal - Hover XDM",
        "rule_name": "AEP Heal - Hover sendEvent",
    },
    # Dropdown / location get DEDICATED recipes (not the generic click recipe) so the deployed rule's
    # selector actually matches the controls the probes detect — and so they keep distinct recipe_ids
    # (no dedup collapse in build_aep_heal_plan). Triggers "dropdown"/"location" resolve to a Core
    # CLICK with control-specific selectors (see websdk_rules.default_event_settings).
    "aep_dropdown_tracking": {
        "issue": "Dropdown / menu interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.linkClicks",
        "trigger": "dropdown",
        "data_element_name": "AEP Heal - Dropdown XDM",
        "rule_name": "AEP Heal - Dropdown sendEvent",
    },
    "aep_location_tracking": {
        "issue": "Location / branch-finder interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.linkClicks",
        "trigger": "location",
        "data_element_name": "AEP Heal - Location XDM",
        "rule_name": "AEP Heal - Location sendEvent",
    },
    # --- Tier-2: correct an EXISTING rule's firing (no new rule). fix_type="correct_firing" records
    # the corrected rule in the manifest's `updated` bucket; rollback restores it. NOTE: identifying
    # WHICH live rule is misfiring needs the live rule inventory — the mock pipeline is proven here;
    # the real correction is best-effort/deferred like the other live calls.
    "aep_duplicate_events": {
        "issue": "Duplicate AEP events firing within 1s",
        "fix_type": "correct_firing",
        "correction": "dedupe",
        "rule_name": "AEP Heal - De-duplicate sendEvent firing",
    },
    "aep_excessive_firing": {
        "issue": "Excessive AEP event firing (>2/s or >20 total)",
        "fix_type": "correct_firing",
        "correction": "throttle",
        "rule_name": "AEP Heal - Throttle sendEvent firing",
    },
    # Tier-3 (entitlement-gated): XDM-field corrections, datastream / schema fixes.
}


# Variant detection labels that map to an existing recipe (the audit emits several ids for the
# same interaction). Mirrors Adobe's `adobe_heal_scenario_registry` (exact map + pattern matching)
# so AEP heals the variants too, not just the canonical ids.
AEP_RECIPE_ALIASES = {
    "aep_click_tracking_classified": "aep_button_click_tracking",
    "aep_form_interaction_tracking": "aep_form_submit_classified",
    "aep_scroll_tracking_classified": "aep_scroll_depth",
    # Click-family probe ids that contain no healable keyword (so the keyword fallback misses them).
    # They map to DEDICATED dropdown/location recipes whose selectors actually fire on the real
    # controls — better than Adobe's generic Button/CTA mapping — and avoid the same-recipe dedup
    # collapse in build_aep_heal_plan.
    "dropdown_menu_tracking": "aep_dropdown_tracking",
    "location_interaction_tracking": "aep_location_tracking",
}

# Explicitly NOT auto-healed (no native trigger / handled elsewhere). Empty now: form-start heals
# via a Core click-on-form-field approximation (see AEP_HEAL_RECIPES["aep_form_start_tracking"]).
AEP_DEFERRED_SCENARIOS: set = set()

# Fallback keyword -> canonical recipe id, for any other variant the audit might emit. Ordered
# most-specific first; the broad button/click match is last. Infrastructure signals (alloy / ee /
# config / datastream / stability) contain none of these and correctly resolve to no recipe.
_AEP_KEYWORD_RECIPE = (
    (("commerce", "purchase", "cart", "product"), "aep_commerce_events_classified"),
    (("duplicate", "dedupe"), "aep_duplicate_events"),
    (("excessive", "throttle"), "aep_excessive_firing"),
    (("search",), "aep_internal_search_classified"),
    (("scroll",), "aep_scroll_depth"),
    (("hover",), "aep_hover_tracking"),
    # Specific form PHASES before the generic ("form",) fallback, so phase variant labels route right
    # (incl. per-form rows like aep_form_start_2 — without the form_start entry they would fall
    # through to the submit recipe).
    (("form_field_error", "field_error", "fielderror", "validation_error"), "aep_form_field_error_tracking"),
    (("form_load", "formload", "form_view", "formview", "form_impression"), "aep_form_load_tracking"),
    (("form_abandon", "formabandon"), "aep_form_abandon_tracking"),
    (("form_start", "formstart"), "aep_form_start_tracking"),
    (("form",), "aep_form_submit_classified"),
    (("page_view", "pageview", "page_views"), "aep_page_view"),
    (("button", "cta", "click", "link"), "aep_button_click_tracking"),
)

# interaction_filter_key -> canonical AEP recipe id (the generic heal framework routes by
# interaction_filter_key, but recipes are keyed by detected scenario id). Click / scroll /
# hover sub-type families fan in to their base recipe. Derived from AEP_HEAL_RECIPES triggers +
# the registry's aep_* scenario->filter_key mappings. Infrastructure filter keys (alloy / config
# / interact) are intentionally absent -> bridge returns None (diagnosis-only, no rule fix).
_AEP_FILTER_KEY_RECIPE: Dict[str, str] = {
    "button_click": "aep_button_click_tracking",
    "click": "aep_button_click_tracking",
    "text_link": "aep_button_click_tracking",
    "cta": "aep_button_click_tracking",
    "logo_home": "aep_button_click_tracking",
    "card_click": "aep_button_click_tracking",
    "image_click": "aep_button_click_tracking",
    "popup": "aep_button_click_tracking",
    "hero_banner": "aep_button_click_tracking",
    "click_phone": "aep_button_click_tracking",
    "click_whatsapp": "aep_button_click_tracking",
    "click_to_top": "aep_button_click_tracking",
    "page_load": "aep_page_view",
    "scroll": "aep_scroll_depth",
    "horizontal_scroll": "aep_scroll_depth",
    "infinite_scroll": "aep_scroll_depth",
    "sticky_scroll": "aep_scroll_depth",
    "scroll_reveal_animation": "aep_scroll_depth",
    "parallax_scroll": "aep_scroll_depth",
    "search": "aep_internal_search_classified",
    "hover": "aep_hover_tracking",
    "hover_animation": "aep_hover_tracking",
    "hover_tooltip": "aep_hover_tracking",
    "hover_dropdown": "aep_hover_tracking",
    "hover_zoom": "aep_hover_tracking",
    "form": "aep_form_submit_classified",
    "commerce": "aep_commerce_events_classified",
    "dropdown": "aep_dropdown_tracking",
    "location": "aep_location_tracking",
}

# gap_code -> Tier-2 correct_firing recipe id (overrides the filter_key Tier-1 choice). Only
# duplicate_tracking has a matching AEP Tier-2 recipe today; aep_excessive_firing has no GapCode
# (reachable by scenario id / keyword only).
_AEP_GAP_TIER2_RECIPE: Dict[str, str] = {
    "duplicate_tracking": "aep_duplicate_events",
}


def resolve_aep_recipe(scenario_id: str) -> Optional[str]:
    """Resolve a detected scenario id to a recipe id: exact → alias → keyword match.

    Returns the canonical recipe id (a key in ``AEP_HEAL_RECIPES``), or ``None`` if the scenario
    has no fix (infrastructure signals, deferred scenarios, unrecognised ids).
    """
    sid = str(scenario_id or "").strip()
    if not sid or sid in AEP_DEFERRED_SCENARIOS:
        return None
    if sid in AEP_HEAL_RECIPES:
        return sid
    if sid in AEP_RECIPE_ALIASES:
        return AEP_RECIPE_ALIASES[sid]
    low = sid.lower()
    for keywords, recipe_id in _AEP_KEYWORD_RECIPE:
        if any(k in low for k in keywords):
            return recipe_id
    return None


def aep_scenario_is_healable(scenario_id: str) -> bool:
    """True if this detected scenario resolves to a Web SDK fix recipe (exact / alias / keyword)."""
    return resolve_aep_recipe(scenario_id) is not None


def stamp_heal_supported(scenarios: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Stamp ``heal_supported`` on each AEP scenario row (mutates in place, returns the list).

    The results UI shows "Auto Heal Now" on every FAIL/WARN row, but rows whose scenario
    resolves to no recipe (infrastructure signals: 404 page tagging, alloy/config presence,
    stability) can never be healed — the button only produced an error (observed live
    2026-07-07 on the "404 Error Page Tagging" row). The frontend hides the button when
    ``heal_supported`` is explicitly ``False``; rows stamped by other platforms' engines
    (no flag) keep today's behavior.
    """
    for scenario in scenarios:
        if isinstance(scenario, dict) and "heal_supported" not in scenario:
            scenario["heal_supported"] = aep_scenario_is_healable(
                str(scenario.get("scenario_id") or "")
            )
    return scenarios


def aep_fix_action_payload(
    interaction_filter_key: Optional[str],
    gap_code: str,
    *,
    correlation_id: Optional[str] = None,
    scenario_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Bridge the generic heal framework -> a concrete AEP Web SDK fix.

    Resolves ``(interaction_filter_key, gap_code)`` to a recipe and returns a payload that is
    BOTH a ``heal_gap_resolver.HealFixAction.payload`` AND a drop-in ``fixes[]`` entry for
    ``aep_heal_setup.run_aep_heal_fix`` (it spreads exactly the recipe keys the deploy reads).
    Returns ``None`` when no recipe resolves (the caller raises ``HealResolutionBlocked``).

    Resolution order:
      1. ``gap_code`` in ``_AEP_GAP_TIER2_RECIPE`` -> Tier-2 correct_firing recipe (gap-driven).
      2. ``scenario_id`` via ``resolve_aep_recipe`` (exact / alias / keyword) when supplied.
      3. ``interaction_filter_key`` via ``_AEP_FILTER_KEY_RECIPE``.
    """
    gap = str(gap_code or "").strip().lower()
    recipe_id: Optional[str] = _AEP_GAP_TIER2_RECIPE.get(gap)
    if recipe_id is None and scenario_id:
        recipe_id = resolve_aep_recipe(scenario_id)
    if recipe_id is None and interaction_filter_key:
        recipe_id = _AEP_FILTER_KEY_RECIPE.get(str(interaction_filter_key).strip().lower())
    if recipe_id is None or recipe_id not in AEP_HEAL_RECIPES:
        return None

    recipe = AEP_HEAL_RECIPES[recipe_id]
    is_tier2 = recipe.get("fix_type") == "correct_firing"
    return {
        "action_type": "aep_rule",
        "recipe_id": recipe_id,
        # scenario_id drives manifest/rollback; fall back to the recipe id itself.
        "scenario_id": str(scenario_id or recipe_id),
        "interaction_filter_key": interaction_filter_key,
        "gap_code": gap,
        "correlation_id": correlation_id,
        "fix_tier": "correct_firing" if is_tier2 else "add_rule",
        **recipe,  # spreads exactly the keys run_aep_heal_fix reads (xdm_path/event_type/... or correction)
    }


def _clean_rule_label(raw: Any) -> str:
    """Printable, compact label for a scoped rule name (audit labels can carry arrows etc.)."""
    text = " ".join(str(raw or "").split())
    text = "".join(ch for ch in text if ch.isascii() and ch.isprintable())
    text = " ".join(text.split()).strip(" -–—>")
    return text[:40].strip() or "element"


def _selector_hash(selector: str) -> str:
    import hashlib

    return hashlib.sha1(selector.encode("utf-8", "replace")).hexdigest()[:6]


# Triggers whose recipes support per-element fan-out (one scoped rule per audited element),
# with the human-readable kind used in the rule name. All these Core event delegates accept an
# elementSelector override (submit + focus + change live-verified 2026-07-05 against the
# demo-org Core package: settings schema allows elementSelector).
_SCOPED_TRIGGER_KIND = {
    "click": "Click",
    "submit": "Form Submit",
    "focus": "Form Start",
    "change": "Form Field Error",
    # enters-viewport watches the form ELEMENT itself (selector unchanged); the settings
    # helper (websdk_rules.event_settings_for) preserves frequency=firstEntry on override.
    "formview": "Form View",
    # custom-code event: the form selector is embedded INSIDE the event source by
    # event_settings_for — element_selector still carries the form's identity for naming.
    "formabandon": "Form Abandon",
}


def _scoped_event_selector(trigger: str, selector: str) -> str:
    """The selector the deployed rule actually fires on, given the ROW's element selector.

    Click/submit rules fire on the element itself. Form-start (focus) and field-error
    (change) rows carry the FORM's selector, but those events happen on the fields INSIDE
    it — scope to those.
    """
    if str(trigger or "") in ("focus", "change"):
        return f"{selector} input, {selector} textarea, {selector} select"
    return selector


def build_scoped_rule_name(label: str, selector: str, kind: str = "Click") -> str:
    """Unique per-element rule name — the bulb's own switch (Phase 3, 2026-07-05).

    The hash comes from the element's SELECTOR (its identity), so the same element always
    maps to the same rule name: a re-heal of an already-healed element collides on the name
    and is skipped as already-healed instead of deploying a duplicate double-firing rule.
    ``kind`` names the interaction in the rule ("Click" / "Form Submit"), keyed off the
    recipe trigger via _SCOPED_TRIGGER_KIND.
    """
    return f"AEP Heal - {kind}: {_clean_rule_label(label)} [{_selector_hash(selector)}]"


def build_aep_heal_plan(
    config_data: Optional[Dict[str, Any]],
    heal_context: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Return the ordered Web SDK fixes for the healable scenarios named in ``heal_context``.

    ``heal_context["scenario_ids"]`` is the list of detected scenarios the user chose to heal.
    Scenarios without a recipe are reported in ``skipped_scenarios`` (not silently dropped).

    Phase 3 (2026-07-05) — per-element fan-out: a scenario on a scoped-capable recipe
    (click or form submit, see _SCOPED_TRIGGER_KIND) whose heal row carries a captured
    ``element_metadata.selector`` gets its OWN rule scoped to exactly that element
    (unique name, shared XDM data element per recipe). Rows without a selector — and
    recipes on other triggers — keep the grouped one-rule-per-recipe behavior and are
    reported in ``grouped_scenarios`` so the UI can say those bulbs share a switch.
    """
    heal_context = heal_context or {}
    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
    rows_by_scenario: Dict[str, Dict[str, Any]] = {}
    for row in heal_context.get("heal_rows") or []:
        if isinstance(row, dict) and str(row.get("scenario_id") or "").strip():
            rows_by_scenario.setdefault(str(row["scenario_id"]).strip(), row)

    fixes: List[Dict[str, Any]] = []
    skipped: List[str] = []
    grouped: List[str] = []
    seen = set()
    seen_recipes = set()
    seen_selectors = set()
    for sid in scenario_ids:
        if sid in seen:
            continue
        seen.add(sid)
        recipe_id = resolve_aep_recipe(sid)
        if recipe_id is None:
            skipped.append(sid)
            continue
        recipe = AEP_HEAL_RECIPES[recipe_id]

        row = rows_by_scenario.get(sid) or {}
        meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
        selector = str((meta or {}).get("selector") or "").strip()
        trigger = str(recipe.get("trigger") or "")
        scoped_kind = _SCOPED_TRIGGER_KIND.get(trigger)
        if (
            selector
            and scoped_kind
            and recipe.get("fix_type") != "correct_firing"
        ):
            # Dedup per (recipe, element): two rows pointing the SAME recipe at the SAME
            # physical element share one switch. The recipe is part of the key — healing
            # submit AND form-start for the same form is two different switches.
            dedup_key = (recipe_id, selector)
            if dedup_key in seen_selectors:
                continue
            seen_selectors.add(dedup_key)
            label = (meta or {}).get("control_label") or row.get("scenario_title") or ""
            fixes.append({
                "scenario_id": sid,
                "recipe_id": recipe_id,
                **recipe,
                # Name hashes the ROW's selector (the element's identity); the deployed
                # trigger may fire on a derived selector (focus -> fields inside the form).
                "rule_name": build_scoped_rule_name(str(label), selector, scoped_kind),
                "element_selector": _scoped_event_selector(trigger, selector),
                "control_label": _clean_rule_label(label),
            })
            continue

        # Grouped fallback: one rule per recipe (pre-Phase-3 behavior).
        if recipe_id in seen_recipes:
            grouped.append(sid)
            continue
        seen_recipes.add(recipe_id)
        # Keep the DETECTED scenario_id (for manifest/rollback) + the canonical recipe_id used.
        fixes.append({"scenario_id": sid, "recipe_id": recipe_id, **AEP_HEAL_RECIPES[recipe_id]})

    return {
        "flow": "aep_websdk_heal",
        "fixes": fixes,
        "skipped_scenarios": skipped,
        "grouped_scenarios": grouped,
        "scenario_ids": scenario_ids,
    }
