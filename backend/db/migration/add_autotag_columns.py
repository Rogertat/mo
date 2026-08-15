"""
Migration script to add new columns to the autotag table
"""
import mysql.connector
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Database connection parameters
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "xdr_db")

def run_migration():
    """Run the migration to add new columns to the autotag table"""
    try:
        # Connect to the database
        conn = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME
        )
        
        cursor = conn.cursor()
        
        # Check if columns already exist
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'name'")
        name_exists = cursor.fetchone()
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'description'")
        description_exists = cursor.fetchone()
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'config_json'")
        config_json_exists = cursor.fetchone()
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'created_at'")
        created_at_exists = cursor.fetchone()
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'updated_at'")
        updated_at_exists = cursor.fetchone()
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'extension_id'")
        extension_id_exists = cursor.fetchone()
        
        # Add columns if they don't exist
        if not name_exists:
            print("Adding 'name' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN name VARCHAR(255) NOT NULL DEFAULT 'Auto-Tag Configuration'")
            
            # Update existing records with a meaningful name based on project_id
            cursor.execute("SELECT id, project_id FROM autotag")
            existing_records = cursor.fetchall()
            for record in existing_records:
                autotag_id = record[0]
                project_id = record[1]
                cursor.execute(
                    "UPDATE autotag SET name = %s WHERE id = %s", 
                    (f"Auto-Tag Configuration for Project {project_id}", autotag_id)
                )
            print(f"Updated {len(existing_records)} existing records with default names")
        
        if not description_exists:
            print("Adding 'description' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN description TEXT")
        
        if not config_json_exists:
            print("Adding 'config_json' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN config_json TEXT")
        
        if not created_at_exists:
            print("Adding 'created_at' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP")
        
        if not updated_at_exists:
            print("Adding 'updated_at' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")
        
        if not extension_id_exists:
            print("Adding 'extension_id' column to autotag table")
            cursor.execute("ALTER TABLE autotag ADD COLUMN extension_id VARCHAR(255)")
        
        # Rename old columns to new names if they exist
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'created_date'")
        if cursor.fetchone():
            print("Renaming 'created_date' to 'created_at' and updating data")
            cursor.execute("UPDATE autotag SET created_at = created_date")
        
        cursor.execute("SHOW COLUMNS FROM autotag LIKE 'updated_date'")
        if cursor.fetchone():
            print("Renaming 'updated_date' to 'updated_at' and updating data")
            cursor.execute("UPDATE autotag SET updated_at = updated_date")
        
        # Commit the changes
        conn.commit()
        print("Migration completed successfully")
        
    except Exception as e:
        print(f"Migration failed: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

if __name__ == "__main__":
    run_migration() 