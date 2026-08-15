"""Recursive credential masking for config-bearing API responses.

``auto_tag_schema_details`` (and the legacy ``autotag`` table) hold platform
secrets in plaintext. Under the approval gate no read endpoint may echo them:
heal/rollback runs resolve credentials from the per-login session store, and
the configure form must never see a real secret again (it treats the mask as
"unchanged" and does not re-save it).
"""

from __future__ import annotations

from typing import Any

CREDENTIAL_MASK = "***"

# Exact key names whose values are secrets wherever they appear.
SECRET_FIELD_NAMES = frozenset(
    {
        "client_secret",
        "secret",
        "gtm_client_secret",
        "gtm_refresh_token",
        "access_token",
        "bearer_token",
        "key",
    }
)


def preserve_masked_credentials(incoming: dict, existing: dict) -> dict:
    """Treat the mask as "unchanged": restore stored secret values when the
    configure form round-trips the placeholder it was shown."""
    merged = dict(incoming or {})
    for key in SECRET_FIELD_NAMES:
        if str(merged.get(key) or "") == CREDENTIAL_MASK and (existing or {}).get(key):
            merged[key] = existing[key]
    return merged


def mask_credentials_deep(value: Any) -> Any:
    """Return a copy of ``value`` with every secret field masked.

    Recurses through dicts and lists; non-container values pass through.
    Empty/None secret values stay as-is so "not configured" remains visible.
    """
    if isinstance(value, dict):
        return {
            k: (
                CREDENTIAL_MASK
                if k in SECRET_FIELD_NAMES and str(v or "").strip()
                else mask_credentials_deep(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_credentials_deep(item) for item in value]
    return value
