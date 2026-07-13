"""GoalsManager platform selection persistence (Story 1.9.2)."""
from __future__ import annotations

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from core.contract.goals import (
    GoalsManager,
    analytics_tool_from_platforms,
    platforms_from_analytics_tool,
)
from models import ProjectDB


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        project = ProjectDB(title="Goals Platform Test", project_name="goals-platform")
        s.add(project)
        s.commit()
        s.refresh(project)
        yield s, project.id


def test_platforms_from_analytics_tool_multi_label():
    assert platforms_from_analytics_tool("GTM & GA4, Adobe Analytics") == [
        "launch",
        "gtm",
    ]
    assert platforms_from_analytics_tool("AEP Web SDK") == ["aep_websdk"]
    assert platforms_from_analytics_tool("") == []


def test_analytics_tool_from_platforms_round_trip_labels():
    label = analytics_tool_from_platforms(["gtm", "adobe_launch", "aep"])
    assert "GTM" in label
    assert "Adobe Analytics" in label
    assert "AEP" in label
    assert platforms_from_analytics_tool(label) == ["launch", "gtm", "aep_websdk"]


def test_save_platform_selection_survives_reload(session):
    db, project_id = session
    manager = GoalsManager()

    saved = manager.save_platform_selection(
        db, project_id=project_id, platforms=["gtm", "adobe_launch"]
    )
    assert saved["platforms"] == ["launch", "gtm"]
    assert saved["project_analytics_tool"]

    reloaded = manager.get_platform_selection(db, project_id=project_id)
    assert reloaded["platforms"] == ["launch", "gtm"]
    assert reloaded["project_analytics_tool"] == saved["project_analytics_tool"]

    project = db.get(ProjectDB, project_id)
    assert project is not None
    assert project.project_analytics_tool == saved["project_analytics_tool"]


def test_save_platform_selection_rejects_unknown(session):
    db, project_id = session
    manager = GoalsManager()
    with pytest.raises(ValueError, match="Unsupported"):
        manager.save_platform_selection(
            db, project_id=project_id, platforms=["not_a_platform"]
        )


def test_save_platform_selection_missing_project(session):
    db, _project_id = session
    manager = GoalsManager()
    with pytest.raises(ValueError, match="not found"):
        manager.save_platform_selection(db, project_id=999999, platforms=["gtm"])
