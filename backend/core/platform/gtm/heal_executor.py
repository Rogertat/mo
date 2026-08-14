"""GTM heal/deploy executor (Step 2.4).

Moved from controllers.autotag_controller without changing deploy logic;
imports are local to the platform layer so controllers can stay thin.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlmodel import Session, select

from core.constants.autotag import GTM_SERVER_CLIENT_REGION_DEFAULT
from core.deploy.cancellation import ImplementationCancellationRequested
from core.governance.activity_log import log_activity_for_actor
from core.heal.launch.core.deploy_plan import resolve_scoped_project_data_for_heal
from core.platform.gtm.api_client import (
    create_container_workspace,
    get_live_container_version_id,
    gtm_http_timeout,
    gtm_request_with_retry,
    persist_workspace_on_config,
    resolve_or_create_deploy_workspace,
    workspace_api_base,
)
from core.platform.gtm.deploy_catalog import (
    build_gtm_event_definitions_from_heal_rows,
    build_gtm_event_definitions_from_project_data,
)
from core.platform.gtm.ga4_collect_utils import (
    GTM_AUTH_INTERACTION_FILTER_KEYS,
    GTM_FEEDBACK_CLICK_FILTER_KEYS,
    GTM_FEEDBACK_IMPRESSION_FILTER_KEYS,
    GTM_FEEDBACK_INTERACTION_FILTER_KEYS,
    GTM_FORM_START_INTERACTION_FILTER_KEYS,
    GTM_GESTURE_INTERACTION_FILTER_KEYS,
    GTM_HOVER_INTERACTION_FILTER_KEYS,
    GTM_INPUT_INTERACTION_FILTER_KEYS,
    GTM_INJECT_INTERACTION_FILTER_KEYS,
    GTM_MEDIA_INTERACTION_FILTER_KEYS,
    GTM_NAVIGATION_INTERACTION_FILTER_KEYS,
    GTM_POPUP_INTERACTION_FILTER_KEYS,
    GTM_SEARCH_INTERACTION_FILTER_KEYS,
    GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS,
    GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS,
)
from core.platform.gtm.manifest import new_deploy_manifest, record_created, record_updated
from core.heal.manifest import set_publish_pre_snapshot
from core.platform.gtm.rollback import append_gtm_heal_history, finalize_deploy_workspace_after_publish
from database import engine
from models import AutotagConfigureDB, ProjectCompleteDetailsDB, ProjectDB


MIME_APPLICATION_JSON = "application/json"
LABEL_VALIDATE_AUTHENTICATION = "Validate Authentication"
LABEL_VALIDATE_OAUTH_REFRESH_TOKEN_FLOW = "Validate OAuth refresh-token flow"
MSG_VALIDATE_GTM_ACCOUNT_CONTAINER_WORKSPACE_ACCESS = "Validate GTM account/container/workspace access"
LABEL_VERIFY_WORKSPACE = "Verify Workspace"
LABEL_CREATE_DATA_LAYER_VARIABLES = "Create Data Layer Variables"
MSG_CREATE_REQUIRED_DATA_LAYER_VARIABLES_IN_GTM = "Create required data layer variables in GTM"
LABEL_CREATE_CUSTOM_EVENT_TRIGGERS_IN_GTM = "Create custom event triggers in GTM"
LABEL_CREATE_TRIGGERS = "Create Triggers"
LABEL_CREATE_BASE_GOOGLE_TAG = "Create Base Google Tag"
MSG_CREATE_GOOGLE_TAG_GOOGTAG_FOR_GA4_WITH_ALL_PAGES_TRIGGER = "Create Google Tag (googtag) for GA4 with All Pages trigger"
LABEL_CREATE_GA4_TAGS = "Create GA4 Tags"
LABEL_CREATE_GA4_EVENT_TAGS_IN_GTM = "Create GA4 event tags in GTM"
LABEL_CREATE_GTM_CONTAINER_VERSION = "Create GTM container version"
LABEL_CREATE_VERSION = "Create Version"
LABEL_PUBLISH_VERSION = "Publish Version"
LABEL_PUBLISH_GTM_CONTAINER_VERSION = "Publish GTM container version"
LABEL_SERVER_CONTAINER = "Server Container"
MSG_VERIFY_SERVER_GTM_CONTAINER_AND_APPLY_TAGGING_SERVER_URL_TAG = "Verify server GTM container and apply tagging server URL (taggingServerUrls)"
MSG_FETCH_SERVER_CLIENT_LIST_AND_CREATE_GTM_CLIENT_WHEN_MISSING = "Fetch server client list and create GTM client when missing"
LABEL_VERIFY_CREATE_SERVER_CLIENT = "Verify/Create Server Client"
LABEL_CREATE_BUILT_IN_VARIABLES = "Create Built-in Variables"
MSG_ENABLE_CLIENT_NAME_AND_VISITOR_REGION_BUILT_IN_VARIABLES = "Enable Client Name and Visitor Region built-in variables"
LABEL_CREATE_CUSTOM_TRIGGER = "Create Custom Trigger"
LABEL_CREATE_SERVER_GTM_CUSTOM_TRIGGER = "Create Server GTM custom trigger"
LABEL_CREATE_SERVER_GTM_GA4_TAG_SGTMGAAW = "Create Server GTM GA4 tag (sgtmgaaw)"

logger = logging.getLogger(__name__)
GTM_WEB_PUBLIC_ID_RE = re.compile(r"^GTM-[A-Za-z0-9]+$")
_GTM_NON_CLICK_FILTER_KEYS = frozenset(
    {
        "scroll",
        "page_view",
        "pageview",
        "page_load",
        "pageload",
        "form",
        "form_submit",
        "form_start",
        "form_complete",
        "video",
        "video_start",
        "video_complete",
        "video_progress",
        # Internal search uses submit/Enter inject — never click on the input.
        "search",
    }
)

_GTM_DEFAULT_SEARCH_SELECTORS = (
    'input[type="search"]',
    'input[role="searchbox"]',
    'input[name*="search" i]',
    'input[id*="search" i]',
    'input[placeholder*="search" i]',
    'input[aria-label*="search" i]',
    '[role="search"] input',
)

_GTM_DEFAULT_FORM_SELECTORS = (
    "form",
    "form[action]",
    "form[id]",
    "form[name]",
)


def _gtm_step(step_id: str, name: str, description: str, status: str = "pending", result: Optional[Dict[str, Any]] = None, error: Optional[str] = None) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "id": step_id,
        "name": name,
        "description": description,
        "status": status,
        "started_at": now_iso if status in ["running", "completed", "error"] else None,
        "completed_at": now_iso if status in ["completed", "error"] else None,
        "result": result or {},
        "error": error,
    }


def _gtm_log(level: str, message: str) -> Dict[str, str]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "message": message
    }


def _save_gtm_progress(
    db: Session,
    config: AutotagConfigureDB,
    *,
    status: str,
    current_step: int,
    total_steps: int,
    steps: List[Dict[str, Any]],
    logs: List[Dict[str, Any]],
    results: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> None:
    from core.deploy.cancellation import (
        ImplementationCancellationRequested,
        load_implementation_results,
        mark_implementation_cancelled,
    )

    locked_config = db.exec(
        select(AutotagConfigureDB)
        .where(AutotagConfigureDB.id == config.id)
        .with_for_update()
    ).first()
    if locked_config is not None:
        db.refresh(locked_config)
        config = locked_config

    existing = load_implementation_results(config)
    same_run = str(existing.get("implementation_id") or "") in {
        "",
        str(config.implementation_id or ""),
    }
    if same_run and existing.get("cancel_requested") and status in {"running", "completed"}:
        mark_implementation_cancelled(config, existing)
        db.add(config)
        db.commit()
        db.refresh(config)
        raise ImplementationCancellationRequested(
            f"Auto Heal {config.implementation_id} was cancelled."
        )

    payload = {
        "implementation_id": str(config.implementation_id or ""),
        "status": status,
        "current_step": current_step,
        "total_steps": total_steps,
        "steps": steps,
        "results": results or {},
        "error": error,
        "implementation_finalized": status == "completed",
    }
    if same_run:
        for lifecycle_key in (
            "cancel_requested",
            "cancel_requested_at",
            "cancelled_at",
            "publish_started",
            "cancellable",
        ):
            if lifecycle_key in existing:
                payload[lifecycle_key] = existing[lifecycle_key]

    active_step = steps[current_step - 1] if 0 < current_step <= len(steps) else {}
    if (
        status == "running"
        and isinstance(active_step, dict)
        and active_step.get("id") == "publish_version"
        and active_step.get("status") == "running"
    ):
        # Persisted under the same transaction as the running publish step.
        payload["publish_started"] = True
        payload["cancellable"] = False
    elif status not in {"completed", "error"}:
        payload.setdefault("cancellable", True)

    config.auto_tag_status = "failed" if status == "error" else ("completed" if status == "completed" else "implementing")
    config.implementation_results = json.dumps(payload)
    config.implementation_logs = json.dumps(logs)
    config.updated_at = datetime.now(timezone.utc)
    db.add(config)
    db.commit()
    db.refresh(config)


def _token_from_refresh(client_id: str, client_secret: str, refresh_token: str) -> str:
    token_payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    with httpx.Client(timeout=gtm_http_timeout()) as client:
        resp = client.post(
            "https://oauth2.googleapis.com/token",
            data=token_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        data = resp.json() if resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
        if resp.status_code != 200 or not data.get("access_token"):
            raise RuntimeError(f"Failed to get access token: {data.get('error', resp.text)}")
        return str(data["access_token"])


# Back-compat alias used throughout this module.
_gtm_request_with_retry = gtm_request_with_retry


def _gtm_normalize_container_version_rel_path(raw_path: str) -> Optional[str]:
    p = (raw_path or "").strip()
    if not p:
        return None
    pfx = "https://tagmanager.googleapis.com/tagmanager/v2/"
    if p.startswith(pfx):
        p = p[len(pfx) :].lstrip("/")
    rel = p.rstrip("/")
    if "/versions/" not in rel:
        return None
    return rel


def _gtm_publish_rel_candidates(
    container_version: Dict[str, Any],
    fallback_account_id: str,
    fallback_container_id: str,
    version_id_display: str,
) -> List[str]:
    """
    Ordered publish path candidates (accounts/.../versions/...). New containers may need
    IDs from containerVersion rather than saved config; fingerprint-only 404s are handled separately.
    """
    seen: set = set()
    out: List[str] = []

    def add(rel: str) -> None:
        r = rel.strip().rstrip("/")
        if r and r not in seen:
            seen.add(r)
            out.append(r)

    pr = _gtm_normalize_container_version_rel_path(str(container_version.get("path") or ""))
    if pr:
        add(pr)

    acc_cv = str(container_version.get("accountId") or "").strip()
    ctr_cv = str(container_version.get("containerId") or "").strip()
    vid_cv = str(container_version.get("containerVersionId") or "").strip()
    if acc_cv and ctr_cv and vid_cv:
        add(f"accounts/{acc_cv}/containers/{ctr_cv}/versions/{vid_cv}")

    fa = str(fallback_account_id or "").strip()
    fc = str(fallback_container_id or "").strip()
    vid_fb = str(version_id_display or "").strip()
    if fa and fc and vid_fb:
        add(f"accounts/{fa}/containers/{fc}/versions/{vid_fb}")

    if not out:
        raise RuntimeError(
            "GTM create_version response missing path and containerVersionId; cannot build publish URL"
        )
    return out


def _gtm_request_publish_container_version(
    client: httpx.Client,
    headers: Dict[str, str],
    container_version: Dict[str, Any],
    fallback_account_id: str,
    fallback_container_id: str,
    version_id_display: str,
    rels: Optional[List[str]] = None,
) -> httpx.Response:
    """
    POST :publish with fallbacks: try each rel path; without fingerprint first (avoids 404 on
    some new containers), then with fingerprint if present.
    """
    rel_list = rels or _gtm_publish_rel_candidates(
        container_version, fallback_account_id, fallback_container_id, version_id_display
    )
    fp_raw = container_version.get("fingerprint")
    fp_val = str(fp_raw).strip() if fp_raw is not None and str(fp_raw).strip() else ""
    fp_params: Optional[Dict[str, str]] = {"fingerprint": fp_val} if fp_val else None

    last_resp: Optional[httpx.Response] = None
    for rel in rel_list:
        url = f"https://tagmanager.googleapis.com/tagmanager/v2/{rel}:publish"
        for params in (None, fp_params) if fp_params else (None,):
            label = "no_fingerprint" if params is None else "with_fingerprint"
            logger.info("GTM publish attempt path=%s mode=%s", rel, label)
            last_resp = _gtm_request_with_retry(
                client, "POST", url, headers=headers, params=params
            )
            if last_resp.status_code in (200, 201):
                return last_resp
    if last_resp is None:
        raise RuntimeError("GTM publish produced no response")
    return last_resp


def _sanitize_key(value: str) -> str:
    sanitized = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    return sanitized or "na"


def _sanitize_dlv_path(value: str) -> str:
    """
    Allow dot notation in DLV display names, sanitize other chars.

    IMPORTANT: Preserve original casing because data layer keys are case-sensitive
    and we want GTM variable names to match the documented paths (e.g. form.applicationStatus).
    """
    sanitized = re.sub(r"[^A-Za-z0-9.]+", "_", (value or "").strip())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    sanitized = re.sub(r"\.+", ".", sanitized).strip(".")
    return sanitized or "na"


def _gtm_trigger_event_name(value: str) -> str:
    """
    GTM Custom Event trigger matching is case-sensitive.
    Preserve the canonical dataLayer casing (ex: formLoad) when creating triggers.
    """
    raw = str(value or "").strip()
    lower = raw.lower()
    # Canonical mappings used by our dataLayer/event documents.
    mapping = {
        "formload": "formLoad",
        "form_load": "formLoad",
        "formstart": "formStart",
        "form_start": "formStart",
        "formcomplete": "formComplete",
        "form_complete": "formComplete",
        "formstepscomplete": "formStepsComplete",
        "formcompletiontime": "formCompletionTime",
        "validationerrors": "validationErrors",
        # Note: dataLayer doc uses lower 'c' in 'campaign' for this event name.
        "internalcampaignclick": "internalcampaignClick",
        "searcheswithresult": "searchesWithResult",
        "searcheswithoutresult": "searchesWithoutResult",
        "searchresultclick": "searchResultClick",
        # "abandonment" is already canonical in lower-case.
    }
    compact = lower.replace("_", "").replace(" ", "")
    return mapping.get(lower) or mapping.get(compact) or raw


def _is_gtm_scroll_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event should fire from native Scroll Depth milestones."""
    if not isinstance(event_def, dict):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    params = event_def.get("parameters") if isinstance(event_def.get("parameters"), dict) else {}
    param_paths = {str(v).strip().lower() for v in params.values() if str(v).strip()}
    return (
        "scroll" in event_name
        or "percent_scrolled" in param_paths
        or "scroll.percent" in param_paths
    )


