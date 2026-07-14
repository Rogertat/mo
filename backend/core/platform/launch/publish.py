"""Launch IPublishService — wraps existing library publish (Step 2.6 P3).

Does not rewrite ``publish_launch_library``; only adapts the Protocol surface
``publish(manifest, environment) -> dict``.

Production heals still publish inside ``execute_implementation`` /
``run_heal_library_publish``. ``HealOrchestrator`` keeps ``skip_publish=True``
by default so registry publish does not double-publish. Opt-in callers pass
``skip_publish=False`` with ``publish_context`` on the manifest (or config keys
merged by the orchestrator).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def _already_published(manifest: dict, environment: str) -> Optional[dict]:
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    status = str(publish.get("status") or "").strip().lower()
    if status in {"published", "completed", "succeeded", "already_published"}:
        return {
            "status": "already_published",
            "platform": "launch",
            "environment": environment or publish.get("environment") or "staging",
            "publish": publish,
        }
    if publish.get("library_id") and publish.get("build_id"):
        return {
            "status": "already_published",
            "platform": "launch",
            "environment": environment or publish.get("environment") or "staging",
            "publish": publish,
        }
    library_build = manifest.get("library_build")
    if isinstance(library_build, dict) and (
        library_build.get("library_id") or library_build.get("skipped") is False
    ):
        if str(library_build.get("status") or "").lower() in {
            "completed",
            "succeeded",
            "published",
        } or library_build.get("library_id"):
            return {
                "status": "already_published",
                "platform": "launch",
                "environment": environment,
                "library_build": library_build,
            }
    return None


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "LaunchPublishService.publish() cannot be called from a running event loop; "
        "use await publish_async(...) instead"
    )


class LaunchPublishService:
    """IPublishService concrete for Adobe Launch — delegates to library publish."""

    def publish(self, manifest: dict, environment: str) -> dict:
        return _run_coro(self.publish_async(manifest, environment))

    async def publish_async(self, manifest: dict, environment: str) -> dict:
        m = dict(manifest or {})
        env = str(environment or m.get("environment") or "staging").strip() or "staging"

        prior = _already_published(m, env)
        if prior is not None:
            return prior

        ctx = m.get("publish_context") if isinstance(m.get("publish_context"), dict) else {}
        access_token = ctx.get("access_token") or m.get("access_token")
        credentials = ctx.get("credentials") or m.get("credentials")
        property_id = str(
            ctx.get("property_id")
            or m.get("property_id")
            or m.get("existing_property_id")
            or ""
        ).strip()
        environments_result = (
            ctx.get("environments_result")
            or m.get("environments_result")
            or []
        )
        service = ctx.get("service") or ctx.get("autotag_service")

        if not access_token or credentials is None or not property_id:
            return {
                "status": "skipped",
                "reason": "missing_publish_context",
                "platform": "launch",
                "environment": env,
                "hint": (
                    "Supply publish_context with access_token, credentials, "
                    "property_id, environments_result (and optional service)."
                ),
            }

        if service is None:
            from core.deploy.orchestrator import AutotagService

            service = AutotagService()

        from core.heal.launch.deploy.library_publish import publish_launch_library
        from core.heal.manifest import set_publish_pre_snapshot

        library_name = str(
            ctx.get("library_name")
            or m.get("library_name")
            or f"Auto Heal Publish {env}"
        )
        deploy_resource_ids = ctx.get("deploy_resource_ids") or m.get("deploy_resource_ids")
        deploy_manifest = (
            ctx.get("deploy_manifest")
            if isinstance(ctx.get("deploy_manifest"), dict)
            else m
        )

        result = await publish_launch_library(
            service,
            str(access_token),
            credentials,
            property_id,
            list(environments_result) if isinstance(environments_result, list) else [],
            library_name,
            target_environment=env,
            deploy_resource_ids=deploy_resource_ids
            if isinstance(deploy_resource_ids, dict)
            else None,
            deploy_manifest=deploy_manifest if isinstance(deploy_manifest, dict) else None,
        )
        out = {
            "status": "skipped" if isinstance(result, dict) and result.get("skipped") else "published",
            "platform": "launch",
            "environment": env,
            "result": result if isinstance(result, dict) else {"raw": result},
        }
        if isinstance(result, dict):
            set_publish_pre_snapshot(
                m,
                library_id=str(result.get("library_id") or "").strip() or None,
                environment=env,
                extra={"source": "LaunchPublishService"},
            )
            out["manifest_publish"] = m.get("publish")
        return out
