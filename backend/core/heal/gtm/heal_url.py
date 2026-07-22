"""Resolve the exact page URL a GTM heal should prove against (Release 5C)."""

from __future__ import annotations

from typing import Any, Mapping, Optional


def resolve_gtm_heal_url(
    heal_context: Optional[Mapping[str, Any]] = None,
    scoped_project_data: Optional[Mapping[str, Any]] = None,
    *,
    completion: Optional[Mapping[str, Any]] = None,
) -> str:
    """Return the best target URL for GTM heal proof."""
    if isinstance(completion, Mapping):
        stored = str(completion.get("heal_url") or completion.get("url") or "").strip()
        if stored:
            return stored

    ctx = dict(heal_context) if isinstance(heal_context, Mapping) else {}
    url = str(ctx.get("heal_url") or ctx.get("url") or "").strip()
    if url:
        return url

    for row in ctx.get("heal_rows") or []:
        if isinstance(row, dict):
            candidate = str(row.get("source_url") or row.get("url") or "").strip()
            if candidate:
                return candidate

    for row_key in ctx.get("row_keys") or []:
        candidate = str(row_key or "").split("::")[0].strip()
        if candidate.startswith("http"):
            return candidate

    scoped = dict(scoped_project_data) if isinstance(scoped_project_data, Mapping) else {}
    if not scoped and isinstance(ctx.get("scoped_project_data"), Mapping):
        scoped = dict(ctx["scoped_project_data"])

    return str(
        scoped.get("project_domain_url")
        or scoped.get("project_url")
        or scoped.get("project_domain")
        or scoped.get("url")
        or ""
    ).strip()
