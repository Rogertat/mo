import pymysql

c = pymysql.connect(
    host="10.100.21.222",
    port=3306,
    user="karthickvel",
    password="Kar#do@2506",
    database="acc_xdr",
)
cur = c.cursor()
cur.execute(
    "SELECT id, name, datalayer_event_name, event_trigger_type, datalayer_trigger "
    "FROM events WHERE datalayer_event_name LIKE %s OR name LIKE %s OR datalayer_trigger LIKE %s",
    ("%page%", "%page%", "%page%"),
)
print("page events:", cur.fetchall())

cur.execute(
    "SELECT id, name, datalayer_event_name, event_trigger_type "
    "FROM events WHERE datalayer_event_name IS NOT NULL ORDER BY id DESC LIMIT 30"
)
print("\nrecent events with datalayer_event_name:")
for row in cur.fetchall():
    print(row)

c.close()
