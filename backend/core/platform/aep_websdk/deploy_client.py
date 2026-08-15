"""AEP Web SDK deploy client — IDeployClient wrapping tags/credentials (Step 2)."""

from __future__ import annotations

from typing import Any


class AepDeployClient:
    """IDeployClient — normalize AEP/Launch tags credentials for Web SDK heal."""

    def configure(self, credentials: dict) -> Any:
        creds = dict(credentials or {})
        if not creds:
            return {"status": "error", "reason": "missing_credentials"}
        token = creds.get("access_token") or creds.get("bearer_token")
        if token:
            return {
                "status": "configured",
                "platform": "aep_websdk",
                "auth_mode": "bearer",
                "access_token": token,
                "property_id": creds.get("property_id") or creds.get("existing_property_id"),
                "ims_org": creds.get("ims_org"),
                "company_id": creds.get("company_id"),
                "client": self,
            }
        return {
            "status": "configured",
            "platform": "aep_websdk",
            "auth_mode": "client_credentials",
            "credentials": {
                k: creds.get(k)
                for k in (
                    "client_id",
                    "client_secret",
                    "scopes",
                    "ims_org",
                    "api_key",
                    "company_id",
                    "property_id",
                    "existing_property_id",
                )
                if creds.get(k) is not None
            },
            "client": self,
        }
