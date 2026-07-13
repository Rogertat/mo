"""Build + publish the Web SDK Launch library — payload/parse helpers (WBS 2.3).

Completed 2026-07-04 for the live Phase 6 run: a Reactor library only deploys what is
ATTACHED to it, into the environment it is ASSIGNED to. The full flow is:

  1. create the library (``build_library_payload``)
  2. assign the target environment (``build_library_environment_relationship_payload``)
     — the sandboxprovision property has THREE development environments, so the caller
     must pin the exact one the site's embed snippet loads
  3. attach the resources (``build_library_resources_payload``): the created rules +
     data elements AND their extension dependencies (alloy + core) — nothing is
     published upstream on the test property, so the library must carry everything
  4. start a build and poll it to a terminal state (dev builds are async)

Rollback rebuilds the SAME library after removing the resources
(``build_library_resources_removal_payload``) — an empty library on an empty upstream
builds back to the original empty bundle.

Pure helpers here are unit-tested; the HTTP calls live in
``AutotagService.build_and_publish_websdk`` and run through a mocked Reactor
transport. ``RealTagsClient.build_and_publish`` delegates to it.
"""

from __future__ import annotations

import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

# Resource types a Web SDK library can carry, in dependency-safe attach order.
LIBRARY_RESOURCE_TYPES = ("extensions", "data_elements", "rules")

# Build states that mean the build is finished (Reactor: pending -> succeeded | failed).
TERMINAL_BUILD_STATUSES = ("succeeded", "failed")

# Library ownership on a deploy (Phase 2, 2026-07-05): "existing" = the heal JOINED the
# library already occupying the environment (a customer's library is never deleted or
# replaced — our revisions are added to it and surgically removed on rollback);
# "created" = the environment was free and the heal created its own library.
LIBRARY_OWNERSHIP_EXISTING = "existing"
LIBRARY_OWNERSHIP_CREATED = "created"


def extract_environment_library(body) -> Tuple[str, str]:
    """(library_id, name) from ``GET /environments/{id}/library`` — ("", "") when free.

    Live-verified 2026-07-05: the fetch-related endpoint returns 200 with the occupant
    library object (``/relationships/library`` 404s). A list-shaped or empty ``data``
    means no occupant.
    """
    data = (body or {}).get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        return "", ""
    name = str(((data.get("attributes") or {}).get("name")) or "")
    return str(data.get("id") or ""), name


def extract_relationship_row_ids(body) -> List[str]:
    """Row ids (REVISION ids — see the 2026-07-04 note) from a typed-relationship response."""
    rows = (body or {}).get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return []
    return [str(r.get("id")) for r in rows if isinstance(r, dict) and r.get("id")]


def extract_revision_origin_id(body) -> str:
    """The ORIGIN resource id of a revision (``GET /{type}/{revision_id}``).

    Library relationship rows hold revision ids; the origin relationship maps a row back
    to the resource it was cut from (live-verified 2026-07-05: revision EXe5f0b3cc… →
    origin EX17dba32c… "core").
    """
    data = (body or {}).get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        return ""
    rel = ((data.get("relationships") or {}).get("origin") or {}).get("data") or {}
    return str(rel.get("id") or "") if isinstance(rel, dict) else ""


def build_library_payload(name: str) -> Dict[str, Any]:
    """POST body for ``/properties/{id}/libraries``."""
    return {"data": {"type": "libraries", "attributes": {"name": name}}}


def build_library_build_payload() -> Dict[str, Any]:
    """POST body for ``/libraries/{id}/builds``.

    Reactor requires an ``attributes`` object even when empty (live-verified 2026-07-04:
    omitting it 400s with "did not contain the following required properties: attributes").
    """
    return {"data": {"type": "builds", "attributes": {}}}


# A library name starting with this prefix is one the pipeline created (deploy or rollback) —
# safe to auto-remove when it's clogging a target environment. Anything else is left alone.
HEAL_LIBRARY_NAME_PREFIX = "AEP Auto-Heal"

_ENV_IN_USE_LIBRARY_RE = re.compile(r'already in use by library\s+\\?"(LB[a-f0-9]+)\\?"', re.IGNORECASE)


def parse_environment_in_use_library_id(error_text: str) -> str:
    """Extract the blocking library id from a Reactor ``environment-in-use`` (409) error, or ``""``.

    Each environment holds ONE library; a rolled-back heal leaves its emptied library parked in
    the slot, so the next deploy 409s. The error names the occupant:
    ``Environment "EN…" is already in use by library "LB…"`` — pull that ``LB…`` so the deploy
    can free the slot when the occupant is one of ours (HEAL_LIBRARY_NAME_PREFIX).
    """
    match = _ENV_IN_USE_LIBRARY_RE.search(str(error_text or ""))
    return match.group(1) if match else ""


