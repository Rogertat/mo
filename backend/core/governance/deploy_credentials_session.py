"""Per-login, in-memory Adobe deploy credentials (roles & manager-approval gate).

The admin types Adobe credentials once per login; they live in backend process
memory only and vanish at logout (DELETE route) or backend restart. The heal
and rollback paths resolve credentials EXCLUSIVELY from this store — when the
admin's entry is absent they fail with HTTP 428 and the UI reopens the
credentials dialog. The heal flow never writes credentials to the database.

Safe as process state: the backend runs single-process (uvicorn without
workers) and entries are guarded by a lock because heal/rollback work executes
on background threads. TTL matches the JWT lifetime (24 h,
``middleware.jwt_auth.create_access_token``), so a stale entry can never
outlive the login that created it.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Union

import logging

from fastapi import HTTPException

from core.deploy.orchestrator import (
    AdobeCredentials,
    resolve_adobe_credentials_from_storage,
)
from models.base import utc_now

logger = logging.getLogger(__name__)

SESSION_CREDENTIALS_TTL = timedelta(hours=24)

CREDENTIALS_REQUIRED_DETAIL = (
    "Platform integration is not connected. Open Configuration → App Integrations "
    "to connect Adobe Launch or Adobe Experience Platform, then retry."
)

CREDENTIALS_INVALID_DETAIL = (
    "Adobe credentials in App Integrations are invalid — update Client ID and "
    "Client Secret under Configuration → App Integrations."
)

# Fields that must be non-empty for a session entry to be storable.
_REQUIRED_FIELD_LABELS = (
    ("client_secret", "Client secret"),
    ("api_key", "Client ID (API key)"),
    ("ims_org", "Organization ID"),
)

_store: Dict[int, Dict[str, Any]] = {}
_guard = threading.Lock()


def _entry_expired(entry: Dict[str, Any]) -> bool:
    saved_at = entry.get("saved_at")
    return not isinstance(saved_at, datetime) or (
        utc_now() - saved_at > SESSION_CREDENTIALS_TTL
    )


def parse_deploy_credentials(raw_credentials: Dict[str, Any]) -> AdobeCredentials:
    """Validate raw payload into AdobeCredentials; 422 when incomplete."""
    credentials = resolve_adobe_credentials_from_storage(
        raw_credentials if isinstance(raw_credentials, dict) else {}
    )
    missing = [
        label
        for field, label in _REQUIRED_FIELD_LABELS
        if not str(getattr(credentials, field, "") or "").strip()
    ]
    if missing:
        raise HTTPException(
            status_code=422,
            detail="Missing credential fields: " + ", ".join(missing),
        )
    return credentials


def store_deploy_credentials(
    user_id: int, raw_or_credentials: Union[Dict[str, Any], AdobeCredentials]
) -> datetime:
    """Validate (if raw) and store an admin's session credentials; returns ``saved_at``.

    Accepts the same flexible key vocabulary as the stored-schema resolver
    (client_id/api_key, ims_org/organization_id, …). 422 when the secret
    material is incomplete. ``company_id`` is optional here — the run-time
    resolver backfills it from the target config's saved schema.
    """
    if isinstance(raw_or_credentials, AdobeCredentials):
        credentials = raw_or_credentials
        missing = [
            label
            for field, label in _REQUIRED_FIELD_LABELS
            if not str(getattr(credentials, field, "") or "").strip()
        ]
        if missing:
            raise HTTPException(
                status_code=422,
                detail="Missing credential fields: " + ", ".join(missing),
            )
    else:
        credentials = parse_deploy_credentials(raw_or_credentials)
    saved_at = utc_now()
    with _guard:
        _store[int(user_id)] = {"credentials": credentials, "saved_at": saved_at}
    return saved_at


def deploy_credentials_status(user_id: int) -> Dict[str, Any]:
    """``{present, saved_at}`` — never echoes secret values."""
    with _guard:
        entry = _store.get(int(user_id))
        if entry and _entry_expired(entry):
            _store.pop(int(user_id), None)
            entry = None
    if not entry:
        return {"present": False, "saved_at": None}
    return {"present": True, "saved_at": entry["saved_at"].isoformat()}


def clear_deploy_credentials(user_id: int) -> bool:
    """Drop the user's entry (logout hook). True when something was cleared."""
    with _guard:
        return _store.pop(int(user_id), None) is not None


