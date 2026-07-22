"""Resolve the exact page URL an AEP heal should prove against (Release 5B).

Precedence: heal_context heal_url/url → row source_url → row_key URL segment →
project root fallback.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional


def resolve_aep_heal_url(
    heal_context: Optional[Mapping[str, Any]] = None,
    project_details: Optional[Mapping[str, Any]] = None,
    *,
    completion: Optional[Mapping[str, Any]] = None,
) -> str:
    """Return the best target URL for AEP heal proof and re-check."""
    if isinstance(completion, Mapping):
        stored = str(completion.get("heal_url") or "").strip()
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

    pd = dict(project_details) if isinstance(project_details, Mapping) else {}
    return str(
        pd.get("project_domain_url")
        or pd.get("project_url")
        or pd.get("project_domain")
        or ""
    ).strip()
