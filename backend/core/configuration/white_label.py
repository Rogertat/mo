"""White-label configuration service (defaults, merge, assets, validation)."""

from __future__ import annotations

import copy
import logging
import mimetypes
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from sqlmodel import Session

from core.governance.activity_log import log_activity
from db.query import white_label_queries as q
from models import UserDB


MIME_IMAGE_PNG = "image/png"
MIME_IMAGE_SVG = "image/svg+xml"
MIME_IMAGE_JPEG = "image/jpeg"
MIME_OCTET_STREAM = "application/octet-stream"

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

ASSET_KEYS = frozenset(
    {
        "favicon",
        "logo",
        "powered_by",
        "login_logo",
        "sidebar_logo",
        "email_logo",
        "login_background",
    }
)

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

_FAVICON_TYPES = frozenset(
    {
        MIME_IMAGE_PNG,
        "image/x-icon",
        "image/vnd.microsoft.icon",
        MIME_IMAGE_SVG,
        "image/ico",
    }
)
_IMAGE_TYPES = frozenset(
    {
        MIME_IMAGE_PNG,
        MIME_IMAGE_JPEG,
        "image/jpg",
        MIME_IMAGE_SVG,
        "image/webp",
    }
)

_FAVICON_MAX = 512 * 1024
_IMAGE_MAX = 2 * 1024 * 1024
_BACKGROUND_MAX = 5 * 1024 * 1024


class WhiteLabelError(Exception):
    """Domain error for white-label operations."""


def _backend_root() -> Path:
    return Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    path = _backend_root() / "data" / "white_label" / "assets"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_config() -> Dict[str, Any]:
    """Canonical defaults — TrueMeasure brand as shipped."""
    return {
        "version": SCHEMA_VERSION,
        "brand": {
            "brandName": "TrueMeasure",
            "productName": "TrueMeasure",
            "companyName": "Xerago",
            "browserTitle": "TrueMeasure - Analytics Tag Manager",
        },
        "theme": {
            "primaryColor": "#198754",
            "secondaryColor": "#2a3289",
            "backgroundColor": "#EDEFEF",
            "surfaceColor": "#FFFFFF",
            "textColor": "#202124",
            "successColor": "#198754",
            "warningColor": "#F59E0B",
            "errorColor": "#DC3545",
            "borderColor": "#E8ECEF",
            "linkColor": "#198754",
            "linearGradient": False,
            "darkMode": False,
            "lightMode": True,
        },
        "typography": {
            "bodyFont": "Inter, system-ui, -apple-system, BlinkMacSystemFont, sans-serif",
            "headingFont": "Inter, system-ui, -apple-system, BlinkMacSystemFont, sans-serif",
            "fontSizeScale": 1,
            "fontWeight": "400",
        },
        "layout": {
            "sidebarWidthPx": 268,
            "chatWidthPx": 381,
            "contentWidth": "full",
            "headerHeightPx": 56,
            "borderRadius": "md",
            "cardStyle": "elevated",
        },
        "locale": {
            "language": "English (US)",
            "supportedLanguages": ["English (US)", "English (UK)"],
            "timezone": "UTC+05:30 Chennai",
            "dateFormat": "DD/MM/YYYY",
            "timeFormat": "12-hour",
            "currency": "USD ($)",
            "numberFormat": "en-US",
            "weekStarts": "Sunday",
        },
        "notifications": {
            "style": "default",
            "toastPosition": "bottom-right",
            "sound": False,
            "inApp": True,
            "email": True,
            "push": False,
        },
        "assets": {},
    }


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge overlay into a copy of base (dicts only; lists replaced)."""
    out = copy.deepcopy(base)
    for key, value in (overlay or {}).items():
        if (
            key in out
            and isinstance(out[key], dict)
            and isinstance(value, dict)
            and key != "assets"
        ):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _validate_hex(value: Any, field: str) -> str:
    s = str(value or "").strip()
    if not _HEX_RE.match(s):
        raise WhiteLabelError(f"Invalid color for {field}: expected #RRGGBB")
    return s.upper()


def validate_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a merged config; raises WhiteLabelError."""
    merged = deep_merge(default_config(), config or {})
    theme = merged.get("theme") or {}
    for key in (
        "primaryColor",
        "secondaryColor",
        "backgroundColor",
        "surfaceColor",
        "textColor",
        "successColor",
        "warningColor",
        "errorColor",
        "borderColor",
        "linkColor",
    ):
        if key in theme and theme[key]:
            theme[key] = _validate_hex(theme[key], key)
    merged["theme"] = theme

    layout = merged.get("layout") or {}
    try:
        sw = int(layout.get("sidebarWidthPx", 268))
        cw = int(layout.get("chatWidthPx", 381))
        hh = int(layout.get("headerHeightPx", 56))
    except (TypeError, ValueError) as exc:
        raise WhiteLabelError("Layout widths must be integers") from exc
    if not 180 <= sw <= 400:
        raise WhiteLabelError("sidebarWidthPx must be between 180 and 400")
    if not 240 <= cw <= 560:
        raise WhiteLabelError("chatWidthPx must be between 240 and 560")
    if not 40 <= hh <= 96:
        raise WhiteLabelError("headerHeightPx must be between 40 and 96")
    layout["sidebarWidthPx"] = sw
    layout["chatWidthPx"] = cw
    layout["headerHeightPx"] = hh
    merged["layout"] = layout

    brand = merged.get("brand") or {}
    for key in ("brandName", "productName", "companyName", "browserTitle"):
        if key in brand and brand[key] is not None:
            brand[key] = str(brand[key]).strip()[:200]
    merged["brand"] = brand

    assets = merged.get("assets") or {}
    cleaned_assets: Dict[str, Any] = {}
    for key, meta in assets.items():
        if key not in ASSET_KEYS:
            continue
        if isinstance(meta, dict) and meta.get("filename"):
            cleaned_assets[key] = {
                "filename": str(meta["filename"]),
                "contentType": str(meta.get("contentType") or MIME_OCTET_STREAM),
                "originalName": str(meta.get("originalName") or meta["filename"])[:255],
            }
    merged["assets"] = cleaned_assets
    merged["version"] = SCHEMA_VERSION
    return merged


