import sqlite3, os
p=os.path.join(os.getcwd(), 'projects.db')
conn=sqlite3.connect(p)
cur=conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
print([r[0] for r in cur.fetchall()])
conn.close()
