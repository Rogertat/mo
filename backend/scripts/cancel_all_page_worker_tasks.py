"""Cancel/revoke all tasks on audit-page-* workers and purge audit-page queue.

Usage (from backend/):
  venv1\\Scripts\\python.exe -m scripts.cancel_all_page_worker_tasks
"""

from __future__ import annotations

import sys


def main() -> int:
    from core.jobs.audit_celery_app import audit_celery_app
    from core.jobs.audit_task_config import set_cancel_requested

    insp = audit_celery_app.control.inspect(timeout=8.0)
    if insp is None:
        print("ERROR: inspect unavailable")
        return 1

    ping = insp.ping() or {}
    active = insp.active() or {}
    reserved = insp.reserved() or {}
    scheduled = insp.scheduled() or {}

    workers = sorted(ping.keys())
    print(f"WORKERS ({len(workers)}): {workers}")

    page_workers = [w for w in workers if "audit-page-" in w]
    if not page_workers:
        # Fall back: any worker whose name starts with audit-page
        page_workers = [w for w in workers if w.startswith("audit-page")]
    print(f"PAGE_WORKERS: {page_workers}")

    task_ids: list[str] = []
    session_ids: set[str] = set()

    def _collect_from_task(t: dict) -> None:
        tid = t.get("id")
        if tid:
            task_ids.append(str(tid))
        kwargs = t.get("kwargs") or {}
        args = t.get("args") or []
        sid = kwargs.get("audit_session_id")
        if not sid and args:
            # common positional shapes: (audit_session_id, ...) or kwargs-only
            for a in args[:3]:
                if isinstance(a, str) and a.startswith("audit_"):
                    sid = a
                    break
        if sid:
            session_ids.add(str(sid))

    targets = page_workers or workers
    for name in targets:
        for t in active.get(name) or []:
            print(f"  ACTIVE  {name} {t.get('id')} {t.get('name')}")
            _collect_from_task(t)
        for t in reserved.get(name) or []:
            print(f"  RESERVED {name} {t.get('id')} {t.get('name')}")
            _collect_from_task(t)
        for entry in scheduled.get(name) or []:
            req = entry.get("request") or entry
            print(f"  SCHEDULED {name} {req.get('id')} {req.get('name')}")
            _collect_from_task(req)

    # Unique preserve order
    seen: set[str] = set()
    unique_ids: list[str] = []
    for tid in task_ids:
        if tid not in seen:
            seen.add(tid)
            unique_ids.append(tid)

    print(f"REVOKING {len(unique_ids)} task(s)...")
    for tid in unique_ids:
        try:
            audit_celery_app.control.revoke(tid, terminate=True, signal="SIGTERM")
            print(f"  revoked {tid}")
        except Exception as exc:
            print(f"  revoke_failed {tid}: {exc}")

    print(f"CANCEL_FLAGS for {len(session_ids)} session(s)...")
    for sid in sorted(session_ids):
        try:
            set_cancel_requested(sid, ttl_seconds=3600)
            print(f"  cancel_flag {sid}")
        except Exception as exc:
            print(f"  cancel_flag_failed {sid}: {exc}")

    purged = 0
    try:
        with audit_celery_app.connection_or_acquire() as connection:
            channel = connection.default_channel
            purged = channel.queue_purge("audit-page") or 0
        print(f"PURGED audit-page queue messages: {purged}")
    except Exception as exc:
        print(f"PURGE_FAILED audit-page: {exc}")

    # Re-inspect
    insp2 = audit_celery_app.control.inspect(timeout=5.0)
    active2 = (insp2.active() or {}) if insp2 else {}
    reserved2 = (insp2.reserved() or {}) if insp2 else {}
    print("AFTER:")
    for name in sorted((insp2.ping() or {}).keys()) if insp2 else page_workers:
        print(
            f"  {name} active={len(active2.get(name) or [])} "
            f"reserved={len(reserved2.get(name) or [])}"
        )

    print(
        f"DONE revoked={len(unique_ids)} purged={purged} "
        f"sessions_cancelled={len(session_ids)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