def is_heal_library_name(name: str) -> bool:
    """True when a library name marks it as pipeline-created (safe to auto-remove)."""
    return str(name or "").strip().startswith(HEAL_LIBRARY_NAME_PREFIX)


def build_library_environment_relationship_payload(environment_id: str) -> Dict[str, Any]:
    """PATCH body for ``/libraries/{id}/relationships/environment`` — pins the build target."""
    return {"data": {"id": str(environment_id), "type": "environments"}}


def build_library_typed_resources_payload(
    resource_type: str, resource_ids: List[str], *, revise: bool = True
) -> Dict[str, Any]:
    """Body for ``/libraries/{id}/relationships/{resource_type}`` (one call PER TYPE).

    Live-verified 2026-07-04: Reactor has NO combined ``relationships/resources`` endpoint —
    the library exposes ``relationships/rules`` / ``relationships/data_elements`` /
    ``relationships/extensions`` separately (the library GET response's relationship links are
    the source of truth). ``revise=True`` adds ``meta.action=revise`` so Reactor snapshots the
    resource's HEAD as a revision and attaches that revision (confirmed live: the response
    returns the new revision ids). ``revise=False`` builds the DELETE body for rollback.
    """
    rows: List[Dict[str, Any]] = []
    for resource_id in resource_ids or []:
        rid = str(resource_id or "").strip()
        if not rid:
            continue
        row: Dict[str, Any] = {"id": rid, "type": resource_type}
        if revise:
            row["meta"] = {"action": "revise"}
        rows.append(row)
    return {"data": rows}


def resolve_environment_id(body: Any, stage: str) -> Tuple[str, str]:
    """Resolve THE environment id for ``stage`` from a ``GET /properties/{id}/environments`` body.

    Returns ``(environment_id, "")`` on success or ``("", reason)`` on failure. Ambiguity is an
    ERROR, not a guess: publishing to the wrong one of several same-stage environments would
    silently deploy where the site never looks (the live test property has three dev envs).
    """
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return "", "environment listing unavailable"
    wanted = str(stage or "").strip().lower()
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        if str(attrs.get("stage") or "").strip().lower() == wanted and row.get("id"):
            matches.append((str(row["id"]), str(attrs.get("library_name") or "")))
    if not matches:
        return "", f"no '{wanted}' environment on the property"
    if len(matches) > 1:
        listing = ", ".join(f"{mid} ({lib})" for mid, lib in matches)
        return "", (
            f"{len(matches)} '{wanted}' environments exist — pass environment_id "
            f"explicitly (candidates: {listing})"
        )
    return matches[0][0], ""


def is_build_terminal(status: str) -> bool:
    """True when a build status will not change anymore (succeeded / failed)."""
    return str(status or "").strip().lower() in TERMINAL_BUILD_STATUSES