def _ensure_gtm_scroll_percent_parameters(
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Force GA4 ``percent_scrolled`` onto scroll events so depth is on the collect hit.

    Scroll source HTML pushes ``percent_scrolled`` into dataLayer. If Define Goals /
    heal contracts omit that dimension, the GA4 Event tag still fires ``en=scroll``
    with no ``ep.percent_scrolled`` / ``epn.percent_scrolled``.
    """
    alias_keys = frozenset(
        {
            "percentscrolled",
            "scrollpercent",
            "scroll_percent",
            "percentage_scrolled",
            "percentagescrolled",
        }
    )
    out: List[Dict[str, Any]] = []
    for event_def in event_definitions or []:
        if not isinstance(event_def, dict):
            continue
        ed = dict(event_def)
        params = (
            dict(ed.get("parameters") or {})
            if isinstance(ed.get("parameters"), dict)
            else {}
        )
        if _is_gtm_scroll_event_definition(
            {"event_name": ed.get("event_name"), "parameters": params}
        ):
            for key in list(params.keys()):
                key_norm = re.sub(r"[^a-z0-9]", "", str(key).lower())
                path_norm = re.sub(
                    r"[^a-z0-9]", "", str(params.get(key) or "").lower()
                )
                if key_norm in alias_keys or path_norm in {
                    "percentscrolled",
                    "scrollpercent",
                }:
                    params.pop(key, None)
            # GA4 recommended event parameter name; matches scroll_source dataLayer key.
            params["percent_scrolled"] = "percent_scrolled"
            ed["parameters"] = params
        out.append(ed)
    return out


def _gtm_scroll_source_html(event_name: str) -> str:
    """Custom HTML tag body that pushes scroll milestones into ``dataLayer``."""
    event_json = json.dumps(str(event_name or "scroll").strip() or "scroll")
    return (
        "<script>\n"
        "(function(){\n"
        "  if (window.__aaScrollHealInstalled) return;\n"
        "  window.__aaScrollHealInstalled = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        "  var fired = {};\n"
        "  var milestones = [25, 50, 75, 100];\n"
        "  var ticking = false;\n"
        "  function depthPct(){\n"
        "    var doc = document.documentElement || {};\n"
        "    var body = document.body || {};\n"
        "    var scrollTop = window.pageYOffset || doc.scrollTop || body.scrollTop || 0;\n"
        "    var view = window.innerHeight || doc.clientHeight || 0;\n"
        "    var height = Math.max(doc.scrollHeight || 0, body.scrollHeight || 0) - view;\n"
        "    if (height <= 0) return 100;\n"
        "    return Math.min(100, Math.round((scrollTop / height) * 100));\n"
        "  }\n"
        "  function pushMilestone(value){\n"
        "    window.dataLayer.push({event: " + event_json + ", percent_scrolled: String(value)});\n"
        "  }\n"
        "  function check(){\n"
        "    ticking = false;\n"
        "    var pct = depthPct();\n"
        "    for (var i = 0; i < milestones.length; i++) {\n"
        "      var m = milestones[i];\n"
        "      if (pct >= m && !fired[m]) { fired[m] = true; pushMilestone(m); }\n"
        "    }\n"
        "  }\n"
        "  function onScroll(){\n"
        "    if (ticking) return;\n"
        "    ticking = true;\n"
        "    if (window.requestAnimationFrame) window.requestAnimationFrame(check);\n"
        "    else setTimeout(check, 50);\n"
        "  }\n"
        "  window.addEventListener('scroll', onScroll, {passive:true});\n"
        "  check();\n"
        "})();\n"
        "</script>"
    )


def _gtm_click_filter_key_from_row(row: Dict[str, Any]) -> str:
    """Best-effort interaction_filter_key for a heal row."""
    if not isinstance(row, dict):
        return ""
    direct = str(row.get("interaction_filter_key") or "").strip().lower()
    if direct:
        return direct
    contract = row.get("expected_contract")
    if isinstance(contract, dict):
        key = str(contract.get("interaction_filter_key") or "").strip().lower()
        if key:
            return key
    scenario = str(row.get("scenario_id") or "").strip().lower()
    for key in GTM_INJECT_INTERACTION_FILTER_KEYS:
        if key in scenario:
            return key
    return ""


def _gtm_element_metadata_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    meta = row.get("element_metadata") if isinstance(row, dict) else None
    return dict(meta) if isinstance(meta, dict) else {}


def _gtm_event_name_from_heal_row(row: Dict[str, Any]) -> str:
    if not isinstance(row, dict):
        return ""
    filter_key = _gtm_click_filter_key_from_row(row)
    # Feedback / toast must keep their own event name. Define Goals often stamps
    # ``cta_click`` on unrelated rows; remapping toast onto that merges toast CSS
    # into a click listener that never fires when the toast only appears.
    if filter_key in GTM_FEEDBACK_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_HOVER_INTERACTION_FILTER_KEYS:
        return filter_key
    contract = row.get("expected_contract")
    if isinstance(contract, dict):
        name = str(contract.get("datalayer_event_name") or "").strip()
        if name:
            return name
    direct_name = str(row.get("datalayer_event_name") or "").strip()
    if direct_name:
        return direct_name
    if filter_key in GTM_AUTH_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_FORM_START_INTERACTION_FILTER_KEYS:
        return "formStart"
    if filter_key in GTM_SEARCH_INTERACTION_FILTER_KEYS:
        return "search"
    if filter_key in GTM_INPUT_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_NAVIGATION_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_POPUP_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_HOVER_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_MEDIA_INTERACTION_FILTER_KEYS:
        return filter_key
    if filter_key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
        return filter_key
    return ""


def _is_gtm_input_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event is an Input Interactions field change."""
    if not isinstance(event_def, dict):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    return event_name in GTM_INPUT_INTERACTION_FILTER_KEYS | GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS


def _is_gtm_auth_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event is an authentication-family interaction."""
    if not isinstance(event_def, dict):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    if event_name in GTM_AUTH_INTERACTION_FILTER_KEYS:
        return True
    if event_name in GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS:
        # Selection clicks use link_text params, not auth form_id heuristics.
        return False
    if event_name in GTM_NAVIGATION_INTERACTION_FILTER_KEYS:
        return False
    if event_name in GTM_POPUP_INTERACTION_FILTER_KEYS:
        return False
    if event_name in GTM_MEDIA_INTERACTION_FILTER_KEYS:
        return False
    if event_name in GTM_FEEDBACK_INTERACTION_FILTER_KEYS:
        return False
    if event_name in GTM_GESTURE_INTERACTION_FILTER_KEYS:
        return False
    params = event_def.get("parameters") if isinstance(event_def.get("parameters"), dict) else {}
    param_paths = {str(v).strip().lower() for v in params.values() if str(v).strip()}
    param_names = {str(k).strip().lower() for k in params.keys() if str(k).strip()}
    if "form_id" in param_paths or "formid" in param_names:
        return True
    if "form_name" in param_paths or "formname" in param_names:
        return True
    return False


def _is_gtm_visibility_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event is toast/status feedback (visibility inject)."""
    if not isinstance(event_def, dict):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    return event_name in GTM_FEEDBACK_IMPRESSION_FILTER_KEYS


def _is_gtm_hover_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event is a hover-family interaction."""
    if not isinstance(event_def, dict):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    return event_name in GTM_HOVER_INTERACTION_FILTER_KEYS


def _is_gtm_click_event_definition(event_def: Dict[str, Any]) -> bool:
    """True when a GTM heal event is a click/CTA interaction (not scroll/page)."""
    if not isinstance(event_def, dict):
        return False
    if _is_gtm_scroll_event_definition(event_def):
        return False
    if _is_gtm_input_event_definition(event_def):
        return False
    if _is_gtm_hover_event_definition(event_def):
        return False
    event_name = str(event_def.get("event_name") or "").strip().lower()
    if event_name in GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS:
        return True
    if event_name in GTM_NAVIGATION_INTERACTION_FILTER_KEYS:
        return True
    if event_name in GTM_POPUP_INTERACTION_FILTER_KEYS:
        return True
    if event_name in GTM_MEDIA_INTERACTION_FILTER_KEYS:
        return True
    if event_name in GTM_FEEDBACK_IMPRESSION_FILTER_KEYS:
        # Toast / status surfaces use visibility inject, not click.
        return False
    if event_name in GTM_FEEDBACK_CLICK_FILTER_KEYS:
        return True
    if event_name in GTM_GESTURE_INTERACTION_FILTER_KEYS:
        # Swipe / drag / pinch use gesture inject, not click.
        return False
    if _is_gtm_auth_event_definition(event_def):
        return True
    if not event_name:
        return False
    if event_name in {"page_view", "pageview", "page_load", "pageload"}:
        return False
    params = event_def.get("parameters") if isinstance(event_def.get("parameters"), dict) else {}
    param_paths = {str(v).strip().lower() for v in params.values() if str(v).strip()}
    param_names = {str(k).strip().lower() for k in params.keys() if str(k).strip()}
    if "link_text" in param_paths or "link_url" in param_paths:
        return True
    if "linktext" in param_names or "linkurl" in param_names:
        return True
    if "click" in event_name or event_name in {"cta_click", "custom_link", "internal_link"}:
        return True
    return False


def _ensure_gtm_click_link_parameters(
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Ensure click/auth events map GA4 params to flat dataLayer keys."""
    out: List[Dict[str, Any]] = []
    for event_def in event_definitions or []:
        if not isinstance(event_def, dict):
            continue
        ed = dict(event_def)
        params = (
            dict(ed.get("parameters") or {})
            if isinstance(ed.get("parameters"), dict)
            else {}
        )
        probe = {"event_name": ed.get("event_name"), "parameters": params}
        is_auth = _is_gtm_auth_event_definition(probe)
        is_input = _is_gtm_input_event_definition(probe)
        is_click = _is_gtm_click_event_definition(probe)
        is_visibility = _is_gtm_visibility_event_definition(probe)
        is_hover = _is_gtm_hover_event_definition(probe)
        is_gesture = str(ed.get("event_name") or "").strip().lower() in GTM_GESTURE_INTERACTION_FILTER_KEYS
        is_search = str(ed.get("event_name") or "").strip().lower() in GTM_SEARCH_INTERACTION_FILTER_KEYS | {
            "view_search_results"
        }
        is_form_start = (
            str(ed.get("event_name") or "").strip().lower().replace("_", "") == "formstart"
        )
        if is_form_start:
            # Prefer flat form_id / form_name (not formID / formName).
            remapped: Dict[str, str] = {}
            for k, v in params.items():
                kl = str(k or "").strip().lower()
                vl = str(v or "").strip().lower()
                if kl in {"formid", "form_id"} or vl in {"form_id", "formid"}:
                    remapped["form_id"] = "form_id"
                elif kl in {"formname", "form_name"} or vl in {"form_name", "formname"}:
                    remapped["form_name"] = "form_name"
                else:
                    remapped[str(k)] = str(v)
            remapped.setdefault("form_id", "form_id")
            remapped.setdefault("form_name", "form_name")
            ed["parameters"] = remapped
            out.append(ed)
            continue
        if is_search:
            # Remap camelCase mistakes; keep GA4 recommended search_term.
            if "searchTerm" in params and "search_term" not in params:
                params["search_term"] = params.pop("searchTerm") or "search_term"
            elif "searchTerm" in params:
                params.pop("searchTerm", None)
            if not any(
                str(v).strip().lower() in {"search_term", "search.keyword", "keyword"}
                or "search_term" in str(k).lower()
                for k, v in params.items()
            ):
                params["search_term"] = "search_term"
            ed["parameters"] = params
            out.append(ed)
            continue
        if is_click or is_visibility or is_hover or is_gesture:
            has_text = any(
                str(v).strip().lower() in {"link_text", "linktext", "text", "label"}
                or "text" in str(k).lower()
                or "label" in str(k).lower()
                for k, v in params.items()
            )
            has_url = any(
                str(v).strip().lower() in {"link_url", "linkurl", "url", "href"}
                or "url" in str(k).lower()
                or "href" in str(k).lower()
                for k, v in params.items()
            )
            if not has_text and not is_auth:
                params["link_text"] = "link_text"
            if not has_url and not is_auth:
                params["link_url"] = "link_url"
        if is_auth or is_input:
            has_form_id = any(
                str(v).strip().lower() in {"form_id", "formid"}
                or "form_id" in str(k).lower()
                for k, v in params.items()
            )
            has_form_name = any(
                str(v).strip().lower() in {"form_name", "formname"}
                or "form_name" in str(k).lower()
                for k, v in params.items()
            )
            if not has_form_id:
                params["form_id"] = "form_id"
            if not has_form_name:
                params["form_name"] = "form_name"
            if is_input and not any(
                "field_name" in str(k).lower() or str(v).strip().lower() == "field_name"
                for k, v in params.items()
            ):
                params["field_name"] = "field_name"
            ed["parameters"] = params
        elif is_click or is_visibility or is_gesture:
            ed["parameters"] = params
        out.append(ed)
    return out


def _gtm_click_push_field_keys(event_def: Dict[str, Any]) -> Dict[str, str]:
    """Resolve dataLayer keys for text/url/form fields from event parameter paths."""
    params = (
        event_def.get("parameters")
        if isinstance(event_def.get("parameters"), dict)
        else {}
    )
    text_key = "link_text"
    url_key = "link_url"
    form_id_key = ""
    form_name_key = ""
    for param_name, path in params.items():
        pl = str(path or "").strip().lower()
        pn = str(param_name or "").strip().lower()
        raw_path = str(path or "").strip()
        if not raw_path:
            continue
        if pl in {"link_text", "linktext", "text", "label"} or "text" in pn or "label" in pn:
            text_key = raw_path
        if pl in {"link_url", "linkurl", "url", "href"} or "url" in pn or "href" in pn:
            url_key = raw_path
        if pl in {"form_id", "formid"} or "form_id" in pn or pn == "formid":
            form_id_key = raw_path
        if pl in {"form_name", "formname"} or "form_name" in pn or pn == "formname":
            form_name_key = raw_path
    return {
        "text": text_key,
        "url": url_key,
        "form_id": form_id_key,
        "form_name": form_name_key,
    }


def _collect_gtm_click_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Group CSS selectors by dataLayer event name for GTM click_source tags.

    Uses Launch-aligned family selectors (phone / WhatsApp / back-to-top) and
    per-element ``element_metadata.selector`` when unique enough.
    """
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key in _GTM_NON_CLICK_FILTER_KEYS:
            continue
        if filter_key in GTM_INPUT_INTERACTION_FILTER_KEYS | GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS:
            # Input / selection-change families use change inject, not click.
            continue
        if filter_key in GTM_FEEDBACK_IMPRESSION_FILTER_KEYS:
            # Toast / status feedback use visibility inject (appearance), not click.
            continue
        if filter_key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
            # Swipe / drag / pinch use gesture inject (touch/pointer), not click.
            continue
        if filter_key in GTM_HOVER_INTERACTION_FILTER_KEYS:
            # Hover family uses mouseover inject, not click.
            continue
        event_name = _gtm_event_name_from_heal_row(row)
        if not event_name:
            # Never invent an event from unrelated Define Goals click defs when the
            # heal row already has a known family filter key (avoids toast → cta_click).
            if filter_key in GTM_INJECT_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            else:
                for name, ed in event_defs_by_name.items():
                    if _is_gtm_click_event_definition(ed):
                        event_name = name
                        break
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        # Family keys keep their Launch selectors; other click rows use per-element CSS.
        resolve_key = (
            filter_key
            if filter_key in GTM_INJECT_INTERACTION_FILTER_KEYS
            else "button_click"
        )
        if (
            filter_key
            and filter_key not in GTM_INJECT_INTERACTION_FILTER_KEYS
            and not str(element.get("selector") or "").strip()
        ):
            # Unknown non-family key with no CSS — skip (do not invent selectors).
            continue
        selector = resolve_element_selector_for_heal(resolve_key, element)
        if not selector:
            continue
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in [p.strip() for p in selector.split(",") if p.strip()]:
            if part not in bucket:
                bucket.append(part)

    # Heal rows drive inject; never invent selectors from event defs alone.
    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": (
                {"form_id": "form_id", "form_name": "form_name"}
                if event_name in GTM_AUTH_INTERACTION_FILTER_KEYS
                else {"link_text": "link_text", "link_url": "link_url"}
            ),
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "text_key": fields["text"],
                "url_key": fields["url"],
                "form_id_key": fields["form_id"],
                "form_name_key": fields["form_name"],
            }
        )
    return specs


def _collect_gtm_change_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by dataLayer event for GTM Input change_source tags."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_INPUT_INTERACTION_FILTER_KEYS | GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or filter_key
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        if not selector:
            continue
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in [p.strip() for p in selector.split(",") if p.strip()]:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": {
                "form_id": "form_id",
                "form_name": "form_name",
                "field_name": "field_name",
            },
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "form_id_key": fields["form_id"] or "form_id",
                "form_name_key": fields["form_name"] or "form_name",
                "field_name_key": "field_name",
            }
        )
    return specs


def _collect_gtm_search_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by dataLayer event for GTM search submit/Enter inject."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_SEARCH_INTERACTION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or "search"
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        parts = [p.strip() for p in str(selector or "").split(",") if p.strip()]
        if not parts:
            parts = list(_GTM_DEFAULT_SEARCH_SELECTORS)
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in parts:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": {"search_term": "search_term"},
        }
        term_key = "search_term"
        params = (
            event_def.get("parameters")
            if isinstance(event_def.get("parameters"), dict)
            else {}
        )
        for param_name, path in (params or {}).items():
            pl = str(path or "").strip().lower()
            pn = str(param_name or "").strip().lower()
            raw_path = str(path or "").strip()
            if not raw_path:
                continue
            if pl in {"search_term", "search.keyword", "keyword", "searchterm"} or (
                "search" in pn and "term" in pn
            ):
                term_key = raw_path if raw_path.lower() != "search.keyword" else "search_term"
                break
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "search_term_key": term_key or "search_term",
            }
        )
    return specs


def _collect_gtm_form_start_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by dataLayer event for GTM formStart (first focus) inject."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_FORM_START_INTERACTION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or "formStart"
        event_name = _gtm_trigger_event_name(event_name)
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        parts = [p.strip() for p in str(selector or "").split(",") if p.strip()]
        if not parts:
            # Prefer an explicit form selector from metadata when present.
            for key in ("form_selector", "formSelector", "closest_form_selector"):
                cand = str(element.get(key) or "").strip()
                if cand:
                    parts = [cand]
                    break
        if not parts:
            parts = list(_GTM_DEFAULT_FORM_SELECTORS)
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in parts:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or event_defs_by_name.get(
            "form_start"
        ) or {
            "event_name": event_name,
            "parameters": {"form_id": "form_id", "form_name": "form_name"},
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "form_id_key": fields.get("form_id") or "form_id",
                "form_name_key": fields.get("form_name") or "form_name",
            }
        )
    return specs


def _collect_gtm_hover_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by dataLayer event for GTM hover source tags."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_HOVER_INTERACTION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or filter_key
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        if not selector:
            continue
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in [p.strip() for p in selector.split(",") if p.strip()]:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": {"link_text": "link_text", "link_url": "link_url"},
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "text_key": fields["text"] or "link_text",
                "url_key": fields["url"] or "link_url",
            }
        )
    return specs


def _gtm_change_source_html(
    event_name: str,
    selectors: List[str],
    *,
    form_id_key: str = "form_id",
    form_name_key: str = "form_name",
    field_name_key: str = "field_name",
) -> str:
    """Custom HTML: CSS-selector change → dataLayer push (field name/id only — never value)."""
    event_json = json.dumps(str(event_name or "field_change").strip() or "field_change")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    form_id_key_json = json.dumps(str(form_id_key or "form_id").strip() or "form_id")
    form_name_key_json = json.dumps(str(form_name_key or "form_name").strip() or "form_name")
    field_name_key_json = json.dumps(
        str(field_name_key or "field_name").strip() or "field_name"
    )
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "field_change"))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaChangeHealInstalled_{guard}) return;\n"
        f"  window.__aaChangeHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var formIdKey = {form_id_key_json};\n"
        f"  var formNameKey = {form_name_key_json};\n"
        f"  var fieldNameKey = {field_name_key_json};\n"
        "  function matchEl(target){\n"
        "    if (!target || !target.closest) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var hit = target.closest(selectors[i]);\n"
        "        if (hit) return hit;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function fieldIdentity(el){\n"
        "    if (!el) return '';\n"
        "    return String(\n"
        "      el.getAttribute('name') || el.id || el.getAttribute('aria-label') || ''\n"
        "    ).trim();\n"
        "  }\n"
        "  document.addEventListener('change', function(ev){\n"
        "    var el = matchEl(ev && ev.target);\n"
        "    if (!el) return;\n"
        "    var name = fieldIdentity(el) || 'field';\n"
        "    var payload = { event: eventName };\n"
        "    payload[formIdKey] = name;\n"
        "    payload[formNameKey] = name;\n"
        "    payload[fieldNameKey] = name;\n"
        "    window.dataLayer.push(payload);\n"
        "  }, true);\n"
        "})();\n"
        "</script>"
    )


def _gtm_search_source_html(
    event_name: str,
    selectors: List[str],
    *,
    search_term_key: str = "search_term",
) -> str:
    """Custom HTML: search input Enter / form submit → dataLayer push with search_term."""
    event_json = json.dumps(str(event_name or "search").strip() or "search")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    term_key_json = json.dumps(
        str(search_term_key or "search_term").strip() or "search_term"
    )
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "search"))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaSearchHealInstalled_{guard}) return;\n"
        f"  window.__aaSearchHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var termKey = {term_key_json};\n"
        "  var lastPush = { term: '', at: 0 };\n"
        "  function matchEl(target){\n"
        "    if (!target || !target.closest) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var hit = target.closest(selectors[i]);\n"
        "        if (hit) return hit;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function termFrom(el){\n"
        "    if (!el) return '';\n"
        "    return String(el.value || el.getAttribute('value') || '').trim();\n"
        "  }\n"
        "  function pushTerm(el){\n"
        "    var term = termFrom(el);\n"
        "    if (!term) return;\n"
        "    var now = Date.now();\n"
        "    if (term === lastPush.term && (now - lastPush.at) < 750) return;\n"
        "    lastPush = { term: term, at: now };\n"
        "    var payload = { event: eventName };\n"
        "    payload[termKey] = term;\n"
        "    window.dataLayer.push(payload);\n"
        "  }\n"
        "  document.addEventListener('keydown', function(ev){\n"
        "    if (!ev) return;\n"
        "    var isEnter = ev.key === 'Enter' || ev.keyCode === 13 || ev.which === 13;\n"
        "    if (!isEnter) return;\n"
        "    var el = matchEl(ev.target);\n"
        "    if (!el) return;\n"
        "    pushTerm(el);\n"
        "  }, true);\n"
        "  document.addEventListener('submit', function(ev){\n"
        "    var form = ev && ev.target;\n"
        "    if (!form || !form.querySelectorAll) return;\n"
        "    var nodes = form.querySelectorAll('input, textarea');\n"
        "    for (var i = 0; i < nodes.length; i++) {\n"
        "      if (matchEl(nodes[i])) {\n"
        "        pushTerm(nodes[i]);\n"
        "        return;\n"
        "      }\n"
        "    }\n"
        "  }, true);\n"
        "})();\n"
        "</script>"
    )


def _gtm_form_start_source_html(
    event_name: str,
    selectors: List[str],
    *,
    form_id_key: str = "form_id",
    form_name_key: str = "form_name",
) -> str:
    """Custom HTML: first focus/input inside a form → dataLayer formStart (once per form)."""
    event_json = json.dumps(str(event_name or "formStart").strip() or "formStart")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    form_id_key_json = json.dumps(str(form_id_key or "form_id").strip() or "form_id")
    form_name_key_json = json.dumps(
        str(form_name_key or "form_name").strip() or "form_name"
    )
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "formStart"))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaFormStartHealInstalled_{guard}) return;\n"
        f"  window.__aaFormStartHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var formIdKey = {form_id_key_json};\n"
        f"  var formNameKey = {form_name_key_json};\n"
        "  var started = {};\n"
        "  function matchHit(target){\n"
        "    if (!target || !target.closest) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var hit = target.closest(selectors[i]);\n"
        "        if (hit) return hit;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function resolveForm(target){\n"
        "    var hit = matchHit(target);\n"
        "    if (!hit) return null;\n"
        "    if (hit.tagName && String(hit.tagName).toLowerCase() === 'form') return hit;\n"
        "    if (hit.closest) {\n"
        "      var form = hit.closest('form');\n"
        "      if (form) return form;\n"
        "    }\n"
        "    return hit;\n"
        "  }\n"
        "  function formIdentity(form){\n"
        "    if (!form) return 'form';\n"
        "    return String(\n"
        "      form.getAttribute('id') || form.getAttribute('name') ||\n"
        "      form.getAttribute('aria-label') || form.getAttribute('action') || 'form'\n"
        "    ).trim() || 'form';\n"
        "  }\n"
        "  function pushStart(form){\n"
        "    if (!form) return;\n"
        "    var id = formIdentity(form);\n"
        "    if (started[id]) return;\n"
        "    started[id] = true;\n"
        "    var payload = { event: eventName };\n"
        "    payload[formIdKey] = id;\n"
        "    payload[formNameKey] = id;\n"
        "    window.dataLayer.push(payload);\n"
        "  }\n"
        "  function onFirstInteract(ev){\n"
        "    var form = resolveForm(ev && ev.target);\n"
        "    if (!form) return;\n"
        "    pushStart(form);\n"
        "  }\n"
        "  document.addEventListener('focusin', onFirstInteract, true);\n"
        "  document.addEventListener('input', onFirstInteract, true);\n"
        "  document.addEventListener('change', onFirstInteract, true);\n"
        "})();\n"
        "</script>"
    )


def _gtm_click_source_html(
    event_name: str,
    selectors: List[str],
    *,
    text_key: str = "link_text",
    url_key: str = "link_url",
    form_id_key: str = "",
    form_name_key: str = "",
) -> str:
    """Custom HTML: CSS-selector click → dataLayer push (Launch-style inject)."""
    event_json = json.dumps(str(event_name or "cta_click").strip() or "cta_click")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    text_key_json = json.dumps(str(text_key or "link_text").strip() or "link_text")
    url_key_json = json.dumps(str(url_key or "link_url").strip() or "link_url")
    form_id_key_json = json.dumps(str(form_id_key or "").strip())
    form_name_key_json = json.dumps(str(form_name_key or "").strip())
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "cta_click"))
    form_block = ""
    if str(form_id_key or "").strip() or str(form_name_key or "").strip():
        form_block = (
            f"  var formIdKey = {form_id_key_json};\n"
            f"  var formNameKey = {form_name_key_json};\n"
        )
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaClickHealInstalled_{guard}) return;\n"
        f"  window.__aaClickHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var textKey = {text_key_json};\n"
        f"  var urlKey = {url_key_json};\n"
        f"{form_block}"
        "  function matchEl(target){\n"
        "    if (!target || !target.closest) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var hit = target.closest(selectors[i]);\n"
        "        if (hit) return hit;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  document.addEventListener('click', function(ev){\n"
        "    var el = matchEl(ev && ev.target);\n"
        "    if (!el) return;\n"
        "    var text = String(\n"
        "      el.getAttribute('aria-label') || el.getAttribute('title') ||\n"
        "      el.textContent || el.innerText || ''\n"
        "    ).replace(/\\s+/g, ' ').trim();\n"
        "    var href = '';\n"
        "    try {\n"
        "      href = String(el.href || el.getAttribute('href') || '').trim();\n"
        "    } catch (e) {}\n"
        "    var payload = { event: eventName };\n"
        "    payload[textKey] = text;\n"
        "    payload[urlKey] = href || (window.location && window.location.href) || '';\n"
        + (
            "    var form = el.closest ? el.closest('form') : null;\n"
            "    if (form) {\n"
            "      if (formIdKey) {\n"
            "        payload[formIdKey] = String(form.id || form.getAttribute('name') || '').trim();\n"
            "      }\n"
            "      if (formNameKey) {\n"
            "        payload[formNameKey] = String(form.getAttribute('name') || form.id || '').trim();\n"
            "      }\n"
            "    }\n"
            if form_block
            else ""
        )
        + "    window.dataLayer.push(payload);\n"
        "  }, true);\n"
        "})();\n"
        "</script>"
    )


def _gtm_hover_source_html(
    event_name: str,
    selectors: List[str],
    *,
    text_key: str = "link_text",
    url_key: str = "link_url",
) -> str:
    """Custom HTML: CSS-selector hover → dataLayer push."""
    event_json = json.dumps(str(event_name or "hover").strip() or "hover")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    text_key_json = json.dumps(str(text_key or "link_text").strip() or "link_text")
    url_key_json = json.dumps(str(url_key or "link_url").strip() or "link_url")
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "hover"))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaHoverHealInstalled_{guard}) return;\n"
        f"  window.__aaHoverHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var textKey = {text_key_json};\n"
        f"  var urlKey = {url_key_json};\n"
        "  var seen = typeof WeakMap !== 'undefined' ? new WeakMap() : null;\n"
        "  function matchEl(target){\n"
        "    if (!target || !target.closest) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var hit = target.closest(selectors[i]);\n"
        "        if (hit) return hit;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function hoveredChild(el, related){\n"
        "    if (!el || !related || !el.contains) return false;\n"
        "    try { return el === related || el.contains(related); } catch (e) { return false; }\n"
        "  }\n"
        "  document.addEventListener('mouseover', function(ev){\n"
        "    var el = matchEl(ev && ev.target);\n"
        "    if (!el) return;\n"
        "    if (hoveredChild(el, ev && ev.relatedTarget)) return;\n"
        "    var now = Date.now();\n"
        "    if (seen) {\n"
        "      var last = seen.get(el) || 0;\n"
        "      if (now - last < 800) return;\n"
        "      seen.set(el, now);\n"
        "    }\n"
        "    var text = String(\n"
        "      el.getAttribute('aria-label') || el.getAttribute('title') ||\n"
        "      el.textContent || el.innerText || ''\n"
        "    ).replace(/\\s+/g, ' ').trim();\n"
        "    if (!text) text = 'hover';\n"
        "    var href = '';\n"
        "    try {\n"
        "      href = String(el.href || el.getAttribute('href') || '').trim();\n"
        "    } catch (e) {}\n"
        "    var payload = { event: eventName };\n"
        "    payload[textKey] = text;\n"
        "    payload[urlKey] = href || (window.location && window.location.href) || '';\n"
        "    window.dataLayer.push(payload);\n"
        "  }, true);\n"
        "})();\n"
        "</script>"
    )


def _collect_gtm_visibility_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by event for toast/status visibility (appearance) inject."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_FEEDBACK_IMPRESSION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or filter_key
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        if not selector:
            continue
        bucket = selectors_by_event.setdefault(event_name, [])
        for part in [p.strip() for p in selector.split(",") if p.strip()]:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": {"link_text": "link_text", "link_url": "link_url"},
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "selectors": selectors,
                "text_key": fields["text"],
                "url_key": fields["url"],
            }
        )
    return specs


def _collect_gtm_gesture_inject_specs(
    heal_rows: List[Dict[str, Any]],
    event_definitions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group CSS selectors by event for swipe/drag/pinch gesture inject."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    event_defs_by_name = {
        str(ed.get("event_name") or "").strip(): ed
        for ed in (event_definitions or [])
        if isinstance(ed, dict) and str(ed.get("event_name") or "").strip()
    }
    selectors_by_event: Dict[str, List[str]] = {}
    filter_key_by_event: Dict[str, str] = {}

    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        filter_key = _gtm_click_filter_key_from_row(row)
        if filter_key not in GTM_GESTURE_INTERACTION_FILTER_KEYS:
            continue
        event_name = _gtm_event_name_from_heal_row(row) or filter_key
        if not event_name:
            continue
        element = _gtm_element_metadata_from_row(row)
        selector = resolve_element_selector_for_heal(filter_key, element)
        if not selector:
            continue
        bucket = selectors_by_event.setdefault(event_name, [])
        filter_key_by_event.setdefault(event_name, filter_key)
        for part in [p.strip() for p in selector.split(",") if p.strip()]:
            if part not in bucket:
                bucket.append(part)

    specs: List[Dict[str, Any]] = []
    for event_name, selectors in selectors_by_event.items():
        if not selectors:
            continue
        event_def = event_defs_by_name.get(event_name) or {
            "event_name": event_name,
            "parameters": {"link_text": "link_text", "link_url": "link_url"},
        }
        fields = _gtm_click_push_field_keys(event_def)
        specs.append(
            {
                "event_name": event_name,
                "filter_key": filter_key_by_event.get(event_name) or event_name,
                "selectors": selectors,
                "text_key": fields["text"],
                "url_key": fields["url"],
            }
        )
    return specs


def _gtm_gesture_source_html(
    event_name: str,
    selectors: List[str],
    *,
    filter_key: str = "swipe",
    text_key: str = "link_text",
    url_key: str = "link_url",
) -> str:
    """Custom HTML: real swipe/drag/pinch → dataLayer.push (not carousel-arrow click)."""
    from core.platform.aep_websdk.rules import GESTURE_EVENT_SOURCE_BY_FILTER_KEY

    key = str(filter_key or event_name or "swipe").strip().lower() or "swipe"
    factory = GESTURE_EVENT_SOURCE_BY_FILTER_KEY.get(key) or GESTURE_EVENT_SOURCE_BY_FILTER_KEY["swipe"]
    selector = ", ".join(str(s).strip() for s in selectors if str(s).strip())
    if key == "swipe":
        source = factory(selector, debounce_key="gtm") if selector else factory(debounce_key="gtm")
    else:
        source = factory(selector) if selector else factory()
    # Launch Core custom-code provides trigger(); GTM Custom HTML must not use that
    # name (tag sequencing / compiled container can shadow it and drop the push).
    source = source.replace("trigger();", "aaFireGesture();").replace("trigger()", "aaFireGesture()")
    event_json = json.dumps(str(event_name or key).strip() or "swipe")
    text_key_json = json.dumps(str(text_key or "link_text").strip() or "link_text")
    url_key_json = json.dumps(str(url_key or "link_url").strip() or "link_url")
    label_json = json.dumps(key.replace("_", " "))
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or key))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaGestureHealInstalled_{guard}) return;\n"
        f"  window.__aaGestureHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var eventName = {event_json};\n"
        f"  var textKey = {text_key_json};\n"
        f"  var urlKey = {url_key_json};\n"
        "  function aaFireGesture(){\n"
        "    var payload = { event: eventName };\n"
        f"    payload[textKey] = {label_json};\n"
        "    payload[urlKey] = (window.location && window.location.href) || '';\n"
        "    window.dataLayer.push(payload);\n"
        "  }\n"
        f"  {source}\n"
        "})();\n"
        "</script>"
    )


def _gtm_visibility_source_html(
    event_name: str,
    selectors: List[str],
    *,
    text_key: str = "link_text",
    url_key: str = "link_url",
) -> str:
    """Custom HTML: toast/status CSS appears → dataLayer push (no click required)."""
    event_json = json.dumps(str(event_name or "toast_notifications").strip() or "toast_notifications")
    selectors_json = json.dumps([str(s).strip() for s in selectors if str(s).strip()])
    text_key_json = json.dumps(str(text_key or "link_text").strip() or "link_text")
    url_key_json = json.dumps(str(url_key or "link_url").strip() or "link_url")
    guard = re.sub(r"[^a-zA-Z0-9_]", "_", str(event_name or "toast_notifications"))
    return (
        "<script>\n"
        "(function(){\n"
        f"  if (window.__aaVisibilityHealInstalled_{guard}) return;\n"
        f"  window.__aaVisibilityHealInstalled_{guard} = true;\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        f"  var selectors = {selectors_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var textKey = {text_key_json};\n"
        f"  var urlKey = {url_key_json};\n"
        "  var seen = typeof WeakSet !== 'undefined' ? new WeakSet() : null;\n"
        "  var seenList = [];\n"
        "  function already(el){\n"
        "    if (!el) return true;\n"
        "    if (seen) {\n"
        "      if (seen.has(el)) return true;\n"
        "      seen.add(el);\n"
        "      return false;\n"
        "    }\n"
        "    for (var i = 0; i < seenList.length; i++) {\n"
        "      if (seenList[i] === el) return true;\n"
        "    }\n"
        "    seenList.push(el);\n"
        "    return false;\n"
        "  }\n"
        "  function fire(el){\n"
        "    if (!el || already(el)) return;\n"
        "    var text = String(\n"
        "      el.getAttribute('aria-label') || el.getAttribute('title') ||\n"
        "      el.textContent || el.innerText || ''\n"
        "    ).replace(/\\s+/g, ' ').trim();\n"
        "    var payload = { event: eventName };\n"
        "    payload[textKey] = text;\n"
        "    payload[urlKey] = (window.location && window.location.href) || '';\n"
        "    window.dataLayer.push(payload);\n"
        "  }\n"
        "  function matchNode(node){\n"
        "    if (!node || node.nodeType !== 1) return null;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        if (node.matches && node.matches(selectors[i])) return node;\n"
        "      } catch (e) {}\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function scan(root){\n"
        "    var scope = root && root.querySelectorAll ? root : document;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "      try {\n"
        "        var nodes = scope.querySelectorAll(selectors[i]);\n"
        "        for (var j = 0; j < nodes.length; j++) fire(nodes[j]);\n"
        "      } catch (e) {}\n"
        "    }\n"
        "  }\n"
        "  scan(document);\n"
        "  if (typeof MutationObserver === 'undefined') return;\n"
        "  var mo = new MutationObserver(function(muts){\n"
        "    for (var i = 0; i < muts.length; i++) {\n"
        "      var added = muts[i].addedNodes || [];\n"
        "      for (var j = 0; j < added.length; j++) {\n"
        "        var n = added[j];\n"
        "        var direct = matchNode(n);\n"
        "        if (direct) fire(direct);\n"
        "        if (n && n.querySelectorAll) scan(n);\n"
        "      }\n"
        "    }\n"
        "  });\n"
        "  mo.observe(document.documentElement || document.body, {\n"
        "    childList: true, subtree: true\n"
        "  });\n"
        "})();\n"
        "</script>"
    )


def _html_parameter_from_gtm_tag(tag: Optional[Dict[str, Any]]) -> str:
    """Return the Custom HTML ``html`` parameter value from a GTM tag resource."""
    if not isinstance(tag, dict):
        return ""
    for param in tag.get("parameter") or []:
        if not isinstance(param, dict):
            continue
        if str(param.get("key") or "").strip() == "html":
            return str(param.get("value") or "")
    return ""


def _extract_selectors_from_click_source_html(html: str) -> List[str]:
    """Parse ``var selectors = [...]`` from a previously deployed click_source tag."""
    text = str(html or "")
    match = re.search(r"var\s+selectors\s*=\s*", text)
    if not match:
        return []
    try:
        parsed, _ = json.JSONDecoder().raw_decode(text[match.end() :])
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    out: List[str] = []
    for item in parsed:
        selector = str(item or "").strip()
        if selector and selector not in out:
            out.append(selector)
    return out


def _normalize_css_selector_token(selector: str) -> str:
    return str(selector or "").strip().lower().replace('"', "'")


def _gtm_gesture_family_selector_parts() -> set:
    """CSS tokens used by swipe/drag/pinch inject — must not live on click_source."""
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    parts: set = set()
    for key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
        raw = resolve_element_selector_for_heal(key, {}) or ""
        for part in str(raw).split(","):
            token = _normalize_css_selector_token(part)
            if token:
                parts.add(token)
    return parts


def _drop_gesture_selectors(selectors: List[str]) -> List[str]:
    gesture = _gtm_gesture_family_selector_parts()
    out: List[str] = []
    for item in selectors or []:
        selector = str(item or "").strip()
        if not selector:
            continue
        if _normalize_css_selector_token(selector) in gesture:
            continue
        if selector not in out:
            out.append(selector)
    return out


def _merge_gtm_click_selectors(
    existing: List[str],
    incoming: List[str],
) -> List[str]:
    """Union CSS selectors so sequential heals for the same event do not wipe prior ones."""
    from core.heal.launch.core.launch_rule_scope import is_audit_stamp_selector

    merged: List[str] = []
    for group in (existing or [], incoming or []):
        for item in group:
            selector = str(item or "").strip()
            if not selector or is_audit_stamp_selector(selector):
                continue
            if selector not in merged:
                merged.append(selector)
    return _drop_gesture_selectors(merged)


def _build_project_key(schema: Dict[str, Any], config_id: int, project: Optional[ProjectDB] = None) -> str:
    # Preferred naming: project-based key for readability
    # Example target: embedur_ai_web
    if project:
        raw_name = (
            str(project.project_name or "").strip()
            or str(project.title or "").strip()
            or str(project.project_domain_url or "").strip()
        )
        platform = str(project.project_platform or "").strip()

        name_key = _sanitize_key(raw_name)
        platform_key = _sanitize_key(platform)

        if name_key and platform_key and name_key != "na" and platform_key != "na":
            return f"{name_key}_{platform_key}"
        if name_key and name_key != "na":
            return name_key

    # Fallback to previous deterministic key if project info isn't available
    account = _sanitize_key(str(schema.get("gtm_account_id", "")))
    container = _sanitize_key(str(schema.get("gtm_container_id", "")))
    return f"{account}_{container}_cfg{config_id}"


def _auto_server_gtm_client_name(project_key: str) -> str:
    # Suffix gtm so {{Client Name}} matches the server custom trigger (contains gtm).
    return f"AA|CLI|{project_key}|gtm"


def _require_gtm_web_public_id(raw: str) -> str:
    v = (raw or "").strip()
    if not v or not GTM_WEB_PUBLIC_ID_RE.match(v):
        raise ValueError("Client-side container public ID must match GTM-XXXXX")
    return v


def _server_gtm_client_parameters(web_public_id: str, region_val: str) -> List[Dict[str, Any]]:
    return [
        {"type": "boolean", "key": "activateResponseCompression", "value": "true"},
        {"type": "boolean", "key": "activateGeoResolution", "value": "true"},
        {"type": "boolean", "key": "activateDependencyServing", "value": "true"},
        {
            "type": "list",
            "key": "allowedContainerIds",
            "list": [
                {
                    "type": "map",
                    "map": [
                        {"type": "template", "key": "containerId", "value": web_public_id},
                    ],
                }
            ],
        },
        {"type": "template", "key": "region", "value": region_val},
    ]


def _client_googtag_base_parameters(measurement_id: str) -> List[Dict[str, Any]]:
    # Web GTM googtag per Postman "Create Base Tag (Google Tag) for GA4"; tagId + send_page_view only for client-only deploy.
    return [
        {"type": "template", "key": "tagId", "value": measurement_id},
        {
            "type": "list",
            "key": "configSettingsTable",
            "list": [
                {
                    "type": "map",
                    "map": [
                        {"type": "template", "key": "parameter", "value": "send_page_view"},
                        {"type": "template", "key": "parameterValue", "value": "true"},
                    ],
                },
            ],
        },
    ]


def _parse_tagging_server_url_optional(raw: Optional[str]) -> Optional[str]:
    s = (raw or "").strip()
    if not s:
        return None
    p = urllib.parse.urlparse(s)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError(
            "Server tagging URL must be http(s) with a host, e.g. https://sgtm.example.com"
        )
    return s


def _build_container_put_tagging_server_urls_body(container_get: Dict[str, Any], urls: List[str]) -> Dict[str, Any]:
    put_body: Dict[str, Any] = {
        "name": container_get.get("name") or "Container",
        "usageContext": container_get.get("usageContext") or ["server"],
        "taggingServerUrls": urls,
    }
    fp = container_get.get("fingerprint")
    if fp is not None:
        put_body["fingerprint"] = fp
    return put_body


def _sync_put_container_tagging_server_urls(
    http_client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    urls: List[str],
) -> None:
    if not urls:
        return
    path = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
    gr = http_client.get(path, headers=headers)
    if gr.status_code != 200:
        raise RuntimeError(f"Failed to load GTM container for taggingServerUrls: {gr.status_code} {gr.text}")
    data = gr.json() if gr.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
    put_body = _build_container_put_tagging_server_urls_body(data, urls)
    pr = http_client.put(path, headers=headers, json=put_body)
    if pr.status_code not in (200, 201):
        raise RuntimeError(f"Failed to set taggingServerUrls on container: {pr.status_code} {pr.text}")
    logger.info("GTM taggingServerUrls applied container_id=%s urls=%s", container_id, urls)


async def _async_put_container_tagging_server_urls(
    http_client: httpx.AsyncClient,
    access_token: str,
    account_id: str,
    container_id: str,
    urls: List[str],
) -> None:
    if not urls:
        return
    path = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
    h = {"Authorization": f"Bearer {access_token}", "Content-Type": MIME_APPLICATION_JSON}
    gr = await http_client.get(path, headers=h)
    if gr.status_code != 200:
        raise RuntimeError(f"Failed to load GTM container for taggingServerUrls: {gr.status_code} {gr.text}")
    data = gr.json() if gr.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
    put_body = _build_container_put_tagging_server_urls_body(data, urls)
    pr = await http_client.put(path, headers=h, json=put_body)
    if pr.status_code not in (200, 201):
        raise RuntimeError(f"Failed to set taggingServerUrls on container: {pr.status_code} {pr.text}")
    logger.info("GTM configure: taggingServerUrls applied container_id=%s urls=%s", container_id, urls)


def _execute_gtm_implementation_with_db_update(
    implementation_id: str,
    config_id: int,
    heal_context: Optional[Dict[str, Any]] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    project_id: Optional[int] = None,
) -> str:
    db = Session(engine)
    logs: List[Dict[str, Any]] = []
    total_steps = 8
    steps = [
        _gtm_step("validate_auth", LABEL_VALIDATE_AUTHENTICATION, LABEL_VALIDATE_OAUTH_REFRESH_TOKEN_FLOW),
        _gtm_step("verify_workspace", LABEL_VERIFY_WORKSPACE, MSG_VALIDATE_GTM_ACCOUNT_CONTAINER_WORKSPACE_ACCESS),
        _gtm_step("create_variable", LABEL_CREATE_DATA_LAYER_VARIABLES, MSG_CREATE_REQUIRED_DATA_LAYER_VARIABLES_IN_GTM),
        _gtm_step("create_trigger", LABEL_CREATE_TRIGGERS, LABEL_CREATE_CUSTOM_EVENT_TRIGGERS_IN_GTM),
        _gtm_step(
            "create_base_googtag",
            LABEL_CREATE_BASE_GOOGLE_TAG,
            MSG_CREATE_GOOGLE_TAG_GOOGTAG_FOR_GA4_WITH_ALL_PAGES_TRIGGER,
        ),
        _gtm_step("create_tag", LABEL_CREATE_GA4_TAGS, LABEL_CREATE_GA4_EVENT_TAGS_IN_GTM),
        _gtm_step("create_version", LABEL_CREATE_VERSION, LABEL_CREATE_GTM_CONTAINER_VERSION),
        _gtm_step("publish_version", LABEL_PUBLISH_VERSION, LABEL_PUBLISH_GTM_CONTAINER_VERSION),
    ]

    heal_run_logger = None
    try:
        from core.heal.run_logger import HealRunLogger

        heal_run_logger = HealRunLogger(
            "deploy",
            platform="gtm",
            property_id="",
            correlation_id=str(
                (heal_context or {}).get("correlation_id")
                or (heal_context or {}).get("heal_id")
                or implementation_id
                or ""
            ),
            config_id=config_id,
            implementation_id=implementation_id,
        )
        heal_run_logger.log_plan(
            {
                "scenario_ids": list((heal_context or {}).get("scenario_ids") or []),
                "categories": list((heal_context or {}).get("categories") or []),
                "issue_types": list((heal_context or {}).get("issue_types") or []),
                "row_keys": list((heal_context or {}).get("row_keys") or []),
            }
        )
    except Exception as heal_log_exc:  # noqa: BLE001
        logger.warning("GTM heal run logger unavailable: %s", heal_log_exc)
        heal_run_logger = None

    def _gtm_log(level: str, message: str) -> Dict[str, str]:
        """Local shadow — mirrors module helper into the per-run heal file."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "message": message,
        }
        if heal_run_logger is not None:
            try:
                if level == "ERROR":
                    heal_run_logger.log_error(message)
                else:
                    heal_run_logger.note(f"[{level}] {message}")
            except Exception:  # noqa: BLE001
                pass
        return entry

    try:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return

        schema = json.loads(config.auto_tag_schema_details or "{}")
        # App Integrations is the SoT for GTM OAuth + container connection.
        try:
            from core.configuration.platform_credentials import (
                get_connected_credentials,
                log_heal_connection,
                merge_schema_with_integration,
            )

            _gtm_creds = get_connected_credentials(db, "gtm")
            log_heal_connection(
                "gtm",
                _gtm_creds,
                phase="gtm_heal_executor",
                extra={
                    "config_id": config_id,
                    "project_id": getattr(config, "project_id", None),
                },
            )
            if _gtm_creds:
                schema = merge_schema_with_integration(schema, _gtm_creds)
            else:
                logger.warning(
                    "GTM heal: App Integrations gtm not connected (config_id=%s)",
                    config_id,
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("GTM heal: App Integrations merge failed: %s", exc)
        project = db.get(ProjectDB, config.project_id) if config.project_id else None
        account_id = str(schema.get("gtm_account_id", "")).strip()
        container_id = str(schema.get("gtm_container_id", "")).strip()
        logger.info(
            "GTM heal connection resolved: account_id=%s container_id=%s "
            "has_oauth=%s (config_id=%s)",
            (account_id[:8] + "…") if len(account_id) > 8 else account_id,
            (container_id[:8] + "…") if len(container_id) > 8 else container_id,
            bool(
                str(schema.get("gtm_client_id") or "").strip()
                and str(schema.get("gtm_client_secret") or "").strip()
                and str(schema.get("gtm_refresh_token") or "").strip()
            ),
            config_id,
        )
        if heal_run_logger is not None and container_id:
            heal_run_logger.note(f"container_id={container_id} account_id={account_id}")
            heal_run_logger.note(
                "app_integrations_gtm="
                + ("connected" if str(schema.get("gtm_client_id") or "").strip() else "missing")
            )
        workspace_id = str(schema.get("gtm_workspace_id", "")).strip()
        client_id = str(schema.get("gtm_client_id", "")).strip()
        client_secret = str(schema.get("gtm_client_secret", "")).strip()
        refresh_token = str(schema.get("gtm_refresh_token", "")).strip()
        measurement_id = str(schema.get("gtm_measurement_id", "")).strip()
        deploy_type = str(schema.get("gtm_deploy_type", "client")).strip().lower()
        if not client_id or not client_secret or not refresh_token:
            raise RuntimeError(
                "GTM integration is not connected. Open Configuration → App Integrations "
                "to connect Google Tag Manager, then retry."
            )
        if deploy_type not in ("client", "server"):
            deploy_type = "client"
        deploy_type_label = "Server Side GTM Deploy" if deploy_type == "server" else "Client Side GTM Deploy"
        if deploy_type == "server":
            total_steps = 9
            steps = [
                _gtm_step("validate_auth", LABEL_VALIDATE_AUTHENTICATION, LABEL_VALIDATE_OAUTH_REFRESH_TOKEN_FLOW),
                _gtm_step("verify_workspace", LABEL_VERIFY_WORKSPACE, MSG_VALIDATE_GTM_ACCOUNT_CONTAINER_WORKSPACE_ACCESS),
                _gtm_step(
                    "configure_server_container",
                    LABEL_SERVER_CONTAINER,
                    MSG_VERIFY_SERVER_GTM_CONTAINER_AND_APPLY_TAGGING_SERVER_URL_TAG,
                ),
                _gtm_step("ensure_server_client", LABEL_VERIFY_CREATE_SERVER_CLIENT, MSG_FETCH_SERVER_CLIENT_LIST_AND_CREATE_GTM_CLIENT_WHEN_MISSING),
                _gtm_step(
                    "create_builtin_variable",
                    LABEL_CREATE_BUILT_IN_VARIABLES,
                    MSG_ENABLE_CLIENT_NAME_AND_VISITOR_REGION_BUILT_IN_VARIABLES,
                ),
                _gtm_step("create_custom_trigger", LABEL_CREATE_CUSTOM_TRIGGER, LABEL_CREATE_SERVER_GTM_CUSTOM_TRIGGER),
                _gtm_step("create_server_ga4_tag", LABEL_CREATE_GA4_TAGS, LABEL_CREATE_SERVER_GTM_GA4_TAG_SGTMGAAW),
                _gtm_step("create_version", LABEL_CREATE_VERSION, LABEL_CREATE_GTM_CONTAINER_VERSION),
                _gtm_step("publish_version", LABEL_PUBLISH_VERSION, LABEL_PUBLISH_GTM_CONTAINER_VERSION),
            ]
        project_key = _build_project_key(schema, config_id, project)

        if not workspace_id:
            workspace_id = "1"

        logs.append(_gtm_log("INFO", f"Starting {deploy_type_label} implementation"))
        _save_gtm_progress(db, config, status="running", current_step=0, total_steps=total_steps, steps=steps, logs=logs)

        # Step 1: auth
        steps[0] = _gtm_step("validate_auth", LABEL_VALIDATE_AUTHENTICATION, LABEL_VALIDATE_OAUTH_REFRESH_TOKEN_FLOW, "running")
        _save_gtm_progress(db, config, status="running", current_step=1, total_steps=total_steps, steps=steps, logs=logs)
        access_token = _token_from_refresh(client_id, client_secret, refresh_token)
        logs.append(_gtm_log("SUCCESS", "OAuth token generated successfully"))
        steps[0] = _gtm_step("validate_auth", LABEL_VALIDATE_AUTHENTICATION, LABEL_VALIDATE_OAUTH_REFRESH_TOKEN_FLOW, "completed")
        _save_gtm_progress(db, config, status="running", current_step=1, total_steps=total_steps, steps=steps, logs=logs)

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": MIME_APPLICATION_JSON,
        }
        base = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}/workspaces/{workspace_id}"

        with httpx.Client(timeout=gtm_http_timeout()) as client:
            # Server GTM: single trigger + single GA4 tag; no Define Goals catalog.
            event_definitions: List[Dict[str, Any]] = []
            if deploy_type != "server":
                complete_details = (
                    db.exec(
                        select(ProjectCompleteDetailsDB).where(
                            ProjectCompleteDetailsDB.project_id == config.project_id,
                            ProjectCompleteDetailsDB.is_active == True,
                        )
                    ).first()
                    if config.project_id
                    else None
                )
                project_data = (
                    complete_details.project_data
                    if complete_details and isinstance(complete_details.project_data, dict)
                    else {}
                )
                scoped_override = heal_context.get("scoped_project_data") if isinstance(heal_context, dict) else None
                if isinstance(scoped_override, dict):
                    effective_project_data = resolve_scoped_project_data_for_heal(
                        scoped_override,
                        heal_context or {},
                    )
                else:
                    effective_project_data = resolve_scoped_project_data_for_heal(
                        project_data,
                        heal_context or {},
                    )
                event_definitions = build_gtm_event_definitions_from_project_data(effective_project_data)
                raw_heal_rows = list((heal_context or {}).get("heal_rows") or [])
                # Stamp GTM blueprint contracts onto rows that lack expected_contract
                # so heal works without saved Define Goals (same as Launch enrich path).
                from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform

                stamped_heal_rows = stamp_heal_rows_for_platform(
                    raw_heal_rows,
                    platform="gtm",
                )
                if isinstance(heal_context, dict) and stamped_heal_rows:
                    heal_context["heal_rows"] = stamped_heal_rows
                heal_row_defs = build_gtm_event_definitions_from_heal_rows(stamped_heal_rows)
                if not event_definitions:
                    event_definitions = list(heal_row_defs)
                elif heal_row_defs:
                    # Merge heal-row events (e.g. toast_notifications) so a Define Goals
                    # catalog that only has cta_click still deploys the healed event's
                    # trigger + GA4 tag + visibility/click source.
                    existing = {
                        str(ed.get("event_name") or "").strip().lower()
                        for ed in event_definitions
                        if isinstance(ed, dict)
                    }
                    for ed in heal_row_defs:
                        if not isinstance(ed, dict):
                            continue
                        name = str(ed.get("event_name") or "").strip().lower()
                        if name and name not in existing:
                            event_definitions.append(ed)
                            existing.add(name)
                event_definitions = _ensure_gtm_scroll_percent_parameters(event_definitions)
                event_definitions = _ensure_gtm_click_link_parameters(event_definitions)
                if not event_definitions:
                    raise RuntimeError(
                        "No deployable GTM events found from Define Goals. "
                        "Please complete Define Goals and ensure events have datalayer_event_name and dimensions have data_layer_path."
                    )

            heal_ctx = heal_context or {}
            deploy_manifest = new_deploy_manifest(
                issue_types=heal_ctx.get("issue_types"),
                categories=heal_ctx.get("categories"),
                deploy_all_goals=bool(heal_ctx.get("deploy_all_goals")),
                row_keys=heal_ctx.get("row_keys"),
                healed_by_email=actor_email,
                healed_by_user_id=actor_user_id,
                event_names=[
                    str(e.get("event_name", "")).strip()
                    for e in event_definitions
                    if str(e.get("event_name", "")).strip()
                ],
            )

            # Step 2: workspace verification (auto-resolve or create when prior workspace was published/deleted)
            steps[1] = _gtm_step("verify_workspace", LABEL_VERIFY_WORKSPACE, MSG_VALIDATE_GTM_ACCOUNT_CONTAINER_WORKSPACE_ACCESS, "running")
            _save_gtm_progress(db, config, status="running", current_step=2, total_steps=total_steps, steps=steps, logs=logs)
            original_workspace_id = workspace_id
            workspace_name = str(schema.get("gtm_workspace_name") or "").strip()
            workspace_id, created_workspace = resolve_or_create_deploy_workspace(
                client,
                headers,
                account_id,
                container_id,
                preferred_workspace_id=workspace_id,
                preferred_workspace_name=workspace_name or None,
            )
            base = workspace_api_base(account_id, container_id, workspace_id)
            ws_resp = _gtm_request_with_retry(
                client,
                "GET",
                base,
                headers=headers,
            )
            if ws_resp.status_code != 200:
                workspace_id = create_container_workspace(
                    client,
                    headers,
                    account_id,
                    container_id,
                    name=workspace_name or None,
                )
                created_workspace = True
                base = workspace_api_base(account_id, container_id, workspace_id)
                ws_resp = _gtm_request_with_retry(
                    client,
                    "GET",
                    base,
                    headers=headers,
                )
                if ws_resp.status_code != 200:
                    raise RuntimeError(
                        f"Workspace verification failed: {ws_resp.status_code} {ws_resp.text}"
                    )
            if workspace_id != original_workspace_id or created_workspace:
                persist_workspace_on_config(config, workspace_id)
                schema["gtm_workspace_id"] = workspace_id
                deploy_manifest["workspace_id_used"] = workspace_id
                db.add(config)
                db.commit()
                if created_workspace:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"Previous GTM workspace unavailable; created new workspace {workspace_id}",
                        )
                    )
                else:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"Previous GTM workspace unavailable; using workspace {workspace_id}",
                        )
                    )
            logs.append(_gtm_log("SUCCESS", "Workspace verified successfully"))
            steps[1] = _gtm_step("verify_workspace", LABEL_VERIFY_WORKSPACE, MSG_VALIDATE_GTM_ACCOUNT_CONTAINER_WORKSPACE_ACCESS, "completed")
            _save_gtm_progress(db, config, status="running", current_step=2, total_steps=total_steps, steps=steps, logs=logs)

            # Phase 3.1 — capture live container version before workspace mutations.
            try:
                live_version_id = get_live_container_version_id(
                    client, headers, account_id, container_id
                )
                if live_version_id:
                    set_publish_pre_snapshot(
                        deploy_manifest,
                        version_id=live_version_id,
                        environment="live",
                    )
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"GTM pre_snapshot captured (live version {live_version_id})",
                        )
                    )
            except Exception:  # noqa: BLE001 — snapshot is best-effort
                logger.debug("GTM pre_snapshot capture skipped", exc_info=True)

            if deploy_type == "server":
                # Step 3: server container (verify + taggingServerUrls)
                steps[2] = _gtm_step(
                    "configure_server_container",
                    LABEL_SERVER_CONTAINER,
                    MSG_VERIFY_SERVER_GTM_CONTAINER_AND_APPLY_TAGGING_SERVER_URL_TAG,
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)
                container_resource_url = (
                    f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
                )
                cverify = _gtm_request_with_retry(client, "GET", container_resource_url, headers=headers)
                if cverify.status_code != 200:
                    raise RuntimeError(
                        f"Server GTM container verification failed: {cverify.status_code} {cverify.text}"
                    )
                logs.append(
                    _gtm_log(
                        "SUCCESS",
                        f"Server GTM container verified (containerId={container_id})",
                    )
                )
                try:
                    tagging_impl = _parse_tagging_server_url_optional(str(schema.get("gtm_server_tagging_url") or ""))
                except ValueError as ve:
                    raise RuntimeError(str(ve)) from ve
                tagging_urls_updated = False
                if tagging_impl:
                    _sync_put_container_tagging_server_urls(
                        client, headers, account_id, container_id, [tagging_impl]
                    )
                    tagging_urls_updated = True
                    logs.append(
                        _gtm_log("SUCCESS", f"taggingServerUrls set on server container: {tagging_impl}")
                    )
                else:
                    logs.append(_gtm_log("INFO", "No server tagging URL in config; taggingServerUrls unchanged"))
                steps[2] = _gtm_step(
                    "configure_server_container",
                    LABEL_SERVER_CONTAINER,
                    MSG_VERIFY_SERVER_GTM_CONTAINER_AND_APPLY_TAGGING_SERVER_URL_TAG,
                    "completed",
                    result={
                        "container_id": container_id,
                        "tagging_server_url": tagging_impl,
                        "tagging_server_urls_updated": tagging_urls_updated,
                    },
                )
                _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

                try:
                    web_pub_impl = _require_gtm_web_public_id(str(schema.get("gtm_web_container_public_id", "") or ""))
                except ValueError as ve:
                    raise RuntimeError(str(ve)) from ve
                server_client_name = _auto_server_gtm_client_name(project_key)
                region_val = (
                    str(schema.get("gtm_server_client_region", "") or "").strip()
                    or GTM_SERVER_CLIENT_REGION_DEFAULT
                )
                param_list_impl = _server_gtm_client_parameters(web_pub_impl, region_val)
                logger.info(
                    "GTM server implement: ensure server client name=%s allowed_web_public_id=%s",
                    server_client_name,
                    web_pub_impl,
                )

                # Step 4: list/create server GTM client
                steps[3] = _gtm_step(
                    "ensure_server_client",
                    LABEL_VERIFY_CREATE_SERVER_CLIENT,
                    MSG_FETCH_SERVER_CLIENT_LIST_AND_CREATE_GTM_CLIENT_WHEN_MISSING,
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)
                clients_resp = _gtm_request_with_retry(client, "GET", f"{base}/clients", headers=headers)
                if clients_resp.status_code != 200:
                    raise RuntimeError(f"Failed to list server clients: {clients_resp.status_code} {clients_resp.text}")
                existing_clients = clients_resp.json().get("client", []) or []
                existing_client = next(
                    (
                        c
                        for c in existing_clients
                        if str(c.get("name", "")).strip().lower() == server_client_name.lower()
                    ),
                    None,
                )
                server_client_created = False
                server_client_updated = False
                server_client_id = str(existing_client.get("clientId", "")).strip() if existing_client else ""
                if not existing_client:
                    create_client_payload = {
                        "name": server_client_name,
                        "type": "gtm_client",
                        "parameter": param_list_impl,
                    }
                    create_client_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/clients",
                        headers=headers,
                        json_body=create_client_payload,
                    )
                    if create_client_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Failed to create server GTM client: {create_client_resp.status_code} {create_client_resp.text}"
                        )
                    server_client_id = str(create_client_resp.json().get("clientId", "")).strip()
                    server_client_created = True
                else:
                    if not server_client_id:
                        raise RuntimeError("Existing server GTM client missing clientId in API response")
                    put_payload_impl: Dict[str, Any] = {
                        "name": server_client_name,
                        "type": "gtm_client",
                        "parameter": param_list_impl,
                    }
                    fp_impl = existing_client.get("fingerprint")
                    if fp_impl is not None and str(fp_impl).strip():
                        put_payload_impl["fingerprint"] = str(fp_impl)
                    put_client_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/clients/{server_client_id}",
                        headers=headers,
                        json_body=put_payload_impl,
                    )
                    if put_client_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Failed to update server GTM client: {put_client_resp.status_code} {put_client_resp.text}"
                        )
                    server_client_updated = True
                logs.append(
                    _gtm_log(
                        "SUCCESS",
                        f"Server client ready: {server_client_name} (created={server_client_created}, updated={server_client_updated}, web_public_id={web_pub_impl})",
                    )
                )
                steps[3] = _gtm_step(
                    "ensure_server_client",
                    LABEL_VERIFY_CREATE_SERVER_CLIENT,
                    MSG_FETCH_SERVER_CLIENT_LIST_AND_CREATE_GTM_CLIENT_WHEN_MISSING,
                    "completed",
                    result={
                        "client_name": server_client_name,
                        "client_id": server_client_id,
                        "created": server_client_created,
                        "updated": server_client_updated,
                        "web_container_public_id": web_pub_impl,
                        "existing_count": len(existing_clients),
                    },
                )
                _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)

                # Read existing triggers/tags once for upsert (single custom trigger + single GA4 tag).
                existing_triggers_by_name: Dict[str, Dict[str, Any]] = {}
                trigs_list_resp = _gtm_request_with_retry(client, "GET", f"{base}/triggers", headers=headers)
                if trigs_list_resp.status_code == 200:
                    for item in trigs_list_resp.json().get("trigger", []) or []:
                        name = str(item.get("name", "")).strip()
                        if name:
                            existing_triggers_by_name[name] = item

                existing_tags_by_name: Dict[str, Dict[str, Any]] = {}
                tags_list_resp = _gtm_request_with_retry(client, "GET", f"{base}/tags", headers=headers)
                if tags_list_resp.status_code == 200:
                    for item in tags_list_resp.json().get("tag", []) or []:
                        name = str(item.get("name", "")).strip()
                        if name:
                            existing_tags_by_name[name] = item

                created_triggers = 0
                updated_triggers = 0

                # Step 5: enable built-ins used by server client (Client Name trigger + Visitor Region in client region field).
                steps[4] = _gtm_step(
                    "create_builtin_variable",
                    LABEL_CREATE_BUILT_IN_VARIABLES,
                    MSG_ENABLE_CLIENT_NAME_AND_VISITOR_REGION_BUILT_IN_VARIABLES,
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)
                built_in_payload = {"type": "clientName", "name": "Client Name"}
                built_in_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/built_in_variables",
                    headers=headers,
                    json_body=built_in_payload,
                )
                built_in_created = built_in_resp.status_code in [200, 201]
                if not built_in_created:
                    built_in_error_text = (built_in_resp.text or "").lower()
                    if "already" not in built_in_error_text:
                        raise RuntimeError(
                            f"Built-in variable creation failed: {built_in_resp.status_code} {built_in_resp.text}"
                        )
                logs.append(_gtm_log("SUCCESS", "Built-in variable 'Client Name' is ready"))
                # Region field on the server client uses {{Visitor Region}}; enable that built-in or publish validation may fail.
                built_in_region_payload = {"type": "visitorRegion", "name": "Visitor Region"}
                built_in_region_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/built_in_variables",
                    headers=headers,
                    json_body=built_in_region_payload,
                )
                built_in_region_ok = built_in_region_resp.status_code in [200, 201]
                if not built_in_region_ok:
                    region_err = (built_in_region_resp.text or "").lower()
                    if "already" not in region_err:
                        raise RuntimeError(
                            f"Built-in variable Visitor Region failed: {built_in_region_resp.status_code} {built_in_region_resp.text}"
                        )
                logs.append(_gtm_log("SUCCESS", "Built-in variable 'Visitor Region' is ready"))
                steps[4] = _gtm_step(
                    "create_builtin_variable",
                    LABEL_CREATE_BUILT_IN_VARIABLES,
                    MSG_ENABLE_CLIENT_NAME_AND_VISITOR_REGION_BUILT_IN_VARIABLES,
                    "completed",
                    result={"created": built_in_created, "visitor_region": built_in_region_ok},
                )
                _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)

                # Step 6: create custom trigger (single)
                steps[5] = _gtm_step("create_custom_trigger", LABEL_CREATE_CUSTOM_TRIGGER, LABEL_CREATE_SERVER_GTM_CUSTOM_TRIGGER, "running")
                _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)
                custom_trigger_name = f"AA|TRG|{project_key}|server_custom"
                custom_trigger_payload = {
                    "name": custom_trigger_name,
                    "type": "always",
                    "filter": [
                        {
                            "type": "contains",
                            "parameter": [
                                {"type": "template", "key": "arg0", "value": "{{Client Name}}"},
                                {"type": "template", "key": "arg1", "value": "gtm"},
                            ],
                        }
                    ],
                }
                existing_custom = existing_triggers_by_name.get(custom_trigger_name)
                if existing_custom and existing_custom.get("triggerId"):
                    custom_trigger_id = str(existing_custom.get("triggerId"))
                    custom_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/triggers/{custom_trigger_id}",
                        headers=headers,
                        json_body=custom_trigger_payload,
                    )
                    if custom_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Custom trigger update failed: {custom_resp.status_code} {custom_resp.text}")
                    updated_triggers += 1
                    custom_trigger_created = False
                    record_updated(
                        deploy_manifest,
                        "triggers",
                        custom_trigger_id,
                        custom_trigger_name,
                        event_name="server_custom",
                    )
                else:
                    custom_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/triggers",
                        headers=headers,
                        json_body=custom_trigger_payload,
                    )
                    if custom_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Custom trigger creation failed: {custom_resp.status_code} {custom_resp.text}")
                    custom_trigger_id = str(custom_resp.json().get("triggerId", ""))
                    created_triggers += 1
                    custom_trigger_created = True
                    record_created(
                        deploy_manifest,
                        "triggers",
                        custom_trigger_id,
                        custom_trigger_name,
                        event_name="server_custom",
                    )
                logs.append(_gtm_log("SUCCESS", "Server custom trigger is ready"))
                steps[5] = _gtm_step(
                    "create_custom_trigger",
                    LABEL_CREATE_CUSTOM_TRIGGER,
                    LABEL_CREATE_SERVER_GTM_CUSTOM_TRIGGER,
                    "completed",
                    result={"trigger_id": custom_trigger_id, "created": custom_trigger_created},
                )
                _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)

                # Step 7: single GA4 tag (sgtmgaaw) on custom trigger only
                steps[6] = _gtm_step("create_server_ga4_tag", LABEL_CREATE_GA4_TAGS, LABEL_CREATE_SERVER_GTM_GA4_TAG_SGTMGAAW, "running")
                _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)
                created_tags = 0
                updated_tags = 0
                single_ga4_tag_name = f"AA|TAG|{project_key}|server_GA4"
                tag_payload = {
                    "name": single_ga4_tag_name,
                    "type": "sgtmgaaw",
                    "parameter": [
                        {"type": "boolean", "key": "redactVisitorIp", "value": "false"},
                        {"type": "template", "key": "epToIncludeDropdown", "value": "all"},
                        {"type": "template", "key": "upToIncludeDropdown", "value": "all"},
                        {"type": "template", "key": "measurementId", "value": measurement_id},
                    ],
                    "firingTriggerId": [custom_trigger_id] if custom_trigger_id else [],
                    "tagFiringOption": "oncePerEvent",
                }
                existing_tag = existing_tags_by_name.get(single_ga4_tag_name)
                if existing_tag and existing_tag.get("tagId"):
                    tag_id = str(existing_tag.get("tagId"))
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{tag_id}",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Server GA4 tag update failed: {tag_resp.status_code} {tag_resp.text}")
                    updated_tags += 1
                    record_updated(
                        deploy_manifest,
                        "tags",
                        tag_id,
                        single_ga4_tag_name,
                        event_name="server_ga4",
                    )
                else:
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/tags",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Server GA4 tag creation failed: {tag_resp.status_code} {tag_resp.text}")
                    new_server_tag_id = str(tag_resp.json().get("tagId", "")).strip()
                    record_created(
                        deploy_manifest,
                        "tags",
                        new_server_tag_id,
                        single_ga4_tag_name,
                        event_name="server_ga4",
                    )
                    created_tags += 1
                logs.append(_gtm_log("SUCCESS", f"Server GA4 tag synced: created {created_tags}, updated {updated_tags}"))
                steps[6] = _gtm_step(
                    "create_server_ga4_tag",
                    LABEL_CREATE_GA4_TAGS,
                    LABEL_CREATE_SERVER_GTM_GA4_TAG_SGTMGAAW,
                    "completed",
                    result={"tags_created": created_tags, "tags_updated": updated_tags, "tag_name": single_ga4_tag_name},
                )
                _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)

                # Step 8: create container version
                steps[7] = _gtm_step("create_version", LABEL_CREATE_VERSION, LABEL_CREATE_GTM_CONTAINER_VERSION, "running")
                _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
                version_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}:create_version",
                    headers=headers,
                    json_body={"name": f"Auto Analytics Server GTM Deploy {int(time.time())}"},
                )
                if version_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Version creation failed: {version_resp.status_code} {version_resp.text}")
                version_data = version_resp.json() if version_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
                if isinstance(version_data, dict) and version_data.get("compilerError") is True:
                    logs.append(
                        _gtm_log(
                            "WARNING",
                            "GTM create_version set compilerError=true; continuing to publish. If publish fails, open the container in Tag Manager and fix any workspace issues.",
                        )
                    )
                container_version = version_data.get("containerVersion", {}) if isinstance(version_data, dict) else {}
                if not isinstance(container_version, dict):
                    container_version = {}
                new_ws = (
                    str(version_data.get("newWorkspacePath") or "").strip()
                    if isinstance(version_data, dict)
                    else ""
                )
                if new_ws:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"GTM created a new default workspace after versioning: {new_ws}. Update workspace ID in config before the next deploy if needed.",
                        )
                    )
                version_id = str(container_version.get("containerVersionId", "")).strip()
                if not version_id:
                    version_path = str(container_version.get("path", "")).strip()
                    if version_path:
                        version_id = version_path.split("/")[-1]
                if not version_id:
                    raise RuntimeError("Version creation succeeded but version id not found in response")
                publish_paths = _gtm_publish_rel_candidates(
                    container_version, account_id, container_id, version_id
                )
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM publish candidate paths: {publish_paths}",
                    )
                )
                logs.append(_gtm_log("SUCCESS", f"Container version created: {version_id}"))
                steps[7] = _gtm_step(
                    "create_version",
                    LABEL_CREATE_VERSION,
                    LABEL_CREATE_GTM_CONTAINER_VERSION,
                    "completed",
                    result={"version_id": version_id, "publish_paths": publish_paths},
                )
                _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)

                # Step 9: publish version (fallback paths + try without fingerprint before with)
                steps[8] = _gtm_step("publish_version", LABEL_PUBLISH_VERSION, LABEL_PUBLISH_GTM_CONTAINER_VERSION, "running")
                _save_gtm_progress(db, config, status="running", current_step=9, total_steps=total_steps, steps=steps, logs=logs)
                publish_resp = _gtm_request_publish_container_version(
                    client,
                    headers,
                    container_version,
                    account_id,
                    container_id,
                    version_id,
                    rels=publish_paths,
                )
                if publish_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Publish failed: {publish_resp.status_code} {publish_resp.text}")
                logs.append(_gtm_log("SUCCESS", f"Published container version: {version_id}"))
                steps[8] = _gtm_step(
                    "publish_version",
                    LABEL_PUBLISH_VERSION,
                    LABEL_PUBLISH_GTM_CONTAINER_VERSION,
                    "completed",
                    result={"published_version_id": version_id},
                )
                _save_gtm_progress(db, config, status="running", current_step=9, total_steps=total_steps, steps=steps, logs=logs)
                finalize_deploy_workspace_after_publish(
                    config,
                    workspace_id_used=workspace_id,
                    version_data=version_data if isinstance(version_data, dict) else {},
                    deploy_manifest=deploy_manifest,
                )
                if deploy_manifest.get("post_publish_workspace_id"):
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"GTM active workspace saved as {deploy_manifest['post_publish_workspace_id']}",
                        )
                    )

                results = {
                    "deploy_type": deploy_type,
                    "deploy_type_label": deploy_type_label,
                    "property_name": "GTM Server Container",
                    "property_id": container_id,
                    "extensions_count": 0,
                    "data_elements_count": 0,
                    "rules_count": created_triggers,
                    "environments_count": 1,
                    "head_tag_scripts": {},
                    "tags_count": created_tags,
                    "tags_updated": updated_tags,
                    "triggers_updated": updated_triggers,
                    "variables_updated": 0,
                    "events_covered": 0,
                    "published_version_id": version_id,
                    "server_client_name": server_client_name,
                    "deploy_manifest": deploy_manifest,
                }
                logs.append(_gtm_log("SUCCESS", "Server Side GTM deploy implementation completed successfully"))
                append_gtm_heal_history(
                    config,
                    implementation_id,
                    deploy_manifest,
                    actor_email=actor_email,
                    actor_user_id=actor_user_id,
                )
                _save_gtm_progress(
                    db,
                    config,
                    status="completed",
                    current_step=total_steps,
                    total_steps=total_steps,
                    steps=steps,
                    logs=logs,
                    results=results,
                )
                if heal_run_logger is not None:
                    try:
                        heal_run_logger.log_manifest(deploy_manifest)
                        heal_run_logger.finish(
                            {
                                "deploy_type": "server",
                                "container_id": container_id,
                                "version_id": version_id,
                            },
                            success=True,
                        )
                    except Exception:  # noqa: BLE001
                        pass
                return

            # Step 3: create all required variables
            steps[2] = _gtm_step("create_variable", LABEL_CREATE_DATA_LAYER_VARIABLES, MSG_CREATE_REQUIRED_DATA_LAYER_VARIABLES_IN_GTM, "running")
            _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

            # path -> variable name
            variable_map: Dict[str, str] = {}
            variable_id_map: Dict[str, str] = {}
            unique_paths = sorted(
                {
                    path
                    for event_def in event_definitions
                    for path in event_def["parameters"].values()
                }
            )

            # Existing variables by name (for deterministic upsert)
            existing_variables_by_name: Dict[str, Dict[str, Any]] = {}
            vars_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/variables",
                headers=headers,
            )
            if vars_list_resp.status_code == 200:
                for item in vars_list_resp.json().get("variable", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_variables_by_name[name] = item

            created_variables = 0
            updated_variables = 0
            for path in unique_paths:
                var_name = f"AA|DLV|{project_key}|{_sanitize_dlv_path(path)}"
                if deploy_type == "server":
                    variable_payload = {
                        "name": var_name,
                        "type": "ed",
                        "parameter": [
                            {"type": "boolean", "key": "setDefaultValue", "value": "false"},
                            {"type": "template", "key": "keyPath", "value": path},
                        ],
                    }
                else:
                    variable_payload = {
                        "name": var_name,
                        "type": "v",
                        "parameter": [
                            {"type": "integer", "key": "dataLayerVersion", "value": "2"},
                            {"type": "boolean", "key": "setDefaultValue", "value": "false"},
                            {"type": "template", "key": "name", "value": path},
                        ],
                    }

                existing_var = existing_variables_by_name.get(var_name)
                if existing_var and existing_var.get("variableId"):
                    variable_id = str(existing_var.get("variableId"))
                    var_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/variables/{variable_id}",
                        headers=headers,
                        json_body=variable_payload,
                    )
                    if var_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Variable update failed for {path}: {var_resp.status_code} {var_resp.text}")
                    updated_variables += 1
                    variable_map[path] = var_name
                    variable_id_map[path] = variable_id
                    record_updated(
                        deploy_manifest,
                        "variables",
                        variable_id,
                        var_name,
                    )
                    logs.append(_gtm_log("INFO", f"Variable updated for path '{path}'"))
                    continue

                var_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/variables",
                    headers=headers,
                    json_body=variable_payload,
                )
                if var_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Variable creation failed for {path}: {var_resp.status_code} {var_resp.text}")
                new_variable_id = str(var_resp.json().get("variableId", ""))
                variable_map[path] = var_name
                variable_id_map[path] = new_variable_id
                record_created(
                    deploy_manifest,
                    "variables",
                    new_variable_id,
                    var_name,
                    datalayer_path=path,
                )
                created_variables += 1
                logs.append(_gtm_log("INFO", f"Variable created for path '{path}'"))

            logs.append(_gtm_log("SUCCESS", f"Variables synced: created {created_variables}, updated {updated_variables}"))
            steps[2] = _gtm_step(
                "create_variable",
                LABEL_CREATE_DATA_LAYER_VARIABLES,
                MSG_CREATE_REQUIRED_DATA_LAYER_VARIABLES_IN_GTM,
                "completed",
                result={"variables_created": created_variables, "variables_updated": updated_variables},
            )
            _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

            # Step 4: create triggers for all events
            steps[3] = _gtm_step("create_trigger", LABEL_CREATE_TRIGGERS, LABEL_CREATE_CUSTOM_EVENT_TRIGGERS_IN_GTM, "running")
            _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)
            trigger_map: Dict[str, str] = {}

            # Existing triggers by name (for deterministic upsert)
            existing_triggers_by_name: Dict[str, Dict[str, Any]] = {}
            trigs_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/triggers",
                headers=headers,
            )
            if trigs_list_resp.status_code == 200:
                for item in trigs_list_resp.json().get("trigger", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_triggers_by_name[name] = item

            created_triggers = 0
            updated_triggers = 0
            for event_def in event_definitions:
                event_name = str(event_def["event_name"])
                trigger_name = f"AA|TRG|{project_key}|{_sanitize_key(event_name)}"
                trigger_event_name = _gtm_trigger_event_name(event_name)
                trigger_payload = {
                    "name": trigger_name,
                    "type": "customEvent",
                    "customEventFilter": [
                        {
                            "type": "equals",
                            "parameter": [
                                {"type": "template", "key": "arg0", "value": "{{_event}}"},
                                {"type": "template", "key": "arg1", "value": trigger_event_name},
                            ],
                        }
                    ],
                }

                existing_trigger = existing_triggers_by_name.get(trigger_name)
                if existing_trigger and existing_trigger.get("triggerId"):
                    trigger_id = str(existing_trigger.get("triggerId"))
                    trig_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/triggers/{trigger_id}",
                        headers=headers,
                        json_body=trigger_payload,
                    )
                    if trig_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Trigger update failed for {event_name}: {trig_resp.status_code} {trig_resp.text}")
                    updated_triggers += 1
                    trigger_map[event_name] = trigger_id
                    record_updated(
                        deploy_manifest,
                        "triggers",
                        trigger_id,
                        trigger_name,
                        event_name=event_name,
                        prior_state=dict(existing_trigger),
                    )
                    logs.append(_gtm_log("INFO", f"Trigger updated for event '{event_name}'"))
                    continue

                trig_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/triggers",
                    headers=headers,
                    json_body=trigger_payload,
                )
                if trig_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Trigger creation failed for {event_name}: {trig_resp.status_code} {trig_resp.text}")
                trigger_id = str(trig_resp.json().get("triggerId", ""))
                trigger_map[event_name] = trigger_id
                record_created(
                    deploy_manifest,
                    "triggers",
                    trigger_id,
                    trigger_name,
                    event_name=event_name,
                )
                created_triggers += 1
                logs.append(_gtm_log("INFO", f"Trigger created for event '{event_name}'"))

            pageview_trigger_name = f"AA|TRG|{project_key}|all_pages"
            pageview_payload = {"name": pageview_trigger_name, "type": "pageview"}
            pv_existing = existing_triggers_by_name.get(pageview_trigger_name)
            pageview_trigger_id = ""
            if pv_existing and pv_existing.get("triggerId"):
                pageview_trigger_id = str(pv_existing.get("triggerId"))
                pv_resp = _gtm_request_with_retry(
                    client,
                    "PUT",
                    f"{base}/triggers/{pageview_trigger_id}",
                    headers=headers,
                    json_body=pageview_payload,
                )
                if pv_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"All Pages trigger update failed: {pv_resp.status_code} {pv_resp.text}"
                    )
                updated_triggers += 1
                record_updated(
                    deploy_manifest,
                    "triggers",
                    pageview_trigger_id,
                    pageview_trigger_name,
                    event_name="all_pages",
                )
                logs.append(_gtm_log("INFO", "All Pages trigger updated for Google Tag (googtag) base"))
            else:
                pv_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/triggers",
                    headers=headers,
                    json_body=pageview_payload,
                )
                if pv_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"All Pages trigger creation failed: {pv_resp.status_code} {pv_resp.text}"
                    )
                pageview_trigger_id = str(pv_resp.json().get("triggerId", "")).strip()
                if not pageview_trigger_id:
                    raise RuntimeError("All Pages trigger created but triggerId missing in GTM response")
                record_created(
                    deploy_manifest,
                    "triggers",
                    pageview_trigger_id,
                    pageview_trigger_name,
                    event_name="all_pages",
                )
                created_triggers += 1
                existing_triggers_by_name[pageview_trigger_name] = {
                    "name": pageview_trigger_name,
                    "triggerId": pageview_trigger_id,
                }
                logs.append(_gtm_log("INFO", "All Pages trigger created for Google Tag (googtag) base"))

            logs.append(_gtm_log("SUCCESS", f"Triggers synced: created {created_triggers}, updated {updated_triggers}"))
            steps[3] = _gtm_step(
                "create_trigger",
                LABEL_CREATE_TRIGGERS,
                LABEL_CREATE_CUSTOM_EVENT_TRIGGERS_IN_GTM,
                "completed",
                result={"triggers_created": created_triggers, "triggers_updated": updated_triggers},
            )
            _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)

            # Step 5: Google Tag (googtag) base on All Pages — same shape as Postman "Create Base Tag (Google Tag) for GA4 in Client GTM".
            steps[4] = _gtm_step(
                "create_base_googtag",
                LABEL_CREATE_BASE_GOOGLE_TAG,
                MSG_CREATE_GOOGLE_TAG_GOOGTAG_FOR_GA4_WITH_ALL_PAGES_TRIGGER,
                "running",
            )
            _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)
            if not re.match(r"^G-[A-Za-z0-9]+$", measurement_id):
                raise RuntimeError(
                    "Measurement ID is required and must be G-XXXXX format for client GTM Google Tag base"
                )

            existing_tags_by_name: Dict[str, Dict[str, Any]] = {}
            tags_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/tags",
                headers=headers,
            )
            if tags_list_resp.status_code == 200:
                for item in tags_list_resp.json().get("tag", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_tags_by_name[name] = item

            base_tag_name = f"AA|TAG|{project_key}|google_tag_ga4"
            googtag_payload: Dict[str, Any] = {
                "name": base_tag_name,
                "type": "googtag",
                "parameter": _client_googtag_base_parameters(measurement_id),
                "firingTriggerId": [pageview_trigger_id],
            }
            created_tags = 0
            updated_tags = 0
            existing_base = existing_tags_by_name.get(base_tag_name)
            if existing_base and existing_base.get("tagId"):
                base_tag_id = str(existing_base.get("tagId"))
                base_resp = _gtm_request_with_retry(
                    client,
                    "PUT",
                    f"{base}/tags/{base_tag_id}",
                    headers=headers,
                    json_body=googtag_payload,
                )
                if base_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"Google Tag base update failed: {base_resp.status_code} {base_resp.text}"
                    )
                updated_tags += 1
                record_updated(
                    deploy_manifest,
                    "tags",
                    base_tag_id,
                    base_tag_name,
                    is_base=True,
                )
                logs.append(_gtm_log("INFO", f"Google Tag (googtag) base updated: {base_tag_name}"))
            else:
                base_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/tags",
                    headers=headers,
                    json_body=googtag_payload,
                )
                if base_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"Google Tag base creation failed: {base_resp.status_code} {base_resp.text}"
                    )
                new_base_id = str(base_resp.json().get("tagId", "")).strip()
                if not new_base_id:
                    raise RuntimeError("Google Tag base created but tagId missing in GTM response")
                record_created(
                    deploy_manifest,
                    "tags",
                    new_base_id,
                    base_tag_name,
                    is_base=True,
                )
                created_tags += 1
                existing_tags_by_name[base_tag_name] = {"name": base_tag_name, "tagId": new_base_id}
                logs.append(_gtm_log("INFO", f"Google Tag (googtag) base created: {base_tag_name}"))

            logs.append(_gtm_log("SUCCESS", "Google Tag (googtag) base synced for GA4"))
            steps[4] = _gtm_step(
                "create_base_googtag",
                LABEL_CREATE_BASE_GOOGLE_TAG,
                MSG_CREATE_GOOGLE_TAG_GOOGTAG_FOR_GA4_WITH_ALL_PAGES_TRIGGER,
                "completed",
                result={"base_googtag_name": base_tag_name, "all_pages_trigger_id": pageview_trigger_id},
            )
            _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)

            scroll_event_names = [
                str(event_def.get("event_name") or "").strip()
                for event_def in event_definitions
                if deploy_type != "server" and _is_gtm_scroll_event_definition(event_def)
            ]
            for event_name in scroll_event_names:
                source_tag_name = (
                    f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|scroll_source"
                )
                source_tag_payload = {
                    "name": source_tag_name,
                    "type": "html",
                    "parameter": [
                        {
                            "type": "template",
                            "key": "html",
                            "value": _gtm_scroll_source_html(event_name),
                        },
                        {
                            "type": "boolean",
                            "key": "supportDocumentWrite",
                            "value": "false",
                        },
                    ],
                    "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                    # GTM UI "Once per Page" maps to API enum oncePerLoad (not oncePerPage).
                    "tagFiringOption": "oncePerLoad",
                }
                existing_source = existing_tags_by_name.get(source_tag_name)
                if existing_source and existing_source.get("tagId"):
                    source_tag_id = str(existing_source.get("tagId"))
                    source_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{source_tag_id}",
                        headers=headers,
                        json_body=source_tag_payload,
                    )
                    if source_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Scroll source tag update failed for {event_name}: "
                            f"{source_resp.status_code} {source_resp.text}"
                        )
                    updated_tags += 1
                    record_updated(
                        deploy_manifest,
                        "tags",
                        source_tag_id,
                        source_tag_name,
                        event_name=event_name,
                    )
                    logs.append(
                        _gtm_log("INFO", f"Scroll source tag updated for event '{event_name}'")
                    )
                else:
                    source_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/tags",
                        headers=headers,
                        json_body=source_tag_payload,
                    )
                    if source_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Scroll source tag creation failed for {event_name}: "
                            f"{source_resp.status_code} {source_resp.text}"
                        )
                    source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                    record_created(
                        deploy_manifest,
                        "tags",
                        source_tag_id,
                        source_tag_name,
                        event_name=event_name,
                    )
                    created_tags += 1
                    existing_tags_by_name[source_tag_name] = {
                        "name": source_tag_name,
                        "tagId": source_tag_id,
                    }
                    logs.append(
                        _gtm_log("INFO", f"Scroll source tag created for event '{event_name}'")
                    )

            # Click inject: Custom HTML on All Pages → CSS selector → dataLayer.push
            # (Launch/AEP-style; does not require site codebase dataLayer scripts).
            # Selectors are merged with any existing click_source tag so healing one
            # CTA (e.g. Back to top) does not wipe another (e.g. Apply Now).
            if deploy_type != "server":
                click_heal_rows = list((heal_ctx or {}).get("heal_rows") or [])
                hover_specs = _collect_gtm_hover_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in hover_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|hover_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_hover_source_html(
                                    event_name,
                                    selectors,
                                    text_key=str(spec.get("text_key") or "link_text"),
                                    url_key=str(spec.get("url_key") or "link_url"),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Hover source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        merge_note = (
                            f", merged +{len(prior_selectors)} prior"
                            if prior_selectors
                            else ""
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Hover source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s){merge_note})",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Hover source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Hover source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                click_specs = _collect_gtm_click_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in click_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|click_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        # List payload sometimes omits parameter; fetch full tag.
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_click_source_html(
                                    event_name,
                                    selectors,
                                    text_key=str(spec.get("text_key") or "link_text"),
                                    url_key=str(spec.get("url_key") or "link_url"),
                                    form_id_key=str(spec.get("form_id_key") or ""),
                                    form_name_key=str(spec.get("form_name_key") or ""),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Click source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        merge_note = (
                            f", merged +{len(prior_selectors)} prior"
                            if prior_selectors
                            else ""
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Click source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s){merge_note})",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Click source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Click source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                # Input change inject: Custom HTML on All Pages → change → dataLayer.push
                # (field name/id only — never typed values / OTP / filenames).
                change_specs = _collect_gtm_change_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in change_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|change_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_change_source_html(
                                    event_name,
                                    selectors,
                                    form_id_key=str(spec.get("form_id_key") or "form_id"),
                                    form_name_key=str(
                                        spec.get("form_name_key") or "form_name"
                                    ),
                                    field_name_key=str(
                                        spec.get("field_name_key") or "field_name"
                                    ),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Change source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Change source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Change source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Change source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                # Search submit inject: Custom HTML on All Pages → Enter/form submit
                # → dataLayer.push({ event, search_term }).
                search_specs = _collect_gtm_search_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in search_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|search_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_search_source_html(
                                    event_name,
                                    selectors,
                                    search_term_key=str(
                                        spec.get("search_term_key") or "search_term"
                                    ),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Search source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Search source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Search source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Search source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                # Form start inject: Custom HTML on All Pages → focusin/input/change
                # → dataLayer.push({ event: formStart, form_id, form_name }) once per form.
                form_start_specs = _collect_gtm_form_start_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in form_start_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|form_start_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_form_start_source_html(
                                    event_name,
                                    selectors,
                                    form_id_key=str(spec.get("form_id_key") or "form_id"),
                                    form_name_key=str(
                                        spec.get("form_name_key") or "form_name"
                                    ),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Form start source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Form start source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Form start source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Form start source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                # Toast / status visibility inject: Custom HTML watches DOM for
                # matching elements (MutationObserver) → dataLayer.push on appear.
                visibility_specs = _collect_gtm_visibility_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in visibility_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|visibility_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    selectors = _merge_gtm_click_selectors(prior_selectors, selectors)
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_visibility_source_html(
                                    event_name,
                                    selectors,
                                    text_key=str(spec.get("text_key") or "link_text"),
                                    url_key=str(spec.get("url_key") or "link_url"),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Visibility source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Visibility source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Visibility source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Visibility source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )

                # Gesture inject: Custom HTML listens for real swipe/drag/pinch
                # (touch + pointer), not carousel-arrow clicks.
                gesture_specs = _collect_gtm_gesture_inject_specs(
                    click_heal_rows, event_definitions
                )
                for spec in gesture_specs:
                    event_name = str(spec.get("event_name") or "").strip()
                    selectors = list(spec.get("selectors") or [])
                    if not event_name or not selectors:
                        continue
                    source_tag_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|gesture_source"
                    )
                    existing_source = existing_tags_by_name.get(source_tag_name)
                    prior_html = _html_parameter_from_gtm_tag(existing_source)
                    if (
                        existing_source
                        and existing_source.get("tagId")
                        and not prior_html
                    ):
                        source_tag_id = str(existing_source.get("tagId"))
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[source_tag_name] = fetched
                                existing_source = fetched
                    source_tag_payload = {
                        "name": source_tag_name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_gesture_source_html(
                                    event_name,
                                    selectors,
                                    filter_key=str(spec.get("filter_key") or event_name),
                                    text_key=str(spec.get("text_key") or "link_text"),
                                    url_key=str(spec.get("url_key") or "link_url"),
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    if existing_source and existing_source.get("tagId"):
                        source_tag_id = str(existing_source.get("tagId"))
                        source_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{source_tag_id}",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Gesture source tag update failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        updated_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            **dict(existing_source),
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        record_updated(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Gesture source tag updated for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    else:
                        source_resp = _gtm_request_with_retry(
                            client,
                            "POST",
                            f"{base}/tags",
                            headers=headers,
                            json_body=source_tag_payload,
                        )
                        if source_resp.status_code not in [200, 201]:
                            raise RuntimeError(
                                f"Gesture source tag creation failed for {event_name}: "
                                f"{source_resp.status_code} {source_resp.text}"
                            )
                        source_tag_id = str(source_resp.json().get("tagId", "")).strip()
                        record_created(
                            deploy_manifest,
                            "tags",
                            source_tag_id,
                            source_tag_name,
                            event_name=event_name,
                        )
                        created_tags += 1
                        existing_tags_by_name[source_tag_name] = {
                            "name": source_tag_name,
                            "tagId": source_tag_id,
                            "parameter": source_tag_payload["parameter"],
                        }
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Gesture source tag created for event '{event_name}' "
                                f"({len(selectors)} selector(s))",
                            )
                        )
                    # Neutralize a prior click_source for the same event so arrow
                    # clicks no longer fire a fake swipe collect hit.
                    stale_click_name = (
                        f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|click_source"
                    )
                    stale_click = existing_tags_by_name.get(stale_click_name)
                    if stale_click and stale_click.get("tagId"):
                        stale_id = str(stale_click.get("tagId"))
                        noop_payload = {
                            "name": stale_click_name,
                            "type": "html",
                            "parameter": [
                                {
                                    "type": "template",
                                    "key": "html",
                                    "value": (
                                        "<script>/* swipe/gesture moved to "
                                        "gesture_source — click inject disabled */</script>"
                                    ),
                                },
                                {
                                    "type": "boolean",
                                    "key": "supportDocumentWrite",
                                    "value": "false",
                                },
                            ],
                            "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                            "tagFiringOption": "oncePerLoad",
                        }
                        stale_resp = _gtm_request_with_retry(
                            client,
                            "PUT",
                            f"{base}/tags/{stale_id}",
                            headers=headers,
                            json_body=noop_payload,
                        )
                        if stale_resp.status_code in [200, 201]:
                            logs.append(
                                _gtm_log(
                                    "INFO",
                                    f"Disabled click_source for gesture event '{event_name}'",
                                )
                            )

                # Strip leftover carousel/swipe selectors from other click_source
                # tags (e.g. swipe previously remapped onto cta_click).
                gesture_event_slugs = {
                    _sanitize_key(str(spec.get("event_name") or ""))
                    for spec in gesture_specs
                    if str(spec.get("event_name") or "").strip()
                }
                for click_name, click_tag in list(existing_tags_by_name.items()):
                    name = str(click_name or "")
                    if not name.endswith("|click_source"):
                        continue
                    event_slug = name[: -len("|click_source")].split("|")[-1]
                    if event_slug in gesture_event_slugs:
                        continue
                    if not isinstance(click_tag, dict) or not click_tag.get("tagId"):
                        continue
                    prior_html = _html_parameter_from_gtm_tag(click_tag)
                    if not prior_html and click_tag.get("tagId"):
                        fetch_resp = _gtm_request_with_retry(
                            client,
                            "GET",
                            f"{base}/tags/{click_tag.get('tagId')}",
                            headers=headers,
                        )
                        if fetch_resp.status_code in [200, 201]:
                            fetched = fetch_resp.json()
                            if isinstance(fetched, dict):
                                existing_tags_by_name[name] = fetched
                                click_tag = fetched
                                prior_html = _html_parameter_from_gtm_tag(fetched)
                    prior_selectors = _extract_selectors_from_click_source_html(prior_html)
                    cleaned = _drop_gesture_selectors(prior_selectors)
                    if not prior_selectors or cleaned == prior_selectors:
                        continue
                    # Keep the deployed event name inside the HTML payload.
                    html_match = re.search(
                        r"var\s+eventName\s*=\s*(\"[^\"]*\"|'[^']*')",
                        prior_html or "",
                    )
                    click_event_name = event_slug
                    if html_match:
                        try:
                            click_event_name = json.loads(html_match.group(1))
                        except (TypeError, ValueError, json.JSONDecodeError):
                            click_event_name = event_slug
                    cleaned_payload = {
                        "name": name,
                        "type": "html",
                        "parameter": [
                            {
                                "type": "template",
                                "key": "html",
                                "value": _gtm_click_source_html(
                                    str(click_event_name or event_slug),
                                    cleaned,
                                ),
                            },
                            {
                                "type": "boolean",
                                "key": "supportDocumentWrite",
                                "value": "false",
                            },
                        ],
                        "firingTriggerId": [pageview_trigger_id] if pageview_trigger_id else [],
                        "tagFiringOption": "oncePerLoad",
                    }
                    clean_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{click_tag.get('tagId')}",
                        headers=headers,
                        json_body=cleaned_payload,
                    )
                    if clean_resp.status_code in [200, 201]:
                        logs.append(
                            _gtm_log(
                                "INFO",
                                f"Removed gesture selectors from click_source '{name}'",
                            )
                        )

            # Step 6: create GA4 event tags (gaawe) for all events
            steps[5] = _gtm_step("create_tag", LABEL_CREATE_GA4_TAGS, LABEL_CREATE_GA4_EVENT_TAGS_IN_GTM, "running")
            _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)
            for event_def in event_definitions:
                event_name = str(event_def["event_name"])
                tag_event_name = _gtm_trigger_event_name(event_name)
                params: Dict[str, str] = event_def["parameters"]
                event_settings_list = []
                for param_name, dl_path in params.items():
                    variable_name = variable_map.get(dl_path)
                    if not variable_name:
                        continue
                    event_settings_list.append(
                        {
                            "type": "map",
                            "map": [
                                {"type": "template", "key": "parameter", "value": param_name},
                                {"type": "template", "key": "parameterValue", "value": f"{{{{{variable_name}}}}}"},
                            ],
                        }
                    )

                tag_name = f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|GA4"
                if deploy_type == "server":
                    tag_payload = {
                        "name": tag_name,
                        "type": "sgtmgaaw",
                        "parameter": [
                            {"type": "boolean", "key": "redactVisitorIp", "value": "false"},
                            {"type": "template", "key": "epToIncludeDropdown", "value": "all"},
                            {"type": "template", "key": "upToIncludeDropdown", "value": "all"},
                            {"type": "template", "key": "measurementId", "value": measurement_id},
                        ],
                        "firingTriggerId": [trigger_map.get(event_name)] if trigger_map.get(event_name) else [],
                        "tagFiringOption": "oncePerEvent",
                    }
                else:
                    tag_payload = {
                        "name": tag_name,
                        "type": "gaawe",
                        "parameter": [
                            {"type": "boolean", "key": "sendEcommerceData", "value": "false"},
                            {"type": "list", "key": "eventSettingsTable", "list": event_settings_list},
                            {"type": "template", "key": "eventName", "value": tag_event_name},
                            {"type": "template", "key": "measurementIdOverride", "value": measurement_id},
                        ],
                        "firingTriggerId": [trigger_map.get(event_name)] if trigger_map.get(event_name) else [],
                        "tagFiringOption": "oncePerEvent",
                    }

                existing_tag = existing_tags_by_name.get(tag_name)
                if existing_tag and existing_tag.get("tagId"):
                    tag_id = str(existing_tag.get("tagId"))
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{tag_id}",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Tag update failed for {event_name}: {tag_resp.status_code} {tag_resp.text}")
                    updated_tags += 1
                    record_updated(
                        deploy_manifest,
                        "tags",
                        tag_id,
                        tag_name,
                        event_name=event_name,
                    )
                    logs.append(_gtm_log("INFO", f"GA4 tag updated for event '{event_name}'"))
                    continue

                tag_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/tags",
                    headers=headers,
                    json_body=tag_payload,
                )
                if tag_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Tag creation failed for {event_name}: {tag_resp.status_code} {tag_resp.text}")
                new_tag_id = str(tag_resp.json().get("tagId", "")).strip()
                record_created(
                    deploy_manifest,
                    "tags",
                    new_tag_id,
                    tag_name,
                    event_name=event_name,
                )
                created_tags += 1
                logs.append(_gtm_log("INFO", f"GA4 tag created for event '{event_name}'"))

            logs.append(_gtm_log("SUCCESS", f"Tags synced: created {created_tags}, updated {updated_tags}"))
            steps[5] = _gtm_step(
                "create_tag",
                LABEL_CREATE_GA4_TAGS,
                LABEL_CREATE_GA4_EVENT_TAGS_IN_GTM,
                "completed",
                result={"tags_created": created_tags, "tags_updated": updated_tags},
            )
            _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)

            # Step 7: create container version
            steps[6] = _gtm_step("create_version", LABEL_CREATE_VERSION, LABEL_CREATE_GTM_CONTAINER_VERSION, "running")
            _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)
            version_resp = _gtm_request_with_retry(
                client,
                "POST",
                f"{base}:create_version",
                headers=headers,
                json_body={"name": f"Auto Analytics GTM Deploy {int(time.time())}"},
            )
            if version_resp.status_code not in [200, 201]:
                raise RuntimeError(f"Version creation failed: {version_resp.status_code} {version_resp.text}")
            version_data = version_resp.json() if version_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
            if isinstance(version_data, dict) and version_data.get("compilerError") is True:
                logs.append(
                    _gtm_log(
                        "WARNING",
                        "GTM create_version set compilerError=true; continuing to publish. If publish fails, open the container in Tag Manager and fix any workspace issues.",
                    )
                )
            container_version = version_data.get("containerVersion", {}) if isinstance(version_data, dict) else {}
            if not isinstance(container_version, dict):
                container_version = {}
            new_ws = (
                str(version_data.get("newWorkspacePath") or "").strip()
                if isinstance(version_data, dict)
                else ""
            )
            if new_ws:
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM created a new default workspace after versioning: {new_ws}. Update workspace ID in config before the next deploy if needed.",
                    )
                )
            version_id = str(container_version.get("containerVersionId", "")).strip()
            if not version_id:
                version_path = str(container_version.get("path", "")).strip()
                if version_path:
                    version_id = version_path.split("/")[-1]
            if not version_id:
                raise RuntimeError("Version creation succeeded but version id not found in response")
            publish_paths = _gtm_publish_rel_candidates(
                container_version, account_id, container_id, version_id
            )
            logs.append(
                _gtm_log(
                    "INFO",
                    f"GTM publish candidate paths: {publish_paths}",
                )
            )
            logs.append(_gtm_log("SUCCESS", f"Container version created: {version_id}"))
            steps[6] = _gtm_step(
                "create_version",
                LABEL_CREATE_VERSION,
                LABEL_CREATE_GTM_CONTAINER_VERSION,
                "completed",
                result={"version_id": version_id, "publish_paths": publish_paths},
            )
            _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)

            # Step 8: publish version (fallback paths + try without fingerprint before with)
            steps[7] = _gtm_step("publish_version", LABEL_PUBLISH_VERSION, LABEL_PUBLISH_GTM_CONTAINER_VERSION, "running")
            _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
            publish_resp = _gtm_request_publish_container_version(
                client,
                headers,
                container_version,
                account_id,
                container_id,
                version_id,
                rels=publish_paths,
            )
            if publish_resp.status_code not in [200, 201]:
                raise RuntimeError(f"Publish failed: {publish_resp.status_code} {publish_resp.text}")
            logs.append(_gtm_log("SUCCESS", f"Published container version: {version_id}"))
            steps[7] = _gtm_step(
                "publish_version",
                LABEL_PUBLISH_VERSION,
                LABEL_PUBLISH_GTM_CONTAINER_VERSION,
                "completed",
                result={"published_version_id": version_id},
            )
            _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
            finalize_deploy_workspace_after_publish(
                config,
                workspace_id_used=workspace_id,
                version_data=version_data if isinstance(version_data, dict) else {},
                deploy_manifest=deploy_manifest,
            )
            if deploy_manifest.get("post_publish_workspace_id"):
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM active workspace saved as {deploy_manifest['post_publish_workspace_id']}",
                    )
                )

            results = {
                "deploy_type": deploy_type,
                "deploy_type_label": deploy_type_label,
                "property_name": "GTM Container",
                "property_id": container_id,
                "extensions_count": 0,
                "data_elements_count": created_variables,
                "rules_count": created_triggers,
                "environments_count": 1,
                "head_tag_scripts": {},
                "tags_count": created_tags,
                "tags_updated": updated_tags,
                "triggers_updated": updated_triggers,
                "variables_updated": updated_variables,
                "events_covered": len(event_definitions),
                "published_version_id": version_id,
                "deploy_manifest": deploy_manifest,
            }
            logs.append(_gtm_log("SUCCESS", "GTM deploy implementation completed successfully"))
            append_gtm_heal_history(
                config,
                implementation_id,
                deploy_manifest,
                actor_email=actor_email,
                actor_user_id=actor_user_id,
            )
            _save_gtm_progress(
                db, config,
                status="completed",
                current_step=total_steps,
                total_steps=total_steps,
                steps=steps,
                logs=logs,
                results=results,
            )
            log_activity_for_actor(
                db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="GTM_DEPLOY_COMPLETE",
                description=f"Completed GTM deploy for project {project_id or config.project_id}",
                details={
                    "project_id": project_id or config.project_id,
                    "config_id": config_id,
                    "implementation_id": implementation_id,
                    "platform": "gtm",
                    "deploy_type": deploy_type,
                },
            )
            original_audit_id = (heal_context or {}).get("original_audit_id")
            if original_audit_id:
                from core.audit.workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=True,
                    implementation_id=implementation_id,
                )
            if heal_run_logger is not None:
                try:
                    heal_run_logger.finish(
                        {
                            "deploy_type": deploy_type,
                            "container_id": container_id,
                            "workspace_id": workspace_id,
                        },
                        success=True,
                    )
                except Exception:  # noqa: BLE001
                    pass
            return "completed"
    except ImplementationCancellationRequested:
        logger.info("GTM Auto Heal %s stopped after cancellation.", implementation_id)
        return "cancelled"
    except Exception as e:
        if heal_run_logger is not None:
            try:
                heal_run_logger.log_error(f"deploy failed: {e}")
                heal_run_logger.finish({"error": str(e)}, success=False)
            except Exception:  # noqa: BLE001
                pass
        original_audit_id = (heal_context or {}).get("original_audit_id")
        if original_audit_id:
            try:
                from core.audit.workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=False,
                    implementation_id=implementation_id,
                )
            except Exception as timing_error:
                logger.warning(
                    "Failed to record GTM Auto-Heal timing failure for audit_id=%s: %s",
                    original_audit_id,
                    timing_error,
                )
        try:
            config = db.get(AutotagConfigureDB, config_id)
            if config:
                logs.append(_gtm_log("ERROR", f"GTM deployment failed: {str(e)}"))
                _save_gtm_progress(
                    db, config,
                    status="error",
                    current_step=0,
                    total_steps=total_steps,
                    steps=steps,
                    logs=logs,
                    error=str(e),
                )
                log_activity_for_actor(
                    db,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    category="deploy",
                    action="GTM_DEPLOY_FAILED",
                    description=f"GTM deploy failed for project {project_id or config.project_id}",
                    details={
                        "project_id": project_id or config.project_id,
                        "config_id": config_id,
                        "implementation_id": implementation_id,
                        "platform": "gtm",
                        "error": str(e),
                    },
                )
        except Exception as persist_error:
            logger.error(
                "Failed to persist GTM deploy failure state for config %s: %s",
                config_id,
                persist_error,
                exc_info=True,
                extra={"implementation_id": implementation_id},
            )
            try:
                db.rollback()
            except Exception as rollback_error:
                logger.warning(
                    "GTM deploy failure rollback failed for config %s: %s",
                    config_id,
                    rollback_error,
                    exc_info=True,
                )
        return "failed"
    finally:
        db.close()