def is_ims_client_auth_failure(exc: BaseException) -> bool:
    """True when Adobe IMS rejected client_id / client_secret (invalid_client)."""
    if not isinstance(exc, HTTPException):
        return False
    detail = str(exc.detail or "").lower()
    return "invalid_client" in detail or (
        "authentication failed" in detail and "client" in detail
    )


def reject_invalid_session_credentials(user_id: Optional[int]) -> None:
    """Clear a bad session entry and raise 428 so the UI reopens the dialog."""
    if user_id is not None:
        clear_deploy_credentials(int(user_id))
    raise HTTPException(status_code=428, detail=CREDENTIALS_INVALID_DETAIL)


def resolve_deploy_credentials(
    user: Any,
    schema_details: Optional[Dict[str, Any]] = None,
    *,
    db: Any = None,
    platform: str = "adobe_launch",
) -> AdobeCredentials:
    """Credential resolution for heal/rollback — App Integrations first.

    Order:
      1. Configuration → App Integrations (single source of truth)
      2. Per-login session store (legacy / in-process cache)
      3. Hydrate from project schema (backward-compat during migration)
      4. HTTP 428 pointing at App Integrations
    """
    if isinstance(user, int):
        user_id = user
    elif user is None:
        user_id = None
    else:
        user_id = getattr(user, "id", None)

    # 1) App Integrations (authoritative)
    if db is not None:
        try:
            from core.configuration.platform_credentials import (
                get_connected_credentials,
                merge_schema_with_integration,
            )

            integration_creds = get_connected_credentials(db, platform)
            if integration_creds:
                merged = merge_schema_with_integration(schema_details, integration_creds)
                if user_id is not None:
                    try:
                        store_deploy_credentials(int(user_id), merged)
                    except HTTPException:
                        # Incomplete integration payload — fall through
                        pass
                    else:
                        logger.info(
                            "Hydrated deploy-credentials session for user %s from App Integrations (%s)",
                            user_id,
                            platform,
                        )
                        try:
                            from core.configuration.platform_credentials import (
                                log_heal_connection,
                            )

                            log_heal_connection(
                                platform,
                                integration_creds,
                                phase="resolve_deploy_credentials",
                                extra={"user_id": user_id, "source": "app_integrations"},
                            )
                        except Exception:  # noqa: BLE001
                            pass
                        with _guard:
                            entry = _store.get(int(user_id))
                        if entry:
                            credentials: AdobeCredentials = entry["credentials"]
                            if not credentials.company_id:
                                schema_company = str(merged.get("company_id") or "").strip()
                                if schema_company:
                                    credentials = credentials.model_copy(
                                        update={"company_id": schema_company}
                                    )
                            return credentials
                # No user session — return credentials directly from integration
                return parse_deploy_credentials(merged)
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("App Integrations credential lookup failed: %s", exc)

    entry = None
    if user_id is not None:
        with _guard:
            entry = _store.get(int(user_id))
            if entry and _entry_expired(entry):
                _store.pop(int(user_id), None)
                entry = None
    if not entry and user_id is not None and isinstance(schema_details, dict):
        try:
            store_deploy_credentials(int(user_id), schema_details)
        except HTTPException:
            pass  # saved connection has no usable secret material -> fall through
        else:
            logger.info(
                "Hydrated deploy-credentials session for user %s from the saved connection",
                user_id,
            )
            with _guard:
                entry = _store.get(int(user_id))
    if not entry:
        raise HTTPException(status_code=428, detail=CREDENTIALS_REQUIRED_DETAIL)

    credentials = entry["credentials"]
    if not credentials.company_id and isinstance(schema_details, dict):
        schema_company = str(schema_details.get("company_id") or "").strip()
        if schema_company:
            credentials = credentials.model_copy(update={"company_id": schema_company})
    return credentials


def reset_deploy_credentials_store_for_tests() -> None:
    with _guard:
        _store.clear()
