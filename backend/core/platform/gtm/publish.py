"""GTM IPublishService — wraps existing version publish (Step 2.6 P3).

Does not rewrite ``publish_workspace_version`` / ``republish_container_version``;
only adapts ``publish(manifest, environment) -> dict``.

Production GTM heals publish inside ``GtmHealExecutor``. Orchestrator keeps
``skip_publish=True`` by default to avoid double-publish.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def _already_published(manifest: dict, environment: str) -> Optional[dict]:
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    status = str(publish.get("status") or "").strip().lower()
    if status in {"published", "completed", "succeeded", "already_published"}:
        return {
            "status": "already_published",
            "platform": "gtm",
            "environment": environment or publish.get("environment") or "live",
            "publish": publish,
        }
    version_id = str(
        publish.get("version_id")
        or manifest.get("published_version_id")
        or ""
    ).strip()
    if version_id and publish.get("status") != "pending":
        # Presence of a published version id after heal means publish already ran.
        if manifest.get("published_version_id") or publish.get("version_id"):
            return {
                "status": "already_published",
                "platform": "gtm",
                "environment": environment,
                "version_id": version_id,
                "publish": publish,
            }
    return None


class GtmPublishService:
    """IPublishService concrete for GTM — delegates to api_client publish helpers."""

    def publish(self, manifest: dict, environment: str) -> dict:
        m = dict(manifest or {})
        env = str(environment or m.get("environment") or "live").strip() or "live"

        prior = _already_published(m, env)
        if prior is not None:
            return prior

        ctx = m.get("publish_context") if isinstance(m.get("publish_context"), dict) else {}
        client = ctx.get("client") or ctx.get("http_client")
        headers = ctx.get("headers")
        account_id = str(ctx.get("account_id") or m.get("account_id") or "").strip()
        container_id = str(ctx.get("container_id") or m.get("container_id") or "").strip()
        workspace_id = str(ctx.get("workspace_id") or m.get("workspace_id") or "").strip()
        version_id = str(
            ctx.get("version_id")
            or m.get("version_id")
            or (m.get("publish") or {}).get("version_id")
            or ""
        ).strip()
        republish = bool(ctx.get("republish") or ctx.get("use_pre_snapshot"))

        if client is None or not isinstance(headers, dict):
            return {
                "status": "skipped",
                "reason": "missing_publish_context",
                "platform": "gtm",
                "environment": env,
                "hint": (
                    "Supply publish_context with client, headers, account_id, "
                    "container_id (and workspace_id or version_id)."
                ),
            }

        from core.heal.manifest import set_publish_pre_snapshot
        from core.platform.gtm.api_client import (
            publish_workspace_version,
            republish_container_version,
            workspace_api_base,
        )

        try:
            if republish and version_id and account_id and container_id:
                published_id = republish_container_version(
                    client, headers, account_id, container_id, version_id
                )
                set_publish_pre_snapshot(
                    m,
                    version_id=published_id,
                    environment=env,
                    extra={"source": "GtmPublishService", "mode": "republish"},
                )
                return {
                    "status": "published",
                    "platform": "gtm",
                    "environment": env,
                    "version_id": published_id,
                    "mode": "republish",
                    "manifest_publish": m.get("publish"),
                }

            if not (account_id and container_id and workspace_id):
                return {
                    "status": "skipped",
                    "reason": "missing_publish_context",
                    "platform": "gtm",
                    "environment": env,
                    "hint": "Need account_id, container_id, workspace_id for create+publish.",
                }

            base = workspace_api_base(account_id, container_id, workspace_id)
            version_label = str(
                ctx.get("version_label") or m.get("version_label") or f"Auto Analytics GTM {env}"
            )
            published_id, new_workspace_id = publish_workspace_version(
                client,
                headers,
                base,
                account_id,
                container_id,
                version_label=version_label,
            )
            set_publish_pre_snapshot(
                m,
                version_id=published_id,
                environment=env,
                extra={"source": "GtmPublishService", "mode": "create_and_publish"},
            )
            out: Dict[str, Any] = {
                "status": "published",
                "platform": "gtm",
                "environment": env,
                "version_id": published_id,
                "mode": "create_and_publish",
                "manifest_publish": m.get("publish"),
            }
            if new_workspace_id:
                out["post_publish_workspace_id"] = new_workspace_id
            return out
        except Exception as exc:  # noqa: BLE001 — surface as publish failure dict
            logger.exception("GTM publish failed")
            return {
                "status": "failed",
                "platform": "gtm",
                "environment": env,
                "error": str(exc),
            }