def _resolve_gtm_heal_context_from_config(config: AutotagConfigureDB) -> Dict[str, Any]:
    """Reconstruct heal_context for post-heal proof from stored config state."""
    heal_context: Dict[str, Any] = {}

    raw_completion = config.completion_details if isinstance(config.completion_details, dict) else {}
    stored_ctx = raw_completion.get("heal_context")
    if isinstance(stored_ctx, dict) and stored_ctx:
        heal_context.update(stored_ctx)
    for key in ("row_keys", "scenario_ids", "heal_rows", "heal_url", "url"):
        if key not in heal_context and raw_completion.get(key) is not None:
            heal_context[key] = raw_completion.get(key)

    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except (json.JSONDecodeError, TypeError):
        schema = {}
    history = schema.get("gtm_heal_history") if isinstance(schema, dict) else None
    impl_id = str(config.implementation_id or raw_completion.get("implementation_id") or "").strip()
    if isinstance(history, list):
        for item in reversed(history):
            if not isinstance(item, dict):
                continue
            item_impl = str(item.get("implementation_id") or "").strip()
            if impl_id and item_impl and item_impl != impl_id:
                continue
            if int(item.get("config_id") or 0) not in (0, int(config.id or 0)):
                if impl_id and item_impl != impl_id:
                    continue
            manifest = item.get("deploy_manifest")
            if isinstance(manifest, dict):
                ctx = manifest.get("heal_context")
                if isinstance(ctx, dict) and ctx:
                    for k, v in ctx.items():
                        heal_context.setdefault(k, v)
            row_keys = item.get("row_keys")
            if row_keys and not heal_context.get("row_keys"):
                heal_context["row_keys"] = list(row_keys)
            if heal_context.get("row_keys") or heal_context.get("heal_rows"):
                break

    try:
        impl_results = (
            json.loads(config.implementation_results) if config.implementation_results else {}
        )
    except (json.JSONDecodeError, TypeError):
        impl_results = {}
    results = impl_results.get("results") if isinstance(impl_results, dict) else {}
    if isinstance(results, dict):
        deploy_manifest = results.get("deploy_manifest")
        if isinstance(deploy_manifest, dict):
            ctx = deploy_manifest.get("heal_context")
            if isinstance(ctx, dict) and ctx:
                for k, v in ctx.items():
                    heal_context.setdefault(k, v)

    if impl_id and not heal_context.get("implementation_id"):
        heal_context["implementation_id"] = impl_id
    return heal_context


