import logging
import warnings
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, DisconnectionError
import time
import traceback
import urllib.parse
import os
from typing import Generator
from dotenv import load_dotenv

# Set up logging
logger = logging.getLogger(__name__)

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
    
    # # Enforce password protection for MySQL
    # if not MYSQL_CONFIG['password']:
    #     raise RuntimeError("Database password is required for MySQL connections. Set the DB_PASSWORD environment variable.")
    
    # URL encode the password to handle special characters safely
    encoded_password = urllib.parse.quote_plus(MYSQL_CONFIG['password']) if MYSQL_CONFIG['password'] else ''
    
    # Create the connection string
    connection_string = f"mysql+pymysql://{MYSQL_CONFIG['user']}:{encoded_password}@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
    return connection_string

# Create the connection string
SQLALCHEMY_DATABASE_URL = create_connection_string()

# Create engine with proper configuration
try:
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=True,  # Verify connections before use
        pool_recycle=3600,  # Recycle connections every hour (increased from 30 minutes)
        pool_timeout=30,  # Wait up to 30 seconds for connection (reduced from 60)
        pool_size=10,  # Reduced pool size to prevent exhaustion
        max_overflow=30,  # Increased overflow to handle spikes
        pool_reset_on_return='commit',  # Reset connections on return
        connect_args={
            "connect_timeout": 10,  # Reduced connection timeout
            "charset": "utf8mb4",   # Support full UTF-8
            "read_timeout": 30,     # Reduced read timeout
            "write_timeout": 30,    # Reduced write timeout
            "autocommit": True,     # Enable autocommit for better connection management
        } if not SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}
    )
    logger.info("✅ Database engine created successfully")
except Exception as e:
    logger.error(f"❌ Error creating database engine: {str(e)}")
    logger.error("📋 Full stack trace:")
    logger.error(traceback.format_exc())
    raise

def get_db_with_retry(max_retries=3, retry_delay=1):
    """Get database session with retry mechanism."""
    attempt = 0

    while attempt < max_retries:
        try:
            with Session(engine) as session:
                yield session
                return
        except (OperationalError, DisconnectionError) as e:
            attempt += 1
            if attempt < max_retries:
                logger.warning(f"⚠️ Database connection attempt {attempt} failed. Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
            else:
                logger.error(f"❌ All database connection attempts failed: {str(e)}")
                raise
        except Exception as e:
            logger.error(f"❌ Unexpected database error: {str(e)}")
            logger.error("📋 Full stack trace:")
            logger.error(traceback.format_exc())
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
        logger.info("🔧 Initializing Database Setup...")
        start_time = time.time()
        
        # Detailed connection information logging
        logger.info(f"📡 Connecting to: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}")
        logger.info(f"👤 User: {MYSQL_CONFIG['user']}")
        logger.info(f"💾 Database: {MYSQL_CONFIG['database']}")
        
        # Test connection first
        conn_test_start = time.time()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            logger.info(f"✅ Database server connection successful! (Took {time.time() - conn_test_start:.2f}s)")
        
        # Dynamically import and create tables
        import_models_start = time.time()
        logger.info("🔍 Importing database models...")
        import models
        logger.info(f"✅ Database models imported. (Took {time.time() - import_models_start:.2f}s)")
        
        create_tables_start = time.time()
        logger.info("🏗️ Creating database tables...")
        SQLModel.metadata.create_all(engine)
        logger.info(f"✅ All tables created successfully! (Took {time.time() - create_tables_start:.2f}s)")
        
        # Verify table creation
        verify_tables_start = time.time()
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tables = sorted([row[0] for row in result.fetchall()])
            
            logger.info(f"📊 Database tables created: {len(tables)}")
            logger.info(f"Tables found: {', '.join(tables)}")
            logger.info(f"✅ Table verification completed. (Took {time.time() - verify_tables_start:.2f}s)")
        
        end_time = time.time()
        logger.info(f"✅ Database initialization completed successfully in {end_time - start_time:.2f} seconds!")
        return True
    
    except Exception as e:
        logger.error(f"❌ Database Initialization Error: {e}")
        
        error_str = str(e).lower()
        if "connection refused" in error_str:
            logger.error("🔧 Connection Refused Troubleshooting:")
            logger.error("   • Ensure MySQL server is running")
            logger.error("   • Check firewall settings")
            logger.error("   • Verify MySQL service is started")
        
        elif "access denied" in error_str:
            logger.error("🔐 Access Denied Troubleshooting:")
            logger.error(f"   • Verify credentials for user: {MYSQL_CONFIG['user']}")
            logger.error("   • Check MySQL user permissions")
            logger.error("   • Ensure correct password")
        
        elif "unknown database" in error_str:
            logger.error("💾 Database Not Found Troubleshooting:")
            logger.error(f"   • Create database: {MYSQL_CONFIG['database']}")
            logger.error("   • Run: CREATE DATABASE acc_xdr;")
        
        return False

def test_connection():
    """Test database connection and display info"""
    try:
        logger.info("🧪 Testing database connection...")
        logger.info(f"   Host: {MYSQL_CONFIG['host']}")
        logger.info(f"   Port: {MYSQL_CONFIG['port']}")
        logger.info(f"   User: {MYSQL_CONFIG['user']}")
        logger.info(f"   Database: {MYSQL_CONFIG['database']}")
        
        with engine.connect() as connection:
            result = connection.execute(text("SELECT VERSION()"))
            version = result.fetchone()
            logger.info("✅ Connection successful!")
            logger.info(f"   MySQL Version: {version[0]}")
            
            result = connection.execute(text("SELECT DATABASE()"))
            db = result.fetchone()
            logger.info(f"   Current Database: {db[0]}")
            
        # Log connection pool status
        pool = engine.pool
        logger.info(f"📊 Connection Pool Status:")
        logger.info(f"   Pool Size: {pool.size()}")
        logger.info(f"   Checked In: {pool.checkedin()}")
        logger.info(f"   Checked Out: {pool.checkedout()}")
        logger.info(f"   Overflow: {pool.overflow()}")
        logger.info(f"   Invalid: {pool.invalid()}")
            
        return True
        
    except Exception as e:
        logger.error(f"❌ Connection test failed: {str(e)}")
        logger.error("📋 Full stack trace:")
        logger.error(traceback.format_exc())
        return False

def get_connection_pool_status():
    """Get current connection pool status for monitoring"""
    try:
        pool = engine.pool
        return {
            "size": pool.size(),
            "checkedin": pool.checkedin(),
            "checkedout": pool.checkedout(),
            "overflow": pool.overflow(),
            "invalid": pool.invalid(),
            "status": "healthy" if pool.checkedout() < pool.size() * 0.8 else "warning"
        }
    except Exception as e:
        logger.error(f"Error getting pool status: {e}")
        return {"status": "error", "error": str(e)}
    
    
