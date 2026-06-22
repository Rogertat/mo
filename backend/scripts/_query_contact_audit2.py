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

cur.execute(
    "SELECT id, project_name, project_domain_url, project_dev_url, datalayer_json "
    "FROM projects WHERE project_domain_url LIKE %s OR project_dev_url LIKE %s OR project_name LIKE %s",
    ("%xerabank%", "%xerabank%", "%xera%"),
)
projects = cur.fetchall()
print("=== PROJECTS ===")
for p in projects:
    print("id:", p[0], "name:", p[1], "domain:", p[2], "dev:", p[3])
    if p[4]:
        dl = p[4]
        if isinstance(dl, str):
            try:
                dl = json.loads(dl)
            except Exception:
                pass
        print("datalayer_json sample:", json.dumps(dl, indent=2)[:1500])

if projects:
    pid = projects[0][0]
    print(f"\n=== GOALS FOR PROJECT {pid} ===")
    cur.execute("SELECT id, name FROM goals WHERE project_id=%s LIMIT 10", (pid,))
    goals = cur.fetchall()
    print(goals)

    print("\n=== EVENTS (page-related) ===")
    cur.execute(
        "SELECT id, name, event_trigger_type, datalayer_event_name, datalayer_trigger "
        "FROM events WHERE datalayer_event_name LIKE %s OR name LIKE %s OR event_trigger_type LIKE %s "
        "ORDER BY id DESC LIMIT 30",
        ("%page%", "%page%", "%page%"),
    )
    for e in cur.fetchall():
        print(e)

    print("\n=== HEAL HISTORY / IMPLEMENTATIONS ===")
    cur.execute("SHOW TABLES LIKE '%heal%'")
    print("heal tables:", cur.fetchall())
    cur.execute("SHOW TABLES LIKE '%implement%'")
    print("impl tables:", cur.fetchall())

conn.close()