def _persist_gtm_completion_details(
    config_id: int,
    *,
    implementation_id: str,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
) -> None:
    """Seed ``completion_details`` so ``/gtm/heal-runtime-proof`` can verify after publish."""
    from database import DatabaseSessionManager

    with DatabaseSessionManager() as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return
        prior = config.completion_details if isinstance(config.completion_details, dict) else {}
        heal_url = str(completion.get("heal_url") or heal_context.get("heal_url") or "").strip()
        config.completion_details = {
            **prior,
            "flow": "gtm_heal",
            "implementation_id": str(implementation_id or ""),
            "heal_url": heal_url or prior.get("heal_url"),
            "url": heal_url or prior.get("url"),
            "heal_context": dict(heal_context),
            "deploy_manifest": completion.get("deploy_manifest")
            or completion.get("manifest")
            or prior.get("deploy_manifest")
            or {},
            "row_keys": list(heal_context.get("row_keys") or prior.get("row_keys") or []),
            "scenario_ids": list(
                heal_context.get("scenario_ids") or prior.get("scenario_ids") or []
            ),
        }
        db.add(config)
        db.commit()


def _load_gtm_proof_context(config_id: int, heal_context: Dict[str, Any]) -> Dict[str, Any]:
    """Build proof context from DB state + heal_context (GTM uses implementation_results)."""
    from database import DatabaseSessionManager

    with DatabaseSessionManager() as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return {"heal_context": heal_context}
        completion: Dict[str, Any] = {}
        raw_completion = config.completion_details
        if isinstance(raw_completion, dict):
            completion.update(raw_completion)
        try:
            impl_results = (
                json.loads(config.implementation_results)
                if config.implementation_results
                else {}
            )
        except (json.JSONDecodeError, TypeError):
            impl_results = {}
        results = impl_results.get("results") if isinstance(impl_results, dict) else {}
        if isinstance(results, dict):
            deploy_manifest = results.get("deploy_manifest")
            if isinstance(deploy_manifest, dict):
                completion["deploy_manifest"] = deploy_manifest
                completion["manifest"] = deploy_manifest
        completion["implementation_id"] = str(config.implementation_id or "")
        completion["heal_context"] = heal_context
        completion["flow"] = "gtm_heal"
        from core.heal.gtm.heal_url import resolve_gtm_heal_url

        heal_url = resolve_gtm_heal_url(
            heal_context,
            heal_context.get("scoped_project_data"),
            completion=completion,
        )
        if heal_url:
            completion["heal_url"] = heal_url
            completion["url"] = heal_url
        return completion


