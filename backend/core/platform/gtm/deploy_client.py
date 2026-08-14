"""GTM deploy client — IDeployClient wrapping OAuth credential configure (Step 2)."""

from __future__ import annotations

from typing import Any


class GtmDeployClient:
    """IDeployClient — normalize GTM OAuth / container credentials for heal/deploy."""

    def configure(self, credentials: dict) -> Any:
        creds = dict(credentials or {})
        if not creds:
            return {"status": "error", "reason": "missing_credentials"}
        token = (
            creds.get("access_token")
            or creds.get("oauth_token")
            or creds.get("bearer_token")
        )
        if token:
            return {
                "status": "configured",
                "platform": "gtm",
                "auth_mode": "oauth",
                "access_token": token,
                "account_id": creds.get("account_id"),
                "container_id": creds.get("container_id"),
                "workspace_id": creds.get("workspace_id"),
                "client": self,
            }
        return {
            "status": "configured",
            "platform": "gtm",
            "auth_mode": "client_credentials",
            "credentials": {
                k: creds.get(k)
                for k in (
                    "client_id",
                    "client_secret",
                    "refresh_token",
                    "account_id",
                    "container_id",
                    "workspace_id",
                )
                if creds.get(k) is not None
            },
            "client": self,
        }
