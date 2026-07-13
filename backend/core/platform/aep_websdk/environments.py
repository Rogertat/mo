"""Environments + host pre-publish validation for the Web SDK deploy (WBS 2.4).

Validates that the Launch property has the target environment with a host assigned
before a publish is attempted. Pure validators here are unit-tested; the Reactor
listing call lives in ``AutotagService.check_websdk_environments``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

VALID_STAGES = ("development", "staging", "production")


def find_environment_by_stage(
    environments: Optional[List[Dict[str, Any]]], stage: str
) -> Optional[Dict[str, Any]]:
    target = str(stage or "").strip().lower()
    for env in environments or []:
        if not isinstance(env, dict):
            continue
        env_stage = str((env.get("attributes") or {}).get("stage") or "").strip().lower()
        if env_stage == target:
            return env
    return None


def environment_host_id(environment: Optional[Dict[str, Any]]) -> str:
    if not isinstance(environment, dict):
        return ""
    rel = (environment.get("relationships") or {}).get("host") or {}
    data = rel.get("data") if isinstance(rel, dict) else None
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    return str((environment.get("attributes") or {}).get("host_id") or "")


def validate_publish_readiness(
    environments: Optional[List[Dict[str, Any]]], stage: str = "staging"
) -> Dict[str, Any]:
    """Return readiness for publishing to ``stage`` (environment present + host assigned)."""
    issues: List[str] = []
    env = find_environment_by_stage(environments, stage)
    environment_id = str(env.get("id") or "") if isinstance(env, dict) else ""
    host_id = environment_host_id(env)
    if not env:
        issues.append(f"No '{stage}' environment found on the property.")
    elif not host_id:
        issues.append(f"The '{stage}' environment has no host assigned.")
    return {
        "ready": not issues,
        "stage": stage,
        "environment_id": environment_id,
        "host_id": host_id,
        "issues": issues,
    }
