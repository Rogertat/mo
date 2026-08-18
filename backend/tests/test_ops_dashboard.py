from datetime import datetime, timedelta, timezone

from core.ops_dashboard.assembler import (
    build_ops_dashboard_payload,
    format_age,
    format_duration,
    format_hours_short,
    scan_type_label,
    site_name,
)


NOW = datetime(2026, 8, 17, 12, 0, tzinfo=timezone.utc)


def _site(site_id: int, name: str, created_at=None):
    return {
        "id": site_id,
        "name": name,
        "created_at": created_at or NOW - timedelta(days=3),
        "detected_tools": "GTM, Adobe Analytics",
        "analytics_tool": "gtm",
    }


def _audit(**overrides):
    row = {
        "id": 1,
        "project_id": 1,
        "session_id": "s1",
        "url": "https://example.com",
        "overall_status": "PASS",
        "health_score": 90,
        "total_scenarios": 10,
        "passed_scenarios": 8,
        "failed_scenarios": 1,
        "warning_scenarios": 1,
        "created_date": NOW - timedelta(hours=2),
        "evidence_summary": {"total_pages_scanned": 40, "elapsed_s": 372},
        "technical_details": {"scan_type": "deep_scan", "max_pages": 240, "pages_done": 40},
        "performance_metrics": {},
    }
    row.update(overrides)
    return row


def test_format_duration_minutes_and_seconds():
    assert format_duration(372) == "6m 12s"
    assert format_duration(45) == "45s"
    assert format_duration(None) == "—"
    assert format_duration(7200) == "2h 00m"


def test_site_name_and_scan_type_label_fallbacks():
    assert site_name({"id": 9}) == "Site 9"
    assert site_name({"name": "  Xerabank  "}) == "Xerabank"
    assert scan_type_label("deep_scan") == "Deep Scan"
    assert scan_type_label("unknown_kind") == "Scan"


def test_format_age_and_hours_short():
    assert format_age(NOW - timedelta(seconds=20), NOW) == "just now"
    assert format_age(NOW - timedelta(minutes=12), NOW) == "12 min ago"
    assert format_age(NOW - timedelta(hours=5), NOW) == "5h ago"
    assert format_age(None, NOW) == "just now"
    assert format_hours_short(NOW - timedelta(minutes=30), NOW) == "30m"
    assert format_hours_short(NOW - timedelta(hours=2), NOW) == "2h"


def test_empty_workspace_has_zero_jobs_and_kpis():
    payload = build_ops_dashboard_payload(
        sites=[],
        latest_audits=[],
        window_audits=[],
        previous_audits=[],
        running_audits=[],
        scenario_rows=[],
        schedules=[],
        deploy_requests=[],
        connections={"platforms": {}},
        now=NOW,
    )
    assert payload["hero"]["sites_healthy"]["total"] == 0
    assert payload["jobs"] == []
    assert payload["job_counts"]["all"] == 0


def test_builds_failed_running_never_and_approval_jobs():
    sites = [
        _site(1, "Xerabank"),
        _site(2, "Xerago", created_at=NOW - timedelta(days=2)),
        _site(3, "Wealth", created_at=NOW - timedelta(days=3)),
    ]
    latest = [
        _audit(
            id=11,
            project_id=1,
            overall_status="FAILED",
            health_score=0,
            technical_details={
                "scan_type": "deep_scan",
                "max_pages": 240,
                "pages_done": 41,
                "error": "403 on /about",
            },
            created_date=NOW - timedelta(minutes=12),
        ),
        _audit(id=12, project_id=2, overall_status="PASS", health_score=88),
    ]
    running = [
        _audit(
            id=99,
            project_id=2,
            overall_status="RUNNING",
            technical_details={"scan_type": "page_scan", "progress_percentage": 24, "audit_type": "aep"},
            failed_scenarios=2,
            warning_scenarios=1,
            created_date=NOW - timedelta(minutes=6),
        )
    ]
    requests = [
        {
            "id": 7,
            "project_id": 1,
            "status": "pending",
            "action": "heal",
            "deployment_type": "gtm",
            "payload_summary": {"row_count": 6, "categories": ["click"]},
            "created_at": NOW - timedelta(hours=5),
            "requested_by_email": "rakshitha@example.com",
            "project_title": "Xerabankaep",
        }
    ]
    payload = build_ops_dashboard_payload(
        sites=sites,
        latest_audits=latest,
        window_audits=latest + running,
        previous_audits=[],
        running_audits=running,
        scenario_rows=[],
        schedules=[],
        deploy_requests=requests,
        connections={
            "platforms": {
                "gtm": {"connected": True, "status": "connected", "last_synced_at": NOW},
                "adobe_launch": {"connected": False, "status": "disconnected"},
                "adobe_experience_platform": {"connected": False, "status": "disconnected"},
            }
        },
        now=NOW,
    )
    groups = {job["group"] for job in payload["jobs"]}
    assert "failed" in groups
    assert "running" in groups
    assert "approvals" in groups
    assert "never" in groups
    assert payload["hero"]["jobs_open"]["urgent"] >= 2
    assert payload["platforms_healthy"] == 1
    failed = next(job for job in payload["jobs"] if job["group"] == "failed")
    assert failed["band"] == "now"
    assert failed["action_href"].startswith("/")
    approval = next(job for job in payload["jobs"] if job["group"] == "approvals")
    assert "24h SLA" in approval["meta"]
    never = next(job for job in payload["jobs"] if job["group"] == "never")
    assert "Wealth" in never["title"]


