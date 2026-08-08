"""Static catalog of available App Integrations (by category)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


LABEL_TAG_MANAGEMENT = "Tag Management"

# Status vocabulary used across catalog + connections.
STATUS_AVAILABLE = "available"
STATUS_CONNECTED = "connected"
STATUS_DISCONNECTED = "disconnected"
STATUS_PENDING = "pending"
STATUS_DISABLED = "disabled"

SECRET_CREDENTIAL_KEYS = frozenset(
    {
        "clientSecret",
        "client_secret",
        "accessToken",
        "access_token",
        "apiKey",
        "api_key",
        "apiSecret",
        "api_secret",
        "developerToken",
        "developer_token",
        "password",
        "key",
        "url",
        "refreshToken",
        "gtm_client_secret",
        "gtm_refresh_token",
    }
)

# Known connectable integrations (forms / special dialogs).
CONNECTABLE_KEYS = frozenset(
    {
        "adobe_launch",
        "adobe_experience_platform",
        "tealium",
        "gtm",
        "ga",
    }
)

INTEGRATION_CATALOG: List[Dict[str, Any]] = [
    {
        "key": "tag",
        "label": "Tag Management & Data Collection",
        "items": [
            {
                "id": "adobe_launch",
                "name": "Adobe Launch",
                "category": LABEL_TAG_MANAGEMENT,
                "auth": "API key auth",
                "desc": "Manage and deploy tracking tags across digital properties without code changes using Adobe Experience Platform Launch.",
                "logoBg": "#E62D1D",
            },
            {
                "id": "tealium",
                "name": "Tealium iQ",
                "category": LABEL_TAG_MANAGEMENT,
                "auth": "OAuth 2.0",
                "desc": "Deploy and manage marketing tags enterprise-wide with Tealium iQ's universal data layer and real-time control.",
                "logoBg": "#0076C0",
            },
            {
                "id": "gtm",
                "name": "Google Tag Manager",
                "category": LABEL_TAG_MANAGEMENT,
                "auth": "Google OAuth",
                "desc": "Centrally manage all your website tags and tracking scripts through Google Tag Manager without editing code.",
                "logoBg": "#4285F4",
            },
        ],
    },
    {
        "key": "analytics",
        "label": "Analytics & Customer Intelligence",
        "items": [
            {
                "id": "ga",
                "name": "Google Analytics",
                "category": "Analytics",
                "auth": "Google OAuth",
                "desc": "Track, analyze, and understand user behavior and business performance across all digital touchpoints.",
                "logoBg": "#E37400",
            },
            {
                "id": "adobe_experience_platform",
                "name": "Adobe Experience Platform",
                "category": "Analytics",
                "auth": "API key auth",
                "desc": "Unify customer data and deliver real-time intelligence across channels with Adobe Experience Platform.",
                "logoBg": "#E62D1D",
            },
        ],
    },
]


def list_catalog(
    *,
    query: Optional[str] = None,
    category: Optional[str] = None,
    connection_status_by_key: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Return catalog groups, optionally filtered by search/category, with live status."""
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    status_map = connection_status_by_key or {}
    groups: List[Dict[str, Any]] = []

    for group in INTEGRATION_CATALOG:
        items: List[Dict[str, Any]] = []
        for raw in group["items"]:
            item = dict(raw)
            key = str(item["id"])
            live = status_map.get(key)
            if live == STATUS_CONNECTED:
                item["status"] = STATUS_CONNECTED
                item["badgeText"] = "Connected"
            elif live == STATUS_PENDING:
                item["status"] = STATUS_PENDING
                item["badgeText"] = "Pending"
            elif live == STATUS_DISABLED:
                item["status"] = STATUS_DISABLED
                item["badgeText"] = "Disabled"
            else:
                item["status"] = STATUS_AVAILABLE
                item["badgeText"] = "Available"

            if cat and cat not in str(item.get("category", "")).lower() and cat != group["key"]:
                continue
            if q:
                hay = " ".join(
                    [
                        str(item.get("name", "")),
                        str(item.get("category", "")),
                        str(item.get("desc", "")),
                        str(item.get("auth", "")),
                        key,
                        group["label"],
                    ]
                ).lower()
                if q not in hay:
                    continue
            items.append(item)

        if items:
            groups.append({"key": group["key"], "label": group["label"], "items": items})
    return groups


def catalog_item_by_id(integration_key: str) -> Optional[Dict[str, Any]]:
    key = str(integration_key or "").strip().lower()
    for group in INTEGRATION_CATALOG:
        for item in group["items"]:
            if item["id"] == key:
                return {**item, "groupKey": group["key"], "groupLabel": group["label"]}
    return None
