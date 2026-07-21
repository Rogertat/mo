"""Close one recipe-covered interaction group: audit → deploy → audit → rollback → silence.

Phase-4 closure runs (docs/AEP-Interaction-Detection-Progress.md, "What closes it"). For ONE
recipe group this script executes the full user-approved cycle against the local bench:

1. PRE  — real scoped audit via the product API; rows must show the missing/absent state.
2. DEPLOY — the group's AEP heal recipe on the connected property (config 61 / project 396).
3. POST — the same scoped audit; records which sub-interactions flip to PASS.
4. ROLLBACK — full rollback of the deploy; asserts 0 active rules remain.
5. SILENCE — waits until the CDN library no longer contains the deployed rule ids, then
   captures a page load + scroll on the bench and asserts no interaction XDM fires.

The hard gate the user set: a group's rollback + silence proof MUST complete before the next
group's deploy starts — run this script once per group, sequentially.

Artifacts land in logs/aep-interaction-tests/<date>/recipe-closure/<recipe>/ (pre-audit.json,
deploy.json, post-audit.json, rollback.json, silence.json, summary.json).

Usage (from backend/, venv python; backend on :8000 and the bench on :8443 must be running):
    python scripts/close_recipe_group.py --group aep_hover_tracking
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(str(BACKEND_DIR / ".env"))

RUN_DATE = datetime.now().strftime("%Y-%m-%d")
OUT_ROOT = BACKEND_DIR.parent / "logs" / "aep-interaction-tests" / RUN_DATE / "recipe-closure"
API = "http://localhost:8000"
BENCH = "https://localhost:8443/interactions.html"
CDN_LIB = "https://assets.adobedtm.com/de3a66fdc88b/c0862ab55be9/launch-db1a1049e36a-development.min.js"
CONFIG_ID = 61
PROJECT_ID = 396

# recipe id -> the audit-wizard interaction_filter_keys it is expected to exercise
GROUPS: Dict[str, List[str]] = {
    "aep_hover_tracking": ["hover", "hover_animation", "hover_tooltip", "hover_dropdown", "hover_zoom"],
    "aep_scroll_depth": ["horizontal_scroll", "infinite_scroll", "sticky_scroll",
                         "scroll_reveal_animation", "parallax_scroll"],
    "aep_button_click_tracking": ["click_to_top", "text_link", "logo_home", "popup", "hero_banner"],
    "aep_dropdown_tracking": ["dropdown"],
    "aep_location_tracking": ["location"],
    "aep_internal_search_classified": ["search"],
    "aep_form_submit_classified": ["form"],
    # --- WBS 9.x recipe proofs (deploy the NEW recipe, prove its audit key flips) ---
    # Provable against the CURRENT contracts (linkClicks-shaped):
    "aep_login_tracking": ["login"],
    "aep_signup_tracking": ["signup"],
    "aep_forgot_password_tracking": ["forgot_password"],
    "aep_social_login_tracking": ["social_login"],
    "aep_filter_tracking": ["filters"],
    "aep_sort_selection_tracking": ["sort_selection"],
    "aep_modal_tracking": ["modal_interaction", "confirmation_dialogs"],
    "aep_carousel_tracking": ["carousel_slider"],
    "aep_video_play_tracking": ["video_play_pause"],
    "aep_tab_tracking": ["tabs"],
    "aep_multi_select_tracking": ["multi_select_dropdown"],
    "aep_side_drawer_tracking": ["side_drawer"],
    "aep_hamburger_menu_tracking": ["hamburger_menu"],
    # Provable only AFTER db/migration/reshape_aep_blueprint_contracts.py (their current DB
    # contracts assert eventTypes no rule produces):
    "aep_checkbox_tracking": ["checkbox_selection"],
    "aep_radio_tracking": ["radio_button_selection"],
    "aep_file_upload_tracking": ["file_upload"],
    "aep_overlay_impression_tracking": ["fullscreen_overlay"],
    "aep_error_message_tracking": ["error_messages"],
    "aep_success_message_tracking": ["success_messages"],
    # --- Backlog 13 (2026-07-13) — the last recipe-less detection keys.
    "aep_text_input_tracking": ["text_input"],
    "aep_date_picker_tracking": ["date_picker"],
    "aep_otp_input_tracking": ["otp_input"],
    "aep_alert_popup_tracking": ["alert_popup"],
    "aep_popup_tracking": ["popup"],
    "aep_tooltip_tracking": ["tooltip"],
    "aep_image_zoom_tracking": ["image_zoom"],
    "aep_lightbox_tracking": ["lightbox_interaction"],
    "aep_gallery_tracking": ["gallery_interaction"],
    "aep_toast_tracking": ["toast_notifications"],
    "aep_password_toggle_tracking": ["password_toggle"],
    "aep_otp_verification_tracking": ["otp_verification"],
    "aep_loading_indicator_tracking": ["loading_indicators"],
    "aep_progress_bar_tracking": ["progress_bars"],
}

# Batched proofs (user-approved 2026-07-12): compatible recipes deploy in ONE implementation —
# one library build, one manifest, one rollback. Guard rails (non-negotiable, see --batch):
# a key is only PROVEN when its beacon is attributed to its exact control AND matches the
# contract eventType strictly; anything ambiguous or failed gets a SOLO re-run before being
# marked. Recipes inside a batch have pairwise-disjoint trigger selectors, so cross-fire can
# only come from window bleed — which the attribution verdict catches.
BATCHES: Dict[str, List[str]] = {
    "auth": ["aep_login_tracking", "aep_signup_tracking",
             "aep_forgot_password_tracking", "aep_social_login_tracking"],
    "selection": ["aep_filter_tracking", "aep_sort_selection_tracking",
                  "aep_tab_tracking", "aep_multi_select_tracking"],
    "overlay_nav": ["aep_modal_tracking", "aep_side_drawer_tracking",
                    "aep_hamburger_menu_tracking"],
    "media": ["aep_carousel_tracking", "aep_video_play_tracking"],
    # post-migration families
    "input": ["aep_checkbox_tracking", "aep_radio_tracking", "aep_file_upload_tracking"],
    "impressions": ["aep_overlay_impression_tracking", "aep_error_message_tracking",
                    "aep_success_message_tracking"],
    # Backlog 13 (2026-07-13) — pairwise-disjoint selectors asserted by
    # tests/test_aep_recipe_families_7x.py::test_batch_selectors_are_pairwise_disjoint.
    "input_fields": ["aep_text_input_tracking", "aep_date_picker_tracking",
                     "aep_otp_input_tracking"],
    "overlay_auth_tail": ["aep_alert_popup_tracking", "aep_tooltip_tracking",
                          "aep_password_toggle_tracking", "aep_otp_verification_tracking"],
    "media_tail": ["aep_image_zoom_tracking", "aep_lightbox_tracking",
                   "aep_gallery_tracking"],
    "feedback_tail": ["aep_toast_tracking", "aep_loading_indicator_tracking",
                      "aep_progress_bar_tracking"],
}


def _labels() -> Dict[str, str]:
    registry = json.loads(
        (BACKEND_DIR / "core" / "constants" / "audit_interaction_registry.json").read_text(
            encoding="utf-8"
        )
    )
    return {f["key"]: f["label"] for f in registry["filter_keys"]}


def _token() -> str:
    from middleware.jwt_auth import create_access_token

    return create_access_token(sub="1")  # tkadmin — the active admin in the dev DB


def _headers(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _read_config_column(column_name: str, attempts: int = 5) -> Any:
    """Read ONE column of config 61 with retries.

    ``session.get()`` loads the whole row, and this table has several huge JSON blob columns
    (implementation_results, completion_details, script_data). Fetching them all at once trips
    the team MySQL's packet/timeout limit and drops the connection (2013). Selecting a single
    column keeps the payload small and the read reliable.
    """
    from sqlalchemy import text

    from database import DatabaseSessionManager

    last: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            with DatabaseSessionManager() as s:
                row = s.exec(
                    text(f"SELECT {column_name} FROM autotag_configure WHERE id = :cid")
                    .bindparams(cid=CONFIG_ID)
                ).first()
                return row[0] if row else None
        except Exception as exc:  # OperationalError 2013 et al.
            last = exc
            print(f"  config read retry {attempt + 1}/{attempts}: {str(exc)[:70]}", flush=True)
            time.sleep(5)
    raise RuntimeError(f"config read failed after {attempts} attempts: {last}")


def _seed_credentials(client: httpx.Client, token: str) -> None:
    """Session credential gate (D4): seed from the config's stored schema, values never printed."""
    schema = _read_config_column("auto_tag_schema_details")
    schema = json.loads(schema) if isinstance(schema, str) else (schema or {})
    creds = {k: schema.get(k) for k in ("client_id", "client_secret", "organization_id",
                                        "company_id", "property_id", "x_sandbox_name",
                                        "datastream_id") if schema.get(k)}
    r = client.post(f"{API}/api/autotag/deploy-credentials/session", headers=_headers(token),
                    json=creds, timeout=30)
    r.raise_for_status()


