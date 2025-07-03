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

# Replace the old get_db with the new retry version
get_db = get_db_with_retry

# Function to create all tables
def create_db_and_tables():
    """
    Create all database tables with error handling.
    This function now dynamically imports all models from the `models` module
    to ensure SQLModel's metadata is aware of all tables.
    """
    try:
        print("🔧 Testing database connection...")
        
        # Test the connection first
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            print("✅ Database connection test successful!")
        
        # Dynamically import all models from the models module
        # This ensures that all classes inheriting from SQLModel are registered
        print("🔍 Importing all database models...")
        import models  # Import the module
        for name in dir(models):
            obj = getattr(models, name)
            if isinstance(obj, type) and issubclass(obj, SQLModel) and hasattr(obj, '__tablename__'):
                print(f"  - Found model: {name}")

        print("🏗️  Creating database tables...")
        
        # Debug: Show which tables SQLModel knows about
        table_names = sorted([table.name for table in SQLModel.metadata.tables.values()])
        print(f"📊 SQLModel is aware of {len(table_names)} tables: {', '.join(table_names)}")
        
        SQLModel.metadata.create_all(engine)
        print("✅ All tables created successfully!")
        
        # Verify tables were created
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tables = sorted([row[0] for row in result.fetchall()])
            print(f"📋 Found {len(tables)} tables in database: {', '.join(tables)}")
            
            # Specifically check for autotag table
            if 'autotag' in tables:
                print("✅ Autotag table created successfully!")
            else:
                print("⚠️  Autotag table NOT found in database.")
                print("   Registered SQLModel tables:", table_names)
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating tables: {str(e)}")
        print("📋 Full stack trace:")
        traceback.print_exc()
        
        # Provide specific error messages
        error_str = str(e)
        if "2003" in error_str:
            print("🔧 Connection refused - Is MySQL server running?")
            print("   • Start MySQL service")
            print("   • Check host and port settings")
            print("   • Verify firewall settings")
        elif "1045" in error_str:
            print("🔧 Access denied - Check credentials:")
            print(f"   • Host: {MYSQL_CONFIG['host']}")
            print(f"   • Port: {MYSQL_CONFIG['port']}")
            print(f"   • User: {MYSQL_CONFIG['user']}")
            print(f"   • Database: {MYSQL_CONFIG['database']}")
        elif "1049" in error_str:
            print(f"🔧 Database '{MYSQL_CONFIG['database']}' doesn't exist")
            print("   • Create the database first:")
            print(f"   • CREATE DATABASE {MYSQL_CONFIG['database']};")
        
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
    
    
