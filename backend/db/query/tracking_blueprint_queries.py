"""Load and persist tracking blueprint registry from the database."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from sqlmodel import Session, select

from models import TrackingBlueprintDB
from core.contract.blueprint.defaults import default_tracking_blueprint_rows
from core.contract.blueprint.models import TrackingBlueprintRegistry


def load_tracking_blueprint_registry(session: Session) -> TrackingBlueprintRegistry:
    rows = session.exec(
        select(TrackingBlueprintDB).order_by(
            TrackingBlueprintDB.platform,
            TrackingBlueprintDB.sort_order,
            TrackingBlueprintDB.interaction_filter_key,
        )
    ).all()
    return TrackingBlueprintRegistry.from_rows(rows)


def count_tracking_blueprints(session: Session) -> int:
    return len(session.exec(select(TrackingBlueprintDB)).all())


_AUTH_CLICK_FILTER_KEYS = frozenset(
    {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)
_INPUT_CHANGE_FILTER_KEYS = frozenset(
    {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
)
_SELECTION_CLICK_FILTER_KEYS = frozenset({"tabs", "filters", "category_selection"})
_SELECTION_CHANGE_FILTER_KEYS = frozenset({"sort_selection", "multi_select_dropdown"})
_NAVIGATION_CLICK_FILTER_KEYS = frozenset(
    {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
)
_POPUP_CLICK_FILTER_KEYS = frozenset({"tooltip", "side_drawer", "fullscreen_overlay"})
_MEDIA_CLICK_FILTER_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
)
_FEEDBACK_CLICK_FILTER_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
    }
)
_GESTURE_CLICK_FILTER_KEYS = frozenset(
    {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)


def seed_default_tracking_blueprints(session: Session) -> int:
    """Insert missing rows and sync family inject contracts from defaults.

    Existing (key, platform) rows are left alone except:
    - auth-family rows still on legacy form/focus → click inject
    - input-family rows still on empty/focus form → change inject
    - selection click rows still missing clickInteraction / event name
    - selection change rows still on click → change inject
    - navigation / popup / media / feedback / gesture click rows still missing clickInteraction / event name
    - gesture AEP rows still on legacy linkClicks → web.gesture.*
    """
    inserted = 0
    updated = 0
    now = datetime.now(timezone.utc)
    existing_rows = list(session.exec(select(TrackingBlueprintDB)).all())
    existing = {
        (row.interaction_filter_key, row.platform): row for row in existing_rows
    }
    defaults_by_key = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }

    for key, row in defaults_by_key.items():
        if key not in existing:
            session.add(
                TrackingBlueprintDB(
                    interaction_filter_key=row["interaction_filter_key"],
                    platform=row["platform"],
                    label=row["label"],
                    coarse_interaction=row["coarse_interaction"],
                    datalayer_event_name=row["datalayer_event_name"],
                    datalayer_root=row["datalayer_root"],
                    event_trigger_type=row["event_trigger_type"],
                    beacon_type=row.get("beacon_type"),
                    required_fields=list(row.get("required_fields") or []),
                    optional_fields=list(row.get("optional_fields") or []),
                    field_bindings=dict(row.get("field_bindings") or {}),
                    dimension_mappings=list(row.get("dimension_mappings") or []),
                    scenario_id=row.get("scenario_id"),
                    issue_types=list(row.get("issue_types") or []),
                    is_active=bool(row.get("is_active", True)),
                    sort_order=int(row.get("sort_order") or 0),
                    updated_at=now,
                )
            )
            inserted += 1
            continue

        filter_key, platform = key
        db_row = existing[key]
        # Upgrade legacy auth form/focus blueprints to click-shaped inject contracts.
        trigger = str(db_row.event_trigger_type or "").strip().lower()
        root = str(db_row.datalayer_root or "").strip().lower()
        event_name = str(db_row.datalayer_event_name or "").strip()
        needs_auth_click_upgrade = filter_key in _AUTH_CLICK_FILTER_KEYS and (
            (platform == "adobe_launch" and (trigger != "click" or root == "form" or not event_name))
            or (platform == "gtm" and (trigger != "click" or not event_name))
            or (
                platform == "aep_websdk"
                and (trigger != "click" or "linkclicks" not in event_name.lower())
            )
        )
        needs_input_change_upgrade = filter_key in _INPUT_CHANGE_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "change" or event_name.lower() != "fieldchange")
            )
            or (platform == "gtm" and (trigger != "change" or not event_name))
            or (
                platform == "aep_websdk"
                and (
                    trigger != "change"
                    or (
                        "fieldchange" not in event_name.lower()
                        and "fileupload" not in event_name.lower()
                    )
                )
            )
        )
        needs_selection_click_upgrade = filter_key in _SELECTION_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
        )
        needs_selection_change_upgrade = filter_key in _SELECTION_CHANGE_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "change" or event_name.lower() != "fieldchange")
            )
            or (platform == "gtm" and (trigger != "change" or not event_name))
        )
        needs_navigation_click_upgrade = filter_key in _NAVIGATION_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
        )
        needs_popup_click_upgrade = filter_key in _POPUP_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
        )
        needs_media_click_upgrade = filter_key in _MEDIA_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
        )
        needs_feedback_click_upgrade = filter_key in _FEEDBACK_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
        )
        needs_gesture_click_upgrade = filter_key in _GESTURE_CLICK_FILTER_KEYS and (
            (
                platform == "adobe_launch"
                and (trigger != "click" or event_name.lower() != "clickinteraction")
            )
            or (platform == "gtm" and (trigger != "click" or not event_name))
            or (
                platform == "aep_websdk"
                and (
                    "linkclicks" in event_name.lower()
                    or "gesture" not in event_name.lower()
                )
            )
        )
        if (
            needs_auth_click_upgrade
            or needs_input_change_upgrade
            or needs_selection_click_upgrade
            or needs_selection_change_upgrade
            or needs_navigation_click_upgrade
            or needs_popup_click_upgrade
            or needs_media_click_upgrade
            or needs_feedback_click_upgrade
            or needs_gesture_click_upgrade
        ):
            db_row.datalayer_event_name = row["datalayer_event_name"]
            db_row.datalayer_root = row["datalayer_root"]
            db_row.event_trigger_type = row["event_trigger_type"]
            db_row.beacon_type = row.get("beacon_type")
            db_row.required_fields = list(row.get("required_fields") or [])
            db_row.optional_fields = list(row.get("optional_fields") or [])
            db_row.field_bindings = dict(row.get("field_bindings") or {})
            db_row.dimension_mappings = list(row.get("dimension_mappings") or [])
            db_row.coarse_interaction = row["coarse_interaction"]
            db_row.scenario_id = row.get("scenario_id") or db_row.scenario_id
            db_row.issue_types = list(row.get("issue_types") or [])
            db_row.updated_at = now
            updated += 1
            continue

        # Existing rows are left as-is. Expected event names come from the live
        # site crawl at audit/heal time — do not overwrite with seed hardcodes.
        continue

    if inserted or updated:
        session.commit()
    return inserted + updated


def replace_tracking_blueprint_registry(
    session: Session,
    registry: TrackingBlueprintRegistry,
) -> TrackingBlueprintRegistry:
    """Replace all blueprint rows with the provided configuration."""
    existing = session.exec(select(TrackingBlueprintDB)).all()
    for row in existing:
        session.delete(row)
    session.commit()

    now = datetime.now(timezone.utc)
    for index, blueprint in enumerate(registry.blueprints):
        fields = blueprint.to_db_fields()
        session.add(
            TrackingBlueprintDB(
                **fields,
                sort_order=index,
                updated_at=now,
            )
        )
    session.commit()
    return load_tracking_blueprint_registry(session)


def list_tracking_blueprint_rows(session: Session) -> List[TrackingBlueprintDB]:
    return list(
        session.exec(
            select(TrackingBlueprintDB).order_by(
                TrackingBlueprintDB.platform,
                TrackingBlueprintDB.sort_order,
                TrackingBlueprintDB.interaction_filter_key,
            )
        ).all()
    )