def test_t1_gap_buckets_and_tracking_percent():
    sites = [_site(1, "Xerabank")]
    latest = [_audit(total_scenarios=10, passed_scenarios=7)]
    scenarios = [
        {"project_id": 1, "status": "PASS", "filter_key": "button_click", "title": "Checkout CTA"},
        {"project_id": 1, "status": "FAIL", "filter_key": "click_phone", "title": "phone click"},
        {"project_id": 1, "status": "WARN", "filter_key": "form", "title": "form submit"},
        {"project_id": 1, "status": "ORPHAN", "filter_key": "page_load", "title": "page load"},
    ]
    payload = build_ops_dashboard_payload(
        sites=sites,
        latest_audits=latest,
        window_audits=latest,
        previous_audits=[_audit(id=2, total_scenarios=10, passed_scenarios=5)],
        running_audits=[],
        scenario_rows=scenarios,
        schedules=[],
        deploy_requests=[],
        connections={"platforms": {}},
        now=NOW,
    )
    ki = payload["key_interactions"]
    assert ki["required"] == 4
    assert ki["untracked"] == 1
    assert ki["mistracked"] == 1
    assert ki["unused"] == 1
    assert ki["accurate"] == 1
    groups = [job["status"] for job in payload["jobs"] if job["group"] == "gaps"]
    assert "Untracked" in groups
    assert "Mistracked" in groups
    assert "Unused" in groups
    assert payload["hero"]["tracking_verified"]["percent"] == 70
    assert payload["hero"]["tracking_verified"]["delta_pts"] == 20


def test_running_scan_job_and_cancelled_failure_copy():
    sites = [_site(1, "Xerago"), _site(2, "Wealth")]
    running = [
        _audit(
            id=50,
            project_id=2,
            overall_status="RUNNING",
            technical_details={
                "scan_type": "page_scan",
                "audit_type": "gtm",
                "progress_percentage": 40,
                "pages_done": 2,
                "max_pages": 5,
            },
            session_id="sess-50",
            failed_scenarios=1,
            warning_scenarios=1,
        )
    ]
    latest = [
        _audit(
            id=51,
            project_id=1,
            overall_status="CANCELLED",
            evidence_summary={},
            technical_details={"scan_type": "deep_scan", "pages_done": 3, "max_pages": 10},
            session_id="sess-51",
        )
    ]
    payload = build_ops_dashboard_payload(
        sites=sites,
        latest_audits=latest,
        window_audits=latest + running,
        previous_audits=[],
        running_audits=running,
        scenario_rows=[],
        schedules=[],
        deploy_requests=[],
        connections={"platforms": {}},
        now=NOW,
    )
    running_job = next(job for job in payload["jobs"] if job["group"] == "running")
    assert "Page Scan running" in running_job["title"]
    assert running_job["progress"] == 40
    assert "2 findings so far" in running_job["meta"]
    stopped = next(job for job in payload["jobs"] if job["group"] == "failed")
    assert stopped["status"] == "Stopped"
    assert "Stopped at 3/10 pages" in stopped["meta"]


def test_platform_cards_and_median_scan_time():
    sites = [_site(1, "Xerago")]
    latest = [
        _audit(
            evidence_summary={"elapsed_s": 120, "total_pages_scanned": 4},
            technical_details={"scan_type": "deep_scan"},
        )
    ]
    payload = build_ops_dashboard_payload(
        sites=sites,
        latest_audits=latest,
        window_audits=latest,
        previous_audits=[],
        running_audits=[],
        scenario_rows=[],
        schedules=[],
        deploy_requests=[],
        connections={
            "platforms": {
                "gtm": {"connected": True, "status": "connected", "last_synced_at": NOW},
                "adobe_launch": {"connected": True, "status": "connected", "last_synced_at": NOW},
                "adobe_experience_platform": {"connected": False, "status": "disconnected"},
            }
        },
        now=NOW,
    )
    assert payload["platforms_healthy"] == 2
    assert len(payload["platforms"]) == 3
    assert payload["platforms"][0]["key"] == "gtm"


