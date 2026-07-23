"""Site-first expected contract: use whatever the website pushed."""

from core.contract.goal_generator_from_observed import (
    prefer_site_contract,
    select_site_interaction_push,
)
from core.contract.generator import TrackingContract


def test_select_site_interaction_push_skips_gtm_noise():
    pushes = [
        {"event": "gtm.js"},
        {"event": "pageLoad", "pageInfo": {"name": "About"}},
        {
            "event": "clickInteraction",
            "clickInteraction": {"label": "Subscribe", "category": "Button click"},
        },
    ]
    selected = select_site_interaction_push(pushes)
    assert selected is not None
    assert selected["event"] == "clickInteraction"


def test_prefer_site_contract_overrides_hardcoded_blueprint_event():
    blueprint = TrackingContract(
        interaction_filter_key="button_click",
        platform="adobe_launch",
        expected_datalayer_push={
            "event": "internalcampaignClick",
            "internalCampaign": {"ctatext": "Subscribe", "category": "Button click"},
        },
        datalayer_event_name="internalcampaignClick",
        datalayer_root="internalCampaign",
        event_trigger_type="Click",
        beacon_type="link",
        required_field_paths=["internalCampaign.ctatext", "internalCampaign.category"],
        scenario_id="button_click_tracking",
    )
    pushes = [
        {
            "event": "clickInteraction",
            "label": "Subscribe",
            "category": "Button click",
        }
    ]
    preferred = prefer_site_contract(
        blueprint,
        pushes,
        interaction_filter_key="button_click",
        scenario_id="button_click_tracking",
    )
    assert preferred is not None
    assert preferred.datalayer_event_name == "clickInteraction"
    assert preferred.interaction_filter_key == "button_click"


def test_prefer_site_contract_no_fallback_when_no_site_push():
    blueprint = TrackingContract(
        interaction_filter_key="button_click",
        platform="adobe_launch",
        expected_datalayer_push={"event": "internalcampaignClick"},
        datalayer_event_name="internalcampaignClick",
        datalayer_root="internalCampaign",
        event_trigger_type="Click",
        beacon_type="link",
        required_field_paths=[],
        scenario_id="button_click_tracking",
    )
    preferred = prefer_site_contract(blueprint, [{"event": "gtm.js"}, {"event": "pageLoad"}])
    # Blueprint fallback disabled — must not return hardcoded contract.
    assert preferred is None
    # Legacy fallback (commented out in prefer_site_contract):
    # assert preferred is blueprint


def test_prefer_site_contract_logs_site_crawled_source(tmp_path, monkeypatch):
    from core.contract.goal_generator_from_observed import SOURCE_SITE_CRAWLED
    import monitoring.logging_config as logging_config

    class _Capture:
        def __init__(self):
            self.messages = []

        def info(self, message, *args, **kwargs):
            self.messages.append(str(message))

    main_dir = tmp_path / "main"
    main_dir.mkdir()
    run_log = main_dir / "application_test.log"
    run_log.write_text("", encoding="utf-8")
    monkeypatch.setattr(logging_config, "get_current_run_log_path", lambda: run_log)
    monkeypatch.setattr(logging_config, "get_main_logs_dir", lambda: main_dir)

    blueprint = TrackingContract(
        interaction_filter_key="click_phone",
        platform="adobe_launch",
        expected_datalayer_push={"event": "clickInteraction"},
        datalayer_event_name="clickInteraction",
        datalayer_root="clickInteraction",
        event_trigger_type="Click",
        beacon_type="link",
        required_field_paths=[],
        scenario_id="click_to_phone_tracking",
    )
    audit = _Capture()
    prefer_site_contract(
        blueprint,
        [{"event": "clickInteraction", "label": "+91 1800 123 4567", "category": "Phone Click"}],
        interaction_filter_key="click_phone",
        scenario_id="click_to_phone_tracking",
        audit_logger=audit,
    )
    assert audit.messages
    assert "crawled from site" in audit.messages[0]
    assert "clickInteraction" in audit.messages[0]
    assert SOURCE_SITE_CRAWLED == "site_crawled"
    written = run_log.read_text(encoding="utf-8")
    assert "Expected event crawled from site" in written
    assert "click_to_phone_tracking" in written