def _public_asset_url(asset_key: str) -> str:
    return f"/api/public/white-labeling/assets/{asset_key}"


def to_api_payload(config: Dict[str, Any], *, include_asset_urls: bool = True) -> Dict[str, Any]:
    payload = copy.deepcopy(config)
    assets = payload.get("assets") or {}
    if include_asset_urls:
        urls: Dict[str, Optional[str]] = {}
        for key in ASSET_KEYS:
            meta = assets.get(key)
            urls[key] = _public_asset_url(key) if meta and meta.get("filename") else None
        payload["assetUrls"] = urls
    return payload


def get_config(db: Session) -> Dict[str, Any]:
    row = q.get_active_config(db)
    if row is None or not row.config_json:
        return to_api_payload(default_config())
    merged = deep_merge(default_config(), row.config_json)
    return to_api_payload(merged)


def get_public_config(db: Session) -> Dict[str, Any]:
    """Subset safe for unauthenticated clients (login / favicon / title)."""
    full = get_config(db)
    return {
        "version": full.get("version", SCHEMA_VERSION),
        "brand": full.get("brand") or {},
        "theme": full.get("theme") or {},
        "typography": full.get("typography") or {},
        "layout": {
            "sidebarWidthPx": (full.get("layout") or {}).get("sidebarWidthPx"),
            "borderRadius": (full.get("layout") or {}).get("borderRadius"),
        },
        "assetUrls": full.get("assetUrls") or {},
    }


