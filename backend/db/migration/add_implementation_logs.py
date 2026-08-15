import sqlite3
import mysql.connector
from datetime import datetime
import os
import sys
from dotenv import load_dotenv

# Add parent directory to path to import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import MYSQL_CONFIG

load_dotenv()

def run_migration():
    """Add implementation_logs column to autotag_configure table"""
    try:
        # Connect to MySQL using config
        try:
            conn = mysql.connector.connect(**MYSQL_CONFIG)
            cursor = conn.cursor()
            
            # Add implementation_logs column
            cursor.execute("""
                ALTER TABLE autotag_configure 
                ADD COLUMN implementation_logs TEXT DEFAULT '[]'
            """)
            
            conn.commit()
            print("Successfully added implementation_logs column to autotag_configure table in MySQL")
            return True
            
        except mysql.connector.Error as e:
            print(f"MySQL migration failed: {e}")
            return False
            
        finally:
            if 'cursor' in locals():
                cursor.close()
            if 'conn' in locals():
                conn.close()
            
    except Exception as e:
        print(f"Error: {e}")
        return False

if __name__ == "__main__":
    run_migration() 