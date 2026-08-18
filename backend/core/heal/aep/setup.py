"""Apply targeted AEP Web SDK heal fixes via the TagsClient (mock now, live later).

Mirrors ``services.websdk_tags_setup.run_websdk_tags_setup`` but, instead of a from-scratch
setup, it attaches ONE fix per detected scenario to the **existing** property + alloy extension
and records every created resource on the deploy manifest — giving rollback parity with the
Adobe/Launch heal. Always uses the live Reactor ``RealTagsClient`` via ``get_tags_client()``.

NOTE (B1): ``create_websdk_rule`` builds the alloy send-event ACTION; the click/page-load
TRIGGER component is a follow-up so the rule actually fires on the live site. The mock path
returns deterministic ids regardless, so the apply/manifest/rollback pipeline is testable now.
"""
from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.platform.launch.manifest import (
    record_created,
    record_updated,
)
from core.heal.manifest import as_nested_buckets, finalize_manifest_for_storage


MSG_HAS_ALREADY_BEEN_TAKEN = "has already been taken"

logger = logging.getLogger(__name__)

OnStep = Callable[[str, str, Optional[Dict[str, Any]]], Awaitable[None]]


async def _resolve_data_element_id_for_publish(
    tags_client: Any,
    property_id: str,
    data_element_name: str,
    data_element_id: str = "",
) -> str:
    """Resolve a Launch data element working-copy id for library attach/publish."""
    resolved_id = str(data_element_id or "").strip()
    if resolved_id:
        return resolved_id
    data_element_name = str(data_element_name or "").strip()
    if not data_element_name:
        return ""
    finder = getattr(tags_client, "find_xdm_data_element", None)
    if not callable(finder):
        return ""
    found = await finder(property_id, data_element_name)
    return str((found or {}).get("data_element_id") or "").strip()