def update_config(
    db: Session,
    *,
    patch: Dict[str, Any],
    notes: Optional[str] = None,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    current_row = q.get_active_config(db)
    current = (
        deep_merge(default_config(), current_row.config_json)
        if current_row and current_row.config_json
        else default_config()
    )
    # Preserve assets unless explicitly provided in patch
    if "assets" not in (patch or {}):
        patch = {**(patch or {}), "assets": current.get("assets") or {}}
    merged = validate_config(deep_merge(current, patch or {}))
    q.upsert_active_config(
        db,
        config=merged,
        schema_version=SCHEMA_VERSION,
        notes=notes,
        user_id=getattr(user, "id", None) if user else None,
        user_email=getattr(user, "email", None) if user else None,
    )
    log_activity(
        db,
        actor=user,
        category="settings",
        action="white_label.update",
        description="Updated white-label configuration",
        details={"keys": sorted((patch or {}).keys())},
    )
    return to_api_payload(merged)


def reset_config(db: Session, *, user: Optional[UserDB] = None) -> Dict[str, Any]:
    # Remove stored asset files
    try:
        root = assets_dir()
        if root.exists():
            for child in root.iterdir():
                if child.is_file():
                    child.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Failed clearing white-label assets: %s", exc)

    cfg = default_config()
    q.upsert_active_config(
        db,
        config=cfg,
        schema_version=SCHEMA_VERSION,
        notes="Reset to defaults",
        user_id=getattr(user, "id", None) if user else None,
        user_email=getattr(user, "email", None) if user else None,
    )
    log_activity(
        db,
        actor=user,
        category="settings",
        action="white_label.reset",
        description="Reset white-label configuration to defaults",
    )
    return to_api_payload(cfg)


def preview_config(patch: Dict[str, Any]) -> Dict[str, Any]:
    merged = validate_config(deep_merge(default_config(), patch or {}))
    return to_api_payload(merged)


def _asset_limits(asset_key: str) -> Tuple[frozenset, int]:
    if asset_key == "favicon":
        return _FAVICON_TYPES, _FAVICON_MAX
    if asset_key == "login_background":
        return _IMAGE_TYPES, _BACKGROUND_MAX
    return _IMAGE_TYPES, _IMAGE_MAX


def resolve_asset_path(db: Session, asset_key: str) -> Tuple[Path, str]:
    key = str(asset_key or "").strip().lower()
    if key not in ASSET_KEYS:
        raise WhiteLabelError(f"Unknown asset key: {asset_key}")
    row = q.get_active_config(db)
    assets = (row.config_json or {}).get("assets") or {} if row else {}
    meta = assets.get(key) or {}
    filename = meta.get("filename")
    if not filename:
        raise WhiteLabelError("Asset not found")
    path = assets_dir() / str(filename)
    try:
        path.resolve().relative_to(assets_dir().resolve())
    except ValueError as exc:
        raise WhiteLabelError("Invalid asset path") from exc
    if not path.is_file():
        raise WhiteLabelError("Asset file missing")
    content_type = str(
        meta.get("contentType") or mimetypes.guess_type(str(path))[0] or MIME_OCTET_STREAM
    )
    return path, content_type


def save_asset(
    db: Session,
    *,
    asset_key: str,
    filename: str,
    content_type: str,
    data: bytes,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = str(asset_key or "").strip().lower()
    if key not in ASSET_KEYS:
        raise WhiteLabelError(f"Unknown asset key: {asset_key}")

    allowed_types, max_bytes = _asset_limits(key)
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct not in allowed_types:
        # Allow by extension fallback for browsers that omit type
        ext = Path(filename or "").suffix.lower()
        ext_ok = {
            ".png": MIME_IMAGE_PNG,
            ".jpg": MIME_IMAGE_JPEG,
            ".jpeg": MIME_IMAGE_JPEG,
            ".svg": MIME_IMAGE_SVG,
            ".webp": "image/webp",
            ".ico": "image/x-icon",
        }
        if ext in ext_ok and (not ct or ct == MIME_OCTET_STREAM):
            ct = ext_ok[ext]
        else:
            raise WhiteLabelError(f"Unsupported file type for {key}: {ct or 'unknown'}")

    if len(data) > max_bytes:
        raise WhiteLabelError(f"File too large for {key} (max {max_bytes // 1024} KB)")
    if len(data) == 0:
        raise WhiteLabelError("Empty file")

    ext = Path(filename or "").suffix.lower() or mimetypes.guess_extension(ct) or ".bin"
    if ext == ".jpe":
        ext = ".jpg"
    stored_name = f"{key}_{uuid.uuid4().hex}{ext}"
    dest = assets_dir() / stored_name
    dest.write_bytes(data)

    current_row = q.get_active_config(db)
    current = (
        deep_merge(default_config(), current_row.config_json)
        if current_row and current_row.config_json
        else default_config()
    )
    # Remove previous file for this key
    prev = (current.get("assets") or {}).get(key) or {}
    prev_name = prev.get("filename")
    if prev_name:
        try:
            old = assets_dir() / str(prev_name)
            if old.is_file():
                old.unlink()
        except Exception:
            pass

    assets = dict(current.get("assets") or {})
    assets[key] = {
        "filename": stored_name,
        "contentType": ct,
        "originalName": (filename or stored_name)[:255],
    }
    current["assets"] = assets
    merged = validate_config(current)
    q.upsert_active_config(
        db,
        config=merged,
        schema_version=SCHEMA_VERSION,
        user_id=getattr(user, "id", None) if user else None,
        user_email=getattr(user, "email", None) if user else None,
    )
    log_activity(
        db,
        actor=user,
        category="settings",
        action="white_label.asset_upload",
        description=f"Uploaded white-label asset: {key}",
        details={"asset": key, "contentType": ct, "bytes": len(data)},
    )
    return to_api_payload(merged)


def clear_asset(
    db: Session,
    *,
    asset_key: str,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = str(asset_key or "").strip().lower()
    if key not in ASSET_KEYS:
        raise WhiteLabelError(f"Unknown asset key: {asset_key}")

    current_row = q.get_active_config(db)
    current = (
        deep_merge(default_config(), current_row.config_json)
        if current_row and current_row.config_json
        else default_config()
    )
    assets = dict(current.get("assets") or {})
    prev = assets.pop(key, None)
    if prev and prev.get("filename"):
        try:
            old = assets_dir() / str(prev["filename"])
            if old.is_file():
                old.unlink()
        except Exception:
            pass
    current["assets"] = assets
    merged = validate_config(current)
    q.upsert_active_config(
        db,
        config=merged,
        schema_version=SCHEMA_VERSION,
        user_id=getattr(user, "id", None) if user else None,
        user_email=getattr(user, "email", None) if user else None,
    )
    log_activity(
        db,
        actor=user,
        category="settings",
        action="white_label.asset_clear",
        description=f"Cleared white-label asset: {key}",
        details={"asset": key},
    )
    return to_api_payload(merged)