class GtmHealExecutor:
    """IHealExecutor concrete for GTM heal/deploy."""

    def execute(self, heal_rows: list, config: Any) -> dict:
        cfg = config if isinstance(config, dict) else {}
        heal_context = cfg.get("heal_context") or {}
        if heal_rows:
            heal_context = dict(heal_context)
            heal_context["heal_rows"] = heal_rows

        implementation_id = str(cfg.get("implementation_id") or "")
        config_id = int(cfg.get("config_id") or 0)
        execution_status = _execute_gtm_implementation_with_db_update(
            implementation_id,
            config_id,
            heal_context,
            cfg.get("actor_user_id"),
            cfg.get("actor_email"),
            cfg.get("project_id"),
        )
        if execution_status != "completed":
            return {
                "status": execution_status,
                "implementation_id": implementation_id,
                "config_id": config_id,
                "message": (
                    "Auto Heal was cancelled before publishing."
                    if execution_status == "cancelled"
                    else "GTM Auto Heal failed."
                ),
            }
        from core.heal.manifest import finalize_manifest_for_storage

        completion = _load_gtm_proof_context(config_id, heal_context)
        # Persist proof contract so the UI can call /gtm/heal-runtime-proof after settle
        # (mirrors AEP completion_details seeding), even when deferred proof is off.
        try:
            _persist_gtm_completion_details(
                config_id,
                implementation_id=implementation_id,
                heal_context=heal_context,
                completion=completion,
            )
            completion = _load_gtm_proof_context(config_id, heal_context)
        except Exception:  # noqa: BLE001
            logger.warning(
                "Failed to seed GTM completion_details for proof (config_id=%s)",
                config_id,
                exc_info=True,
            )

        from core.heal.gtm.proof_policy import gtm_deferred_proof_enabled

        proof_requested = bool(
            heal_context.get("proof_requested") or heal_context.get("auto_verify")
        )
        deferred_proof = gtm_deferred_proof_enabled(proof_requested=proof_requested)
        proof_job_id = None
        if deferred_proof:
            from core.proof.adapters import maybe_schedule_deferred_gtm_proof

            proof_job_id = maybe_schedule_deferred_gtm_proof(
                implementation_id=implementation_id,
                config_id=config_id,
                project_id=int(cfg.get("project_id") or 0),
                heal_context=heal_context,
                completion=completion,
                scoped_project_data=heal_context.get("scoped_project_data"),
            )
            if proof_job_id:
                completion = _load_gtm_proof_context(config_id, heal_context)

        completion_status = str(completion.get("verification_status") or "").upper()
        if completion_status == "VERIFYING" or proof_job_id:
            manifest_status = "verifying"
        elif completion_status == "VERIFIED":
            manifest_status = "verified"
        elif deferred_proof or proof_requested:
            manifest_status = "published_unverified"
        else:
            manifest_status = "published_unverified"

        deploy_manifest = completion.get("deploy_manifest") or {}
        if not isinstance(deploy_manifest, dict):
            deploy_manifest = {}

        out: Dict[str, Any] = {
            "status": "completed",
            "implementation_id": implementation_id,
            "config_id": config_id,
            "manifest": finalize_manifest_for_storage(
                {
                    **deploy_manifest,
                    "heal_context": heal_context,
                    "healed_by_email": cfg.get("actor_email"),
                    "healed_by_user_id": cfg.get("actor_user_id"),
                },
                platform="gtm",
                heal_id=cfg.get("heal_id") or implementation_id,
                project_id=cfg.get("project_id"),
                actor_user_id=cfg.get("actor_user_id"),
                status=manifest_status,
            ),
        }
        if proof_job_id:
            out["proof_job_id"] = proof_job_id
            out["verification_status"] = "VERIFYING"
        elif proof_requested:
            out["verification_status"] = "PUBLISHED_UNVERIFIED"
            out["proof_skip_reason"] = "proof_not_scheduled"
        return out
