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

from core.platform.aep_websdk.rules import CLICK_NAME_TOKEN, SCROLL_PERCENT_TOKEN, SEARCH_TERM_TOKEN


WEB_WEBINTERACTION_FIELDCHANGE = "web.webinteraction.fieldChange"
THIS_NAME = "%this.name%"
WEB_WEBINTERACTION_LINKCLICKS_VALUE = "web.webInteraction.linkClicks.value"
WEB_WEBINTERACTION_LINKCLICKS = "web.webinteraction.linkClicks"
WEB_WEBINTERACTION_LINKCLICKS_2 = "web.webInteraction.linkClicks"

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
    # web_interaction_name resolves the clicked control's text at runtime — the 2026-07-12
    # dropdown closure run proved every click-family contract REQUIRES web.webInteraction.name
    # (required_fields in tracking_blueprint_registry) and a manual sendEvent rule, unlike
    # alloy's automatic click collection, does not set it (gap missing_field, live). The name
    # comes from the shared CLICK_NAME_TOKEN custom-code data element rather than
    # %this.@cleanText%: the bare token resolves EMPTY when the click binds to a textless
    # element (live: the logo anchor's beacon carried name='' because the click landed on the
    # image inside it). The resolver climbs to the nearest actionable ancestor and falls back
    # text → aria-label/title → img alt → href leaf (see rules.click_name_resolver_source).
    "aep_button_click_tracking": {
        "issue": "Button / CTA clicks not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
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
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
        "event_type": "web.webinteraction.formSubmit",
        "web_interaction_type": "other",
        "web_interaction_name": "Form submit",
        "trigger": "submit",
        "data_element_name": "AEP Heal - Form Submit XDM",
        "rule_name": "AEP Heal - Form Submit sendEvent",
    },
    "aep_form_start_tracking": {
        "issue": "Form-start interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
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
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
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
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
        "event_type": "web.webinteraction.formView",
        "web_interaction_type": "other",
        "web_interaction_name": "Form view",
        "trigger": "formview",
        "data_element_name": "AEP Heal - Form View XDM",
        "rule_name": "AEP Heal - Form View sendEvent",
    },
    "aep_form_abandon_tracking": {
        "issue": "Form-abandon interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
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
    # interaction with its own eventType + type="other" + the typed search term as name — a valid,
    # standard shape the Edge accepts. (The old `siteSearch.term` / `search` shape was non-standard
    # XDM and would likely be dropped.) The searchsubmit EVENT stamps the term onto
    # window.__aepHealSearchTerm; %AEP Heal - Search Term% resolves it at send-event time.
    "aep_internal_search_classified": {
        "issue": "Internal site search not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
        "event_type": "web.webinteraction.internalSearch",
        "web_interaction_type": "other",
        "web_interaction_name": SEARCH_TERM_TOKEN,
        "trigger": "submit",
        "data_element_name": "AEP Heal - Internal Search XDM",
        "rule_name": "AEP Heal - Internal Search sendEvent",
    },
    "aep_scroll_depth": {
        "issue": "Scroll depth not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
        "event_type": "web.webinteraction.scroll",
        "web_interaction_type": "other",
        # Dynamic milestone (25% / 50% / 75% / 100%) from the Scroll Percent DE — matches the
        # aep_websdk scroll contract (web.webInteraction.name = Scroll Milestone).
        "web_interaction_name": SCROLL_PERCENT_TOKEN,
        "trigger": "scroll",
        "data_element_name": "AEP Heal - Scroll Depth XDM",
        "rule_name": "AEP Heal - Scroll Depth sendEvent",
    },
    # Horizontal product-strip scroll (e.g. #product-scroll / .horizontal-scroll-track). Distinct
    # from vertical scroll depth: listens to scrollLeft on dedicated tracks and stamps
    # web.webInteraction.name as H-25% / H-50% / H-75% / H-100%.
    "aep_horizontal_scroll": {
        "issue": "Horizontal scroll engagement not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
        "event_type": "web.webinteraction.scroll",
        "web_interaction_type": "other",
        "web_interaction_name": SCROLL_PERCENT_TOKEN,
        "trigger": "horizontalscroll",
        "data_element_name": "AEP Heal - Horizontal Scroll XDM",
        "rule_name": "AEP Heal - Horizontal Scroll sendEvent",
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
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_2,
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
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # Required by the dropdown contract — see the aep_button_click_tracking comment
        # (missing_field proven live on this exact recipe, 2026-07-12 closure run).
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "dropdown",
        "data_element_name": "AEP Heal - Dropdown XDM",
        "rule_name": "AEP Heal - Dropdown sendEvent",
    },
    "aep_location_tracking": {
        "issue": "Location / branch-finder interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # Required by the location contract — same live-found gap as dropdown.
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "location",
        "data_element_name": "AEP Heal - Location XDM",
        "rule_name": "AEP Heal - Location sendEvent",
    },
    # --- Authentication family (WBS 9.2) — login / signup / forgot password / social login.
    # Like dropdown/location these are DEDICATED CLICK recipes scoped to the auth controls.
    # Deliberate divergence from the spec doc's userAccount.* eventTypes: the shipped auth
    # contracts (tracking_blueprint_registry, F2-migrated) expect web.webinteraction.linkClicks
    # and the comparator matches eventType by STRICT equality — a userAccount.login beacon
    # would audit as wrong_event. That is also the honest shape: ground truth (Luma) shows
    # real logins surfacing as linkClicks on the submit click, and a userAccount-strict
    # contract would FAIL correctly-tracked auto-collection sites. Reporting still separates
    # the flows: each recipe deploys its own named rule, and webInteraction.name carries the
    # clicked control's text. Moving to userAccount.* is a contract redesign (catalog + DB
    # migration + schema field-group mount for the loginThirdParty marker) — a team decision,
    # not a recipe-side call.
    "aep_login_tracking": {
        "issue": "Login interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "login",
        "data_element_name": "AEP Heal - Login XDM",
        "rule_name": "AEP Heal - Login sendEvent",
    },
    "aep_signup_tracking": {
        "issue": "Signup / registration interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "signup",
        "data_element_name": "AEP Heal - Signup XDM",
        "rule_name": "AEP Heal - Signup sendEvent",
    },
    "aep_forgot_password_tracking": {
        "issue": "Forgot-password interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "forgotpassword",
        "data_element_name": "AEP Heal - Forgot Password XDM",
        "rule_name": "AEP Heal - Forgot Password sendEvent",
    },
    "aep_social_login_tracking": {
        "issue": "Social / third-party login interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "sociallogin",
        "data_element_name": "AEP Heal - Social Login XDM",
        "rule_name": "AEP Heal - Social Login sendEvent",
    },
    # --- statusMessage family (WBS 9.1) — error / success messages shown to the user. These are
    # IMPRESSIONS, not clicks: the trigger is enters-viewport on the message element (fires for
    # both static banners scrolled into view and dynamically-inserted ones — Core's poller picks
    # up new elements; a MutationObserver custom-code event would MISS static banners entirely,
    # e.g. the bench's always-rendered save/payment banners). Two hard constraints:
    #   * xdm_path is EMPTY on purpose: a non-web.webinteraction.* eventType that carried the
    #     webInteraction.linkClicks metric would satisfy has_web_interaction_link_click() and
    #     false-PASS click contracts (util/aep_xdm_utils.py:99-109). eventType alone makes the
    #     payload count as interaction XDM (push_is_xdm_interaction).
    #   * PII guard: the XDM payload is built ENTIRELY from constants at deploy time (eventType +
    #     type/name) — message text, which interpolates emails/amounts/account numbers, never
    #     leaves the page.
    "aep_error_message_tracking": {
        "issue": "Error messages shown to users are not sent to AEP",
        "xdm_path": "",
        "event_type": "web.statusMessage.error",
        "web_interaction_type": "other",
        "web_interaction_name": "Error message",
        "trigger": "errormessage",
        "data_element_name": "AEP Heal - Error Message XDM",
        "rule_name": "AEP Heal - Error Message sendEvent",
    },
    "aep_success_message_tracking": {
        "issue": "Success / confirmation messages not sent to AEP",
        "xdm_path": "",
        "event_type": "web.statusMessage.success",
        "web_interaction_type": "other",
        "web_interaction_name": "Success message",
        "trigger": "successmessage",
        # Doorman: [role="status"] is also the accessibility hook for loading spinners and
        # progress indicators (two live on the bench alone) — a spinner scrolling into view must
        # not count as a "success message". Element-shape check only; no text is read.
        "condition_source": (
            "var el = event && event.element; if (!el) return false; "
            "if (el.getAttribute && el.getAttribute('aria-busy') === 'true') return false; "
            "if (el.querySelector && el.querySelector('progress, .spinner, .loading')) return false; "
            "var cls = String(el.className || ''); "
            "return !/(^|[\\s-])(spinner|loading|progress)([\\s-]|$)/i.test(cls);"
        ),
        "data_element_name": "AEP Heal - Success Message XDM",
        "rule_name": "AEP Heal - Success Message sendEvent",
    },
    # --- fieldChange + siteSearch family (WBS 9.3). Filters/sort are click-shaped per their
    # shipped contracts (linkClicks + required name). Checkbox/radio emit the honest
    # web.webinteraction.fieldChange — their shipped contracts still say formStart (the
    # eventType ground truth proved never fires); closing those rows needs the contract
    # re-shape decision, same bucket as hover/form/search. The standard siteSearch
    # refinement*/sortType fields need a schema field-group mount (Platform-side) plus value
    # data elements — deferred exactly like the shipped search recipe defers term capture.
    "aep_filter_tracking": {
        "issue": "Filter selections not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "filterselect",
        "data_element_name": "AEP Heal - Filter XDM",
        "rule_name": "AEP Heal - Filter sendEvent",
    },
    "aep_sort_selection_tracking": {
        "issue": "Sort selections not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "sortselect",
        "data_element_name": "AEP Heal - Sort XDM",
        "rule_name": "AEP Heal - Sort sendEvent",
    },
    "aep_checkbox_tracking": {
        "issue": "Checkbox selections not sent to AEP",
        "xdm_path": "",
        "event_type": WEB_WEBINTERACTION_FIELDCHANGE,
        "web_interaction_type": "other",
        # PII guard: the FIELD's identifier, never its value/label ("codes only").
        "web_interaction_name": THIS_NAME,
        "trigger": "checkboxchange",
        "data_element_name": "AEP Heal - Checkbox XDM",
        "rule_name": "AEP Heal - Checkbox sendEvent",
    },
    "aep_radio_tracking": {
        "issue": "Radio-button selections not sent to AEP",
        "xdm_path": "",
        "event_type": WEB_WEBINTERACTION_FIELDCHANGE,
        "web_interaction_type": "other",
        # Spec: the VALUE token (e.g. "monthly"), never the human label.
        "web_interaction_name": "%this.value%",
        "trigger": "radiochange",
        "data_element_name": "AEP Heal - Radio XDM",
        "rule_name": "AEP Heal - Radio sendEvent",
    },
    # --- linkClicks-reuse core family (WBS 9.4). All contract-shaped (linkClicks + dynamic
    # name = the clicked control's text, which carries the modal phase Confirm/Cancel or the
    # carousel control). Video rides the native media-play delegate so autoplay-free sites
    # capture only user intent.
    "aep_modal_tracking": {
        "issue": "Modal / dialog interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "modalclick",
        "data_element_name": "AEP Heal - Modal XDM",
        "rule_name": "AEP Heal - Modal sendEvent",
    },
    "aep_carousel_tracking": {
        "issue": "Carousel / slider interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "carouselclick",
        "data_element_name": "AEP Heal - Carousel XDM",
        "rule_name": "AEP Heal - Carousel sendEvent",
    },
    "aep_video_play_tracking": {
        "issue": "Video play interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # A <video> has no text — name the media element by its identifier.
        "web_interaction_name": "%this.id%",
        "trigger": "mediaplay",
        "data_element_name": "AEP Heal - Video Play XDM",
        "rule_name": "AEP Heal - Video Play sendEvent",
    },
    # --- Templated tail (WBS 9.5) — the shared click/change/impression templates.
    "aep_tab_tracking": {
        "issue": "Tab selections not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "tabclick",
        "data_element_name": "AEP Heal - Tab XDM",
        "rule_name": "AEP Heal - Tab sendEvent",
    },
    "aep_multi_select_tracking": {
        "issue": "Multi-select dropdown interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "multiselectchange",
        "data_element_name": "AEP Heal - Multi-Select XDM",
        "rule_name": "AEP Heal - Multi-Select sendEvent",
    },
    "aep_side_drawer_tracking": {
        "issue": "Side-drawer interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "drawerclick",
        "data_element_name": "AEP Heal - Side Drawer XDM",
        "rule_name": "AEP Heal - Side Drawer sendEvent",
    },
    "aep_hamburger_menu_tracking": {
        "issue": "Hamburger-menu interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "hamburgerclick",
        "data_element_name": "AEP Heal - Hamburger Menu XDM",
        "rule_name": "AEP Heal - Hamburger Menu sendEvent",
    },
    # Navigation family (remaining after hamburger) — linkClicks reuse with nav-scoped
    # selectors from navigation_probe (same XDM shape as CTA / hamburger heals).
    "aep_menu_navigation_tracking": {
        "issue": "Menu navigation interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "menuclick",
        "data_element_name": "AEP Heal - Menu Navigation XDM",
        "rule_name": "AEP Heal - Menu Navigation sendEvent",
    },
    "aep_breadcrumb_navigation_tracking": {
        "issue": "Breadcrumb navigation interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "breadcrumbclick",
        "data_element_name": "AEP Heal - Breadcrumb Navigation XDM",
        "rule_name": "AEP Heal - Breadcrumb Navigation sendEvent",
    },
    "aep_pagination_tracking": {
        "issue": "Pagination interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "paginationclick",
        "data_element_name": "AEP Heal - Pagination XDM",
        "rule_name": "AEP Heal - Pagination sendEvent",
    },
    "aep_sidebar_navigation_tracking": {
        "issue": "Sidebar navigation interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "sidebarclick",
        "data_element_name": "AEP Heal - Sidebar Navigation XDM",
        "rule_name": "AEP Heal - Sidebar Navigation sendEvent",
    },
    "aep_anchor_link_navigation_tracking": {
        "issue": "Anchor link navigation interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "anchorclick",
        "data_element_name": "AEP Heal - Anchor Link Navigation XDM",
        "rule_name": "AEP Heal - Anchor Link Navigation sendEvent",
    },
    # Gesture family — custom eventTypes (no linkClicks metric) so they cannot false-PASS a
    # click contract. Triggers are Core custom-code events mirroring gesture_probe actions.
    "aep_swipe_tracking": {
        "issue": "Swipe gestures not sent to AEP",
        "xdm_path": "",
        "event_type": "web.gesture.swipe",
        "web_interaction_type": "other",
        "web_interaction_name": "Swipe",
        "trigger": "gestureswipe",
        "data_element_name": "AEP Heal - Swipe XDM",
        "rule_name": "AEP Heal - Swipe sendEvent",
    },
    "aep_drag_and_drop_tracking": {
        "issue": "Drag-and-drop gestures not sent to AEP",
        "xdm_path": "",
        "event_type": "web.gesture.dragDrop",
        "web_interaction_type": "other",
        "web_interaction_name": "Drag and drop",
        "trigger": "gesturedrag",
        "data_element_name": "AEP Heal - Drag and Drop XDM",
        "rule_name": "AEP Heal - Drag and Drop sendEvent",
    },
    "aep_pinch_zoom_tracking": {
        "issue": "Pinch-zoom gestures not sent to AEP",
        "xdm_path": "",
        "event_type": "web.gesture.pinchZoom",
        "web_interaction_type": "other",
        "web_interaction_name": "Pinch zoom",
        "trigger": "gesturepinch",
        "data_element_name": "AEP Heal - Pinch Zoom XDM",
        "rule_name": "AEP Heal - Pinch Zoom sendEvent",
    },
    "aep_pull_to_refresh_tracking": {
        "issue": "Pull-to-refresh gestures not sent to AEP",
        "xdm_path": "",
        "event_type": "web.gesture.pullToRefresh",
        "web_interaction_type": "other",
        "web_interaction_name": "Pull to refresh",
        "trigger": "gesturepull",
        "data_element_name": "AEP Heal - Pull to Refresh XDM",
        "rule_name": "AEP Heal - Pull to Refresh sendEvent",
    },
    "aep_long_press_tracking": {
        "issue": "Long-press gestures not sent to AEP",
        "xdm_path": "",
        "event_type": "web.gesture.longPress",
        "web_interaction_type": "other",
        "web_interaction_name": "Long press",
        "trigger": "gesturelongpress",
        "data_element_name": "AEP Heal - Long Press XDM",
        "rule_name": "AEP Heal - Long Press sendEvent",
    },
    "aep_file_upload_tracking": {
        "issue": "File-upload interactions not sent to AEP",
        "xdm_path": "",
        "event_type": "web.webinteraction.fileUpload",
        "web_interaction_type": "other",
        # PII guard: the FIELD's identifier — never the file name/path (%this.value% would
        # leak C:\\fakepath\\<filename>).
        "web_interaction_name": THIS_NAME,
        "trigger": "fileupload",
        "data_element_name": "AEP Heal - File Upload XDM",
        "rule_name": "AEP Heal - File Upload sendEvent",
    },
    # Impressions (denominators for CTR) — non-click eventTypes with NO linkClicks metric, so
    # they can never satisfy a click contract's capture window (same isolation rule as the
    # statusMessage family).
    "aep_popup_impression_tracking": {
        "issue": "Popup impressions not sent to AEP",
        "xdm_path": "",
        "event_type": "web.popup.impression",
        "web_interaction_type": "other",
        "web_interaction_name": "Popup impression",
        "trigger": "popupimpression",
        "data_element_name": "AEP Heal - Popup Impression XDM",
        "rule_name": "AEP Heal - Popup Impression sendEvent",
    },
    "aep_overlay_impression_tracking": {
        "issue": "Full-screen overlay impressions not sent to AEP",
        "xdm_path": "",
        "event_type": "web.overlay.impression",
        "web_interaction_type": "other",
        "web_interaction_name": "Overlay impression",
        "trigger": "overlayimpression",
        "data_element_name": "AEP Heal - Overlay Impression XDM",
        "rule_name": "AEP Heal - Overlay Impression sendEvent",
    },
    # --- Backlog 13 (WBS 7.x tail, 2026-07-13) — the recipe-less detection keys. Three
    # proven templates: fieldChange (checkbox/radio), linkClicks click (modal/tab), and
    # statusMessage impressions (error/success). Triggers/selectors mirror what each key's
    # PROBE actually drives (input_probe / popup_overlay_probe / hero_media_probe /
    # feedback_probe / auth_probe), so the deployed rule fires under the audit.
    #
    # fieldChange family — text / date / OTP entry. PII guard: web.webInteraction.name is
    # the FIELD's identifier (%this.name%), NEVER %this.value% — typed text is user data
    # and OTP digits are credentials. Caveat (documented, native-select precedent): fields
    # with no name attribute resolve an empty name and fail the contract's required-name
    # check honestly.
    "aep_text_input_tracking": {
        "issue": "Text-input interactions not sent to AEP",
        "xdm_path": "",
        "event_type": WEB_WEBINTERACTION_FIELDCHANGE,
        "web_interaction_type": "other",
        "web_interaction_name": THIS_NAME,
        "trigger": "textinput",
        "data_element_name": "AEP Heal - Text Input XDM",
        "rule_name": "AEP Heal - Text Input sendEvent",
    },
    "aep_date_picker_tracking": {
        "issue": "Date-picker interactions not sent to AEP",
        "xdm_path": "",
        "event_type": WEB_WEBINTERACTION_FIELDCHANGE,
        "web_interaction_type": "other",
        "web_interaction_name": THIS_NAME,
        "trigger": "datechange",
        "data_element_name": "AEP Heal - Date Picker XDM",
        "rule_name": "AEP Heal - Date Picker sendEvent",
    },
    "aep_otp_input_tracking": {
        "issue": "OTP-input interactions not sent to AEP",
        "xdm_path": "",
        "event_type": WEB_WEBINTERACTION_FIELDCHANGE,
        "web_interaction_type": "other",
        # HARD PII rule: the digits are credentials — only the field identifier ever leaves
        # the page. %this.value% must never appear in this recipe.
        "web_interaction_name": THIS_NAME,
        "trigger": "otpchange",
        "data_element_name": "AEP Heal - OTP Input XDM",
        "rule_name": "AEP Heal - OTP Input sendEvent",
    },
    # linkClicks click family — dedicated click triggers scoped to each control kind.
    "aep_alert_popup_tracking": {
        "issue": "Alert-popup interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "alertpopupclick",
        "data_element_name": "AEP Heal - Alert Popup XDM",
        "rule_name": "AEP Heal - Alert Popup sendEvent",
    },
    "aep_popup_tracking": {
        "issue": "Pop-up opener interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        # Opens modals/dialogs (Apply Now, View Profile, Express Interest) — NOT buttons
        # inside an already-open dialog (those belong to modalclick).
        "trigger": "popupclick",
        "data_element_name": "AEP Heal - Pop up XDM",
        "rule_name": "AEP Heal - Pop up sendEvent",
    },
    "aep_tooltip_tracking": {
        "issue": "Tooltip interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        # Click-to-show tooltips (tap/ⓘ icons). The HOVER-shown variant is the separate
        # Hover tooltip key, closed by aep_hover_tracking.
        "trigger": "tooltipclick",
        "data_element_name": "AEP Heal - Tooltip XDM",
        "rule_name": "AEP Heal - Tooltip sendEvent",
    },
    "aep_image_zoom_tracking": {
        "issue": "Image-zoom interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "imagezoomclick",
        "data_element_name": "AEP Heal - Image Zoom XDM",
        "rule_name": "AEP Heal - Image Zoom sendEvent",
    },
    "aep_lightbox_tracking": {
        "issue": "Lightbox interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "lightboxclick",
        "data_element_name": "AEP Heal - Lightbox XDM",
        "rule_name": "AEP Heal - Lightbox sendEvent",
    },
    "aep_gallery_tracking": {
        "issue": "Gallery interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "galleryclick",
        "data_element_name": "AEP Heal - Gallery XDM",
        "rule_name": "AEP Heal - Gallery sendEvent",
    },
    "aep_toast_tracking": {
        "issue": "Toast-notification interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # Toast text is UI copy (resolver text branch). Sites that interpolate
        # account data into toasts are a documented caveat.
        "web_interaction_name": CLICK_NAME_TOKEN,
        # IMPRESSION: toasts appear after an action (comment submit, save, …).
        # Core Click never fires unless the visitor clicks the toast; enters-
        # viewport + firstEntry matches success/error message behaviour.
        "trigger": "toastimpression",
        "data_element_name": "AEP Heal - Toast XDM",
        "rule_name": "AEP Heal - Toast sendEvent",
    },
    "aep_password_toggle_tracking": {
        "issue": "Password-toggle interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # PII-safe by construction: the resolver reads the toggle BUTTON's UI copy
        # (aria-label "Show password"), never the password field or its value.
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "passwordtoggleclick",
        "data_element_name": "AEP Heal - Password Toggle XDM",
        "rule_name": "AEP Heal - Password Toggle sendEvent",
    },
    "aep_otp_verification_tracking": {
        "issue": "OTP-verification interactions not sent to AEP",
        "xdm_path": WEB_WEBINTERACTION_LINKCLICKS_VALUE,
        "xdm_value": 1,
        "event_type": WEB_WEBINTERACTION_LINKCLICKS,
        # The VERIFY button's text ("Verify OTP") — the submit step of the OTP flow.
        # Digits stay in aep_otp_input_tracking territory and NEVER leave the page.
        "web_interaction_name": CLICK_NAME_TOKEN,
        "trigger": "otpverifyclick",
        "data_element_name": "AEP Heal - OTP Verify XDM",
        "rule_name": "AEP Heal - OTP Verify sendEvent",
    },
    # statusMessage impression family — loading / progress are OBSERVED states, not clicks
    # (same isolation rule as error/success: xdm_path empty so a click contract can never
    # false-PASS on them; payload built entirely from deploy-time constants).
    "aep_loading_indicator_tracking": {
        "issue": "Loading indicators shown to users are not sent to AEP",
        "xdm_path": "",
        "event_type": "web.statusMessage.loading",
        "web_interaction_type": "other",
        "web_interaction_name": "Loading indicator",
        "trigger": "loadingimpression",
        "data_element_name": "AEP Heal - Loading Indicator XDM",
        "rule_name": "AEP Heal - Loading Indicator sendEvent",
    },
    "aep_progress_bar_tracking": {
        "issue": "Progress bars shown to users are not sent to AEP",
        "xdm_path": "",
        "event_type": "web.statusMessage.progress",
        "web_interaction_type": "other",
        "web_interaction_name": "Progress bar",
        "trigger": "progressimpression",
        "data_element_name": "AEP Heal - Progress Bar XDM",
        "rule_name": "AEP Heal - Progress Bar sendEvent",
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
    "horizontal_scroll_tracking": "aep_horizontal_scroll",
    # Click-family probe ids that contain no healable keyword (so the keyword fallback misses them).
    # They map to DEDICATED dropdown/location recipes whose selectors actually fire on the real
    # controls — better than Adobe's generic Button/CTA mapping — and avoid the same-recipe dedup
    # collapse in build_aep_heal_plan.
    "dropdown_menu_tracking": "aep_dropdown_tracking",
    "location_interaction_tracking": "aep_location_tracking",
    "tabs_tracking": "aep_tab_tracking",
    # Backlog 13 (2026-07-13): the EXACT scenario ids the audit emits for these rows
    # (verified against the bench audit artifacts — every one is <filter_key>_tracking).
    # Exact aliases beat keyword matching, so ordering hazards ("otp" vs "otp_verification",
    # "tooltip" vs "hover_tooltip") never arise for the real ids.
    "text_input_tracking": "aep_text_input_tracking",
    "date_picker_tracking": "aep_date_picker_tracking",
    "otp_input_tracking": "aep_otp_input_tracking",
    "alert_popup_tracking": "aep_alert_popup_tracking",
    "popup_tracking": "aep_popup_tracking",
    "tooltip_tracking": "aep_tooltip_tracking",
    "image_zoom_tracking": "aep_image_zoom_tracking",
    "lightbox_interaction_tracking": "aep_lightbox_tracking",
    "gallery_interaction_tracking": "aep_gallery_tracking",
    "toast_notifications_tracking": "aep_toast_tracking",
    "password_toggle_tracking": "aep_password_toggle_tracking",
    "otp_verification_tracking": "aep_otp_verification_tracking",
    "loading_indicators_tracking": "aep_loading_indicator_tracking",
    "progress_bars_tracking": "aep_progress_bar_tracking",
    "internal_search_tracking": "aep_internal_search_classified",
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
    # Horizontal before the generic ("scroll",) so horizontal_scroll_* scenario ids route right.
    (("horizontal_scroll", "horizontalscroll"), "aep_horizontal_scroll"),
    (("scroll",), "aep_scroll_depth"),
    (("hover",), "aep_hover_tracking"),
    # Specific form PHASES before the generic ("form",) fallback, so phase variant labels route right
    # (incl. per-form rows like aep_form_start_2 — without the form_start entry they would fall
    # through to the submit recipe).
    (("form_field_error", "field_error", "fielderror", "validation_error"), "aep_form_field_error_tracking"),
    (("form_load", "formload", "form_view", "formview", "form_impression"), "aep_form_load_tracking"),
    (("form_abandon", "formabandon"), "aep_form_abandon_tracking"),
    (("form_start", "formstart"), "aep_form_start_tracking"),
    # statusMessage family — before the generic ("form",) so e.g. "form_error_message" variants
    # route to the message recipe, not the submit recipe.
    (("error_message", "errormessage"), "aep_error_message_tracking"),
    (("success_message", "successmessage"), "aep_success_message_tracking"),
    # Auth family — most-specific first ("social_login" contains "login"; the reset flow must
    # not fall into the generic login match) and all before the generic ("form",) fallback.
    (("social_login", "sociallogin", "third_party_login", "oauth"), "aep_social_login_tracking"),
    (("forgot_password", "forgotpassword", "password_reset", "reset_password"), "aep_forgot_password_tracking"),
    (("signup", "sign_up", "register", "create_profile", "createprofile"), "aep_signup_tracking"),
    (("login", "signin", "sign_in"), "aep_login_tracking"),
    # WBS 9.3–9.5 families. "filter" before the generic matches; "file_upload" before ("form",)
    # (upload widgets usually live inside forms and must not route to the submit recipe).
    (("filter",), "aep_filter_tracking"),
    (("category_selection", "category_select"), "aep_filter_tracking"),
    (("sort_selection", "sort_select", "sortselect", "sort_by", "sortby"), "aep_sort_selection_tracking"),
    (("checkbox",), "aep_checkbox_tracking"),
    (("radio",), "aep_radio_tracking"),
    (("file_upload", "fileupload", "upload"), "aep_file_upload_tracking"),
    (("confirmation_dialog", "modal", "dialog"), "aep_modal_tracking"),
    (("carousel", "slider_interaction", "slideshow"), "aep_carousel_tracking"),
    (("video",), "aep_video_play_tracking"),
    (("multi_select", "multiselect"), "aep_multi_select_tracking"),
    (("tab_selection", "tab_switch", "tab_click", "tabs_"), "aep_tab_tracking"),
    (("side_drawer", "sidedrawer", "drawer"), "aep_side_drawer_tracking"),
    (("hamburger",), "aep_hamburger_menu_tracking"),
    # Navigation remaining keys — before generic ("button"/"click"/"link") so
    # anchor_link_navigation does not false-route to the CTA recipe.
    (("menu_navigation", "menu_nav"), "aep_menu_navigation_tracking"),
    (("breadcrumb",), "aep_breadcrumb_navigation_tracking"),
    (("pagination", "page_link", "pager"), "aep_pagination_tracking"),
    (("sidebar_navigation", "sidebar_nav", "sidenav"), "aep_sidebar_navigation_tracking"),
    (("anchor_link", "anchorlink", "in_page_anchor"), "aep_anchor_link_navigation_tracking"),
    # Gesture family — custom eventTypes; before generic click/form fallbacks.
    (("swipe",), "aep_swipe_tracking"),
    (("drag_and_drop", "draganddrop", "drag_drop"), "aep_drag_and_drop_tracking"),
    (("pinch_zoom", "pinchzoom", "pinch"), "aep_pinch_zoom_tracking"),
    (("pull_to_refresh", "pulltorefresh", "pull_refresh"), "aep_pull_to_refresh_tracking"),
    (("long_press", "longpress", "press_and_hold"), "aep_long_press_tracking"),
    (("fullscreen_overlay", "full_screen_overlay", "overlay_impression", "takeover"), "aep_overlay_impression_tracking"),
    (("popup_tracking", "popup_open"), "aep_popup_tracking"),
    (("popup_impression", "popup_view"), "aep_popup_impression_tracking"),
    # Backlog 13 (2026-07-13). Deliberately SPECIFIC keywords, ordered inside this list so
    # earlier families keep their variants: "tooltip" sits AFTER ("hover",) so hover_tooltip
    # stays on the hover recipe; otp_verification is matched before otp_input's tokens; no
    # bare "loading"/"zoom"/"alert"/"progress" (they collide with download/hover_zoom/
    # alert-banner/page-loading style ids).
    (("otp_verification", "otp_verify", "otpverify"), "aep_otp_verification_tracking"),
    (("otp_input", "otpinput", "one_time_code", "otp"), "aep_otp_input_tracking"),
    (("password_toggle", "show_password", "toggle_password"), "aep_password_toggle_tracking"),
    (("text_input", "textinput", "text_field"), "aep_text_input_tracking"),
    (("date_picker", "datepicker", "date_input"), "aep_date_picker_tracking"),
    (("alert_popup", "alertpopup"), "aep_alert_popup_tracking"),
    (("tooltip",), "aep_tooltip_tracking"),
    (("image_zoom", "imagezoom"), "aep_image_zoom_tracking"),
    (("lightbox",), "aep_lightbox_tracking"),
    (("gallery",), "aep_gallery_tracking"),
    (("toast", "snackbar"), "aep_toast_tracking"),
    (("loading_indicator", "loadingindicator", "spinner"), "aep_loading_indicator_tracking"),
    (("progress_bar", "progressbar"), "aep_progress_bar_tracking"),
    (("form",), "aep_form_submit_classified"),
    # page_load is the audit interaction_filter_key (and CDP scenario suffix); page_view is
    # the recipe/scenario naming. Both must resolve — CDP emits ``cdp_aep_websdk_page_load``.
    (("page_view", "pageview", "page_views", "page_load", "pageload"), "aep_page_view"),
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
    "popup": "aep_popup_tracking",
    "hero_banner": "aep_button_click_tracking",
    "click_phone": "aep_button_click_tracking",
    "click_whatsapp": "aep_button_click_tracking",
    "click_to_top": "aep_button_click_tracking",
    "page_load": "aep_page_view",
    "scroll": "aep_scroll_depth",
    "horizontal_scroll": "aep_horizontal_scroll",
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
    # Feedback family (WBS 9.1) — the audit's Feedback Interactions rows.
    "error_messages": "aep_error_message_tracking",
    "success_messages": "aep_success_message_tracking",
    # Authentication family (WBS 9.2). password_toggle / otp_verification joined via the
    # backlog-13 recipes (2026-07-13, user-directed) with hard PII guards: only the toggle /
    # verify BUTTON's UI copy is captured — OTP digits and password values never leave the page.
    "login": "aep_login_tracking",
    "signup": "aep_signup_tracking",
    "forgot_password": "aep_forgot_password_tracking",
    "social_login": "aep_social_login_tracking",
    # fieldChange + siteSearch family (WBS 9.3).
    "filters": "aep_filter_tracking",
    "sort_selection": "aep_sort_selection_tracking",
    "checkbox_selection": "aep_checkbox_tracking",
    "radio_button_selection": "aep_radio_tracking",
    # linkClicks-reuse core family (WBS 9.4). confirmation_dialogs rides the modal recipe
    # (the spec's "confirmation-dialog extension" — same dialog-scoped click, the button text
    # in webInteraction.name carries confirm/cancel).
    "modal_interaction": "aep_modal_tracking",
    "confirmation_dialogs": "aep_modal_tracking",
    "carousel_slider": "aep_carousel_tracking",
    "video_play_pause": "aep_video_play_tracking",
    # Templated tail (WBS 9.5).
    "tabs": "aep_tab_tracking",
    "multi_select_dropdown": "aep_multi_select_tracking",
    "side_drawer": "aep_side_drawer_tracking",
    "hamburger_menu": "aep_hamburger_menu_tracking",
    "menu_navigation": "aep_menu_navigation_tracking",
    "breadcrumb_navigation": "aep_breadcrumb_navigation_tracking",
    "pagination": "aep_pagination_tracking",
    "sidebar_navigation": "aep_sidebar_navigation_tracking",
    "anchor_link_navigation": "aep_anchor_link_navigation_tracking",
    # UI aliases category_selection → filters; keep a direct recipe map for CDP/legacy rows.
    "category_selection": "aep_filter_tracking",
    "swipe": "aep_swipe_tracking",
    "drag_and_drop": "aep_drag_and_drop_tracking",
    "pinch_zoom": "aep_pinch_zoom_tracking",
    "pull_to_refresh": "aep_pull_to_refresh_tracking",
    "long_press": "aep_long_press_tracking",
    "file_upload": "aep_file_upload_tracking",
    "fullscreen_overlay": "aep_overlay_impression_tracking",
    # Backlog 13 (2026-07-13) — the last recipe-less detection keys.
    "text_input": "aep_text_input_tracking",
    "date_picker": "aep_date_picker_tracking",
    "otp_input": "aep_otp_input_tracking",
    "alert_popup": "aep_alert_popup_tracking",
    "tooltip": "aep_tooltip_tracking",
    "image_zoom": "aep_image_zoom_tracking",
    "lightbox_interaction": "aep_lightbox_tracking",
    "gallery_interaction": "aep_gallery_tracking",
    "toast_notifications": "aep_toast_tracking",
    "password_toggle": "aep_password_toggle_tracking",
    "otp_verification": "aep_otp_verification_tracking",
    "loading_indicators": "aep_loading_indicator_tracking",
    "progress_bars": "aep_progress_bar_tracking",
}

# gap_code -> Tier-2 correct_firing recipe id (overrides the filter_key Tier-1 choice). Only
# duplicate_tracking has a matching AEP Tier-2 recipe today; aep_excessive_firing has no GapCode
# (reachable by scenario id / keyword only).
_AEP_GAP_TIER2_RECIPE: Dict[str, str] = {
    "duplicate_tracking": "aep_duplicate_events",
}


def _filter_key_from_cdp_scenario_id(scenario_id: str) -> str:
    """Extract ``interaction_filter_key`` from CDP ids like ``cdp_aep_websdk_page_load``.

    Nodriver CDP audits emit ``cdp_{platform}_{filter_key}`` (optional ``_{index}``). Those
    ids do not always contain recipe keywords (``page_load`` ≠ ``page_view``), so the heal
    planner must recover the filter key and map via ``_AEP_FILTER_KEY_RECIPE``.
    """
    low = str(scenario_id or "").strip().lower()
    for prefix in ("cdp_aep_websdk_", "cdp_launch_", "cdp_gtm_"):
        if not low.startswith(prefix):
            continue
        rest = low[len(prefix) :]
        if not rest:
            return ""
        parts = rest.rsplit("_", 1)
        if len(parts) == 2 and parts[1].isdigit():
            rest = parts[0]
        return rest
    return ""


def resolve_aep_recipe(
    scenario_id: str,
    *,
    interaction_filter_key: Optional[str] = None,
) -> Optional[str]:
    """Resolve a detected scenario id to a recipe id: exact → alias → keyword → filter key.

    Returns the canonical recipe id (a key in ``AEP_HEAL_RECIPES``), or ``None`` if the scenario
    has no fix (infrastructure signals, deferred scenarios, unrecognised ids).

    ``interaction_filter_key`` is an optional fallback used by CDP/nodriver rows, which carry
    stable filter keys even when the scenario id is ``cdp_aep_websdk_<filter_key>``.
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
    cdp_key = _filter_key_from_cdp_scenario_id(sid)
    if cdp_key and cdp_key in _AEP_FILTER_KEY_RECIPE:
        return _AEP_FILTER_KEY_RECIPE[cdp_key]
    filter_key = str(interaction_filter_key or "").strip().lower()
    if filter_key and filter_key in _AEP_FILTER_KEY_RECIPE:
        return _AEP_FILTER_KEY_RECIPE[filter_key]
    return None


def aep_scenario_is_healable(
    scenario_id: str,
    *,
    interaction_filter_key: Optional[str] = None,
) -> bool:
    """True if this detected scenario resolves to a Web SDK fix recipe (exact / alias / keyword)."""
    return resolve_aep_recipe(
        scenario_id, interaction_filter_key=interaction_filter_key
    ) is not None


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
        if not isinstance(scenario, dict) or "heal_supported" in scenario:
            continue
        sid = str(scenario.get("scenario_id") or "")
        filter_key = str(scenario.get("interaction_filter_key") or "").strip().lower() or None
        healable = aep_scenario_is_healable(sid, interaction_filter_key=filter_key)
        recipe_id = (
            resolve_aep_recipe(sid, interaction_filter_key=filter_key) if healable else None
        )
        meta = scenario.get("element_metadata") if isinstance(scenario.get("element_metadata"), dict) else {}
        if healable and recipe_id == "aep_internal_search_classified":
            from core.interaction.probes.internal_search_probe import (
                enrich_search_metadata_for_heal,
                search_metadata_is_heal_ready,
            )

            meta = enrich_search_metadata_for_heal(meta)
            scenario["element_metadata"] = meta
            healable = search_metadata_is_heal_ready(meta)
        elif healable and recipe_id and str(AEP_HEAL_RECIPES[recipe_id].get("trigger") or "") in _SCOPED_CLICK_METADATA_TRIGGERS:
            # Per-element click rows from audit carry selector + labels; grouped heals
            # (no element context) keep today's healable=True behavior.
            if str(meta.get("selector") or "").strip() or str(meta.get("control_label") or "").strip():
                scoped_key = str(
                    scenario.get("interaction_filter_key")
                    or meta.get("interaction_kind")
                    or ""
                ).strip().lower()
                healable = scoped_click_metadata_is_heal_ready(meta, filter_key=scoped_key)
        scenario["heal_supported"] = healable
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
        recipe_id = resolve_aep_recipe(
            scenario_id, interaction_filter_key=interaction_filter_key
        )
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


def _clean_rule_label(raw: Any, *, max_len: int = 40) -> str:
    """Printable, compact label for a scoped rule name (audit labels can carry arrows etc.)."""
    text = " ".join(str(raw or "").split())
    text = "".join(ch for ch in text if ch.isascii() and ch.isprintable())
    text = " ".join(text.split()).strip(" -–—>")
    return text[:max_len].strip() or "element"


def _scoped_heal_display_name(label: str, section_heading: str = "") -> str:
    """Combine control label + section so duplicate button names stay distinguishable."""
    clean_label = _clean_rule_label(label, max_len=28)
    section_raw = str(section_heading or "").strip()
    clean_section = _clean_rule_label(section_raw, max_len=28) if section_raw else ""
    if clean_section and clean_section.lower() != clean_label.lower():
        combined = f"{clean_label} | {clean_section}"
    else:
        combined = clean_label
    return _clean_rule_label(combined, max_len=50)


def _scoped_analytics_interaction_name(label: str, section_heading: str = "") -> str:
    """Human name stamped into ``web.webInteraction.name`` for a scoped heal.

    Duplicate CTA labels (e.g. six "Apply Now" buttons) must carry section/product context
    in the Edge payload — Launch rule names alone are not visible in analytics reporting.
    """
    return _scoped_heal_display_name(label, section_heading)


def _scoped_data_element_name(recipe_de_name: str, display_name: str, selector: str) -> str:
    """Unique XDM data-element name per scoped element (shared recipe DE would collide names)."""
    base = str(recipe_de_name or "AEP Heal - XDM").strip() or "AEP Heal - XDM"
    display = _clean_rule_label(display_name, max_len=40)
    return f"{base}: {display} [{_selector_hash(selector)}]"


def _recipe_is_link_clicks(recipe: Dict[str, Any]) -> bool:
    """True when the recipe ships the standard ``web.webInteraction.linkClicks`` metric."""
    event_type = str(recipe.get("event_type") or "")
    xdm_path = str(recipe.get("xdm_path") or "")
    return "linkClicks" in event_type or "linkClicks" in xdm_path


# Per-element click-family heals need selector + labels so scoped rules can be named and deployed.
_SCOPED_CLICK_METADATA_TRIGGERS = frozenset(
    {
        "click",
        "dropdown",
        "location",
        "mouseover",
        "tabclick",
        "popupclick",
        "menuclick",
        "breadcrumbclick",
        "paginationclick",
        "sidebarclick",
        "anchorclick",
        "hamburgerclick",
    }
)

# Human-readable category labels stamped on heal payloads (UI + scoped rule names).
_INTERACTION_FILTER_CATEGORY = {
    "tabs": "Tab",
    "dropdown": "Dropdown",
    "location": "Location",
    "hover": "Hover",
    "hover_dropdown": "Hover",
    "button_click": "Click",
    "click": "Click",
    "cta": "Click",
    "text_link": "Click",
    "image_click": "Image",
    "card_click": "Card",
    "logo_home": "Logo",
    "popup": "Pop up",
    "login": "Authentication",
    "signup": "Authentication",
    "password_toggle": "Authentication",  # NOSONAR - interaction filter key, not a credential
    "otp_verification": "Authentication",
    "forgot_password": "Authentication",  # NOSONAR - interaction filter key, not a credential
    "social_login": "Authentication",
    "text_input": "Input",
    "checkbox_selection": "Input",
    "radio_button_selection": "Input",
    "date_picker": "Input",
    "file_upload": "Input",
    "otp_input": "Input",
    "menu_navigation": "Navigation",
    "breadcrumb_navigation": "Navigation",
    "pagination": "Navigation",
    "sidebar_navigation": "Navigation",
    "anchor_link_navigation": "Navigation",
    "hamburger_menu": "Navigation",
    "swipe": "Gesture",
    "drag_and_drop": "Gesture",
    "pinch_zoom": "Gesture",
    "pull_to_refresh": "Gesture",
    "long_press": "Gesture",
}

# Image/card/logo clicks often carry the full CTA in control_label (e.g. "Arun Mehta …")
# without a separate nearest heading — still enough to deploy a scoped rule.
# Hover family CDP rows similarly often lack section/product; selector + label is enough.
_SCOPED_CLICK_LABEL_ONLY_KEYS = frozenset(
    {
        "image_click",
        "card_click",
        "logo_home",
        "search",
        "hover",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
        "hover_animation",
    }
)


def _selector_hash(selector: str) -> str:
    import hashlib

    return hashlib.sha1(selector.encode("utf-8", "replace")).hexdigest()[:6]


# Triggers whose recipes support per-element fan-out (one scoped rule per audited element),
# with the human-readable kind used in the rule name. All these Core event delegates accept an
# elementSelector override (submit + focus + change live-verified 2026-07-05 against the
# demo-org Core package: settings schema allows elementSelector).
_SCOPED_TRIGGER_KIND = {
    "click": "Click",
    "dropdown": "Dropdown",
    "location": "Location",
    "mouseover": "Hover",
    "tabclick": "Tab",
    "popupclick": "Pop up",
    "menuclick": "Menu",
    "breadcrumbclick": "Breadcrumb",
    "paginationclick": "Pagination",
    "sidebarclick": "Sidebar",
    "anchorclick": "Anchor",
    "hamburgerclick": "Hamburger",
    "submit": "Form Submit",
    "searchsubmit": "Search",
    "focus": "Form Start",
    "change": "Form Field Error",
    # enters-viewport watches the form ELEMENT itself (selector unchanged); the settings
    # helper (websdk_rules.event_settings_for) preserves frequency=firstEntry on override.
    "formview": "Form View",
    # custom-code event: the form selector is embedded INSIDE the event source by
    # event_settings_for — element_selector still carries the form's identity for naming.
    "formabandon": "Form Abandon",
}


def enrich_scoped_heal_element_metadata(
    meta: Dict[str, Any],
    *,
    filter_key: str = "",
    trigger: str = "",
) -> Dict[str, Any]:
    """Ensure scoped heal rows carry category + control label in element_metadata."""
    enriched = dict(meta or {})
    key = str(filter_key or enriched.get("interaction_kind") or "").strip().lower()
    category = str(enriched.get("interaction_category") or "").strip()
    if not category:
        category = _INTERACTION_FILTER_CATEGORY.get(key) or _SCOPED_TRIGGER_KIND.get(str(trigger or "").strip(), "")
    if category:
        enriched["interaction_category"] = category
    if key and not str(enriched.get("interaction_kind") or "").strip():
        enriched["interaction_kind"] = key
    label = str(enriched.get("control_label") or enriched.get("text") or "").strip()
    if label:
        enriched["control_label"] = label
    # Prefer explicit CSS; otherwise use Launch/AEP family selectors for hover so
    # CDP rows without a unique stamp still get a deployable mouseover scope.
    if not str(enriched.get("selector") or "").strip() and key.startswith("hover"):
        try:
            from core.heal.launch.core.launch_rule_scope import (
                resolve_element_selector_for_heal,
            )

            family_sel = resolve_element_selector_for_heal(key, enriched)
            if family_sel:
                enriched["selector"] = family_sel
        except Exception:  # noqa: BLE001
            pass
    # Search must rewrite audit stamps via placeholder/id before the generic
    # stamp resolver (which prefers aria-label/title and skips placeholder).
    if key == "search" or str(enriched.get("interaction_kind") or "").strip().lower() == "search":
        from core.interaction.probes.internal_search_probe import enrich_search_metadata_for_heal

        enriched = enrich_search_metadata_for_heal(enriched)
    # CDP audit stamps (data-cdp-audit-btn) exist only in the probe browser session.
    # Deploying them publishes a rule that never matches the live site (Products
    # dropdown click → no alloy call). Replace with production/family selectors.
    from core.heal.launch.core.launch_rule_scope import (
        is_audit_stamp_selector,
        resolve_element_selector_for_heal,
    )

    stored_selector = str(enriched.get("selector") or "").strip()
    if is_audit_stamp_selector(stored_selector):
        resolve_key = key or str(trigger or "").strip().lower()
        resolved = resolve_element_selector_for_heal(resolve_key, enriched)
        if resolved and not is_audit_stamp_selector(resolved):
            enriched["selector"] = resolved
            enriched["selector_source"] = "production_resolved"
        else:
            enriched.pop("selector", None)
            enriched["selector_source"] = "cleared_audit_stamp"
    return enriched


def enrich_heal_row_element_metadata(row: Dict[str, Any]) -> Dict[str, Any]:
    """Merge interaction category + labels onto a heal_rows[] entry (request payload)."""
    if not isinstance(row, dict):
        return row
    enriched_row = dict(row)
    meta = enriched_row.get("element_metadata") if isinstance(enriched_row.get("element_metadata"), dict) else {}
    # Heal triggers may only carry top-level element_context (audit evidence / FE).
    ctx = enriched_row.get("element_context") if isinstance(enriched_row.get("element_context"), dict) else {}
    if ctx:
        merged = dict(ctx)
        merged.update({k: v for k, v in meta.items() if v not in (None, "")})
        meta = merged
    sid = str(enriched_row.get("scenario_id") or "").strip()
    filter_key = str(enriched_row.get("interaction_filter_key") or "").strip().lower()
    if not filter_key:
        filter_key = _filter_key_from_cdp_scenario_id(sid)
    if not filter_key:
        try:
            from core.heal.launch.core.contract_bridge import (
                _resolve_interaction_filter_key_for_row,
            )

            filter_key = str(
                _resolve_interaction_filter_key_for_row(enriched_row) or ""
            ).strip().lower()
        except Exception:
            filter_key = ""
    recipe_id = resolve_aep_recipe(sid, interaction_filter_key=filter_key or None) if sid else None
    trigger = str(AEP_HEAL_RECIPES[recipe_id].get("trigger") or "") if recipe_id else ""
    if recipe_id == "aep_internal_search_classified" and not filter_key:
        filter_key = "search"
    enriched_row["element_metadata"] = enrich_scoped_heal_element_metadata(
        meta,
        filter_key=filter_key,
        trigger=trigger,
    )
    if filter_key and not str(enriched_row.get("interaction_filter_key") or "").strip():
        enriched_row["interaction_filter_key"] = filter_key
    return enriched_row


def scoped_click_metadata_is_heal_ready(
    meta: Dict[str, Any],
    *,
    filter_key: str = "",
) -> bool:
    """True when a click-family row has the address + labels required for scoped heal."""
    selector = str(meta.get("selector") or "").strip()
    control_label = str(meta.get("control_label") or "").strip()
    section = str(meta.get("section_heading") or meta.get("nearest_heading") or "").strip()
    product = str(meta.get("product") or meta.get("data_product") or "").strip()
    if selector and control_label and (section or product):
        return True
    key = str(
        filter_key
        or meta.get("interaction_kind")
        or meta.get("interaction_filter_key")
        or ""
    ).strip().lower()
    # Image/card/logo rows: selector + control label is enough (section often absent).
    return bool(key in _SCOPED_CLICK_LABEL_ONLY_KEYS and selector and control_label)


def _scoped_event_selector(trigger: str, selector: str) -> str:
    """The selector the deployed rule actually fires on, given the ROW's element selector.

    Click/submit rules fire on the element itself. Form-start (focus) and field-error
    (change) rows carry the FORM's selector, but those events happen on the fields INSIDE
    it — scope to those.
    """
    if str(trigger or "") in ("focus", "change"):
        return f"{selector} input, {selector} textarea, {selector} select"
    return selector


def _search_heal_trigger_and_selector(
    recipe_id: str,
    trigger: str,
    selector: str,
    meta: Dict[str, Any],
) -> tuple[str, str, str]:
    """Resolve the deployed trigger/selector/kind for internal-search scoped heals."""
    if recipe_id != "aep_internal_search_classified":
        return trigger, _scoped_event_selector(trigger, selector), _SCOPED_TRIGGER_KIND.get(trigger) or ""

    effective_trigger = str(meta.get("search_trigger") or trigger).strip().lower()
    if effective_trigger == "submit":
        event_selector = str(meta.get("submit_selector") or selector).strip()
    else:
        event_selector = str(meta.get("input_selector") or selector).strip()
    scoped_kind = "Search"
    return (
        effective_trigger,
        _scoped_event_selector(effective_trigger, event_selector or selector),
        scoped_kind,
    )


def build_scoped_rule_name(
    label: str,
    selector: str,
    kind: str = "Click",
    section_heading: str = "",
) -> str:
    """Unique per-element rule name — the bulb's own switch (Phase 3, 2026-07-05).

    The hash comes from the element's SELECTOR (its identity), so the same element always
    maps to the same rule name: a re-heal of an already-healed element collides on the name
    and is skipped as already-healed instead of deploying a duplicate double-firing rule.
    ``kind`` names the interaction category in the rule ("Click" / "Dropdown" / "Form Submit"),
    keyed off the recipe trigger via _SCOPED_TRIGGER_KIND. When ``section_heading`` differs
    from the control label it is appended so two "Apply Now" buttons in different sections
    get distinct rule names.
    """
    display = _scoped_heal_display_name(label, section_heading)
    return f"AEP Heal - {kind}: {display} [{_selector_hash(selector)}]"


def _heal_plan_work_items(heal_context: Dict[str, Any]) -> List[tuple[str, Dict[str, Any]]]:
    """Rows to plan fixes for — one item per heal row when rows are supplied.

    Multiple audited elements can share the same ``scenario_id`` (e.g. four tab bulbs all
    emit ``tabs_tracking``). Iterating deduped ``scenario_ids`` alone would deploy only
    the first tab/dropdown; fan-out must walk ``heal_rows`` instead.
    """
    scenario_filter = {
        str(s).strip()
        for s in (heal_context.get("scenario_ids") or [])
        if str(s).strip()
    }
    heal_rows = [
        row
        for row in (heal_context.get("heal_rows") or [])
        if isinstance(row, dict) and str(row.get("scenario_id") or "").strip()
    ]
    if heal_rows:
        items: List[tuple[str, Dict[str, Any]]] = []
        for row in heal_rows:
            sid = str(row["scenario_id"]).strip()
            if scenario_filter and sid not in scenario_filter:
                continue
            items.append((sid, enrich_heal_row_element_metadata(row)))
        if items:
            return items
    return [(sid, {}) for sid in sorted(scenario_filter)]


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
    work_items = _heal_plan_work_items(heal_context)

    fixes: List[Dict[str, Any]] = []
    skipped: List[str] = []
    grouped: List[str] = []
    seen_recipes = set()
    seen_selectors = set()
    for sid, row in work_items:
        filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
        if not filter_key:
            filter_key = _filter_key_from_cdp_scenario_id(sid)
        if not filter_key:
            try:
                from core.heal.launch.core.contract_bridge import (
                    _resolve_interaction_filter_key_for_row,
                )

                filter_key = str(
                    _resolve_interaction_filter_key_for_row(row) or ""
                ).strip().lower()
            except Exception:
                filter_key = ""
        recipe_id = resolve_aep_recipe(sid, interaction_filter_key=filter_key or None)
        if recipe_id is None:
            skipped.append(sid)
            continue
        recipe = AEP_HEAL_RECIPES[recipe_id]

        meta_raw = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
        trigger = str(recipe.get("trigger") or "")
        if recipe_id == "aep_internal_search_classified" and not filter_key:
            filter_key = "search"
        meta = enrich_scoped_heal_element_metadata(meta_raw, filter_key=filter_key, trigger=trigger)
        selector = str((meta or {}).get("selector") or "").strip()

        search_ready = False
        if recipe_id == "aep_internal_search_classified":
            from core.interaction.probes.internal_search_probe import (
                enrich_search_metadata_for_heal,
                search_metadata_is_heal_ready,
            )

            meta = enrich_search_metadata_for_heal(meta or {})
            search_ready = search_metadata_is_heal_ready(meta or {})
            if not search_ready:
                skipped.append(sid)
                continue
            # Prefer the resolved search input/form selector after enrichment.
            selector = str((meta or {}).get("selector") or selector).strip()
        elif trigger in _SCOPED_CLICK_METADATA_TRIGGERS and selector:
            if not scoped_click_metadata_is_heal_ready(meta or {}, filter_key=filter_key):
                # Incomplete element context (e.g. CDP hover with selector but no
                # section/product). Do NOT skip — fall through to the grouped
                # one-rule-per-recipe deploy that uses recipe default selectors.
                selector = ""
                meta = dict(meta or {})
                meta.pop("selector", None)

        effective_trigger, event_selector, scoped_kind = _search_heal_trigger_and_selector(
            recipe_id,
            trigger,
            selector,
            meta or {},
        )
        if not scoped_kind:
            scoped_kind = _SCOPED_TRIGGER_KIND.get(trigger)
        allow_scoped = (
            search_ready
            if recipe_id == "aep_internal_search_classified"
            else scoped_click_metadata_is_heal_ready(meta or {}, filter_key=filter_key)
        )
        if (
            selector
            and scoped_kind
            and recipe.get("fix_type") != "correct_firing"
            and allow_scoped
        ):
            # Dedup per (recipe, element): two rows pointing the SAME recipe at the SAME
            # physical element share one switch. The recipe is part of the key — healing
            # submit AND form-start for the same form is two different switches.
            dedup_key = (recipe_id, selector)
            if dedup_key in seen_selectors:
                continue
            seen_selectors.add(dedup_key)
            label = (meta or {}).get("control_label") or row.get("scenario_title") or ""
            section = str(
                (meta or {}).get("section_heading") or (meta or {}).get("nearest_heading") or ""
            ).strip()
            fix_trigger = effective_trigger if recipe_id == "aep_internal_search_classified" else trigger
            product = str(
                (meta or {}).get("product")
                or (meta or {}).get("data_product")
                or ""
            ).strip()
            context = section or product.replace("-", " ").replace("_", " ").title()
            # Image/card/search rows without a heading: keep a short unique context from the label
            # so multi-card grids (Arun / Priya / Rajiv / Sunita) do not collide on name.
            if not context and filter_key in _SCOPED_CLICK_LABEL_ONLY_KEYS:
                context = _clean_rule_label(str(label)).split("|")[0].strip()[:48]
            display = _scoped_analytics_interaction_name(str(label), context)
            fix_payload = {
                "scenario_id": sid,
                "recipe_id": recipe_id,
                **recipe,
                "trigger": fix_trigger,
                # Name hashes the ROW's selector (the element's identity); the deployed
                # trigger may fire on a derived selector (focus -> fields inside the form).
                "rule_name": build_scoped_rule_name(str(label), selector, scoped_kind, context),
                "element_selector": event_selector,
                "control_label": _clean_rule_label(label),
                "section_heading": context,
                "interaction_category": scoped_kind,
            }
            # linkClicks Edge payloads must look like ``View Profile | Arun Mehta`` — bake
            # section/product into webInteraction.name on a per-element XDM DE. A shared DE
            # would stamp every scoped rule with the first element's literal name.
            if (
                context
                and _recipe_is_link_clicks(recipe)
                and str(recipe.get("web_interaction_name") or "") == CLICK_NAME_TOKEN
            ):
                fix_payload["web_interaction_name"] = display
                fix_payload["data_element_name"] = _scoped_data_element_name(
                    str(recipe.get("data_element_name") or ""),
                    display,
                    selector,
                )
            fixes.append(fix_payload)
            continue

        # Never deploy an unscoped "all forms submit" search rule — require element context.
        if recipe_id == "aep_internal_search_classified":
            skipped.append(sid)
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
