"""App Integrations domain service — connect, disconnect, enable/disable, catalog."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from sqlmodel import Session

from core.configuration.catalog import (
    CONNECTABLE_KEYS,
    SECRET_CREDENTIAL_KEYS,
    STATUS_CONNECTED,
    STATUS_DISABLED,
    STATUS_DISCONNECTED,
    STATUS_PENDING,
    catalog_item_by_id,
    list_catalog,
)
from db.query import app_integration_queries as q
from models import UserDB
from models.app_integration import AppIntegrationConnectionDB


SCHEME_HTTPS = "https://"
SCHEME_HTTP = "http://"

logger = logging.getLogger(__name__)


class AppIntegrationError(Exception):
    """Domain error for App Integrations."""


def _iso(dt: Any) -> Optional[str]:
    if dt is None:
        return None
    try:
        return dt.isoformat()
    except Exception:
        return str(dt)


def _merge_credentials(
    incoming: Dict[str, Any],
    existing: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Merge credentials; empty secret fields preserve previously saved values."""
    merged = dict(existing or {})
    for key, value in (incoming or {}).items():
        if isinstance(value, bool):
            merged[key] = value
            continue
        if value is None:
            continue
        text = str(value).strip() if not isinstance(value, (dict, list)) else value
        if key in SECRET_CREDENTIAL_KEYS and text == "":
            continue
        merged[key] = text if not isinstance(value, (dict, list, bool)) else value
    return merged


