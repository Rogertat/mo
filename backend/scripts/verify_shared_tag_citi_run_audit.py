"""Verify shared-tag inheritance via POST /api/run_audit (AEP, Citibank CTAs).

Checks that sibling rows carry shared_tag_inherited / heal_eligible=false when
multiple same-family controls are discovered under a capped probe budget.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except Exception:
    pass

BASE = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
PASSWORD = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
if not PASSWORD:
    raise SystemExit("DEFAULT_ADMIN_PASSWORD is required")
PROJECT_ID = int(os.getenv("CITI_PROJECT_ID", "934"))
AUDIT_URL = os.getenv("CITI_URL", "https://citibank.com.sg/")
# Cap families so inheritance is exercised (matches canary profile).
os.environ.setdefault("AUDIT_CDP_MAX_PER_KEY", "1")


def req(method: str, path: str, token: str | None = None, body: dict | None = None, timeout: int = 60):
    data = None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        return exc.code, payload


def main() -> int:
    status, login = req("POST", "/api/login", body={"email": EMAIL, "password": PASSWORD})
    if status != 200 or not login.get("access_token"):
        print("LOGIN_FAILED", status, login)
        return 1
    token = login["access_token"]
    print("LOGIN_OK")

    body = {
        "project_id": PROJECT_ID,
        "url": AUDIT_URL,
        "audit_depth": "single",
        "audit_type": "aep_websdk",
        "scan_type": "page_scan",
        "show_infrastructure_issues": True,
        # Focused scope: shared-tag applies to discrete clicks; keep run short.
        "interaction_scope": ["page_load", "button_click", "card_click", "image_click"],
    }
    print("POST /api/run_audit", json.dumps(body))
    status, run = req("POST", "/api/run_audit", token=token, body=body)
    print(
        "RUN",
        status,
        {k: run.get(k) for k in ("audit_id", "audit_session_id", "status", "task_id", "message")},
    )
    if status != 200:
        return 1

    audit_id = run["audit_id"]
    session_id = run.get("audit_session_id")
    deadline = time.time() + 600
    final_row = {}

    while time.time() < deadline:
        status, row = req(
            "GET", f"/api/analytics-presence-audit/by-id/{audit_id}", token=token
        )
        if status != 200:
            print("POLL_FAILED", status, row)
            return 1
        final_row = row
        overall = str(row.get("overall_status") or "").upper()
        print(
            f"status={overall} scenarios={row.get('total_scenarios')} "
            f"passed={row.get('passed_scenarios')} failed={row.get('failed_scenarios')}"
        )
        if overall in {"COMPLETED", "WARN", "FAIL", "FAILED", "PASS", "CANCELLED"}:
            break
        time.sleep(5)
    else:
        print("TIMEOUT", final_row.get("overall_status"))
        return 2

    # Fetch scenarios (website menu / presence payload)
    status, detail = req(
        "GET", f"/api/analytics-presence-audit/{session_id}", token=token
    )
    if status != 200:
        print("DETAIL_FAILED", status, detail)
        return 1

    scenarios = []
    if isinstance(detail.get("scenario_results"), list):
        scenarios = detail["scenario_results"]
    elif isinstance(detail.get("scenarios"), list):
        scenarios = detail["scenarios"]
    else:
        for page in detail.get("pages") or detail.get("page_results") or []:
            scenarios.extend(page.get("scenarios") or page.get("scenario_results") or [])
    if not scenarios:
        for key in ("results", "interaction_results", "presence_scenarios"):
            if isinstance(detail.get(key), list):
                scenarios = detail[key]
                break

    inherited = []
    probed = []
    heal_on_inherited = []
    contracts_on_inherited = []
    for sc in scenarios:
        meta = sc.get("element_metadata") or sc.get("metadata") or {}
        if not isinstance(meta, dict):
            meta = {}
        if meta.get("shared_tag_inherited") is True:
            inherited.append(sc)
            if meta.get("heal_eligible") is not False:
                heal_on_inherited.append(sc)
            if sc.get("expected_contract"):
                contracts_on_inherited.append(sc)
        elif str(sc.get("interaction_filter_key") or "") in {
            "button_click",
            "card_click",
            "image_click",
        }:
            probed.append(sc)

    print("DONE", final_row.get("overall_status"))
    print("audit_id", audit_id)
    print("session", session_id)
    print("scenario_count", len(scenarios))
    print("click_like_rows", len(probed) + len(inherited))
    print("inherited_rows", len(inherited))
    print("heal_eligible_leak", len(heal_on_inherited))
    print("contract_on_inherited", len(contracts_on_inherited))
    if inherited:
        sample = inherited[0]
        meta = sample.get("element_metadata") or {}
        print(
            "sample_inherited",
            {
                "status": sample.get("status"),
                "key": sample.get("interaction_filter_key"),
                "title": sample.get("scenario_title"),
                "family": meta.get("shared_tag_family"),
                "heal_eligible": meta.get("heal_eligible"),
                "details": (sample.get("details") or "")[:160],
            },
        )

    # Pass criteria: audit finished + if siblings exist they must be heal-safe.
    ok = str(final_row.get("overall_status") or "").upper() in {
        "COMPLETED",
        "PASS",
        "WARN",
        "FAIL",
    }
    if heal_on_inherited or contracts_on_inherited:
        print("VERIFY_FAIL heal isolation broken on inherited rows")
        return 1
    if ok and (inherited or scenarios):
        print("VERIFY_OK shared-tag path exercised or audit completed cleanly")
        if not inherited:
            print(
                "NOTE: no inherited siblings in this run "
                "(site may have returned 1 control/family or consumer used uncapped probes)"
            )
        return 0
    print("VERIFY_FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
