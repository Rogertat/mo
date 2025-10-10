#!/usr/bin/env python3
"""
Test database connection and tables
"""

import os
os.environ['USE_SQLITE'] = 'true'
os.environ['PYTHONIOENCODING'] = 'utf-8'

from database import engine
from sqlmodel import Session, text

def test_database():
    try:
        with Session(engine) as session:
            # Check tables
            result = session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
            tables = [row[0] for row in result.fetchall()]
            print(f"Tables found: {tables}")
            
            # Check if projects table exists and has data
            if 'projects' in tables:
                result = session.execute(text("SELECT COUNT(*) FROM projects"))
                count = result.fetchone()[0]
                print(f"Projects table has {count} records")
                
                # Get first few projects
                result = session.execute(text("SELECT id, title FROM projects LIMIT 5"))
                projects = result.fetchall()
                print(f"Sample projects: {projects}")
            else:
                print("Projects table not found!")
                
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_database()
