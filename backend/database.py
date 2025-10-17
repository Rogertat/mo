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
from datetime import datetime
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

# Production-ready engine configuration
try:
    # Determine if we're in production based on environment
    is_production = os.getenv('ENVIRONMENT', 'development').lower() == 'production'
    
    if is_production:
        # Production settings - optimized for high load
        pool_size = int(os.getenv('DB_POOL_SIZE', '20'))
        max_overflow = int(os.getenv('DB_MAX_OVERFLOW', '50'))
        pool_timeout = int(os.getenv('DB_POOL_TIMEOUT', '60'))
        pool_recycle = int(os.getenv('DB_POOL_RECYCLE', '3600'))
        pool_pre_ping = True
        pool_reset_on_return = 'commit'
    else:
        # Development settings - more conservative
        pool_size = int(os.getenv('DB_POOL_SIZE', '5'))
        max_overflow = int(os.getenv('DB_MAX_OVERFLOW', '10'))
        pool_timeout = int(os.getenv('DB_POOL_TIMEOUT', '30'))
        pool_recycle = int(os.getenv('DB_POOL_RECYCLE', '1800'))
        pool_pre_ping = True
        pool_reset_on_return = 'commit'
    
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=pool_pre_ping,  # Verify connections before use
        pool_recycle=pool_recycle,  # Recycle connections to prevent stale connections
        pool_timeout=pool_timeout,  # Wait for available connection
        pool_size=pool_size,  # Base pool size
        max_overflow=max_overflow,  # Additional connections during spikes
        pool_reset_on_return=pool_reset_on_return,  # Reset connections on return
        connect_args={
            "connect_timeout": 10,  # Connection establishment timeout
            "charset": "utf8mb4",   # Support full UTF-8
            "read_timeout": 30,     # Read operation timeout
            "write_timeout": 30,    # Write operation timeout
            "autocommit": True,     # Enable autocommit for better connection management
            "sql_mode": "TRADITIONAL",  # Strict SQL mode
        } if not SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}
    )
    
    # Add connection pool event listeners for monitoring
    from sqlalchemy import event
    
    @event.listens_for(engine, "connect")
    def receive_connect(dbapi_connection, connection_record):
        logger.debug("🔗 Database connection established")
    
    @event.listens_for(engine, "checkout")
    def receive_checkout(dbapi_connection, connection_record, connection_proxy):
        logger.debug("📤 Database connection checked out from pool")
    
    @event.listens_for(engine, "checkin")
    def receive_checkin(dbapi_connection, connection_record):
        logger.debug("📥 Database connection checked back into pool")
    
    @event.listens_for(engine, "invalidate")
    def receive_invalidate(dbapi_connection, connection_record, exception):
        logger.warning("⚠️ Database connection invalidated", exc_info=exception)
    
    logger.info("✅ Database engine created successfully")
    logger.info(f"📊 Pool Configuration: size={pool_size}, overflow={max_overflow}, timeout={pool_timeout}s")
    logger.info(f"🌍 Environment: {'Production' if is_production else 'Development'}")
    
except Exception as e:
    logger.error(f"❌ Error creating database engine: {str(e)}")
    logger.error("📋 Full stack trace:")
    logger.error(traceback.format_exc())
    raise

class DatabaseSessionManager:
    """Context manager for database sessions with proper cleanup and monitoring."""
    
    def __init__(self):
        self.session = None
        self.connection_attempts = 0
        self.max_retries = 3
        self.retry_delay = 1
    
    def __enter__(self):
        """Enter context and get database session."""
        attempt = 0
        
        while attempt < self.max_retries:
            try:
                self.session = Session(engine)
                self.connection_attempts = attempt + 1
                logger.debug(f"🔗 Database session created (attempt {self.connection_attempts})")
                return self.session
                
            except (OperationalError, DisconnectionError) as e:
                attempt += 1
                if attempt < self.max_retries:
                    logger.warning(f"⚠️ Database connection attempt {attempt} failed. Retrying in {self.retry_delay} seconds...")
                    time.sleep(self.retry_delay)
                    self.retry_delay *= 2  # Exponential backoff
                else:
                    logger.error(f"❌ All database connection attempts failed: {str(e)}")
                    raise
            except Exception as e:
                logger.error(f"❌ Unexpected database error: {str(e)}")
                logger.error("📋 Full stack trace:")
                logger.error(traceback.format_exc())
                raise
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context and cleanup database session."""
        if self.session:
            try:
                if exc_type is not None:
                    # Exception occurred, rollback transaction
                    self.session.rollback()
                    logger.warning(f"🔄 Database session rolled back due to exception: {exc_type.__name__}")
                else:
                    # No exception, commit transaction
                    self.session.commit()
                    logger.debug("✅ Database session committed successfully")
            except Exception as e:
                logger.error(f"❌ Error during session cleanup: {str(e)}")
                # Force rollback if commit fails
                try:
                    self.session.rollback()
                except:
                    pass
            finally:
                # Always close the session
                try:
                    self.session.close()
                    logger.debug(f"🔒 Database session closed (attempts: {self.connection_attempts})")
                except Exception as e:
                    logger.error(f"❌ Error closing database session: {str(e)}")
                self.session = None

def get_db_with_retry(max_retries=3, retry_delay=1):
    """Get database session with retry mechanism - DEPRECATED, use DatabaseSessionManager."""
    logger.warning("⚠️ get_db_with_retry is deprecated. Use DatabaseSessionManager for better connection management.")
    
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

def get_db_session():
    """Get a new database session context manager for background tasks."""
    return DatabaseSessionManager()

def safe_db_operation(operation_func, *args, **kwargs):
    """Safely execute database operations with proper connection management."""
    try:
        with DatabaseSessionManager() as db:
            return operation_func(db, *args, **kwargs)
    except Exception as e:
        logger.error(f"❌ Database operation failed: {str(e)}")
        raise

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
        total_connections = pool.size() + pool.overflow()
        checked_out = pool.checkedout()
        utilization_percentage = (checked_out / total_connections * 100) if total_connections > 0 else 0
        
        # Determine health status
        if utilization_percentage > 90:
            status = "critical"
        elif utilization_percentage > 75:
            status = "warning"
        else:
            status = "healthy"
        
        return {
            "pool_size": pool.size(),
            "max_overflow": pool.overflow(),
            "total_connections": total_connections,
            "checked_in": pool.checkedin(),
            "checked_out": checked_out,
            "invalid_connections": pool.invalid(),
            "utilization_percentage": round(utilization_percentage, 2),
            "status": status,
            "environment": os.getenv('ENVIRONMENT', 'development'),
            "database_url": SQLALCHEMY_DATABASE_URL.split('@')[-1] if '@' in SQLALCHEMY_DATABASE_URL else "sqlite",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error getting pool status: {e}")
        return {"status": "error", "error": str(e)}

def health_check():
    """Perform comprehensive database health check"""
    try:
        # Test basic connection
        with Session(engine) as session:
            session.execute(text("SELECT 1"))
        
        # Get pool status
        pool_status = get_connection_pool_status()
        
        return {
            "database": "healthy",
            "connection_test": "passed",
            "pool_status": pool_status,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {
            "database": "unhealthy",
            "connection_test": "failed",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }
    
    
