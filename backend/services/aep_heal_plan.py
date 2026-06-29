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
        "trigger": "submit",
        "data_element_name": "AEP Heal - Form Submit XDM",
        "rule_name": "AEP Heal - Form Submit sendEvent",
    },
    "aep_internal_search_classified": {
        "issue": "Internal site search not sent to AEP",
        "xdm_path": "siteSearch.term",
        "event_type": "search",
        "trigger": "submit",
        "data_element_name": "AEP Heal - Site Search XDM",
        "rule_name": "AEP Heal - Internal Search sendEvent",
    },
    "aep_scroll_depth": {
        "issue": "Scroll depth not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.scroll",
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
    "aep_hover_tracking": {
        "issue": "Hover interactions not sent to AEP",
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.linkClicks",
        "trigger": "mouseover",
        "data_element_name": "AEP Heal - Hover XDM",
        "rule_name": "AEP Heal - Hover sendEvent",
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
    # Deferred: aep_form_start_tracking ("focus" trigger — Core has no native focus event).
    # Tier-3 (entitlement-gated): XDM-field corrections, datastream / schema fixes.
}


# Variant detection labels that map to an existing recipe (the audit emits several ids for the
# same interaction). Mirrors Adobe's `adobe_heal_scenario_registry` (exact map + pattern matching)
# so AEP heals the variants too, not just the canonical ids.
AEP_RECIPE_ALIASES = {
    "aep_click_tracking_classified": "aep_button_click_tracking",
    "aep_form_interaction_tracking": "aep_form_submit_classified",
    "aep_scroll_tracking_classified": "aep_scroll_depth",
}

# Explicitly NOT auto-healed (no native trigger / handled elsewhere).
AEP_DEFERRED_SCENARIOS = {"aep_form_start_tracking"}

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
    (("form",), "aep_form_submit_classified"),
    (("page_view", "pageview", "page_views"), "aep_page_view"),
    (("button", "cta", "click", "link"), "aep_button_click_tracking"),
)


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


def build_aep_heal_plan(
    config_data: Optional[Dict[str, Any]],
    heal_context: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Return the ordered Web SDK fixes for the healable scenarios named in ``heal_context``.

    ``heal_context["scenario_ids"]`` is the list of detected scenarios the user chose to heal.
    Scenarios without a recipe are reported in ``skipped_scenarios`` (not silently dropped).
    """
    heal_context = heal_context or {}
    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]

    fixes: List[Dict[str, Any]] = []
    skipped: List[str] = []
    seen = set()
    seen_recipes = set()
    for sid in scenario_ids:
        if sid in seen:
            continue
        seen.add(sid)
        recipe_id = resolve_aep_recipe(sid)
        if recipe_id is None:
            skipped.append(sid)
            continue
        if recipe_id in seen_recipes:
            # A different label for the same interaction is already covered in this plan.
            continue
        seen_recipes.add(recipe_id)
        # Keep the DETECTED scenario_id (for manifest/rollback) + the canonical recipe_id used.
        fixes.append({"scenario_id": sid, "recipe_id": recipe_id, **AEP_HEAL_RECIPES[recipe_id]})

    return {
        "flow": "aep_websdk_heal",
        "fixes": fixes,
        "skipped_scenarios": skipped,
        "scenario_ids": scenario_ids,
    }
