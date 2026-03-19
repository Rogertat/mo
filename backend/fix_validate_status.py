import sqlite3
import os

p = os.path.join(os.getcwd(), 'projects.db')
print('DB:', p)
conn = sqlite3.connect(p)
cur = conn.cursor()
cols = [r[1] for r in cur.execute('PRAGMA table_info(projects)')]
print('projects columns:', cols)

def add_column(col_name: str, ddl: str) -> None:
    global cols
    if col_name in cols:
        print(f'{col_name} already exists')
        return
    print(f'Adding {col_name}...')
    cur.execute(ddl)
    conn.commit()
    cols = [r[1] for r in cur.execute('PRAGMA table_info(projects)')]
    print('Added.')

add_column('validate_status', 'ALTER TABLE projects ADD COLUMN validate_status INTEGER DEFAULT 0')
add_column('project_dev_url', 'ALTER TABLE projects ADD COLUMN project_dev_url VARCHAR(255) DEFAULT NULL')
add_column('project_qa_url', 'ALTER TABLE projects ADD COLUMN project_qa_url VARCHAR(255) DEFAULT NULL')
conn.close()
