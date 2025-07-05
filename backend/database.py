from sqlmodel import create_engine, Session, SQLModel, text
import urllib.parse
import warnings
import os
from dotenv import load_dotenv
import time
import traceback
from sqlalchemy.exc import OperationalError, DisconnectionError

load_dotenv()

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# MySQL Configuration - Single database setup
MYSQL_CONFIG = {
     'host': os.getenv('DB_HOST', 'localhost'),
     'user': os.getenv('DB_USER', 'root'),
     'password': os.getenv('DB_PASSWORD', ''),  # Update this with your actual MySQL password
     'database': os.getenv('DB_NAME', 'acc_xdr'),
     'port': os.getenv('DB_PORT', '3306')
}

def create_connection_string():
    """Create a properly formatted MySQL connection string."""
    # Check if we should use SQLite for development
    if os.getenv('USE_SQLITE', 'false').lower() == 'true':
        return "sqlite:///./projects.db"
    
    # URL encode the password to handle special characters safely
    encoded_password = urllib.parse.quote_plus(MYSQL_CONFIG['password']) if MYSQL_CONFIG['password'] else ''
    
    # Create the connection string
    if MYSQL_CONFIG['password']:
        connection_string = f"mysql+pymysql://{MYSQL_CONFIG['user']}:{encoded_password}@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
    else:
        # If no password, don't include the colon and password part
        connection_string = f"mysql+pymysql://{MYSQL_CONFIG['user']}@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
    
    return connection_string

# Create the connection string
SQLALCHEMY_DATABASE_URL = create_connection_string()

# Create engine with proper configuration
try:
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=True,  # Verify connections before use
        pool_recycle=1800,  # Recycle connections every 30 minutes (increased from 5)
        pool_timeout=60,  # Wait up to 60 seconds for connection (increased from 30)
        pool_size=20,  # Set a fixed pool size
        max_overflow=20,  # Allow up to 20 overflow connections (increased from 10)
        connect_args={
            "connect_timeout": 30,  # Connection timeout increased
            "charset": "utf8mb4",   # Support full UTF-8
            "read_timeout": 60,     # Read timeout in seconds
            "write_timeout": 60,    # Write timeout in seconds,
        } if not SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}
    )
    print("✅ Database engine created successfully")
except Exception as e:
    print(f"❌ Error creating database engine: {str(e)}")
    print("📋 Full stack trace:")
    traceback.print_exc()
    raise

def get_db_with_retry(max_retries=3, retry_delay=1):
    """Get database session with retry mechanism."""
    attempt = 0
    last_error = None

    while attempt < max_retries:
        try:
            with Session(engine) as session:
                yield session
                return
        except (OperationalError, DisconnectionError) as e:
            last_error = e
            attempt += 1
            if attempt < max_retries:
                print(f"⚠️ Database connection attempt {attempt} failed. Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
            else:
                print(f"❌ All database connection attempts failed: {str(e)}")
                raise
        except Exception as e:
            print(f"❌ Unexpected database error: {str(e)}")
            print("📋 Full stack trace:")
            traceback.print_exc()
            raise

# Create a proper dependency function that doesn't expose parameters
def get_db():
    """Get database session with retry mechanism for FastAPI dependency."""
    yield from get_db_with_retry()

# Function to create all tables
def create_db_and_tables():
    """
    Enhanced database table creation with comprehensive error handling.
    Includes timing for each step to diagnose performance issues.
    """
    try:
        print("🔧 Initializing Database Setup...")
        start_time = time.time()
        
        # Detailed connection information logging
        print(f"📡 Connecting to: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}")
        print(f"👤 User: {MYSQL_CONFIG['user']}")
        print(f"💾 Database: {MYSQL_CONFIG['database']}")
        
        # Test connection first
        conn_test_start = time.time()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            print(f"✅ Database server connection successful! (Took {time.time() - conn_test_start:.2f}s)")
        
        # Dynamically import and create tables
        import_models_start = time.time()
        print("🔍 Importing database models...")
        import models
        print(f"✅ Database models imported. (Took {time.time() - import_models_start:.2f}s)")
        
        create_tables_start = time.time()
        print("🏗️ Creating database tables...")
        SQLModel.metadata.create_all(engine)
        print(f"✅ All tables created successfully! (Took {time.time() - create_tables_start:.2f}s)")
        
        # Verify table creation
        verify_tables_start = time.time()
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tables = sorted([row[0] for row in result.fetchall()])
            
            print(f"📊 Database tables created: {len(tables)}")
            print("Tables found:", ", ".join(tables))
            print(f"✅ Table verification completed. (Took {time.time() - verify_tables_start:.2f}s)")
        
        end_time = time.time()
        print(f"✅ Database initialization completed successfully in {end_time - start_time:.2f} seconds!")
        return True
    
    except Exception as e:
        print(f"❌ Database Initialization Error: {e}")
        
        error_str = str(e).lower()
        if "connection refused" in error_str:
            print("🔧 Connection Refused Troubleshooting:")
            print("   • Ensure MySQL server is running")
            print("   • Check firewall settings")
            print("   • Verify MySQL service is started")
        
        elif "access denied" in error_str:
            print("🔐 Access Denied Troubleshooting:")
            print(f"   • Verify credentials for user: {MYSQL_CONFIG['user']}")
            print("   • Check MySQL user permissions")
            print("   • Ensure correct password")
        
        elif "unknown database" in error_str:
            print("💾 Database Not Found Troubleshooting:")
            print(f"   • Create database: {MYSQL_CONFIG['database']}")
            print("   • Run: CREATE DATABASE acc_xdr;")
        
        raise

# Helper function to test connection
def test_connection():
    """Test database connection independently."""
    try:
        print("🧪 Testing database connection...")
        print(f"   Host: {MYSQL_CONFIG['host']}")
        print(f"   Port: {MYSQL_CONFIG['port']}")
        print(f"   User: {MYSQL_CONFIG['user']}")
        print(f"   Database: {MYSQL_CONFIG['database']}")
        
        with engine.connect() as connection:
            result = connection.execute(text("SELECT VERSION()"))
            version = result.fetchone()
            print("✅ Connection successful!")
            print(f"   MySQL Version: {version[0]}")
            
            result = connection.execute(text("SELECT DATABASE()"))
            db = result.fetchone()
            print(f"   Current Database: {db[0]}")
            
        return True
        
    except Exception as e:
        print(f"❌ Connection test failed: {str(e)}")
        print("📋 Full stack trace:")
        traceback.print_exc()
        return False
    
    
