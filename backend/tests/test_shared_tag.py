from __future__ import annotations

from core.audit.shared_tag import (
    assign_probe_roles,
    choose_probe_control,
    inherited_metadata,
    share_family,
    siblings_in_family,
)


def test_share_family_groups_aem_cmp_buttons():
    a = {
        "tag": "a",
        "class_name": "cmp-button cmp-button--primary",
        "text": "Get started",
        "href": "/cards",
    }
    b = {
        "tag": "a",
        "class_name": "cmp-button",
        "text": "Apply Now",
        "href": "/apply",
    }
    assert share_family(a) == "aem_cmp_button"
    assert share_family(b) == share_family(a)


def test_share_family_keeps_native_button_separate_from_cmp():
    native = {"tag": "button", "class_name": "", "text": "Accept cookies"}
    cta = {"tag": "a", "class_name": "cmp-button", "text": "Know More"}
    assert share_family(native) != share_family(cta)


def test_share_family_groups_card_links_and_hover_targets():
    cards = [
        {"tag": "a", "class_name": "card offer-card", "text": f"Card {i}", "href": f"/{i}"}
        for i in range(3)
    ]
    families = {share_family(c) for c in cards}
    assert len(families) == 1
    assert next(iter(families)).startswith("link:")


def test_assign_probe_roles_one_probe_rest_inherit_when_capped():
    entries = []
    for i, text in enumerate(["Get started", "Apply Now", "Know More"]):
        entries.append(
            {
                "identity": f"u{i}",
                "control": {
                    "tag": "a",
                    "class_name": "cmp-button",
                    "text": text,
                    "selector": f"[data-cdp-audit-btn='btn:{i}']",
                },
                "mapped_keys": {"button_click"},
            }
        )
    assign_probe_roles(entries, ordered_keys=["button_click"], probe_cap=1)
    roles = [e["shared_tag_role"] for e in entries]
    assert roles.count("probe") == 1
    assert roles.count("inherit") == 2


def test_assign_probe_roles_prefers_cta_family_over_native_when_capped():
    entries = [
        {
            "identity": "cookie",
            "control": {"tag": "button", "class_name": "", "text": "Accept"},
            "mapped_keys": {"button_click"},
        },
        {
            "identity": "cta",
            "control": {"tag": "a", "class_name": "cmp-button", "text": "Apply Now"},
            "mapped_keys": {"button_click"},
        },
    ]
    assign_probe_roles(entries, ordered_keys=["button_click"], probe_cap=1)
    by_id = {e["identity"]: e["shared_tag_role"] for e in entries}
    assert by_id["cta"] == "probe"
    assert by_id["cookie"] == "unprobed"


def test_choose_probe_control_all_families_when_uncapped(monkeypatch):
    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    controls = [
        {"tag": "a", "class_name": "cmp-button", "text": "Apply Now", "selector": "#a"},
        {"tag": "a", "class_name": "cmp-button", "text": "Know More", "selector": "#b"},
        {"tag": "button", "class_name": "", "text": "Accept", "selector": "#c"},
    ]
    probes = choose_probe_control(controls, probe_cap=0)
    assert len(probes) == 2
    families = {share_family(p) for p in probes}
    assert "aem_cmp_button" in families


def test_inherited_metadata_is_not_heal_eligible():
    meta = inherited_metadata(
        {"selector": "[data-cdp-audit-btn='btn:2']", "selector_unique": True},
        family="aem_cmp_button",
        probed_label="Get started",
        sibling_labels=["Apply Now"],
        sibling_count=3,
    )
    assert meta["shared_tag_inherited"] is True
    assert meta["heal_eligible"] is False
    assert meta["selector"] == "[data-cdp-audit-btn='btn:2']"


def test_siblings_in_family_skips_probed_selector():
    controls = [
        {"tag": "a", "class_name": "cmp-button", "text": "A", "selector": "#a"},
        {"tag": "a", "class_name": "cmp-button", "text": "B", "selector": "#b"},
    ]
    sibs = siblings_in_family(
        controls, family="aem_cmp_button", probed_selector="#a"
    )
    assert len(sibs) == 1
    assert sibs[0]["text"] == "B"


def test_plan_shared_tag_probes_skips_page_level_scroll():
    from types import SimpleNamespace

    from core.celery_audit_consumer import _is_page_level_spec, _plan_shared_tag_probes

    spec = SimpleNamespace(action="scroll", selector="body", key="scroll")
    assert _is_page_level_spec(spec) is True
    assert _plan_shared_tag_probes(spec, [{"tag": "body"}]) == [None]


def test_plan_shared_tag_probes_covers_hover_and_click_families(monkeypatch):
    from types import SimpleNamespace

    from core.celery_audit_consumer import _plan_shared_tag_probes

    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_FAST_PROBES", raising=False)
    spec = SimpleNamespace(action="hover", selector=".card", key="hover")
    controls = [
        {"tag": "a", "class_name": "card", "text": "Offer 1", "selector": "#c1"},
        {"tag": "a", "class_name": "card", "text": "Offer 2", "selector": "#c2"},
        {"tag": "button", "class_name": "", "text": "Menu", "selector": "#m"},
    ]
    probes = _plan_shared_tag_probes(spec, controls)
    assert None not in probes
    assert len(probes) == 2



def test_share_family_groups_aem_cmp_buttons():
    a = {
        "tag": "a",
        "class_name": "cmp-button cmp-button--primary",
        "text": "Get started",
        "href": "/cards",
    }
    b = {
        "tag": "a",
        "class_name": "cmp-button",
        "text": "Apply Now",
        "href": "/apply",
    }
    assert share_family(a) == "aem_cmp_button"
    assert share_family(b) == share_family(a)


def test_share_family_keeps_native_button_separate_from_cmp():
    native = {"tag": "button", "class_name": "", "text": "Accept cookies"}
    cta = {"tag": "a", "class_name": "cmp-button", "text": "Know More"}
    assert share_family(native) != share_family(cta)


def test_assign_probe_roles_one_probe_rest_inherit_when_capped():
    entries = []
    for i, text in enumerate(["Get started", "Apply Now", "Know More"]):
        entries.append(
            {
                "identity": f"u{i}",
                "control": {
                    "tag": "a",
                    "class_name": "cmp-button",
                    "text": text,
                    "selector": f"[data-cdp-audit-btn='btn:{i}']",
                },
                "mapped_keys": {"button_click"},
            }
        )
    assign_probe_roles(entries, ordered_keys=["button_click"], probe_cap=1)
    roles = [e["shared_tag_role"] for e in entries]
    assert roles.count("probe") == 1
    assert roles.count("inherit") == 2


def test_inherited_metadata_is_not_heal_eligible():
    meta = inherited_metadata(
        {"selector": "[data-cdp-audit-btn='btn:2']", "selector_unique": True},
        family="aem_cmp_button",
        probed_label="Get started",
        sibling_labels=["Apply Now"],
        sibling_count=3,
    )
    assert meta["shared_tag_inherited"] is True
    assert meta["heal_eligible"] is False
    assert meta["selector"] == "[data-cdp-audit-btn='btn:2']"


def test_siblings_in_family_skips_probed_selector():
    controls = [
        {"tag": "a", "class_name": "cmp-button", "text": "A", "selector": "#a"},
        {"tag": "a", "class_name": "cmp-button", "text": "B", "selector": "#b"},
    ]
    sibs = siblings_in_family(
        controls, family="aem_cmp_button", probed_selector="#a"
    )
    assert len(sibs) == 1
    assert sibs[0]["text"] == "B"
