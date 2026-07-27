"""Smoke tests for white-label configuration service."""

from __future__ import annotations

import pytest
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from core.configuration import white_label as svc
from core.configuration.white_label import WhiteLabelError


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_defaults_returned_when_empty():
    db = _session()
    cfg = svc.get_config(db)
    assert cfg["brand"]["brandName"] == "TrueMeasure"
    assert cfg["theme"]["primaryColor"] == "#198754"
    assert cfg["assetUrls"]["logo"] is None


def test_update_and_get_roundtrip():
    db = _session()
    out = svc.update_config(
        db,
        patch={
            "brand": {"brandName": "Acme Analytics", "browserTitle": "Acme"},
            "theme": {"primaryColor": "#4F46E5"},
            "layout": {"sidebarWidthPx": 280},
        },
    )
    assert out["brand"]["brandName"] == "Acme Analytics"
    assert out["theme"]["primaryColor"] == "#4F46E5"
    assert out["layout"]["sidebarWidthPx"] == 280
    # Unchanged fields preserved
    assert out["theme"]["secondaryColor"] == "#2A3289"

    again = svc.get_config(db)
    assert again["brand"]["browserTitle"] == "Acme"


def test_invalid_color_rejected():
    db = _session()
    with pytest.raises(WhiteLabelError):
        svc.update_config(db, patch={"theme": {"primaryColor": "blue"}})


def test_asset_upload_and_clear(tmp_path, monkeypatch):
    db = _session()
    monkeypatch.setattr(svc, "assets_dir", lambda: tmp_path)

    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx"
        b"\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    out = svc.save_asset(
        db,
        asset_key="logo",
        filename="logo.png",
        content_type="image/png",
        data=png,
    )
    assert out["assetUrls"]["logo"] is not None
    path, ct = svc.resolve_asset_path(db, "logo")
    assert path.is_file()
    assert "png" in ct

    cleared = svc.clear_asset(db, asset_key="logo")
    assert cleared["assetUrls"]["logo"] is None


def test_reset_restores_defaults():
    db = _session()
    svc.update_config(db, patch={"brand": {"brandName": "Custom Co"}})
    out = svc.reset_config(db)
    assert out["brand"]["brandName"] == "TrueMeasure"


def test_preview_does_not_persist():
    db = _session()
    preview = svc.preview_config({"brand": {"brandName": "Preview Only"}})
    assert preview["brand"]["brandName"] == "Preview Only"
    stored = svc.get_config(db)
    assert stored["brand"]["brandName"] == "TrueMeasure"