def public_credentials(credentials: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return form-safe credentials: secrets omitted, listed in savedSecrets."""
    raw = dict(credentials or {})
    saved: List[str] = []
    out: Dict[str, Any] = {}
    # Internal resolved ids are useful to keep for re-save, but hide raw secrets.
    for key, value in raw.items():
        if key in SECRET_CREDENTIAL_KEYS:
            if str(value or "").strip():
                saved.append(key)
            continue
        out[key] = value
    if saved:
        out["savedSecrets"] = saved
    return out


def _connection_status_map(session: Session) -> Dict[str, str]:
    return {row.integration_key: row.status for row in q.list_connections(session)}


def get_catalog(
    session: Session,
    *,
    query: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    groups = list_catalog(
        query=query,
        category=category,
        connection_status_by_key=_connection_status_map(session),
    )
    return {"groups": groups}


def list_connections(session: Session) -> Dict[str, Any]:
    rows = []
    for row in q.list_connections(session):
        rows.append(
            {
                "integration": row.integration_key,
                "status": row.status,
                "lastUpdated": _iso(row.updated_at),
                "meta": (row.meta_json or {}).get("display")
                if isinstance(row.meta_json, dict)
                else row.meta_json,
                "enabled": row.status != STATUS_DISABLED,
            }
        )
    return {"integrationConnections": rows}


def get_credentials(session: Session, integration_key: str) -> Dict[str, Any]:
    row = q.get_connection(session, integration_key)
    if row is None:
        return {"integrationCredentials": {}}
    return {"integrationCredentials": public_credentials(row.credentials_json)}


def list_logs(
    session: Session,
    *,
    integration: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    rows = q.list_logs(session, integration_key=integration, limit=limit)
    return {
        "integrationLogs": [
            {
                "id": row.id,
                "ts": _iso(row.created_at) or "",
                "integration": row.integration_key,
                "level": row.level,
                "message": row.message,
            }
            for row in rows
        ]
    }


def _require_connectable(integration_key: str) -> str:
    key = str(integration_key or "").strip().lower()
    if key not in CONNECTABLE_KEYS:
        raise AppIntegrationError(
            f"Connect flow for '{integration_key}' is not available yet."
        )
    return key


def _actor(user: Optional[UserDB]) -> Tuple[Optional[int], Optional[str]]:
    if user is None:
        return None, None
    return getattr(user, "id", None), getattr(user, "email", None)


def connect_integration(
    session: Session,
    *,
    integration_key: str,
    credentials: Dict[str, Any],
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    """Persist integration credentials (sync path — no live Adobe/AEP cloud calls).

    For Adobe Experience Platform, prefer :func:`connect_integration_async` so Connect & Save
    also provisions schema/dataset/datastream. This sync entry stays for non-AEP platforms and
    unit tests.
    """
    key = _require_connectable(integration_key)
    user_id, email = _actor(user)
    existing = q.get_connection(session, key)
    existing_creds = existing.credentials_json if existing else None
    merged = _merge_credentials(credentials or {}, existing_creds)

    # Adobe Launch: resolve Reactor property id from property name (no Property ID in UI).
    if key == "adobe_launch":
        try:
            from core.configuration.platform_credentials import (
                enrich_adobe_launch_credentials_with_property_id,
            )

            merged = enrich_adobe_launch_credentials_with_property_id(merged)
        except ValueError as exc:
            q.add_log(
                session,
                integration_key=key,
                level="error",
                message=str(exc),
                user_id=user_id,
            )
            raise AppIntegrationError(str(exc)) from exc

    q.add_log(
        session,
        integration_key=key,
        level="info",
        message="Saving integration credentials…",
        user_id=user_id,
    )
    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_CONNECTED,
        credentials=merged,
        meta={"display": catalog_item_by_id(key)},
        user_id=user_id,
        user_email=email,
    )
    q.add_log(
        session,
        integration_key=key,
        level="success",
        message=f"{key} connected successfully.",
        user_id=user_id,
    )
    return {"ok": True, "message": f"{key} connected", "status": STATUS_CONNECTED}


async def connect_integration_async(
    session: Session,
    *,
    integration_key: str,
    credentials: Dict[str, Any],
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    """Connect an integration; AEP/GTM may provision cloud resources before saving."""
    key = _require_connectable(integration_key)
    if key == "adobe_experience_platform":
        user_id, email = _actor(user)
        existing = q.get_connection(session, key)
        existing_creds = existing.credentials_json if existing else None
        merged = _merge_credentials(credentials or {}, existing_creds)

        q.add_log(
            session,
            integration_key=key,
            level="info",
            message="Running AEP cloud setup (schema, dataset, datastream bind)…",
            user_id=user_id,
        )
        try:
            from core.configuration.platform_credentials import (
                enrich_adobe_aep_credentials_with_cloud_setup,
            )

            merged, aep_provisioning = await enrich_adobe_aep_credentials_with_cloud_setup(merged)
        except ValueError as exc:
            q.add_log(
                session,
                integration_key=key,
                level="error",
                message=str(exc),
                user_id=user_id,
            )
            raise AppIntegrationError(str(exc)) from exc
        except Exception as exc:
            q.add_log(
                session,
                integration_key=key,
                level="error",
                message=f"AEP cloud setup failed: {exc}",
                user_id=user_id,
            )
            raise AppIntegrationError(f"AEP cloud setup failed: {exc}") from exc

        q.upsert_connection(
            session,
            integration_key=key,
            status=STATUS_CONNECTED,
            credentials=merged,
            meta={
                "display": catalog_item_by_id(key),
                "aep_provisioning": {
                    "schema_id": aep_provisioning.get("schema_id"),
                    "dataset_id": aep_provisioning.get("dataset_id"),
                    "datastream_id": aep_provisioning.get("datastream_id"),
                    "created": aep_provisioning.get("created"),
                    "source": aep_provisioning.get("source"),
                },
            },
            user_id=user_id,
            user_email=email,
        )
        q.add_log(
            session,
            integration_key=key,
            level="success",
            message=(
                "AEP connected with cloud setup "
                f"({'created' if aep_provisioning.get('created') else 'reused'} schema/dataset)."
            ),
            user_id=user_id,
        )
        return {
            "ok": True,
            "message": (
                "AEP connected — Web Events schema, dataset, and datastream binding are ready."
            ),
            "status": STATUS_CONNECTED,
            "aep_provisioning": aep_provisioning,
        }

    if key == "gtm":
        user_id, email = _actor(user)
        existing = q.get_connection(session, key)
        existing_creds = existing.credentials_json if existing else None
        merged = _merge_credentials(credentials or {}, existing_creds)

        q.add_log(
            session,
            integration_key=key,
            level="info",
            message="Resolving GTM container/workspace (create by name when needed)…",
            user_id=user_id,
        )
        try:
            from core.configuration.platform_credentials import (
                enrich_gtm_credentials_with_resources,
            )

            merged = await enrich_gtm_credentials_with_resources(merged)
        except ValueError as exc:
            q.add_log(
                session,
                integration_key=key,
                level="error",
                message=str(exc),
                user_id=user_id,
            )
            raise AppIntegrationError(str(exc)) from exc
        except Exception as exc:
            q.add_log(
                session,
                integration_key=key,
                level="error",
                message=f"GTM resource resolve failed: {exc}",
                user_id=user_id,
            )
            raise AppIntegrationError(f"GTM resource resolve failed: {exc}") from exc

        q.upsert_connection(
            session,
            integration_key=key,
            status=STATUS_CONNECTED,
            credentials=merged,
            meta={"display": catalog_item_by_id(key)},
            user_id=user_id,
            user_email=email,
        )
        q.add_log(
            session,
            integration_key=key,
            level="success",
            message=f"{key} connected successfully.",
            user_id=user_id,
        )
        return {"ok": True, "message": f"{key} connected", "status": STATUS_CONNECTED}

    return connect_integration(
        session,
        integration_key=key,
        credentials=credentials,
        user=user,
    )


def connect_postgres(
    session: Session,
    *,
    url: str,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = "postgres"
    user_id, email = _actor(user)
    raw = str(url or "").strip()
    if not raw:
        raise AppIntegrationError("PostgreSQL connection string is required.")
    if not re.match(r"^postgres(ql)?://", raw, re.I):
        raise AppIntegrationError("Connection string must start with postgresql:// or postgres://")

    q.add_log(session, integration_key=key, level="info", message="Validating connection string…", user_id=user_id)
    parsed = urlparse(raw)
    if not parsed.hostname:
        q.add_log(session, integration_key=key, level="error", message="Invalid host in connection string.", user_id=user_id)
        raise AppIntegrationError("Invalid PostgreSQL connection string (missing host).")

    q.add_log(
        session,
        integration_key=key,
        level="success",
        message=f"PostgreSQL configuration saved for host {parsed.hostname}.",
        user_id=user_id,
    )
    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_CONNECTED,
        credentials={"url": raw},
        meta={"display": catalog_item_by_id(key), "host": parsed.hostname},
        user_id=user_id,
        user_email=email,
    )
    return {"ok": True, "message": "PostgreSQL connected", "status": STATUS_CONNECTED}


def connect_drupal(
    session: Session,
    *,
    login_url: str,
    username: str,
    password: str,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = "drupal"
    user_id, email = _actor(user)
    url = str(login_url or "").strip()
    uname = str(username or "").strip()
    pwd = str(password or "")
    if not url or not uname or not pwd:
        raise AppIntegrationError("Login URL, username, and password are required.")
    if not url.lower().startswith((SCHEME_HTTP, SCHEME_HTTPS)):
        raise AppIntegrationError("Login URL must be an http(s) URL.")

    q.add_log(session, integration_key=key, level="info", message="Saving Drupal credentials…", user_id=user_id)
    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_CONNECTED,
        credentials={"loginUrl": url, "username": uname, "password": pwd},
        meta={"display": catalog_item_by_id(key)},
        user_id=user_id,
        user_email=email,
    )
    q.add_log(session, integration_key=key, level="success", message="Drupal connected successfully.", user_id=user_id)
    return {"ok": True, "message": "Drupal connected", "status": STATUS_CONNECTED}


def connect_truenas(
    session: Session,
    *,
    base_url: str,
    api_key: str,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = "truenas"
    user_id, email = _actor(user)
    url = str(base_url or "").strip().rstrip("/")
    token = str(api_key or "").strip()
    if not url or not token:
        raise AppIntegrationError("Base URL and API key are required.")
    if not url.lower().startswith((SCHEME_HTTP, SCHEME_HTTPS)):
        raise AppIntegrationError("Base URL must be an http(s) URL.")

    q.add_log(session, integration_key=key, level="info", message="Saving TrueNAS credentials…", user_id=user_id)
    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_CONNECTED,
        credentials={"baseUrl": url, "apiKey": token},
        meta={"display": catalog_item_by_id(key), "url": url},
        user_id=user_id,
        user_email=email,
    )
    q.add_log(session, integration_key=key, level="success", message="TrueNAS connected successfully.", user_id=user_id)
    return {"ok": True, "message": "TrueNAS connected", "status": STATUS_CONNECTED}


def connect_prometheus(
    session: Session,
    *,
    base_url: str,
    api_key: Optional[str] = None,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = "prometheus"
    user_id, email = _actor(user)
    url = str(base_url or "").strip().rstrip("/")
    token = str(api_key or "").strip() or None
    if not url:
        raise AppIntegrationError("Prometheus base URL is required.")
    if not url.lower().startswith((SCHEME_HTTP, SCHEME_HTTPS)):
        raise AppIntegrationError("Base URL must be an http(s) URL.")

    creds: Dict[str, Any] = {"baseUrl": url}
    if token:
        creds["apiKey"] = token

    q.add_log(session, integration_key=key, level="info", message="Saving Prometheus configuration…", user_id=user_id)
    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_CONNECTED,
        credentials=creds,
        meta={"display": catalog_item_by_id(key), "url": url},
        user_id=user_id,
        user_email=email,
    )
    q.add_log(session, integration_key=key, level="success", message="Prometheus connected successfully.", user_id=user_id)
    return {"ok": True, "message": "Prometheus connected", "status": STATUS_CONNECTED}


def disconnect_integration(
    session: Session,
    *,
    integration_key: str,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = str(integration_key or "").strip().lower()
    if not key:
        raise AppIntegrationError("Integration key is required.")
    user_id, email = _actor(user)
    existing = q.get_connection(session, key)
    if existing is None:
        return {"ok": True, "message": "Already disconnected", "status": STATUS_DISCONNECTED}

    q.upsert_connection(
        session,
        integration_key=key,
        status=STATUS_DISCONNECTED,
        user_id=user_id,
        user_email=email,
        clear_credentials=True,
    )
    q.add_log(
        session,
        integration_key=key,
        level="warn",
        message=f"{key} disconnected; credentials cleared.",
        user_id=user_id,
    )
    return {"ok": True, "message": "Disconnected", "status": STATUS_DISCONNECTED}


def set_integration_enabled(
    session: Session,
    *,
    integration_key: str,
    enabled: bool,
    user: Optional[UserDB] = None,
) -> Dict[str, Any]:
    key = str(integration_key or "").strip().lower()
    row = q.get_connection(session, key)
    if row is None or row.status == STATUS_DISCONNECTED:
        raise AppIntegrationError("Connect the integration before enabling or disabling it.")

    user_id, email = _actor(user)
    if enabled:
        new_status = STATUS_CONNECTED
        message = f"{key} enabled"
    else:
        new_status = STATUS_DISABLED
        message = f"{key} disabled"

    # Keep credentials when toggling enable/disable.
    q.upsert_connection(
        session,
        integration_key=key,
        status=new_status,
        credentials=row.credentials_json,
        meta=row.meta_json,
        user_id=user_id,
        user_email=email,
    )
    q.add_log(
        session,
        integration_key=key,
        level="info",
        message=message,
        user_id=user_id,
    )
    return {"ok": True, "message": message, "status": new_status}


def mark_pending(
    session: Session,
    *,
    integration_key: str,
    message: str = "Connection pending",
    user: Optional[UserDB] = None,
) -> AppIntegrationConnectionDB:
    user_id, email = _actor(user)
    return q.upsert_connection(
        session,
        integration_key=integration_key,
        status=STATUS_PENDING,
        user_id=user_id,
        user_email=email,
    )