async def _resolve_rollback_resource_ids(
    tags_client: Any,
    property_id: str,
    rules_to_remove: List[Dict[str, Any]],
    des_to_remove: List[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Resolve working-copy ids for rollback strip/disable/delete (incl. adopted DEs with empty manifest id)."""
    resolved_rules: List[str] = []
    for rule in rules_to_remove:
        rule_id = str(rule.get("id") or "").strip()
        if rule_id:
            resolved_rules.append(rule_id)

    resolved_des: List[str] = []
    for de in des_to_remove:
        de_id = str(de.get("id") or "").strip()
        if not de_id:
            de_id = await _resolve_data_element_id_for_publish(
                tags_client,
                property_id,
                str(de.get("name") or ""),
            )
            if de_id:
                de["id"] = de_id
        if de_id:
            resolved_des.append(de_id)

    return {
        "rules": resolved_rules,
        "data_elements": resolved_des,
        "extensions": [],
    }


def merge_aep_heal_manifest(
    previous: Optional[Dict[str, Any]], fresh: Dict[str, Any]
) -> Dict[str, Any]:
    """Seed a new deploy's manifest with every entry of the previous one.

    The manifest used to be single-slot: a second "Auto Heal Now" overwrote the
    first deploy's record, so its rule kept firing while the app forgot it ever
    created it — no rollback possible, and the UI showed "Active heal: 0"
    (5 orphaned click rules observed live 2026-07-06). Carrying the previous
    entries forward (``rolled_back`` flags included) makes per-row rollback,
    the full rollback and ``run_aep_heal_fix``'s duplicate guard span every
    deploy on the property.

    Merges only when both manifests target the same property — another
    property's resources could not be rolled back through this config anyway.
    Returns ``fresh`` (mutated in place).
    """
    if not isinstance(previous, dict):
        return fresh
    prev_property = str(previous.get("property_id") or "").strip()
    fresh_property = str(fresh.get("property_id") or "").strip()
    if prev_property and fresh_property and prev_property != fresh_property:
        logger.warning(
            "AEP heal manifest merge skipped: previous property %s != new property %s",
            prev_property,
            fresh_property,
        )
        return fresh

    for bucket_name in ("created", "updated"):
        prev_nested = as_nested_buckets(previous, field=bucket_name, platform="aep_websdk")
        fresh_bucket = fresh.get(bucket_name)
        if isinstance(fresh_bucket, list) or not isinstance(fresh_bucket, dict):
            fresh[bucket_name] = as_nested_buckets(fresh, field=bucket_name, platform="aep_websdk")
            fresh_bucket = fresh[bucket_name]
        for resource_type in ("rules", "data_elements"):
            carried: List[Dict[str, Any]] = [
                dict(item)
                for item in (prev_nested.get(resource_type) or [])
                if isinstance(item, dict) and item.get("id")
            ]
            carried_ids = {str(item.get("id")) for item in carried}
            for item in fresh_bucket.get(resource_type) or []:
                if isinstance(item, dict) and str(item.get("id")) not in carried_ids:
                    carried.append(item)
            fresh_bucket[resource_type] = carried

    # Library bookkeeping seeds — run_aep_heal_fix unions its own publish on top.
    for key in ("library_id", "library_ownership"):
        if not str(fresh.get(key) or "").strip() and previous.get(key):
            fresh[key] = previous[key]
    merged_extension_ids = [str(x) for x in (previous.get("library_extension_ids") or [])]
    for ext_id in fresh.get("library_extension_ids") or []:
        if str(ext_id) not in merged_extension_ids:
            merged_extension_ids.append(str(ext_id))
    if merged_extension_ids:
        fresh["library_extension_ids"] = merged_extension_ids
    merged_rows: Dict[str, List[str]] = {}
    for source in (previous.get("library_revision_rows"), fresh.get("library_revision_rows")):
        for resource_type, rows in (source or {}).items():
            if not rows:
                continue
            bucket = merged_rows.setdefault(str(resource_type), [])
            for row_id in rows:
                if str(row_id) not in bucket:
                    bucket.append(str(row_id))
    if merged_rows:
        fresh["library_revision_rows"] = merged_rows

    # Context union keeps every covered row visible to the UI/history.
    prev_ctx = previous.get("heal_context") or {}
    ctx = fresh.setdefault("heal_context", {})
    for key in ("issue_types", "categories", "scenario_ids", "row_keys"):
        merged_list = [str(x) for x in (prev_ctx.get(key) or [])]
        for value in ctx.get(key) or []:
            if str(value) not in merged_list:
                merged_list.append(str(value))
        ctx[key] = merged_list
    ctx["deploy_all_goals"] = bool(prev_ctx.get("deploy_all_goals")) or bool(
        ctx.get("deploy_all_goals")
    )

    # The new deploy is about to add active entries.
    fresh["rolled_back"] = False
    fresh["rolled_back_at"] = None
    return fresh


def _reactivate_manifest_entry(
    manifest: Dict[str, Any], resource_type: str, resource_id: str
) -> None:
    """Clear ``rolled_back`` when a re-created resource collides with an old entry's id.

    ``record_created`` dedupes by id, so a re-heal that yields the id of a
    previously rolled-back entry (mock ids are name-stable; Reactor could in
    principle recycle ids) would otherwise leave the live resource marked as
    rolled back — invisible to rollback, the exact orphan bug this module fixes.
    """
    created = manifest.get("created")
    if isinstance(created, list):
        singular = "rule" if resource_type == "rules" else "data_element"
        for item in created:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "").strip().lower()
            if item_type not in {resource_type, singular}:
                continue
            if str(item.get("id") or "") == str(resource_id) and item.get("rolled_back"):
                item["rolled_back"] = False
        return
    for item in (created or {}).get(resource_type) or []:
        if str(item.get("id") or "") == str(resource_id) and item.get("rolled_back"):
            item["rolled_back"] = False


async def run_aep_heal_fix(
    tags_client: Any,
    *,
    heal_plan: Dict[str, Any],
    manifest: Dict[str, Any],
    property_id: str,
    datastream_id: str = "",
    dataset_id: str = "",
    aep_client: Any = None,
    environment: str = "staging",
    environment_id: str = "",
    correlation_id: str = "",
    tenant: str = "",
    schema_id: str = "",
    schema_version: str = "1.0",
    sandbox_name: str = "",
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Apply each fix in ``heal_plan`` to ``property_id`` via ``tags_client``; return the result.

    For each fix: create the XDM data element, then the send-event rule referencing it, recording
    both on ``manifest`` (with their ``scenario_id``). Builds/publishes only when something changed;
    the publish attaches the created resources to the library and pins ``environment_id`` (the
    exact environment the site's snippet loads — pass it on live properties with several same-stage
    environments). The library id is recorded on the manifest for the rollback republish.

    When ``aep_client`` is supplied with a real property ``datastream_id`` and saved ``dataset_id``,
    the property datastream is bound to that dataset/schema before rules deploy so ``/interact``
    events land in the Save Configuration stack.
    """
    is_mock = bool(getattr(tags_client, "is_mock", False))
    fixes: List[Dict[str, Any]] = list((heal_plan or {}).get("fixes") or [])

    # Normalize §13.5 flat lists back to nested buckets before any read below (the rollback
    # path does the same). Callers merge first, which already nests — but reading `created`
    # as a dict when it is a list raises "'list' object has no attribute 'get'" and kills the
    # whole run, and that exact bug shipped twice (frontend records, then the preview).
    # as_nested_buckets is a no-op on an already-nested manifest, so this is free insurance.
    for _field in ("created", "updated"):
        if isinstance((manifest or {}).get(_field), list):
            manifest[_field] = as_nested_buckets(
                manifest, field=_field, platform="aep_websdk"
            )

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    from core.platform.aep_websdk.config import is_placeholder_datastream_id
    from core.platform.aep_websdk.execution_mode import (
        assert_live_binding_allowed,
        heal_requires_live_platform_binding,
        resolve_execution_mode,
    )

    execution_mode = resolve_execution_mode(aep_client=aep_client, tags_client=tags_client)
    manifest["execution_mode"] = execution_mode
    datastream_binding: Dict[str, Any] = {}
    needs_datastream_binding = (
        not is_placeholder_datastream_id(datastream_id)
        and bool(str(dataset_id or "").strip())
        and aep_client is not None
    )
    if needs_datastream_binding:
        await report(
            "datastream_bind",
            "running",
            {
                "datastream_id": datastream_id,
                "dataset_id": dataset_id,
                "schema_id": schema_id,
            },
        )
        from core.platform.aep_websdk.cloud_setup import ensure_property_datastream_aep_binding

        try:
            assert_live_binding_allowed(
                aep_client=aep_client,
                datastream_id=datastream_id,
                dataset_id=dataset_id,
            )
            datastream_binding = await ensure_property_datastream_aep_binding(
                aep_client=aep_client,
                datastream_id=datastream_id,
                dataset_id=dataset_id,
                schema_id=schema_id,
                strict_live=heal_requires_live_platform_binding(
                    datastream_id=datastream_id,
                    dataset_id=dataset_id,
                ),
            )
        except Exception as exc:
            await report("datastream_bind", "failed", {"error": str(exc)})
            raise
        await report("datastream_bind", "completed", datastream_binding)
    elif not is_placeholder_datastream_id(datastream_id) and not str(dataset_id or "").strip():
        raise ValueError(
            "AEP dataset id is required to bind the property datastream during auto-heal. "
            "Save configuration first (creates schema + dataset), then retry."
        )

    # Attach to the EXISTING alloy extension on the connected property (reuse; do not install).
    await report("extension", "running")
    extension = await tags_client.find_websdk_extension(property_id)
    extension_id = str((extension or {}).get("extension_id") or "")
    await report("extension", "completed", {"extension_id": extension_id, "mock": is_mock})

    def _is_name_taken(exc: Exception) -> bool:
        return MSG_HAS_ALREADY_BEEN_TAKEN in str(exc)

    applied: List[Dict[str, Any]] = []
    already_healed: List[Dict[str, Any]] = []
    # Rules a previous deploy created and never rolled back — carried into this manifest by
    # merge_aep_heal_manifest. Reactor rule names are NOT unique (unlike data elements), so
    # re-creating one would NOT collide and would silently double-fire its event (two
    # identical "Open search" rules observed live 2026-07-06). Skip those fixes instead.
    previously_active_rule_names = {
        str(r.get("name") or "").strip()
        for r in (manifest.get("created", {}) or {}).get("rules") or []
        if isinstance(r, dict) and not r.get("rolled_back")
    }
    previously_active_rule_names.discard("")
    # Phase 3: per-element fixes SHARE one XDM data element per recipe type — create it once
    # per run; a name collision means an earlier heal owns it, so adopt it by NAME (the rule
    # references data elements by name) without claiming it on this manifest.
    created_des: Dict[str, str] = {}

    # Click-family fixes name the clicked control via the shared custom-code resolver data
    # element (%AEP Heal - Click Name%) — %this.@cleanText% resolves EMPTY for image-wrapped
    # controls (live 2026-07-12: the logo anchor's beacon carried name='' and failed the
    # contract's required-name check). Ensure it exists once per run and ride it into the
    # library attach (a build ships only what the library carries).
    from core.platform.aep_websdk.rules import (
        CLICK_NAME_DATA_ELEMENT,
        CLICK_NAME_TOKEN,
        SCROLL_PERCENT_DATA_ELEMENT,
        SCROLL_PERCENT_TOKEN,
        SEARCH_TERM_DATA_ELEMENT,
        SEARCH_TERM_TOKEN,
    )

    click_name_de_id = ""
    needs_click_name = any(
        str(f.get("web_interaction_name") or "") == CLICK_NAME_TOKEN
        or "linkClicks" in str(f.get("event_type") or "")
        or "linkClicks" in str(f.get("xdm_path") or "")
        for f in fixes
    )
    if needs_click_name:
        await report("data_element", "running", {"name": CLICK_NAME_DATA_ELEMENT})
        created_resolver = False
        updated_resolver = False
        try:
            resolver = await tags_client.create_click_name_data_element(property_id)
            click_name_de_id = str((resolver or {}).get("data_element_id") or "")
            created_resolver = True
        except Exception as exc:
            if MSG_HAS_ALREADY_BEEN_TAKEN not in str(exc):
                raise
        if not click_name_de_id:
            click_name_de_id = await _resolve_data_element_id_for_publish(
                tags_client, property_id, CLICK_NAME_DATA_ELEMENT
            )
        # Always refresh resolver source so existing properties pick up
        # ``Button | section`` metadata for every linkClicks rule.
        if click_name_de_id and not created_resolver:
            try:
                await tags_client.update_click_name_data_element(
                    property_id, click_name_de_id
                )
                updated_resolver = True
            except Exception as exc:
                logger.warning(
                    "Could not refresh click-name resolver '%s': %s",
                    CLICK_NAME_DATA_ELEMENT,
                    exc,
                )
        if (created_resolver or updated_resolver) and click_name_de_id:
            if created_resolver:
                record_created(
                    manifest, "data_elements", click_name_de_id, CLICK_NAME_DATA_ELEMENT
                )
            else:
                record_updated(
                    manifest, "data_elements", click_name_de_id, CLICK_NAME_DATA_ELEMENT
                )
            _reactivate_manifest_entry(manifest, "data_elements", click_name_de_id)
        await report(
            "data_element", "completed",
            {"data_element_id": click_name_de_id, "adopted_existing": not created_resolver,
             "updated_existing": updated_resolver,
             "name": CLICK_NAME_DATA_ELEMENT, "mock": is_mock},
        )

    scroll_percent_de_id = ""
    if any(str(f.get("web_interaction_name") or "") == SCROLL_PERCENT_TOKEN for f in fixes):
        await report("data_element", "running", {"name": SCROLL_PERCENT_DATA_ELEMENT})
        created_scroll_pct = False
        try:
            scroll_pct = await tags_client.create_scroll_percent_data_element(property_id)
            scroll_percent_de_id = str((scroll_pct or {}).get("data_element_id") or "")
            created_scroll_pct = True
        except Exception as exc:
            if MSG_HAS_ALREADY_BEEN_TAKEN not in str(exc):
                raise
        if not scroll_percent_de_id:
            scroll_percent_de_id = await _resolve_data_element_id_for_publish(
                tags_client, property_id, SCROLL_PERCENT_DATA_ELEMENT
            )
        if created_scroll_pct and scroll_percent_de_id:
            record_created(
                manifest, "data_elements", scroll_percent_de_id, SCROLL_PERCENT_DATA_ELEMENT
            )
            _reactivate_manifest_entry(manifest, "data_elements", scroll_percent_de_id)
        await report(
            "data_element", "completed",
            {"data_element_id": scroll_percent_de_id, "adopted_existing": not created_scroll_pct,
             "name": SCROLL_PERCENT_DATA_ELEMENT, "mock": is_mock},
        )

    search_term_de_id = ""
    if any(str(f.get("web_interaction_name") or "") == SEARCH_TERM_TOKEN for f in fixes):
        await report("data_element", "running", {"name": SEARCH_TERM_DATA_ELEMENT})
        created_search_term = False
        try:
            search_term = await tags_client.create_search_term_data_element(property_id)
            search_term_de_id = str((search_term or {}).get("data_element_id") or "")
            created_search_term = True
        except Exception as exc:
            if MSG_HAS_ALREADY_BEEN_TAKEN not in str(exc):
                raise
        if not search_term_de_id:
            search_term_de_id = await _resolve_data_element_id_for_publish(
                tags_client, property_id, SEARCH_TERM_DATA_ELEMENT
            )
        if created_search_term and search_term_de_id:
            record_created(
                manifest, "data_elements", search_term_de_id, SEARCH_TERM_DATA_ELEMENT
            )
            _reactivate_manifest_entry(manifest, "data_elements", search_term_de_id)
        await report(
            "data_element", "completed",
            {"data_element_id": search_term_de_id, "adopted_existing": not created_search_term,
             "name": SEARCH_TERM_DATA_ELEMENT, "mock": is_mock},
        )

    for fix in fixes:
        sid = fix.get("scenario_id")

        if fix.get("fix_type") == "correct_firing":
            from core.heal.aep.tier2_policy import aep_tier2_correction_available

            if fix.get("manual_fix_required") or not aep_tier2_correction_available(
                tags_client=tags_client
            ):
                applied.append({
                    "scenario_id": sid,
                    "fix_type": "correct_firing",
                    "skipped": True,
                    "reason": "manual_fix_required",
                    "rule_name": fix.get("rule_name"),
                })
                await report(
                    "rule",
                    "completed",
                    {
                        "scenario_id": sid,
                        "rule_name": fix.get("rule_name"),
                        "manual_fix_required": True,
                        "mock": is_mock,
                    },
                )
                continue
            # Tier-2: correct an EXISTING rule's firing (de-dupe / throttle) — no new rule created.
            await report("rule", "running", {"scenario_id": sid, "rule_name": fix["rule_name"]})
            correction = await tags_client.correct_firing_rule(
                property_id, fix["rule_name"], fix.get("correction", "dedupe")
            )
            corrected_rule_id = str((correction or {}).get("rule_id") or "")
            prior_state = (correction or {}).get("prior_state")
            record_updated(
                manifest,
                "rules",
                corrected_rule_id,
                str((correction or {}).get("rule_name") or fix["rule_name"]),
                scenario_id=sid,
                prior_state=prior_state if isinstance(prior_state, dict) else None,
            )
            await report(
                "rule", "completed",
                {"rule_id": corrected_rule_id, "corrected": True, "mock": is_mock},
            )
            applied.append({
                "scenario_id": sid,
                "fix_type": "correct_firing",
                "rule_id": corrected_rule_id,
                "correction": fix.get("correction"),
            })
            continue

        # Tier-1: add a new XDM data element + send-event rule.
        if str(fix.get("rule_name") or "").strip() in previously_active_rule_names:
            already_healed.append({
                "scenario_id": sid,
                "rule_name": fix["rule_name"],
                "reason": "active_from_previous_heal",
            })
            await report(
                "rule", "completed",
                {"already_healed": True, "rule_name": fix["rule_name"], "mock": is_mock},
            )
            continue

        de_name_wanted = str(fix["data_element_name"])
        if de_name_wanted in created_des:
            de_id = created_des[de_name_wanted]
            de_name = de_name_wanted
            if not de_id:
                de_id = await _resolve_data_element_id_for_publish(
                    tags_client, property_id, de_name_wanted
                )
                created_des[de_name_wanted] = de_id
        else:
            await report("data_element", "running", {"scenario_id": sid, "name": de_name_wanted})
            created_new_de = False
            try:
                de = await tags_client.create_xdm_data_element(
                    property_id, de_name_wanted, fix["xdm_path"], fix.get("event_type", ""),
                    correlation_id=correlation_id, tenant=tenant,
                    web_interaction_type=fix.get("web_interaction_type", ""),
                    web_interaction_name=fix.get("web_interaction_name", ""),
                    schema_id=schema_id, schema_version=schema_version, sandbox_name=sandbox_name,
                    xdm_value=fix.get("xdm_value"),
                )
                created_new_de = True
            except Exception as exc:
                if not _is_name_taken(exc):
                    raise
                # An earlier (un-rolled-back) heal owns this DE — adopt by name, own nothing.
                de = {"data_element_id": "", "name": de_name_wanted}
            de_id = str((de or {}).get("data_element_id") or "")
            if not de_id:
                de_id = await _resolve_data_element_id_for_publish(
                    tags_client, property_id, de_name_wanted
                )
                if de_id:
                    logger.info(
                        "Resolved existing Launch data element '%s' (%s) for library publish.",
                        de_name_wanted,
                        de_id,
                    )
            if created_new_de and de_id:
                record_created(manifest, "data_elements", de_id, de_name_wanted, scenario_id=sid)
                _reactivate_manifest_entry(manifest, "data_elements", de_id)
            created_des[de_name_wanted] = de_id
            await report(
                "data_element", "completed",
                {
                    "data_element_id": de_id,
                    "adopted_existing": not created_new_de,
                    "mock": is_mock,
                },
            )
            # The rule's send-event action references the data element by NAME — Launch's %…%
            # token resolves names, not ids (live sample: %XDM Variable%). The id stays on the
            # manifest for rollback; the name rides into the rule payload.
            de_name = str((de or {}).get("name") or de_name_wanted or "")

        await report("rule", "running", {"scenario_id": sid, "name": fix["rule_name"]})
        try:
            rule = await tags_client.create_websdk_rule(
                property_id, fix["rule_name"], [de_name] if de_name else [],
                trigger=fix.get("trigger", "click"),
                element_selector=str(fix.get("element_selector") or ""),
                condition_source=str(fix.get("condition_source") or ""),
            )
        except Exception as exc:
            if not _is_name_taken(exc):
                raise
            # Phase 3: scoped rule names hash the element's selector, so a collision means
            # THIS element's switch already exists from a previous heal. Skip it (deploying a
            # duplicate would double-fire events; failing would kill the whole deploy).
            already_healed.append({"scenario_id": sid, "rule_name": fix["rule_name"]})
            await report(
                "rule", "completed",
                {"already_healed": True, "rule_name": fix["rule_name"], "mock": is_mock},
            )
            continue
        rule_id = str((rule or {}).get("rule_id") or "")
        record_created(manifest, "rules", rule_id, fix["rule_name"], scenario_id=sid)
        _reactivate_manifest_entry(manifest, "rules", rule_id)
        await report("rule", "completed", {"rule_id": rule_id, "mock": is_mock})

        applied.append({
            "scenario_id": sid,
            "fix_type": "add_rule",
            "data_element_id": de_id,
            "rule_id": rule_id,
            "event_component_id": (rule or {}).get("event_component_id"),
            "xdm_path": fix.get("xdm_path"),
            "event_type": fix.get("event_type"),
            "trigger": fix.get("trigger"),
            "element_selector": str(fix.get("element_selector") or ""),
            "control_label": str(fix.get("control_label") or ""),
        })

    publish: Dict[str, Any] = {}
    if applied:
        from core.platform.aep_websdk.publish import make_library_publish_progress

        # The publish is minutes of sequential Reactor work; surface its internal
        # phases as separate progress steps instead of one silent library_build row.
        advance_publish_substep, on_publish_phase = make_library_publish_progress(report)
        await advance_publish_substep("library_prepare")
        # The library must CARRY the created resources — a Reactor build ships only what is
        # attached (+ the published upstream baseline, which is empty on the test property).
        created_resource_ids = {
            "rules": [str(a.get("rule_id") or "") for a in applied if a.get("rule_id")],
            "data_elements": list(dict.fromkeys(
                [str(a.get("data_element_id") or "").strip()
                 for a in applied
                 if str(a.get("data_element_id") or "").strip()]
                + ([click_name_de_id] if click_name_de_id else [])
                + ([scroll_percent_de_id] if scroll_percent_de_id else [])
            )),
        }
        publish = await tags_client.build_and_publish(
            property_id, environment,
            environment_id=environment_id,
            resource_ids=created_resource_ids,
            library_name=f"AEP Auto-Heal {correlation_id}".strip(),
            on_phase=on_publish_phase,
        ) or {}
        # A client that emitted no phases still ends with every sub-step completed.
        await advance_publish_substep("library_build")
        # Rollback strips OUR rows from this library and republishes; on a JOINED library
        # (Phase 2: ownership "existing") everything else in it belongs to the customer and
        # survives. attached_revision_rows are the exact rows this publish created — UNION
        # them with the rows the merged manifest carried from previous deploys; replacing
        # would orphan the earlier heals' library rows on the next full rollback.
        manifest["library_id"] = (
            str(publish.get("library_id") or "") or str(manifest.get("library_id") or "")
        )
        manifest["library_ownership"] = (
            str(publish.get("library_ownership") or "")
            or str(manifest.get("library_ownership") or "")
        )
        merged_extension_ids = [str(x) for x in (manifest.get("library_extension_ids") or [])]
        for ext_id in publish.get("attached_extension_ids") or []:
            if str(ext_id) not in merged_extension_ids:
                merged_extension_ids.append(str(ext_id))
        manifest["library_extension_ids"] = merged_extension_ids
        merged_revision_rows: Dict[str, List[str]] = {
            k: [str(x) for x in v]
            for k, v in (manifest.get("library_revision_rows") or {}).items()
            if v
        }
        for resource_type, rows in (publish.get("attached_revision_rows") or {}).items():
            if not rows:
                continue
            bucket = merged_revision_rows.setdefault(str(resource_type), [])
            for row_id in rows:
                if str(row_id) not in bucket:
                    bucket.append(str(row_id))
        manifest["library_revision_rows"] = merged_revision_rows
        await report("library_build", "completed", dict(publish))

    return {
        "flow": "aep_websdk_heal",
        "mode": execution_mode,
        "execution_mode": execution_mode,
        "mock": is_mock,
        "property_id": property_id,
        "extension_id": extension_id,
        "datastream_id": datastream_id,
        "dataset_id": dataset_id,
        "datastream_binding": datastream_binding,
        "applied": applied,
        "already_healed": already_healed,
        "grouped_scenarios": list((heal_plan or {}).get("grouped_scenarios") or []),
        "skipped_scenarios": list((heal_plan or {}).get("skipped_scenarios") or []),
        "library_id": publish.get("library_id"),
        "build_id": publish.get("build_id"),
        "publish_status": publish.get("status"),
        "environment": environment,
        "environment_id": environment_id,
        "manifest": manifest,
    }


async def run_aep_heal_rollback(
    tags_client: Any,
    *,
    manifest: Dict[str, Any],
    property_id: str,
    environment: str = "staging",
    environment_id: str = "",
    scenario_ids: Optional[List[str]] = None,
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Undo an AEP Web SDK heal — delete the created rule(s) + data element(s), then republish.

    Mirrors ``services.adobe_rollback_service`` for the Web SDK path, but deletes through the
    live ``RealTagsClient``. Deleting a rule cascade-removes its
    trigger + send-event components. The republish reuses the deploy's library
    (``manifest["library_id"]``), removing only what this run rolls back.

    Phase 4: with ``scenario_ids`` this is a PER-ROW rollback — only those scenarios' rules
    are stripped (by origin) and deleted; the shared XDM data element survives until the last
    rule goes; per-item ``rolled_back`` flags land on the manifest and the manifest-level
    ``rolled_back`` flips only when nothing active remains.
    """
    is_mock = bool(getattr(tags_client, "is_mock", False))

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    # Normalize §13.5 flat lists back to nested buckets for in-place rolled_back flags.
    for field in ("created", "updated"):
        if isinstance(manifest.get(field), list):
            manifest[field] = as_nested_buckets(
                manifest, field=field, platform="aep_websdk"
            )

    # Phase 4 — per-row ("per-bulb") rollback. With scenario_ids given, roll back ONLY the
    # rules created for those scenarios; the shared XDM data element is deleted only when the
    # LAST remaining rule goes. NOTE: this selection is deliberately STRICT (item.scenario_id
    # must match) — the shared filter_manifest_for_rollback helper is permissive by Launch
    # semantics and would keep non-matching items.
    scenario_filter = {str(s).strip() for s in (scenario_ids or []) if str(s).strip()}
    created_rules_all: List[Dict[str, Any]] = list(manifest.get("created", {}).get("rules") or [])
    created_des_all: List[Dict[str, Any]] = list(manifest.get("created", {}).get("data_elements") or [])

    def _active(item: Dict[str, Any]) -> bool:
        return not item.get("rolled_back")

    if scenario_filter:
        rules_to_remove = [
            r for r in created_rules_all
            if _active(r) and str(r.get("scenario_id") or "").strip() in scenario_filter
        ]
        remove_rule_ids = {str(r.get("id") or "") for r in rules_to_remove}
        remaining_rules = [
            r for r in created_rules_all
            if _active(r) and str(r.get("id") or "") not in remove_rule_ids
        ]
        des_to_remove = [] if remaining_rules else [d for d in created_des_all if _active(d)]
        partial = bool(remaining_rules)
    else:
        rules_to_remove = [r for r in created_rules_all if _active(r)]
        des_to_remove = [d for d in created_des_all if _active(d)]
        remaining_rules = []
        partial = False

    resource_ids = await _resolve_rollback_resource_ids(
        tags_client, property_id, rules_to_remove, des_to_remove
    )
    created_total = len(resource_ids["rules"]) + len(resource_ids["data_elements"])
    updated_rule_ids = [
        str(item.get("id") or "").strip()
        for item in (manifest.get("updated", {}) or {}).get("rules", []) or []
        if str(item.get("id") or "").strip()
        and (
            not scenario_filter
            or str(item.get("scenario_id") or "").strip() in scenario_filter
        )
    ]

    # 1) Restore Tier-2 corrected rules FIRST so the library republish ships the pre-heal firing.
    restored: List[str] = []
    restore_errors: List[str] = []
    restore_results: List[Dict[str, Any]] = []
    if updated_rule_ids:
        await report("restore", "running")
        prior_by_id = {
            str(item.get("id") or "").strip(): item.get("prior_state")
            for item in (manifest.get("updated") or {}).get("rules") or []
            if isinstance(item, dict) and str(item.get("id") or "").strip()
        }
        for rid in updated_rule_ids:
            prior_state = prior_by_id.get(rid)
            try:
                result = await tags_client.restore_firing_rule(
                    property_id, rid, prior_state=prior_state
                )
                restore_results.append(dict(result or {}))
                restored.append(rid)
            except Exception as exc:  # noqa: BLE001 — collect and continue where possible
                restore_errors.append(f"{rid}: {exc}")
                logger.warning("AEP Tier-2 restore failed for rule %s: %s", rid, exc)
        await report(
            "restore",
            "completed" if not restore_errors else "failed",
            {"restored": restored, "errors": restore_errors, "results": restore_results},
        )

    # 2) Disable FIRST so healed rules stop firing even if the library strip is delayed.
    #    Mirrors Adobe Launch heal rollback (disable → publish → delete).
    disable: Dict[str, Any] = {}
    disable_error = ""
    if created_total:
        await report("disable", "running")
        try:
            disable = await tags_client.disable_resources_for_rollback(property_id, resource_ids)
            disable_errors = list((disable or {}).get("errors") or [])
            if disable_errors:
                disable_error = "; ".join(disable_errors)
                await report("disable", "failed", {"errors": disable_errors})
            else:
                await report("disable", "completed", dict(disable or {}))
        except Exception as exc:  # noqa: BLE001 — best-effort; strip/delete still run
            disable_error = str(exc)
            logger.warning("AEP rollback disable failed (continuing to republish): %s", exc)
            await report("disable", "failed", {"error": disable_error})

    # 3) Republish: strip created resources and attach restored Tier-2 rules so Adobe serves
    #    the pre-correction firing again.
    publish: Dict[str, Any] = {}
    publish_error = ""
    if created_total or restored:
        # Phase 2 manifests record the exact relationship rows the deploy added — strip ONLY
        # those (mandatory on a joined library: the occupant's own rows must survive).
        # Pre-Phase-2 manifests have no rows recorded → legacy strip-everything, which is
        # only safe because those deploys always created their own private library.
        revision_rows: Dict[str, List[str]] = {
            k: [str(x) for x in v]
            for k, v in (manifest.get("library_revision_rows") or {}).items()
            if v and k != "extensions"
        }
        remove_ids: Dict[str, List[str]] = {k: list(v) for k, v in resource_ids.items()}
        # Extension rows are shared Launch infrastructure — never strip them on rollback.
        # Stripping our extension rows leaves the library without the upgraded alloy/core
        # revision Reactor requires to build ("This Library must include the newly upgraded
        # extension(s) …").
        await report("library_build", "running")
        try:
            publish_common: Dict[str, Any] = {
                "environment_id": environment_id,
                "library_id": str(manifest.get("library_id") or ""),
                "library_name": "AEP Auto-Heal Rollback",
            }
            if restored:
                publish_common["resource_ids"] = {"rules": list(restored)}
            if partial:
                publish = await tags_client.build_and_publish(
                    property_id,
                    environment,
                    **publish_common,
                    remove_rows_by_origin={
                        "rules": list(resource_ids["rules"]),
                        "data_elements": list(resource_ids["data_elements"]),
                    },
                ) or {}
            elif revision_rows:
                publish = await tags_client.build_and_publish(
                    property_id,
                    environment,
                    **publish_common,
                    remove_revision_rows=revision_rows,
                ) or {}
            elif created_total:
                publish = await tags_client.build_and_publish(
                    property_id,
                    environment,
                    **publish_common,
                    remove_resource_ids=remove_ids,
                ) or {}
            else:
                publish = await tags_client.build_and_publish(
                    property_id,
                    environment,
                    **publish_common,
                ) or {}
            await report("library_build", "completed", dict(publish))
        except Exception as exc:  # noqa: BLE001 — never let a republish failure skip the deletes
            publish_error = str(exc)
            logger.warning("AEP rollback republish failed (continuing to delete): %s", exc)
            await report("library_build", "failed", {"error": publish_error})

    # 4) Now the created resources can be deleted (delete_resources collects errors, never raises).
    await report("delete", "running")
    delete_result = await tags_client.delete_resources(property_id, resource_ids)
    await report("delete", "completed", dict(delete_result))

    # 5) Book-keeping: flag rolled-back entities; manifest is fully rolled back when nothing
    #    active remains in created OR updated buckets.
    for item in rules_to_remove + des_to_remove:
        item["rolled_back"] = True
    restored_set = set(restored)
    for item in (manifest.get("updated") or {}).get("rules") or []:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id") or "").strip()
        if rid and rid in restored_set:
            item["rolled_back"] = True

    def _updated_active(item: Dict[str, Any]) -> bool:
        return not item.get("rolled_back")

    manifest["rolled_back"] = all(
        not _active(item) for item in created_rules_all + created_des_all
    ) and all(
        not _updated_active(item)
        for item in (manifest.get("updated") or {}).get("rules") or []
        if isinstance(item, dict)
    )

    errors = list(delete_result.get("errors") or []) + restore_errors
    warnings: List[str] = []
    if disable_error:
        # Disable is belt-and-braces (stop the rule firing while the strip is
        # in flight). When the strip + delete below succeeded the healed rule
        # is gone from the property regardless — a disable hiccup must surface
        # as a warning, never fail an otherwise-complete rollback.
        warnings.append(f"disable: {disable_error}")
    if publish_error:
        errors.append(f"republish: {publish_error}")

    return {
        "flow": "aep_websdk_heal_rollback",
        "mock": is_mock,
        "property_id": property_id,
        "deleted": delete_result.get("deleted"),
        "disabled": (disable or {}).get("disabled"),
        "restored": restored,
        "restore_results": restore_results,
        "errors": errors,
        "warnings": warnings,
        "publish_status": publish.get("status"),
        "environment": environment,
        "partial": partial,
        "scenario_ids": sorted(scenario_filter),
        "remaining_active_rules": len(remaining_rules),
        "rolled_back": bool(manifest["rolled_back"]),
        "manifest": finalize_manifest_for_storage(
            manifest,
            platform="aep_websdk",
            status="rolled_back" if manifest.get("rolled_back") else "verified",
        ),
    }


def record_aep_project_history(
    config: Any,
    *,
    action: str,
    status: str,
    implementation_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    row_keys: Optional[list] = None,
    scenario_ids: Optional[list] = None,
    execution_details: Optional[dict] = None,
) -> None:
    """Dual-write AEP heal/rollback into project-scoped history. Never raises."""
    try:
        from core.heal.project_history import record_from_config

        record_from_config(
            config,
            platform="aep_websdk",
            action=action,
            status=status,
            implementation_id=implementation_id,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            row_keys=row_keys,
            scenario_ids=scenario_ids,
            execution_details=execution_details,
        )
    except Exception:
        logger.warning("AEP heal history dual-write skipped", exc_info=True)
