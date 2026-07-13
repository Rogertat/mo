"""Migration tests for the deploy_requests approval-gate columns.

Verifies ``ensure_deploy_request_governance_columns`` is idempotent, adds the
five columns + action index to a legacy-shaped table, and no-ops when the
table does not exist (fresh DBs are owned by create_all).
"""

from sqlalchemy import inspect, text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from db.migration.add_deploy_request_governance_columns import (
    ensure_deploy_request_governance_columns,
)
from models import DeployRequestDB

LEGACY_DDL = """
CREATE TABLE deploy_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    config_id INTEGER NOT NULL,
    deployment_type VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,
    requested_by_user_id INTEGER,
    requested_by_email VARCHAR(255),
    requested_by_role VARCHAR(50),
    reviewed_by_user_id INTEGER,
    reviewed_by_email VARCHAR(255),
    review_comment VARCHAR(1000),
    implementation_id VARCHAR(255),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
)
"""

NEW_COLUMNS = {"action", "payload", "run_status", "run_completed_at", "run_error"}


def _engine():
    return create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )


def _columns(engine):
    return {col["name"] for col in inspect(engine).get_columns("deploy_requests")}


def test_adds_columns_to_legacy_table_and_is_idempotent():
    engine = _engine()
    with engine.connect() as conn:
        conn.execute(text(LEGACY_DDL))
        conn.commit()
    assert not (NEW_COLUMNS & _columns(engine))

    ensure_deploy_request_governance_columns(engine)
    assert NEW_COLUMNS <= _columns(engine)
    index_names = {ix["name"] for ix in inspect(engine).get_indexes("deploy_requests")}
    assert "ix_deploy_requests_action" in index_names

    # Second run: no error, no duplicates.
    ensure_deploy_request_governance_columns(engine)
    assert NEW_COLUMNS <= _columns(engine)

    # Legacy rows survive and read back with NULL gate columns via the model.
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO deploy_requests "
                "(project_id, config_id, deployment_type, status, created_at, updated_at) "
                "VALUES (1, 10, 'adobe', 'pending', '2026-01-01', '2026-01-01')"
            )
        )
        conn.commit()
    with Session(engine) as session:
        row = session.exec(select(DeployRequestDB)).one()
        assert row.action is None
        assert row.payload is None
        assert row.run_status is None


def test_noop_when_table_absent():
    engine = _engine()
    ensure_deploy_request_governance_columns(engine)  # must not raise
    assert "deploy_requests" not in inspect(engine).get_table_names()


def test_model_created_tables_already_have_columns():
    engine = _engine()
    DeployRequestDB.__table__.create(bind=engine)
    assert NEW_COLUMNS <= _columns(engine)
    ensure_deploy_request_governance_columns(engine)  # idempotent over create_all too
