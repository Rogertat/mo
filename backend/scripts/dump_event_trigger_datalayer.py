"""Dump event_trigger_type and datalayer_event_name from DB.

Requires DEV_DB_PASSWORD (optional DEV_DB_HOST / DEV_DB_USER / DEV_DB_NAME).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import pymysql

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from db.migration.db_targets import require_db_password, source_db  # noqa: E402

_cfg = source_db()
require_db_password(_cfg, label="SOURCE (dev)", env_var="DEV_DB_PASSWORD")

c = pymysql.connect(
    host=_cfg["host"],
    port=int(_cfg["port"]),
    user=_cfg["user"],
    password=_cfg["password"],
    database=_cfg["database"],
    charset="utf8mb4",
)
cur = c.cursor()

print("=" * 90)
print("1. MASTER events TABLE")
print("=" * 90)
cur.execute(
    """
SELECT id, name, datalayer_event_name, event_trigger_type, datalayer_trigger, is_active
FROM events
ORDER BY id
"""
)
rows = cur.fetchall()
print("Total events:", len(rows))
print(f"{'id':<6} {'name':<14} {'datalayer_event_name':<30} {'event_trigger_type':<24} active")
print("-" * 90)
for r in rows:
    print(
        f"{r[0]:<6} {str(r[1] or ''):<14} {str(r[2] or ''):<30} "
        f"{str(r[3] or ''):<24} {r[5]}"
    )

print()
print("=" * 90)
print("2. DISTINCT PAIRS — events TABLE")
print("=" * 90)
cur.execute(
    """
SELECT event_trigger_type, datalayer_event_name, COUNT(*) AS cnt
FROM events
GROUP BY event_trigger_type, datalayer_event_name
ORDER BY event_trigger_type, datalayer_event_name
"""
)
for r in cur.fetchall():
    print(r)

print()
print("=" * 90)
print("3. SAVED Define Goals — project_complete_details.project_data")
print("=" * 90)
cur.execute(
    """
SELECT project_id, project_title, project_data
FROM project_complete_details
WHERE project_data IS NOT NULL AND is_active = 1
ORDER BY project_id
"""
)
all_saved = []
for pid, title, pdata in cur.fetchall():
    if isinstance(pdata, str):
        try:
            pdata = json.loads(pdata)
        except json.JSONDecodeError:
            continue
    if not isinstance(pdata, dict):
        continue
    for g in pdata.get("goals") or []:
        for cat in g.get("kpi_categories") or []:
            for kpi in cat.get("kpis") or []:
                for m in kpi.get("metrics") or []:
                    for ev in m.get("events") or []:
                        all_saved.append(
                            {
                                "project_id": pid,
                                "project_title": title,
                                "metric_name": m.get("metric_name"),
                                "event_id": ev.get("event_id"),
                                "event_name": ev.get("event_name"),
                                "event_trigger_type": ev.get("event_trigger_type"),
                                "datalayer_event_name": ev.get("datalayer_event_name"),
                            }
                        )

print("Total metric-event rows:", len(all_saved))
print(
    f"{'proj':<6} {'title':<20} {'metric':<30} {'trigger_type':<20} datalayer_event_name"
)
print("-" * 110)
for s in all_saved:
    print(
        f"{s['project_id']:<6} {str(s['project_title'] or '')[:19]:<20} "
        f"{str(s['metric_name'] or '')[:29]:<30} "
        f"{str(s['event_trigger_type'] or ''):<20} {s['datalayer_event_name'] or ''}"
    )

print()
print("=" * 90)
print("4. DISTINCT PAIRS — saved project_data (all projects)")
print("=" * 90)
pairs = defaultdict(set)
for s in all_saved:
    key = (s.get("event_trigger_type"), s.get("datalayer_event_name"))
    pairs[key].add(s["project_id"])
for (trig, dln), pids in sorted(pairs.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
    print(f"trigger={trig!r:24} datalayer={dln!r:30} projects={sorted(pids)}")

print()
print("=" * 90)
print("5. PROJECT 277 (Xerabank) — JSON export")
print("=" * 90)
xerabank = [s for s in all_saved if s["project_id"] == 277]
print(json.dumps(xerabank, indent=2))

c.close()