def _extract_id(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    data = body.get("data")
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id"):
        return str(data[0]["id"])
    if body.get("id"):
        return str(body["id"])
    return ""


def extract_library_id(body: Any) -> str:
    return _extract_id(body)


def extract_build_id(body: Any) -> str:
    return _extract_id(body)


def build_status_from_response(body: Any) -> str:
    """Read the build status from a Reactor build response; default 'pending'."""
    if isinstance(body, dict):
        data = body.get("data")
        if isinstance(data, dict):
            status = str((data.get("attributes") or {}).get("status") or "").strip()
            if status:
                return status
    return "pending"


# --------------------------------------------------------------------------- #
# Library publish progress sub-steps
# --------------------------------------------------------------------------- #
# ``build_and_publish`` spends ~3 minutes on many sequential Reactor calls; these
# sub-steps let the deploy/heal progress dialogs show which part is running instead
# of one long silent row. The LAST id stays ``library_build`` — rollback, history,
# and completion-details consumers look the publish result up under that id.
LIBRARY_PUBLISH_SUBSTEPS = (
    "library_prepare",
    "library_revisions",
    "library_attach",
    "library_build",
)
LIBRARY_PUBLISH_PHASE_SUBSTEP = {
    "prepare_library": "library_prepare",
    "revisions": "library_revisions",
    "attach": "library_attach",
    "build": "library_build",
}

OnStepReport = Callable[..., Awaitable[None]]


def make_library_publish_progress(
    report: OnStepReport,
) -> Tuple[Callable[[str], Awaitable[None]], Callable[[str], Awaitable[None]]]:
    """Ordered sub-step walker for a library publish: returns ``(advance_to, on_phase)``.

    ``report`` is the flow's ``async report(step_id, status, result=None)``.
    ``advance_to(substep)`` completes every earlier sub-step and marks ``substep``
    running; it never moves backwards, so repeated or out-of-order phases are safe.
    A tags client that never emits phases still ends consistent: calling
    ``advance_to("library_build")`` after the publish walks any skipped sub-steps
    through running -> completed (the deploy-complete check requires every step
    to reach completed).
    """
    state = {"index": -1}

    async def advance_to(substep: str) -> None:
        try:
            target = LIBRARY_PUBLISH_SUBSTEPS.index(str(substep or ""))
        except ValueError:
            return
        while state["index"] < target:
            if state["index"] >= 0:
                await report(LIBRARY_PUBLISH_SUBSTEPS[state["index"]], "completed")
            state["index"] += 1
            await report(LIBRARY_PUBLISH_SUBSTEPS[state["index"]], "running")

    async def on_phase(phase: str) -> None:
        await advance_to(LIBRARY_PUBLISH_PHASE_SUBSTEP.get(str(phase or ""), ""))

    return advance_to, on_phase


def _aep_already_published(manifest: dict, environment: str) -> Optional[Dict[str, Any]]:
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    status = str(publish.get("status") or "").strip().lower()
    if status in {"published", "completed", "succeeded", "already_published"}:
        return {
            "status": "already_published",
            "platform": "aep_websdk",
            "environment": environment or publish.get("environment") or "staging",
            "publish": publish,
        }
    if publish.get("library_id") and (
        publish.get("build_id") or publish.get("build_status") == "succeeded"
    ):
        return {
            "status": "already_published",
            "platform": "aep_websdk",
            "environment": environment,
            "publish": publish,
        }
    return None


def _run_aep_publish_coro(coro):
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "AepPublishService.publish() cannot be called from a running event loop; "
        "use await publish_async(...) instead"
    )


class AepPublishService:
    """IPublishService concrete for AEP Web SDK — delegates to tags build_and_publish.

    Production heals publish inside ``execute_implementation`` / tags setup.
    Orchestrator defaults ``skip_publish=True`` to avoid double-publish.
    """

    def publish(self, manifest: dict, environment: str) -> dict:
        return _run_aep_publish_coro(self.publish_async(manifest, environment))

    async def publish_async(self, manifest: dict, environment: str) -> dict:
        m = dict(manifest or {})
        env = str(environment or m.get("environment") or "staging").strip() or "staging"

        prior = _aep_already_published(m, env)
        if prior is not None:
            return prior

        ctx = m.get("publish_context") if isinstance(m.get("publish_context"), dict) else {}
        tags_client = ctx.get("tags_client") or m.get("tags_client")
        property_id = str(
            ctx.get("property_id") or m.get("property_id") or m.get("existing_property_id") or ""
        ).strip()
        environment_id = str(
            ctx.get("environment_id")
            or m.get("environment_id")
            or ctx.get("publish_environment_id")
            or ""
        ).strip()
        rule_ids = list(ctx.get("rule_ids") or m.get("rule_ids") or [])
        data_element_ids = list(
            ctx.get("data_element_ids") or m.get("data_element_ids") or []
        )
        library_name = str(ctx.get("library_name") or m.get("library_name") or "AEP Auto-Heal")

        if tags_client is None or not property_id:
            return {
                "status": "skipped",
                "reason": "missing_publish_context",
                "platform": "aep_websdk",
                "environment": env,
                "hint": (
                    "Supply publish_context with tags_client, property_id, "
                    "environment_id (and rule/data_element ids)."
                ),
            }

        from core.heal.manifest import set_publish_pre_snapshot

        resource_ids = ctx.get("resource_ids")
        if not isinstance(resource_ids, dict):
            resource_ids = {
                "rules": rule_ids,
                "data_elements": data_element_ids,
            }
            extensions = list(ctx.get("extension_ids") or m.get("extension_ids") or [])
            if extensions:
                resource_ids["extensions"] = extensions

        try:
            result = await tags_client.build_and_publish(
                property_id,
                env,
                environment_id=environment_id,
                resource_ids=resource_ids,
                library_name=library_name,
                on_phase=ctx.get("on_phase") if callable(ctx.get("on_phase")) else None,
            )
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "failed",
                "platform": "aep_websdk",
                "environment": env,
                "error": str(exc),
            }

        result_dict = result if isinstance(result, dict) else {"raw": result}
        set_publish_pre_snapshot(
            m,
            library_id=str(result_dict.get("library_id") or "").strip() or None,
            environment=env,
            extra={"source": "AepPublishService"},
        )
        return {
            "status": "published",
            "platform": "aep_websdk",
            "environment": env,
            "result": result_dict,
            "manifest_publish": m.get("publish"),
        }
