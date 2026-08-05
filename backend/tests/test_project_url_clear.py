"""Tests for project URL normalize / update_project_fields clear semantics."""

from types import SimpleNamespace

from models.project_schemas import ProjectUpdate
from core.governance.project import normalize_project_url, update_project_fields


def test_normalize_project_url_empty_becomes_none():
    assert normalize_project_url(None) is None
    assert normalize_project_url("") is None
    assert normalize_project_url("   ") is None


def test_normalize_project_url_strips_scheme_and_www():
    assert normalize_project_url("https://www.example.com/path") == "example.com/path"
    assert normalize_project_url("http://dev.example.com") == "dev.example.com"


def test_update_project_fields_clears_dev_and_qa_when_empty_string():
    db_project = SimpleNamespace(
        project_domain_url="example.com",
        project_dev_url="dev.example.com",
        project_qa_url="qa.example.com",
        title="Demo",
    )
    update = ProjectUpdate(
        project_domain_url="https://example.com",
        project_dev_url="",
        project_qa_url="",
    )

    update_project_fields(db_project, update)

    assert db_project.project_domain_url == "example.com"
    assert db_project.project_dev_url is None
    assert db_project.project_qa_url is None


def test_update_project_fields_omitted_urls_unchanged():
    db_project = SimpleNamespace(
        project_domain_url="example.com",
        project_dev_url="dev.example.com",
        project_qa_url="qa.example.com",
        title="Demo",
    )
    update = ProjectUpdate(title="Renamed")

    update_project_fields(db_project, update)

    assert db_project.title == "Renamed"
    assert db_project.project_dev_url == "dev.example.com"
    assert db_project.project_qa_url == "qa.example.com"


def test_update_project_fields_explicit_null_clears_url():
    db_project = SimpleNamespace(
        project_domain_url="example.com",
        project_dev_url="dev.example.com",
        project_qa_url="qa.example.com",
        title="Demo",
    )
    # JSON null → field is set in exclude_unset payload
    update = ProjectUpdate.model_validate({"project_dev_url": None})

    update_project_fields(db_project, update)

    assert db_project.project_dev_url is None
    assert db_project.project_qa_url == "qa.example.com"
