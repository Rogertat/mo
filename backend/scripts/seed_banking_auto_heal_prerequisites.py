#!/usr/bin/env python3
"""
Seed Banking industry Auto Heal prerequisites and Xerabank (project 3) Define Goals.

Creates the goal → KPI → metric → event chain for:
  - internalcampaignClick (click)
  - hoverInteraction (mouseover)

Also maps the goal to Banking and saves project complete-details when missing.

Usage (from backend/):
  python scripts/seed_banking_auto_heal_prerequisites.py
  python scripts/seed_banking_auto_heal_prerequisites.py --project-id 3
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Type, TypeVar

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import Session, select

from database import DatabaseSessionManager
from models import (
    DimensionDB,
    EvarDB,
    EventDB,
    GoalDB,
    Industry,
    KpiCategoryDB,
    KpiDB,
    MapDimensionEvarDB,
    MapGoalIndustryDB,
    MapGoalKpiCategoryDB,
    MapGoalKpiCategoryKpiDB,
    MapKpiCategoryKpiDB,
    MapKpiDimensionDB,
    MapKpiMetricDB,
    MapMetricEventDB,
    MetricDB,
    ProjectCompleteDetailsDB,
    ProjectDB,
)
from services.heal_interaction_config_service import bootstrap_heal_interaction_mappings

logger = logging.getLogger(__name__)

T = TypeVar("T")

GOAL_NAME = "Engagement Tracking"
CATEGORY_NAME = "CTA & Interaction Tracking"
CLICK_KPI_NAME = "Internal Campaign Click"
HOVER_KPI_NAME = "Hover Engagement"
CLICK_METRIC_NAME = "CTA Clicks"
HOVER_METRIC_NAME = "Hover Events"
CLICK_EVENT_NAME = "internalcampaignClick"
HOVER_EVENT_NAME = "hoverInteraction"
BANKING_INDUSTRY_NAME = "Banking"


def get_or_create(db: Session, model: Type[T], name: str, **fields: Any) -> T:
    row = db.exec(select(model).where(model.name == name)).first()  # type: ignore[attr-defined]
    if row:
        return row
    row = model(name=name, **fields)  # type: ignore[call-arg, misc]
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def ensure_mapping(db: Session, model: Type[T], **filters: Any) -> T:
    query = select(model)
    for key, value in filters.items():
        query = query.where(getattr(model, key) == value)
    existing = db.exec(query).first()
    if existing:
        return existing
    row = model(**filters)  # type: ignore[call-arg, misc]
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def build_project_goals_payload(
    *,
    goal_id: int,
    category_id: int,
    click_kpi_id: int,
    hover_kpi_id: int,
    click_metric_id: int,
    hover_metric_id: int,
    click_event_id: int,
    hover_event_id: int,
    click_dimension_id: int,
    hover_dimension_id: int,
    click_evar_id: int,
    hover_evar_id: int,
) -> list[dict[str, Any]]:
    return [
        {
            "goal_id": goal_id,
            "goal_name": GOAL_NAME,
            "kpi_categories": [
                {
                    "kpi_category_id": category_id,
                    "kpi_category_name": CATEGORY_NAME,
                    "kpis": [
                        {
                            "kpi_id": click_kpi_id,
                            "kpi_name": CLICK_KPI_NAME,
                            "metrics": [
                                {
                                    "metric_id": click_metric_id,
                                    "metric_name": CLICK_METRIC_NAME,
                                    "events": [
                                        {
                                            "event_id": click_event_id,
                                            "event_name": "event10",
                                            "event_scope": "Global",
                                            "event_trigger_type": "click",
                                            "datalayer_event_name": CLICK_EVENT_NAME,
                                            "datalayer_path": ["internalCampaign", "ctatext"],
                                            "adobe_analytics_name": "event10",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_id": click_dimension_id,
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "evars": [
                                        {
                                            "evar_id": click_evar_id,
                                            "evar_name": "eVar22",
                                            "data_layer_path": ["internalCampaign.ctatext"],
                                        }
                                    ],
                                    "properties": [],
                                }
                            ],
                        },
                        {
                            "kpi_id": hover_kpi_id,
                            "kpi_name": HOVER_KPI_NAME,
                            "metrics": [
                                {
                                    "metric_id": hover_metric_id,
                                    "metric_name": HOVER_METRIC_NAME,
                                    "events": [
                                        {
                                            "event_id": hover_event_id,
                                            "event_name": "event11",
                                            "event_scope": "Global",
                                            "event_trigger_type": "mouseover",
                                            "datalayer_event_name": HOVER_EVENT_NAME,
                                            "datalayer_path": ["interaction", "name"],
                                            "adobe_analytics_name": "event11",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_id": hover_dimension_id,
                                    "dimension_name": "Interaction Name",
                                    "evars": [
                                        {
                                            "evar_id": hover_evar_id,
                                            "evar_name": "eVar23",
                                            "data_layer_path": ["interaction.name"],
                                        }
                                    ],
                                    "properties": [],
                                }
                            ],
                        },
                    ],
                }
            ],
        }
    ]


def seed_banking_catalog(db: Session) -> dict[str, int]:
    banking = db.exec(select(Industry).where(Industry.name == BANKING_INDUSTRY_NAME)).first()
    if not banking or not banking.id:
        raise RuntimeError(f"{BANKING_INDUSTRY_NAME} industry not found. Run init_industries first.")

    goal = get_or_create(db, GoalDB, GOAL_NAME)
    category = get_or_create(db, KpiCategoryDB, CATEGORY_NAME)
    click_kpi = get_or_create(db, KpiDB, CLICK_KPI_NAME)
    hover_kpi = get_or_create(db, KpiDB, HOVER_KPI_NAME)
    click_metric = get_or_create(db, MetricDB, CLICK_METRIC_NAME)
    hover_metric = get_or_create(db, MetricDB, HOVER_METRIC_NAME)

    click_event = db.exec(
        select(EventDB).where(EventDB.datalayer_event_name == CLICK_EVENT_NAME)
    ).first()
    if not click_event:
        click_event = EventDB(
            name=CLICK_EVENT_NAME,
            datalayer_event_name=CLICK_EVENT_NAME,
            datalayer_path=["internalCampaign", "ctatext"],
            event_trigger_type="click",
            event_scope="Global",
            Adobe_Analytics_Name="event10",
            is_active=True,
        )
        db.add(click_event)
        db.commit()
        db.refresh(click_event)

    hover_event = db.exec(
        select(EventDB).where(EventDB.datalayer_event_name == HOVER_EVENT_NAME)
    ).first()
    if not hover_event:
        hover_event = EventDB(
            name=HOVER_EVENT_NAME,
            datalayer_event_name=HOVER_EVENT_NAME,
            datalayer_path=["interaction", "name"],
            event_trigger_type="mouseover",
            event_scope="Global",
            Adobe_Analytics_Name="event11",
            is_active=True,
        )
        db.add(hover_event)
        db.commit()
        db.refresh(hover_event)

    click_dimension = get_or_create(db, DimensionDB, "Internal Campaign CTA Text")
    hover_dimension = get_or_create(db, DimensionDB, "Interaction Name")
    click_evar = get_or_create(db, EvarDB, "eVar22", Path='internalCampaign.ctatext')
    hover_evar = get_or_create(db, EvarDB, "eVar23", Path='interaction.name')

    ensure_mapping(
        db,
        MapGoalIndustryDB,
        goal_id_bigint=goal.id,
        industry_id_bigint=banking.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapGoalKpiCategoryDB,
        goal_id_bigint=goal.id,
        kpi_category_id_bigint=category.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiCategoryKpiDB,
        kpi_category_id_bigint=category.id,
        kpi_id_bigint=click_kpi.id,
        kpi_goal_id=goal.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiCategoryKpiDB,
        kpi_category_id_bigint=category.id,
        kpi_id_bigint=hover_kpi.id,
        kpi_goal_id=goal.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapGoalKpiCategoryKpiDB,
        goal_id_bigint=goal.id,
        kpi_category_id_bigint=category.id,
        kpi_id_bigint=click_kpi.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapGoalKpiCategoryKpiDB,
        goal_id_bigint=goal.id,
        kpi_category_id_bigint=category.id,
        kpi_id_bigint=hover_kpi.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiMetricDB,
        kpi_id_bigint=click_kpi.id,
        metric_id_bigint=click_metric.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiMetricDB,
        kpi_id_bigint=hover_kpi.id,
        metric_id_bigint=hover_metric.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapMetricEventDB,
        metric_id_bigint=click_metric.id,
        event_id_bigint=click_event.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapMetricEventDB,
        metric_id_bigint=hover_metric.id,
        event_id_bigint=hover_event.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiDimensionDB,
        kpi_id_bigint=click_kpi.id,
        dimension_id_bigint=click_dimension.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapKpiDimensionDB,
        kpi_id_bigint=hover_kpi.id,
        dimension_id_bigint=hover_dimension.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapDimensionEvarDB,
        dimension_id_bigint=click_dimension.id,
        evar_id_bigint=click_evar.id,
        is_active=True,
    )
    ensure_mapping(
        db,
        MapDimensionEvarDB,
        dimension_id_bigint=hover_dimension.id,
        evar_id_bigint=hover_evar.id,
        is_active=True,
    )

    return {
        "banking_industry_id": banking.id,
        "goal_id": goal.id,
        "category_id": category.id,
        "click_kpi_id": click_kpi.id,
        "hover_kpi_id": hover_kpi.id,
        "click_metric_id": click_metric.id,
        "hover_metric_id": hover_metric.id,
        "click_event_id": click_event.id,
        "hover_event_id": hover_event.id,
        "click_dimension_id": click_dimension.id,
        "hover_dimension_id": hover_dimension.id,
        "click_evar_id": click_evar.id,
        "hover_evar_id": hover_evar.id,
    }


def seed_project_define_goals(db: Session, project_id: int, ids: dict[str, int]) -> None:
    project = db.get(ProjectDB, project_id)
    if not project:
        raise RuntimeError(f"Project {project_id} not found")

    if project.project_industry_id is None:
        project.project_industry_id = ids["banking_industry_id"]
        project.project_industry = BANKING_INDUSTRY_NAME
        db.add(project)
        db.commit()

    goals = build_project_goals_payload(
        goal_id=ids["goal_id"],
        category_id=ids["category_id"],
        click_kpi_id=ids["click_kpi_id"],
        hover_kpi_id=ids["hover_kpi_id"],
        click_metric_id=ids["click_metric_id"],
        hover_metric_id=ids["hover_metric_id"],
        click_event_id=ids["click_event_id"],
        hover_event_id=ids["hover_event_id"],
        click_dimension_id=ids["click_dimension_id"],
        hover_dimension_id=ids["hover_dimension_id"],
        click_evar_id=ids["click_evar_id"],
        hover_evar_id=ids["hover_evar_id"],
    )

    project_data = {"goals": goals}
    title = project.title or project.project_name or f"Project {project_id}"
    existing = db.exec(
        select(ProjectCompleteDetailsDB).where(ProjectCompleteDetailsDB.project_id == project_id)
    ).first()
    now = datetime.now(timezone.utc)

    if existing:
        existing.project_title = title
        existing.project_data = project_data
        existing.updated_date = now
        existing.is_active = True
        db.add(existing)
    else:
        db.add(
            ProjectCompleteDetailsDB(
                project_id=project_id,
                project_title=title,
                project_data=project_data,
                created_date=now,
                updated_date=now,
                is_active=True,
            )
        )

    project.xdr_status = 100
    db.add(project)
    db.commit()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed Banking Auto Heal prerequisites.")
    parser.add_argument("--project-id", type=int, default=3, help="Project to save Define Goals for.")
    parser.add_argument(
        "--skip-project",
        action="store_true",
        help="Only seed industry catalog mappings, do not write project complete-details.",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args()

    heal_rows = bootstrap_heal_interaction_mappings()
    logger.info("Refreshed heal interaction mappings (%s new rows).", heal_rows)

    with DatabaseSessionManager() as db:
        ids = seed_banking_catalog(db)
        logger.info("Banking catalog seeded: %s", json.dumps(ids, indent=2))

        if not args.skip_project:
            seed_project_define_goals(db, args.project_id, ids)
            logger.info("Saved Define Goals for project %s.", args.project_id)

    logger.info("Done. Restart the API if it is running so heal mapping cache refreshes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
