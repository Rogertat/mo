"""Realtime verification for POST /api/run_audit (xerabank page_scan, headless)."""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
PASSWORD = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
PROJECT_ID = int(os.getenv("XERABANK_PROJECT_ID", "882"))
AUDIT_URL = os.getenv("XERABANK_URL", "https://xerabank.xerago.com/")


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


def chrome_headless_snapshot() -> dict:
    """Inspect only nodriver/audit Chromium processes (ignore the user's normal Chrome windows)."""
    ps = (
        "Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" "
        "| Select-Object -ExpandProperty CommandLine"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except Exception as exc:
        return {"error": str(exc)}
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    audit_markers = ("--user-data-dir=", "uc_", "remote-debugging-port", "--headless")
    audit_lines = [
        ln
        for ln in lines
        if any(m in ln.lower() for m in ("uc_", "nodriver"))
        or ("--headless" in ln.lower() and "--remote-debugging-port" in ln.lower())
    ]
    headed = [
        ln
        for ln in audit_lines
        if "--headless" not in ln.lower() and "crashpad-handler" not in ln.lower()
    ]
    headless = [ln for ln in audit_lines if "--headless" in ln.lower()]
    return {
        "chrome_procs": len(lines),
        "audit_chrome_procs": len(audit_lines),
        "headless_procs": len(headless),
        "headed_procs": len(headed),
        "headed_sample": (headed[0][:180] if headed else None),
        "headless_sample": (headless[0][:180] if headless else None),
        "markers": list(audit_markers),
    }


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
        "audit_type": "gtm",
        "scan_type": "page_scan",
        "show_infrastructure_issues": True,
        # omit interaction_scope => consumer resolves full active catalog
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
    deadline = time.time() + 900
    seen_moves = 0
    final_row = {}
    chrome = {}

    while time.time() < deadline:
        status, row = req("GET", f"/api/analytics-presence-audit/by-id/{audit_id}", token=token)
        if status != 200:
            print("POLL_FAILED", status, row)
            return 1
        final_row = row
        td = row.get("technical_details") or {}
        if isinstance(td, str):
            try:
                td = json.loads(td)
            except Exception:
                td = {}
        moves = td.get("run_audit_moves") or []
        cur = td.get("run_audit_last_move") or {}
        chrome = chrome_headless_snapshot()
        print(
            f"status={row.get('overall_status')} scenarios={row.get('total_scenarios')} "
            f"passed={row.get('passed_scenarios')} moves={len(moves)} last={cur.get('move')} "
            f"key={cur.get('key')} headless_flag={td.get('run_audit_headless')} "
            f"chrome={chrome.get('chrome_procs')} hl={chrome.get('headless_procs')} "
            f"headed={chrome.get('headed_procs')}"
        )
        if len(moves) > seen_moves:
            for move in moves[seen_moves:]:
                slim = {
                    k: move.get(k)
                    for k in (
                        "url",
                        "key",
                        "status",
                        "headless",
                        "scope_count",
                        "celery_task_id",
                        "task_name",
                        "action",
                    )
                    if move.get(k) is not None
                }
                print("  MOVE", move.get("move"), slim)
            seen_moves = len(moves)

        overall = str(row.get("overall_status") or "").upper()
        if overall in {"COMPLETED", "WARN", "FAIL", "FAILED", "PASS", "CANCELLED"}:
            keys = sorted(
                {
                    m.get("key")
                    for m in moves
                    if m.get("move") == "interaction_done" and m.get("key")
                }
            )
            print("DONE", overall)
            print("health", row.get("health_score"))
            print("total_scenarios", row.get("total_scenarios"))
            print("scope_count", td.get("run_audit_scope_count"))
            print("pipeline", td.get("run_audit_pipeline"))
            print("endpoint", td.get("run_audit_endpoint"))
            print("headless_stamped", td.get("run_audit_headless"))
            print("interaction_done_keys", len(keys))
            print("move_count", len(moves))
            if chrome.get("headed_procs"):
                print("WARN_HEADED_CHROME", chrome.get("headed_sample"))
            out = Path(os.environ.get("TEMP", ".")) / "xdr_run_audit_result.json"
            out.write_text(
                json.dumps(
                    {"run": run, "row": row, "chrome": chrome, "interaction_keys": keys},
                    indent=2,
                    default=str,
                ),
                encoding="utf-8",
            )
            print("saved", out)
            return 0 if overall in {"COMPLETED", "PASS", "WARN"} else 1
        time.sleep(4)

    print("TIMEOUT", final_row.get("overall_status"), chrome)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
