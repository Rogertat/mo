from sqlmodel import SQLModel, create_engine, Session
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

# MySQL Configuration
MYSQL_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_NAME'),
    'port': os.getenv('DB_PORT')
}

def create_connection_string():
    """Create a properly formatted MySQL connection string."""
    return f"mysql+pymysql://{MYSQL_CONFIG['user']}:{MYSQL_CONFIG['password']}@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"

def run_migration():
    """Run the migration to add implementation_status table"""
    engine = create_engine(create_connection_string())
    
    with Session(engine) as session:
        # Create implementation_status table
        session.execute("""
            CREATE TABLE IF NOT EXISTS implementation_status (
                implementation_id VARCHAR(255) PRIMARY KEY,
                status VARCHAR(50) NOT NULL,
                current_step INT NOT NULL,
                total_steps INT NOT NULL,
                started_at DATETIME NOT NULL,
                completed_at DATETIME,
                results TEXT,
                error TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)
        
        session.commit()
        print("✅ Successfully created implementation_status table")

if __name__ == "__main__":
    run_migration() 