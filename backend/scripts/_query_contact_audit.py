import json
import pymysql

conn = pymysql.connect(
    host="10.100.21.222",
    port=3306,
    user="karthickvel",
    password="Kar#do@2506",
    database="acc_xdr",
    charset="utf8mb4",
)
cur = conn.cursor()

print("=== AUDIT SESSIONS ===")
for sid in [
    "audit_0be4ada3-01ef-49cc-a35f-4b6be3476560",
    "audit_37179bff-ae71-4974-8665-3ccbd48b70cf",
    "audit_9b2ab0d1-c73a-4228-9c08-5212f9384bb9",
]:
    cur.execute(
        "SELECT id, url, overall_status, health_score, created_date "
        "FROM analytics_presence_audits WHERE audit_session_id=%s",
        (sid,),
    )
    print(sid, "=>", cur.fetchone())

print("\n=== LATEST AUDIT 540 SCENARIOS ===")
cur.execute(
    "SELECT scenario_id, status, details FROM analytics_presence_scenarios WHERE audit_id=540"
)
for s in cur.fetchall():
    print(s)

print("\n=== XERABANK PROJECTS ===")
cur.execute("DESCRIBE projects")
project_cols = [r[0] for r in cur.fetchall()]
print("project cols:", project_cols)
cur.execute("SELECT * FROM projects WHERE project_url LIKE %s OR domain LIKE %s LIMIT 5", ("%xerabank%", "%xerabank%"))
projects = cur.fetchall()
print(projects)

if projects:
    pid = projects[0][0]
    print(f"\n=== EVENTS WITH pageLoad/pageload FOR PROJECT {pid} ===")
    cur.execute(
        "SELECT e.id, e.name, e.event_trigger_type, e.datalayer_event_name, e.datalayer_trigger "
        "FROM events e "
        "JOIN map_goal_kpi mgk ON 1=1 "
        "LIMIT 5"
    )
    cur.execute(
        "SELECT id, name, event_trigger_type, datalayer_event_name, datalayer_trigger "
        "FROM events WHERE datalayer_event_name LIKE %s OR name LIKE %s OR event_trigger_type LIKE %s",
        ("%page%", "%page%", "%page%"),
    )
    events = cur.fetchall()
    for e in events:
        print(e)

    print("\n=== PRESENCE AUDIT technical_details (latest contact) ===")
    cur.execute(
        "SELECT id, audit_session_id, technical_details, evidence_summary "
        "FROM analytics_presence_audits "
        "WHERE url LIKE %s ORDER BY created_date DESC LIMIT 1",
        ("%contact.html%",),
    )
    row = cur.fetchone()
    if row:
        print("audit id:", row[0], "session:", row[1])
        for label, val in [("technical_details", row[2]), ("evidence_summary", row[3])]:
            if val:
                if isinstance(val, str):
                    try:
                        val = json.loads(val)
                    except Exception:
                        pass
                print(f"\n{label}:")
                print(json.dumps(val, indent=2)[:3000])

conn.close()