def test_select_form_family_prefers_form_event_over_click():
    pushes = [
        {"event": "clickInteraction", "label": "x"},
        {"event": "formStart", "form": {"name": "Contact"}},
        {"event": "pageLoad"},
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="form")
    assert selected is not None
    assert selected["event"] == "formStart"


def test_select_scroll_family_prefers_scroll_event():
    pushes = [
        {"event": "clickInteraction"},
        {"event": "scrollDepth", "scroll": {"percent": "50"}},
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="scroll")
    assert selected is not None
    assert selected["event"] == "scrollDepth"


def test_select_prefers_structured_site_push_over_ga4_display_label():
    """Real adobeDataLayer payload wins over GA4-synthesized 'Scroll Depth' label."""
    pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Vertical scroll", "percent": 25},
        },
        {"event": "Scroll Depth", "percent_scrolled": "50"},
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="scroll")
    assert selected is not None
    assert selected["event"] == "scrollInteraction"
    assert selected["scroll"]["percent"] == 25


def test_prefer_site_contract_scroll_ignores_ga4_label_when_site_push_exists():
    blueprint = TrackingContract(
        interaction_filter_key="scroll",
        platform="adobe_launch",
        expected_datalayer_push={"event": "Scroll Depth"},
        datalayer_event_name="Scroll Depth",
        datalayer_root="",
        event_trigger_type="Scroll",
        beacon_type="link",
        required_field_paths=[],
        scenario_id="scroll_depth_tracking",
    )
    preferred = prefer_site_contract(
        blueprint,
        [
            {
                "event": "scrollInteraction",
                "scroll": {"subtype": "Vertical scroll", "percent": 75},
            },
            {"event": "Scroll Depth", "percent_scrolled": "100"},
        ],
        interaction_filter_key="scroll",
        scenario_id="scroll_depth_tracking",
    )
    assert preferred is not None
    assert preferred.datalayer_event_name == "scrollInteraction"
    assert preferred.datalayer_root == "scroll"


def test_select_scroll_depth_prefers_vertical_subtype_over_recent_reveal():
    """Vertical scroll_depth contract must not adopt a reveal/parallax push that
    fired later in the crawl — its subtype becomes the Launch rule scope
    condition, which would then never match real vertical scrolling."""
    pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Vertical scroll", "percent": 50},
        },
        {
            "event": "scrollInteraction",
            "scroll": {
                "subtype": "Scroll reveal animation",
                "component": "testimonial-card",
            },
        },
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Parallax scroll", "component": "parallax-banner"},
        },
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="scroll")
    assert selected is not None
    assert selected["scroll"]["subtype"] == "Vertical scroll"


def test_select_scroll_subtype_scenarios_prefer_their_own_subtype():
    pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Vertical scroll", "percent": 100},
        },
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Scroll reveal animation", "component": "card"},
        },
    ]
    selected = select_site_interaction_push(
        pushes, interaction_filter_key="scroll_reveal_animation"
    )
    assert selected is not None
    assert selected["scroll"]["subtype"] == "Scroll reveal animation"


def test_select_scroll_depth_falls_back_when_no_vertical_push_exists():
    pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Sticky scroll", "component": "rate-note"},
        },
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="scroll")
    assert selected is not None
    assert selected["scroll"]["subtype"] == "Sticky scroll"


def test_prefer_site_contract_scroll_depth_condition_targets_vertical_subtype():
    """End to end: the generated heal scope condition gates on the vertical subtype."""
    from core.heal.launch.core.launch_rule_scope import (
        build_datalayer_push_condition_source,
    )

    preferred = prefer_site_contract(
        None,
        [
            {
                "event": "scrollInteraction",
                "scroll": {"subtype": "Vertical scroll", "percent": 25},
            },
            {
                "event": "scrollInteraction",
                "scroll": {
                    "subtype": "Scroll reveal animation",
                    "component": "testimonial-card",
                },
            },
        ],
        interaction_filter_key="scroll",
        scenario_id="scroll_depth_tracking",
    )
    assert preferred is not None
    condition = build_datalayer_push_condition_source(preferred)
    assert 'subtype === "vertical scroll"' in condition
    assert "reveal" not in condition