def _run_scoped_audit(client: httpx.Client, token: str, scope: List[str], tag: str,
                      out_dir: Path) -> Dict[str, Any]:
    """Run the REAL scoped audit and return the rows the audit-results UI would render.

    The audit ENGINE is driven in-process rather than through ``POST /analytics-presence-audit/run``.
    Two reasons, both deliberate:

    * The team MySQL has ``wait_timeout = 60`` while an audit holds its request-scoped session for
      the whole Playwright run, so the API path dies with "2013 Lost connection" before it can
      persist (an infra constraint, not an audit bug — see the progress doc).
    * This run is a verification, and the user's standing instruction for this batch is that the
      database stays untouched — running the engine directly persists nothing.

    The rows produced here are the SAME ``scenario_results`` the endpoint returns and the
    audit-results table renders: same engine, same scope runner, same discovery mode.
    """
    from core.audit.interaction_scope import InteractionScopeRunner
    from core.audit.engines.aep import AepWebSdkAuditEngine
    from core.audit.logger import AuditLogger
    from core.constants.discovery import DEFAULT_DISCOVERY_MODE

    print(f"  [{tag}] scoped audit starting (scope={scope})", flush=True)

    async def _audit() -> List[Dict[str, Any]]:
        from playwright.async_api import async_playwright

        from core.browser.audit_browser import new_audit_browser_context

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False)
            context = await new_audit_browser_context(browser)
            engine = AepWebSdkAuditEngine(None, browser, context)
            engine.interaction_scope_runner = InteractionScopeRunner(list(scope))
            engine.discovery_mode = DEFAULT_DISCOVERY_MODE
            logger_ = AuditLogger(f"closure-{tag}")
            try:
                data = await engine.run_comprehensive_audit(
                    BENCH, logger_, audit_session_id=f"closure-{tag}", base_url=BENCH
                )
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
        return list(data.get("scenario_results") or [])

    rows = asyncio.run(_audit())
    status = "COMPLETED"
    session_id = f"in-process:{tag}"
    print(f"  [{tag}] audit finished: {status} ({len(rows)} rows)", flush=True)

    labels = _labels()
    in_scope = [r_ for r_ in rows if str(r_.get("interaction_filter_key")) in scope]
    view = {}
    for row in in_scope:
        key = str(row.get("interaction_filter_key"))
        view.setdefault(key, []).append({
            "ui_label": labels.get(key, key),
            "scenario_title": row.get("scenario_title"),
            "status": row.get("status"),
            "details": str(row.get("details"))[:300],
        })
    result = {
        "audit_session_id": session_id,
        "overall_status": status,
        "scope": scope,
        "rows_in_scope": view,
        "all_rows_count": len(rows),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / f"{tag}-audit.json").write_text(
        json.dumps({**result, "raw_rows_in_scope": in_scope}, indent=1, ensure_ascii=False,
                   default=str), encoding="utf-8")
    for key, rows_ in view.items():
        for row in rows_:
            print(f"    {row['ui_label']:26s} {row['status']:5s} {str(row['scenario_title'])[:44]}",
                  flush=True)
    return result