def test_overdue_schedule_and_scan_success_bars():
    sites = [_site(1, "Xerago")]
    latest = [_audit(overall_status="PASS")]
    schedules = [
        {
            "id": 3,
            "project_id": 1,
            "scan_type": "deep_scan",
            "schedule_type": "interval_days",
            "interval_days": 7,
            "next_run_at": NOW - timedelta(days=1),
            "last_run_at": NOW - timedelta(days=8),
            "last_status": "completed",
            "is_active": True,
        }
    ]
    window = [
        _audit(id=1, overall_status="PASS", created_date=NOW - timedelta(days=1)),
        _audit(id=2, overall_status="FAILED", created_date=NOW - timedelta(days=1)),
        _audit(id=3, overall_status="WARN", created_date=NOW),
    ]
    payload = build_ops_dashboard_payload(
        sites=sites,
        latest_audits=latest,
        window_audits=window,
        previous_audits=[],
        running_audits=[],
        scenario_rows=[],
        schedules=schedules,
        deploy_requests=[],
        connections={"platforms": {}},
        now=NOW,
        window_days=7,
    )
    overdue = next(job for job in payload["jobs"] if job["group"] == "schedules")
    assert overdue["status"] == "Overdue"
    assert payload["scan_success"]["failed_runs"] == 1
    assert payload["scan_success"]["total_runs"] == 3
    assert len(payload["scan_success"]["days"]) == 7
    assert payload["next_scheduled"] is None


def test_fixes_that_worked_uses_heal_outcomes():
    payload = build_ops_dashboard_payload(
        sites=[_site(1, "Xerabank")],
        latest_audits=[_audit()],
        window_audits=[],
        previous_audits=[],
        running_audits=[],
        scenario_rows=[],
        schedules=[],
        deploy_requests=[
            {
                "id": 1,
                "project_id": 1,
                "status": "approved",
                "action": "heal",
                "run_status": "completed",
                "run_completed_at": NOW - timedelta(days=1),
            },
            {
                "id": 2,
                "project_id": 1,
                "status": "approved",
                "action": "heal",
                "run_status": "rolled_back",
                "run_completed_at": NOW - timedelta(days=1),
            },
        ],
        connections={"platforms": {}},
        now=NOW,
    )
    fixes = payload["hero"]["fixes_that_worked"]
    assert fixes["applied"] == 2
    assert fixes["verified"] == 1
    assert fixes["undone"] == 1
    assert fixes["percent"] == 50


def test_ops_dashboard_endpoint_returns_payload():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool
    from sqlmodel import Session, SQLModel, create_engine

    from controllers.ops_dashboard_controller import router
    from db.engine import get_db_readonly
    from middleware.jwt_auth import get_current_user
    from models import (
        AnalyticsPresenceAuditDB,
        AnalyticsPresenceScenarioDB,
        AppIntegrationConnectionDB,
        AuditScheduleDB,
        DeployRequestDB,
        ProjectDB,
        UserDB,
    )

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(
        engine,
        tables=[
            ProjectDB.__table__,
            AnalyticsPresenceAuditDB.__table__,
            AnalyticsPresenceScenarioDB.__table__,
            AuditScheduleDB.__table__,
            DeployRequestDB.__table__,
            AppIntegrationConnectionDB.__table__,
        ],
    )
    with Session(engine) as db:
        db.add(
            ProjectDB(
                id=1,
                title="Xerabank",
                project_name="Xerabank",
                owner="admin@test.com",
                is_active=True,
                project_detected_tools="GTM",
            )
        )
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=1,
                audit_session_id="s1",
                url="https://xerabank.test",
                overall_status="PASS",
                health_score=88,
                total_scenarios=10,
                passed_scenarios=9,
                failed_scenarios=1,
                warning_scenarios=0,
                created_date=NOW,
            )
        )
        db.commit()

    app = FastAPI()
    app.include_router(router)

    def _db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_readonly] = _db
    app.dependency_overrides[get_current_user] = lambda: UserDB(
        id=1, name="Admin", email="admin@test.com", role="admin", hashed_password="x"
    )
    client = TestClient(app)
    response = client.get("/api/ops-dashboard")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["hero"]["sites_healthy"]["total"] == 1
    assert body["hero"]["tracking_verified"]["required"] == 10
    assert "jobs" in body
    engine.dispose()

