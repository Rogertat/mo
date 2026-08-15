from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class DeployRequestDB(SQLModel, table=True):
    """
    Deploy request queue (WBS 3.1).

    A deploy is submitted as a request (status=pending) and a reviewer/approver
    moves it to approved / rejected (or the submitter cancels it). The state
    machine lives in services/deploy_request_queue.py.

    NOTE: this table ALREADY EXISTS in the production DB with live rows; the
    column names here match that schema exactly (deployment_type, requested_by_*,
    reviewed_by_*, review_comment) so the model maps onto the real table. The
    existing FK ``config_id -> autotag_configure.id`` is what drives
    ``_purge_deploy_requests_for_project`` (base_routes) on project delete.
    """

    __tablename__ = "deploy_requests"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    config_id: int = Field(foreign_key="autotag_configure.id", index=True)  # NOT NULL in DB
    deployment_type: str = Field(default="adobe", max_length=20)  # adobe | gtm

    status: str = Field(default="pending", max_length=20, index=True)  # pending | approved | rejected | cancelled

    requested_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    requested_by_email: Optional[str] = Field(default=None, max_length=255, index=True)
    requested_by_role: Optional[str] = Field(default=None, max_length=50)  # requester's role at submit time

    reviewed_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    reviewed_by_email: Optional[str] = Field(default=None, max_length=255)
    review_comment: Optional[str] = Field(default=None, max_length=1000)  # reviewer's note; DB is varchar(1000)

    implementation_id: Optional[str] = Field(default=None, index=True)  # set when an approved deploy runs

    # Approval-gate additions (nullable so pre-existing production rows stay valid).
    action: Optional[str] = Field(default=None, max_length=20, index=True)  # heal | rollback; NULL = legacy row
    payload: Optional[Dict] = Field(default=None, sa_column=Column(JSON))  # verbatim trigger body replayed at Approve & Run
    run_status: Optional[str] = Field(default=None, max_length=20)  # running | completed | failed | rolled_back
    run_completed_at: Optional[datetime] = Field(default=None)  # the run's OWN completion time (rollbacks included)
    run_error: Optional[str] = Field(default=None, max_length=1000)

    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)

    def __repr__(self) -> str:
        return f"<DeployRequestDB(id={self.id}, project_id={self.project_id}, status={self.status})>"

    def __str__(self):
        return f"DeployRequest {self.id} for Project {self.project_id} ({self.status})"

class DeployRequestRecheckDB(SQLModel, table=True):
    """
    Post-deploy re-check linked to a deploy request (WBS 3.3).

    A re-check runs the existing credential-free analytics scan against the
    project's deployed URL and records whether the expected tag/Web SDK signal
    is present. NEW table (absent in prod as of 2026-06-24, verified read-only);
    created by create_all, touches no existing table. Linked to the deploy
    request via ``deploy_request_id`` (+ the 3.1 ``implementation_id`` hook).
    """

    __tablename__ = "deploy_request_rechecks"

    id: Optional[int] = Field(default=None, primary_key=True)
    deploy_request_id: int = Field(foreign_key="deploy_requests.id", index=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    implementation_id: Optional[str] = Field(default=None, index=True)  # copied from the request (3.1 hook)
    deployment_type: str = Field(default="adobe", max_length=20)  # adobe | gtm
    url: Optional[str] = Field(default=None, max_length=512)  # audited URL (project.project_domain_url)

    status: str = Field(default="pending", max_length=20, index=True)  # pending|running|passed|failed|error
    expected_signal: Optional[str] = Field(default=None, max_length=50)  # adobe | gtm
    detected: Optional[Dict] = Field(default=None, sa_column=Column(JSON))  # detection flags from the scan
    summary: Optional[str] = Field(default=None, max_length=1000)
    scan_session_id: Optional[str] = Field(default=None, max_length=100)

    created_at: datetime = Field(default_factory=utc_now, index=True)
    completed_at: Optional[datetime] = Field(default=None)

    def __repr__(self) -> str:
        return f"<DeployRequestRecheckDB(id={self.id}, deploy_request_id={self.deploy_request_id}, status={self.status})>"

    def __str__(self):
        return f"DeployRecheck {self.id} for request {self.deploy_request_id} ({self.status})"


# Audit model