def _deploy(client: httpx.Client, token: str, recipes: List[str], out_dir: Path) -> str:
    """Trigger ONE implementation for one or more recipes (one build, one manifest)."""
    # Guard (live bite 2026-07-12): a bare string here becomes list("aep_…") = a list of
    # CHARACTERS, and the backend "completes" a zero-fix deploy without deploying anything.
    assert not isinstance(recipes, str), "recipes must be a list, not a string"
    unknown = [r for r in recipes if r not in GROUPS]
    assert not unknown, f"unknown recipe id(s): {unknown}"
    body = {
        "config_id": CONFIG_ID,
        "project_id": PROJECT_ID,
        "issue_types": [],
        "categories": [],
        "scenario_ids": list(recipes),
        "row_keys": [],
        "heal_rows": [],
        "publish_environment": "development",
        "original_audit_id": None,
    }
    # Phase 4 preview-then-apply (heal-preview live proof): preview first, deploy with the
    # fingerprint, then assert the applied plan IS the previewed plan — every closure cycle
    # re-proves the no-drift guarantee live.
    pr = client.post(f"{API}/api/autotag/aep/heal-preview", headers=_headers(token),
                     json=body, timeout=120)
    pr.raise_for_status()
    preview = pr.json()
    (out_dir / "preview.json").write_text(
        json.dumps(preview, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    fingerprint = str(preview.get("preview_fingerprint") or "")
    assert fingerprint, "heal preview returned no fingerprint"
    previewed_rules = [
        str(item.get("name")) for item in preview.get("rules") or []
        if item.get("action") == "create"
    ]
    print(f"  preview: {preview.get('headline')}", flush=True)
    if preview.get("nothing_to_do"):
        raise RuntimeError("preview says nothing_to_do — refusing a zero-fix deploy")

    r = client.post(f"{API}/api/autotag/aep/trigger-implementation", headers=_headers(token),
                    json={**body, "preview_fingerprint": fingerprint}, timeout=120)
    r.raise_for_status()
    impl = r.json()["implementation_id"]
    print(f"  deploy started: {impl} (preview fingerprint {fingerprint[:12]}…)", flush=True)
    _wait_deploy(impl, out_dir)
    _assert_previewed_plan_applied(fingerprint, previewed_rules, out_dir)
    return impl


def _assert_previewed_plan_applied(fingerprint: str, previewed_rules: List[str],
                                   out_dir: Path) -> None:
    """The deploy's persisted plan must BE the previewed one (fingerprint + rule names)."""
    completion = _read_config_column("completion_details", attempts=3)
    completion = json.loads(completion) if isinstance(completion, str) else (completion or {})
    heal_plan = completion.get("heal_plan") or {}
    applied_fp = str(heal_plan.get("preview_fingerprint") or "")
    if applied_fp != fingerprint:
        raise RuntimeError(
            f"plan drift: applied fingerprint {applied_fp[:12]}… != previewed {fingerprint[:12]}…"
        )
    manifest = completion.get("aep_heal_manifest") or {}
    # Canonical §13.5 storage keeps ``created`` as a flat list — read via the
    # normalizer so this proof survives both storage shapes.
    from core.heal.manifest import as_nested_buckets

    active_rules = {
        str(r.get("name"))
        for r in as_nested_buckets(manifest, field="created", platform="aep_websdk").get("rules") or []
        if isinstance(r, dict) and not r.get("rolled_back")
    }
    missing = [name for name in previewed_rules if name not in active_rules]
    if missing:
        raise RuntimeError(f"previewed rules missing from the deployed manifest: {missing}")
    (out_dir / "preview-applied-proof.json").write_text(
        json.dumps({
            "preview_fingerprint": fingerprint,
            "applied_fingerprint": applied_fp,
            "previewed_created_rules": previewed_rules,
            "manifest_active_rules": sorted(active_rules),
            "verified_at": datetime.now().isoformat(timespec="seconds"),
        }, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"  preview==applied VERIFIED: fingerprint match + {len(previewed_rules)} "
          "previewed rule(s) present in the manifest", flush=True)


def _wait_deploy(impl: str, out_dir: Path) -> None:
    """Poll implementation_results until THIS implementation completes.

    The column keeps the PREVIOUS run's payload until the backend's background task writes its
    first update, so a poll that trusts ``status`` alone can read a stale "completed" from an
    earlier deploy (live bite 2026-07-12: a 19:22 UI heal's completed row made a fresh deploy
    look done in 5s). Results are ignored until ``implementation_id`` matches."""
    deadline = time.time() + 600
    status = ""
    steps: List[Dict[str, Any]] = []
    while time.time() < deadline:
        try:
            results = _read_config_column("implementation_results", attempts=3)
            results = json.loads(results) if isinstance(results, str) else (results or {})
        except Exception as exc:
            print(f"  deploy poll retry: {str(exc)[:60]}", flush=True)
            time.sleep(8)
            continue
        if str(results.get("implementation_id") or "") != impl:
            print("  waiting for the deploy task to claim implementation_results "
                  f"(still {results.get('implementation_id')})", flush=True)
            time.sleep(3)
            continue
        status = str(results.get("status") or "")
        steps = results.get("steps") or []
        if status in ("completed", "failed", "error"):
            break
        time.sleep(12)
    done = sum(1 for st in steps if st.get("status") in ("completed", "success"))
    print(f"  deploy {status}: {done}/{len(steps)} steps", flush=True)
    (out_dir / "deploy.json").write_text(
        json.dumps({"implementation_id": impl, "status": status, "steps": steps}, indent=1,
                   default=str), encoding="utf-8")
    if status != "completed":
        raise RuntimeError(f"deploy did not complete: {status}")


def _wait_cdn_has_rules(recipes: List[str], out_dir: Path) -> None:
    """Block until the CDN development library serves EVERY deployed recipe's rule.

    The library build succeeding does NOT mean the CDN edge serves it yet — the first dropdown
    cycle (2026-07-12) ran its POST audit against the still-cached empty library and recorded
    4 false FAILs. Per recipe, ready = the library text contains its rule NAME (grouped deploys
    use the recipe's rule_name); deploy.json ids serve as a fallback marker set."""
    deploy = json.loads((out_dir / "deploy.json").read_text(encoding="utf-8"))
    fallback = set()
    for st in deploy.get("steps") or []:
        details = st.get("details") or {}
        if st.get("id") == "rule" and details.get("rule_id"):
            fallback.add(str(details["rule_id"]))
        if st.get("id") == "library_build":
            for rid in (details.get("attached_revision_rows") or {}).get("rules") or []:
                fallback.add(str(rid))
    from core.heal.aep.plan import AEP_HEAL_RECIPES

    wanted = {r: str(AEP_HEAL_RECIPES.get(r, {}).get("rule_name") or "") for r in recipes}
    deadline = time.time() + 300
    while time.time() < deadline:
        try:
            lib = httpx.get(f"{CDN_LIB}?cb={int(time.time())}", timeout=30, verify=False).text
        except Exception:
            lib = None
        if lib:
            missing = [r for r, name in wanted.items() if name and name not in lib]
            if not missing and (any(wanted.values()) or any(m in lib for m in fallback)):
                print("  CDN library now serves every deployed rule", flush=True)
                time.sleep(5)
                return
            if missing:
                print(f"  CDN not ready yet (missing {len(missing)} rule(s))", flush=True)
        time.sleep(10)
    raise RuntimeError("CDN library never picked up every deployed rule within 5 minutes")


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip().lower()


def _relates(a: str, b: str) -> bool:
    a, b = _norm_text(a), _norm_text(b)
    return bool(a) and bool(b) and (a in b or b in a)


def _batch_key_verdicts(recipes: List[str], scope: List[str], out_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Per-key strict verdict for a batched deploy (guard 1 of the batch protocol).

    A key is PROVEN only when at least one of its PASS rows carries a beacon that (a) matches
    the key's recipe eventType EXACTLY and (b) is attributed to the row's own control — via
    webInteraction.name relating to the control's label/text, or, for recipes with a static
    name, that name plus an eventType UNIQUE within the batch (the event itself identifies the
    recipe; the probe's per-element capture window scopes the element). Anything else —
    FAIL rows only, PASS with no readable beacon, PASS with an unrelated name — is NOT proven
    and must be solo re-run (guard 2)."""
    from core.heal.aep.plan import AEP_HEAL_RECIPES
    from util.aep_xdm_utils import parse_aep_post_data

    key_recipe = {k: r for r in recipes for k in GROUPS[r]}
    event_counts: Dict[str, int] = {}
    for r in recipes:
        ev = _norm_text(AEP_HEAL_RECIPES[r].get("event_type"))
        event_counts[ev] = event_counts.get(ev, 0) + 1

    raw = json.loads((out_dir / "post-audit.json").read_text(encoding="utf-8"))
    rows_by_key: Dict[str, List[Dict[str, Any]]] = {}
    for row in raw.get("raw_rows_in_scope") or []:
        rows_by_key.setdefault(str(row.get("interaction_filter_key")), []).append(row)

    verdicts: Dict[str, Dict[str, Any]] = {}
    for key in scope:
        recipe = key_recipe[key]
        rec = AEP_HEAL_RECIPES[recipe]
        expected_event = _norm_text(rec.get("event_type"))
        raw_name = str(rec.get("web_interaction_name") or "")
        static_name = raw_name if raw_name and "%" not in raw_name else ""
        event_unique = event_counts.get(expected_event, 0) == 1
        rows = rows_by_key.get(key) or []
        pass_rows = [r_ for r_ in rows if str(r_.get("status")) == "PASS"]
        bases: List[str] = []
        reasons: List[str] = []
        for row in pass_rows:
            meta = row.get("element_metadata") or {}
            identities = [meta.get("control_label"), meta.get("aria_label"), meta.get("text"),
                          row.get("scenario_title")]
            pushes: List[dict] = []
            for beacon in (row.get("observed_contract") or {}).get("beacons") or []:
                pushes.extend(parse_aep_post_data(beacon.get("post_data") or ""))
            matching = [p for p in pushes if _norm_text(p.get("event")) == expected_event]
            if not matching:
                reasons.append("PASS row without a contract-event beacon in evidence")
                continue
            names = []
            for push in matching:
                web = push.get("web") if isinstance(push.get("web"), dict) else {}
                wi = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else {}
                if str(wi.get("name") or "").strip():
                    names.append(str(wi["name"]).strip())
            if names and any(_relates(n, i) for n in names for i in identities if i):
                bases.append("control-name")
            elif static_name and names and any(_relates(n, static_name) for n in names) and event_unique:
                bases.append("static-name+unique-event")
            elif not names and event_unique:
                bases.append("unique-event+window")
            else:
                reasons.append(
                    f"PASS row with unattributable name(s) {sorted(set(names))[:3]}"
                )
        if bases:
            verdict = "proven"
        elif pass_rows:
            verdict = "ambiguous"
        elif rows:
            verdict = "failed"
        else:
            verdict = "no-rows"
        verdicts[key] = {
            "recipe": recipe,
            "verdict": verdict,
            "needs_solo": verdict in ("ambiguous", "failed"),
            "attribution_basis": sorted(set(bases)),
            "reasons": reasons[:4],
        }
    return verdicts


def _rollback(client: httpx.Client, token: str, impl: str, out_dir: Path) -> Dict[str, Any]:
    r = client.post(f"{API}/api/autotag/aep/rollback", headers=_headers(token),
                    json={"implementation_id": impl, "config_id": CONFIG_ID,
                          "project_id": PROJECT_ID}, timeout=420)
    r.raise_for_status()
    result = r.json()
    (out_dir / "rollback.json").write_text(json.dumps(result, indent=1, default=str),
                                           encoding="utf-8")
    ok = (result.get("aep_rollback_status") == "completed"
          and not result.get("partial")
          and int(result.get("remaining_active_rules") or 0) == 0)
    print(f"  rollback: {result.get('aep_rollback_status')} deleted_rules="
          f"{len((result.get('deleted') or {}).get('rules') or [])} "
          f"remaining={result.get('remaining_active_rules')}", flush=True)
    if not ok:
        raise RuntimeError(f"rollback not clean: {json.dumps(result)[:300]}")
    return result


def _prove_silence(rollback_result: Dict[str, Any], out_dir: Path) -> None:
    """CDN must drop the deployed rule ids, then the bench must be beacon-silent again."""
    deleted_rules = (rollback_result.get("deleted") or {}).get("rules") or []
    deadline = time.time() + 300
    clean = False
    while time.time() < deadline:
        try:
            lib = httpx.get(f"{CDN_LIB}?cb={int(time.time())}", timeout=30, verify=False).text
        except Exception:
            lib = None
        if lib is not None and not any(rule_id in lib for rule_id in deleted_rules):
            clean = True
            break
        time.sleep(15)
    if not clean:
        raise RuntimeError("CDN library still contains rolled-back rule ids after 5 minutes")
    print("  CDN clean of rolled-back rule ids", flush=True)

    async def _capture() -> Dict[str, Any]:
        from playwright.async_api import async_playwright

        from core.browser.audit_browser import new_audit_browser_context
        from util.aep_xdm_utils import is_aep_tracking_url, parse_aep_post_data, push_is_xdm_interaction

        hits: List[str] = []
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False)
            context = await new_audit_browser_context(browser)
            page = await context.new_page()

            def on_req(req) -> None:
                if is_aep_tracking_url(req.url):
                    for push in parse_aep_post_data(req.post_data or ""):
                        hits.append(str(push.get("event")))

            page.on("request", on_req)
            await page.goto(BENCH, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(5000)
            for pct in (30, 70, 100):
                await page.evaluate(
                    "p => window.scrollTo(0, document.body.scrollHeight * p / 100)", pct)
                await page.wait_for_timeout(1500)
            await browser.close()
        interactions = [h for h in hits if push_is_xdm_interaction({"event": h})]
        return {"all_events": hits, "interaction_events": interactions}

    capture = asyncio.run(_capture())
    (out_dir / "silence.json").write_text(json.dumps(capture, indent=1), encoding="utf-8")
    if capture["interaction_events"] or capture["all_events"]:
        raise RuntimeError(f"bench NOT silent after rollback: {capture['all_events'][:5]}")
    print("  bench silent after rollback (0 Edge events on load + scroll)", flush=True)


def main() -> None:
    if sys.stdout and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--group", choices=sorted(GROUPS))
    mode.add_argument(
        "--batch",
        choices=sorted(BATCHES),
        help="deploy a whole compatible family in ONE implementation (one build, one manifest, "
             "one rollback) with the strict per-key attribution verdict; failed/ambiguous keys "
             "are queued for solo re-runs",
    )
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="run only the PRE scoped audit (absence-state proof); no deploy, no rollback",
    )
    parser.add_argument(
        "--resume-impl",
        default=None,
        metavar="IMPL_ID",
        help="finish a cycle whose deploy is already in flight: reuse the saved pre-audit.json, "
             "wait for IMPL_ID to complete, then POST audit + rollback + silence",
    )
    args = parser.parse_args()

    if args.batch:
        recipes = list(BATCHES[args.batch])
        recipe = args.batch  # naming for artifacts
        scope = [k for r in recipes for k in GROUPS[r]]
        out_dir = OUT_ROOT / f"batch-{args.batch}"
    else:
        recipe = args.group
        recipes = [recipe]
        scope = GROUPS[recipe]
        out_dir = OUT_ROOT / recipe
    out_dir.mkdir(parents=True, exist_ok=True)
    token = _token()
    labels = _labels()

    with httpx.Client() as client:
        if not args.audit_only:
            _seed_credentials(client, token)
        if args.resume_impl:
            pre_path = out_dir / "pre-audit.json"
            if not pre_path.exists():
                raise SystemExit(f"--resume-impl needs a saved PRE audit at {pre_path}")
            pre = json.loads(pre_path.read_text(encoding="utf-8"))
            impl = args.resume_impl
            print(f"== {recipe}: RESUME — waiting on in-flight deploy {impl} ==", flush=True)
            _wait_deploy(impl, out_dir)
        else:
            print(f"== {recipe}: PRE audit (expect missing/absent) ==", flush=True)
            pre = _run_scoped_audit(client, token, scope, "pre", out_dir)
        if args.audit_only:
            summary = {
                "recipe": recipe,
                "mode": "audit-only (absence-state proof; deploy blocked on the team MySQL)",
                "rows": {k: pre["rows_in_scope"].get(k, []) for k in scope},
                "completed_at": datetime.now().isoformat(timespec="seconds"),
            }
            (out_dir / "absence-proof.json").write_text(
                json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"  absence-state proof saved -> {out_dir / 'absence-proof.json'}", flush=True)
            return
        if not args.resume_impl:
            print(f"== {recipe}: DEPLOY ({len(recipes)} recipe(s), one implementation) ==",
                  flush=True)
            impl = _deploy(client, token, recipes, out_dir)
        print(f"== {recipe}: CDN readiness ==", flush=True)
        _wait_cdn_has_rules(recipes, out_dir)
        print(f"== {recipe}: POST audit (expect flips) ==", flush=True)
        post = _run_scoped_audit(client, token, scope, "post", out_dir)
        print(f"== {recipe}: ROLLBACK ==", flush=True)
        rollback = _rollback(client, token, impl, out_dir)
        print(f"== {recipe}: SILENCE PROOF ==", flush=True)
        _prove_silence(rollback, out_dir)

    flips = []
    for key in scope:
        pre_status = sorted({r["status"] for r in pre["rows_in_scope"].get(key, [])}) or ["NO ROW"]
        post_status = sorted({r["status"] for r in post["rows_in_scope"].get(key, [])}) or ["NO ROW"]
        flipped = "PASS" in post_status and "PASS" not in pre_status
        flips.append({"key": key, "ui_label": labels.get(key, key), "pre": pre_status,
                      "post": post_status, "flipped_to_pass": flipped})
    summary = {
        "recipe": recipe,
        "recipes_deployed": recipes,
        "implementation_id": impl,
        "flips": flips,
        "rollback_clean": True,
        "silence_proven": True,
        "completed_at": datetime.now().isoformat(timespec="seconds"),
    }
    if args.batch:
        verdicts = _batch_key_verdicts(recipes, scope, out_dir)
        summary["key_verdicts"] = verdicts
        solo_queue = sorted(
            {verdicts[k]["recipe"] for k in scope if verdicts[k]["needs_solo"]}
        )
        summary["solo_rerun_queue"] = solo_queue
        # Clean-but-suspicious guard: a batch where EVERY key flips and proves on the first
        # try earns a solo spot-check of one key before anything is marked closed.
        all_clean = all(
            verdicts[k]["verdict"] == "proven" for k in scope
        ) and all(f["flipped_to_pass"] for f in flips)
        summary["clean_sweep_spot_check"] = (
            verdicts[sorted(scope)[0]]["recipe"] if all_clean else None
        )
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False),
                                          encoding="utf-8")
    print("\nSUMMARY:", flush=True)
    for flip in flips:
        print(f"  {flip['ui_label']:26s} {'/'.join(flip['pre']):18s} -> "
              f"{'/'.join(flip['post']):18s} {'FLIPPED' if flip['flipped_to_pass'] else ''}",
              flush=True)
    if args.batch:
        for key in scope:
            v = summary["key_verdicts"][key]
            print(f"  VERDICT {labels.get(key, key):24s} {v['verdict']:10s} "
                  f"basis={','.join(v['attribution_basis']) or '-'} "
                  f"{'SOLO-RERUN' if v['needs_solo'] else ''}", flush=True)
        if summary["solo_rerun_queue"]:
            print(f"  solo re-run queue: {summary['solo_rerun_queue']}", flush=True)
        if summary["clean_sweep_spot_check"]:
            print(f"  clean sweep — spot-check required: {summary['clean_sweep_spot_check']}",
                  flush=True)


if __name__ == "__main__":
    main()