def test_select_click_prefers_structured_root_over_display_label():
    pushes = [
        {
            "event": "clickInteraction",
            "clickInteraction": {"label": "Subscribe", "category": "Button click"},
        },
        {"event": "Button Click", "label": "Subscribe"},
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="button_click")
    assert selected is not None
    assert selected["event"] == "clickInteraction"


def test_select_card_click_prefers_matching_subtype_over_later_button_click():
    """Recency must not steal card_click contracts for a later Close profile push."""
    pushes = [
        {
            "event": "clickInteraction",
            "click": {"subtype": "Card click", "label": "Arun Mehta"},
            "namespace": "adobeDataLayer",
        },
        {
            "event": "clickInteraction",
            "click": {"subtype": "Button click", "label": "Close profile"},
            "namespace": "adobeDataLayer",
        },
    ]
    selected = select_site_interaction_push(pushes, interaction_filter_key="card_click")
    assert selected is not None
    assert selected["click"]["subtype"] == "Card click"


def test_classify_prefers_adobe_datalayer_over_gtm_datalayer_for_same_push():
    from core.contract.goal_generator_from_observed import (
        classify_site_interaction_candidates,
    )

    result = classify_site_interaction_candidates(
        [
            {
                "index": 1,
                "namespace": "dataLayer",
                "payload": {
                    "event": "clickInteraction",
                    "click": {"subtype": "Click to phone", "label": "+91"},
                },
            },
            {
                "index": 2,
                "namespace": "adobeDataLayer",
                "payload": {
                    "event": "clickInteraction",
                    "click": {"subtype": "Click to phone", "label": "+91"},
                },
            },
        ],
        interaction_filter_key="click_phone",
        platform="adobe_launch",
    )
    assert result["selected_candidate"]["namespace"] == "adobeDataLayer"


def test_classify_prefers_datalayer_for_gtm_platform():
    from core.contract.goal_generator_from_observed import (
        classify_site_interaction_candidates,
    )

    result = classify_site_interaction_candidates(
        [
            {
                "index": 1,
                "namespace": "adobeDataLayer",
                "payload": {
                    "event": "select_content",
                    "click": {"subtype": "Click to phone", "label": "+91"},
                },
            },
            {
                "index": 2,
                "namespace": "dataLayer",
                "payload": {
                    "event": "select_content",
                    "click": {"subtype": "Click to phone", "label": "+91"},
                },
            },
        ],
        interaction_filter_key="click_phone",
        platform="gtm",
    )
    assert result["selected_candidate"]["namespace"] == "dataLayer"


def test_prefer_site_contract_form_uses_site_event():
    blueprint = TrackingContract(
        interaction_filter_key="form",
        platform="adobe_launch",
        expected_datalayer_push={"event": "formStart"},
        datalayer_event_name="formStart",
        datalayer_root="form",
        event_trigger_type="focus",
        beacon_type="link",
        required_field_paths=[],
        scenario_id="form_tracking",
    )
    preferred = prefer_site_contract(
        blueprint,
        [{"event": "customFormOpen", "form": {"name": "Signup"}}],
        interaction_filter_key="form",
        scenario_id="form_tracking",
    )
    assert preferred is not None
    assert preferred.datalayer_event_name == "customFormOpen"


def test_prefer_site_contract_hover_no_fallback():
    blueprint = TrackingContract(
        interaction_filter_key="hover",
        platform="adobe_launch",
        expected_datalayer_push={"event": "hover"},
        datalayer_event_name="hover",
        datalayer_root="hover",
        event_trigger_type="mouseover",
        beacon_type="link",
        required_field_paths=[],
        scenario_id="hover_interaction_tracking",
    )
    preferred = prefer_site_contract(
        blueprint,
        [{"event": "gtm.js"}, {"event": "clickInteraction"}],
        interaction_filter_key="hover",
    )
    assert preferred is None
