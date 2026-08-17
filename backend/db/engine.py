import logging
import warnings
from fastapi import HTTPException
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy import text, inspect
from sqlalchemy.exc import OperationalError, DisconnectionError
import time
import traceback
import urllib.parse
import os
from typing import Generator
from datetime import datetime
from models.base import utc_now
from dotenv import load_dotenv


MSG_FULL_STACK_TRACE = "📋 Full stack trace:"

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
    
    # Enforce password protection for MySQL
    #if not MYSQL_CONFIG['password']:
    #    raise RuntimeError("Database password is required for MySQL connections. Set the DB_PASSWORD environment variable.")
    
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
        # Production settings - optimized for high load and connection safety
        # pool_recycle must be below MySQL wait_timeout (often 610s) to avoid 2013 "Lost connection"
        pool_size = int(os.getenv('DB_POOL_SIZE', '50'))           # Increased from 20
        max_overflow = int(os.getenv('DB_MAX_OVERFLOW', '100'))    # Increased from 50
        pool_timeout = int(os.getenv('DB_POOL_TIMEOUT', '60'))     # Keep at 60s
        pool_recycle = int(os.getenv('DB_POOL_RECYCLE', '600'))    # 10 min (below wait_timeout)
        pool_pre_ping = True                                        # Must be True
        pool_reset_on_return = 'rollback'                          # Changed to rollback
    else:
        # Development settings — recycle below common MySQL wait_timeout=60 (seen on
        # shared/dev hosts). Holding idle pooled connections past wait_timeout causes
        # OperationalError 2013/2006 on the next use even with pool_pre_ping.
        pool_size = int(os.getenv('DB_POOL_SIZE', '20'))           # Increased from 5
        max_overflow = int(os.getenv('DB_MAX_OVERFLOW', '40'))     # Increased from 10
        pool_timeout = int(os.getenv('DB_POOL_TIMEOUT', '30'))
        pool_recycle = int(os.getenv('DB_POOL_RECYCLE', '50'))     # below wait_timeout=60
        pool_pre_ping = True
        pool_reset_on_return = 'rollback'
    
    sqlite_url = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    if sqlite_url:
        engine = create_engine(
            SQLALCHEMY_DATABASE_URL,
            echo=False,
            connect_args={"check_same_thread": False},
        )
    else:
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
                "connect_timeout": 10,             # Connection establishment timeout
                "charset": "utf8mb4",
                "read_timeout": 60,                # Increased from 30
                "write_timeout": 60,               # Increased from 30
                # REMOVE autocommit - this can cause issues
                "sql_mode": "TRADITIONAL",
            },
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
        # Stale pooled connections are discarded and replaced automatically (pool_pre_ping).
        if exception:
            logger.debug(
                "Database connection invalidated (pool will reconnect): %s",
                exception,
            )
        else:
            logger.debug("Database connection invalidated (pool will reconnect)")
    
    logger.info(" Database engine created successfully")
    logger.info(f"📊 Pool Configuration: size={pool_size}, overflow={max_overflow}, timeout={pool_timeout}s")
    logger.info(f"🌍 Environment: {'Production' if is_production else 'Development'}")
    
except Exception as e:
    logger.error(f"❌ Error creating database engine: {str(e)}")
    logger.error(MSG_FULL_STACK_TRACE)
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
                logger.error(MSG_FULL_STACK_TRACE)
                logger.error(traceback.format_exc())
                raise
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context and cleanup database session."""
        if self.session:
            try:
                if exc_type is not None:
                    # Exception occurred, rollback transaction
                    self.session.rollback()
                    logger.warning(
                        "🔄 Database session rolled back due to exception: %s: %s",
                        exc_type.__name__,
                        exc_val,
                    )
                else:
                    # No exception, commit transaction
                    self.session.commit()
                    logger.debug(" Database session committed successfully")
            except Exception as e:
                logger.error(f"❌ Error during session cleanup: {str(e)}")
                # Force rollback if commit fails
                try:
                    self.session.rollback()
                except Exception as rollback_error:
                    logger.error(
                        "Forced rollback failed during session cleanup: %s",
                        rollback_error,
                        exc_info=True,
                    )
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
            logger.error(MSG_FULL_STACK_TRACE)
            logger.error(traceback.format_exc())
            raise

def _session_has_pending_changes(session: Session) -> bool:
    """True when the session still has uncommitted ORM writes."""
    return bool(session.new or session.dirty or session.deleted)


def _invalidate_session_connection(session: Session) -> None:
    """Drop a dead pooled connection so the next checkout reconnects."""
    try:
        conn = session.connection()
        conn.invalidate()
    except Exception as invalidate_error:
        logger.warning(
            "Could not invalidate database connection after commit failure: %s",
            invalidate_error,
            exc_info=True,
        )


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency for database sessions.
    Ensures proper cleanup even on exceptions.

    Routes that call close_read_session() before long external work rely on this
    cleanup path being safe when the session is already closed.
    """
    session = None
    try:
        session = Session(engine)
        logger.debug("🔗 Database session created")
        yield session
        if session is None or not session.is_active:
            return
        if not _session_has_pending_changes(session):
            try:
                session.rollback()
                logger.debug("Database session rolled back (no pending changes)")
            except (OperationalError, DisconnectionError) as rollback_error:
                logger.debug(
                    "Idle session rollback skipped (connection already closed): %s",
                    rollback_error,
                )
                _invalidate_session_connection(session)
            except Exception as rollback_error:
                logger.warning(
                    "Could not rollback idle request session: %s",
                    rollback_error,
                )
            return
        try:
            session.commit()
            logger.debug("✅ Database session committed")
        except (OperationalError, DisconnectionError) as commit_error:
            # Connection lost during teardown commit (e.g. MySQL 2013). Log and
            # invalidate only — do not raise HTTPException here because the route
            # may have already returned a response body to the client.
            logger.warning(f"⚠️ Connection lost during commit: {commit_error}")
            try:
                session.rollback()
                logger.debug("🔄 Rollback attempted after connection loss")
            except Exception as rollback_error:
                logger.warning(f"⚠️ Could not rollback - connection already lost: {rollback_error}")
            _invalidate_session_connection(session)
    except Exception as e:
        if session and session.is_active:
            try:
                session.rollback()
                if isinstance(e, HTTPException):
                    logger.debug(
                        "Database session rolled back after HTTP %s: %s",
                        e.status_code,
                        e.detail,
                    )
                else:
                    logger.error(f"🔄 Database session rolled back due to error: {str(e)}")
            except Exception as rollback_error:
                logger.warning(f"⚠️ Could not rollback - connection lost: {rollback_error}")
        raise
    finally:
        if session:
            try:
                if session.is_active:
                    session.close()
                    logger.debug("🔒 Database session closed")
            except Exception as close_error:
                logger.warning(f"⚠️ Error closing session: {close_error}")

def get_db_readonly() -> Generator[Session, None, None]:
    """FastAPI dependency for read-only endpoints (no commit on exit)."""
    session = None
    try:
        session = Session(engine)
        yield session
    finally:
        if session:
            try:
                session.close()
            except Exception as close_error:
                logger.warning(f"⚠️ Error closing read-only session: {close_error}")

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
            logger.info(f" Database server connection successful! (Took {time.time() - conn_test_start:.2f}s)")
        
        # Dynamically import and create tables
        import_models_start = time.time()
        logger.info("🔍 Importing database models...")
        import models
        logger.info(f" Database models imported. (Took {time.time() - import_models_start:.2f}s)")
        
        create_tables_start = time.time()
        logger.info("🏗️ Creating database tables...")
        SQLModel.metadata.create_all(engine)
        logger.info(f" All tables created successfully! (Took {time.time() - create_tables_start:.2f}s)")

        # Backward-compatible schema fix: ensure users.allowed_domain exists.
        # Some running environments may have an older users table without this column,
        # which causes ORM SELECTs to fail immediately.
        ensure_user_domain_start = time.time()
        with engine.connect() as connection:
            column_check = connection.execute(
                text(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = :db_name
                      AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'allowed_domain'
                    """
                ),
                {"db_name": MYSQL_CONFIG["database"]},
            ).scalar()
            if int(column_check or 0) == 0:
                connection.execute(text("ALTER TABLE users ADD COLUMN allowed_domain VARCHAR(255) NULL"))
                connection.commit()
                logger.info(" Added missing column users.allowed_domain")
        logger.info(f" users.allowed_domain schema check completed. (Took {time.time() - ensure_user_domain_start:.2f}s)")
        
        # Verify table creation
        verify_tables_start = time.time()
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tables = sorted([row[0] for row in result.fetchall()])
            
            logger.info(f"📊 Database tables created: {len(tables)}")
            logger.info(f"Tables found: {', '.join(tables)}")
            logger.info(f" Table verification completed. (Took {time.time() - verify_tables_start:.2f}s)")

        # Backward-compatible schema fix: ensure projects.project_detected_tools exists.
        ensure_detected_tools_start = time.time()
        with engine.connect() as connection:
            inspector = inspect(connection)
            project_columns = {col.get("name") for col in inspector.get_columns("projects")}
            if "project_detected_tools" not in project_columns:
                dialect = connection.dialect.name
                if dialect == "sqlite":
                    connection.execute(text("ALTER TABLE projects ADD COLUMN project_detected_tools VARCHAR(255)"))
                else:
                    connection.execute(text("ALTER TABLE projects ADD COLUMN project_detected_tools VARCHAR(255) NULL"))
                connection.commit()
                logger.info(" Added missing column projects.project_detected_tools")
        logger.info(
            f" projects.project_detected_tools schema check completed. "
            f"(Took {time.time() - ensure_detected_tools_start:.2f}s)"
        )

        # Backward-compatible schema fix: ensure analytics_presence_audits.performance_metrics exists.
        ensure_perf_metrics_start = time.time()
        with engine.connect() as connection:
            inspector = inspect(connection)
            audit_columns = {
                col.get("name") for col in inspector.get_columns("analytics_presence_audits")
            }
            if "performance_metrics" not in audit_columns:
                dialect = connection.dialect.name
                if dialect == "sqlite":
                    connection.execute(
                        text(
                            "ALTER TABLE analytics_presence_audits "
                            "ADD COLUMN performance_metrics JSON"
                        )
                    )
                else:
                    connection.execute(
                        text(
                            "ALTER TABLE analytics_presence_audits "
                            "ADD COLUMN performance_metrics JSON NULL"
                        )
                    )
                connection.commit()
                logger.info(" Added missing column analytics_presence_audits.performance_metrics")
        logger.info(
            f" analytics_presence_audits.performance_metrics schema check completed. "
            f"(Took {time.time() - ensure_perf_metrics_start:.2f}s)"
        )

        # Backward-compatible schema fix: ensure analytics_presence_audits.audit_group_id exists.
        ensure_group_id_start = time.time()
        with engine.connect() as connection:
            inspector = inspect(connection)
            audit_columns = {
                col.get("name") for col in inspector.get_columns("analytics_presence_audits")
            }
            if "audit_group_id" not in audit_columns:
                dialect = connection.dialect.name
                if dialect == "sqlite":
                    connection.execute(
                        text(
                            "ALTER TABLE analytics_presence_audits "
                            "ADD COLUMN audit_group_id VARCHAR(64)"
                        )
                    )
                else:
                    connection.execute(
                        text(
                            "ALTER TABLE analytics_presence_audits "
                            "ADD COLUMN audit_group_id VARCHAR(64) NULL"
                        )
                    )
                connection.commit()
                logger.info(" Added missing column analytics_presence_audits.audit_group_id")

            indexes = {idx.get("name") for idx in inspector.get_indexes("analytics_presence_audits")}
            if "ix_analytics_presence_audit_group" not in indexes:
                dialect = connection.dialect.name
                if dialect == "sqlite":
                    connection.execute(
                        text(
                            "CREATE INDEX IF NOT EXISTS ix_analytics_presence_audit_group "
                            "ON analytics_presence_audits (audit_group_id)"
                        )
                    )
                else:
                    connection.execute(
                        text(
                            "CREATE INDEX ix_analytics_presence_audit_group "
                            "ON analytics_presence_audits (audit_group_id)"
                        )
                    )
                connection.commit()
                logger.info(" Added index ix_analytics_presence_audit_group")

            composite_index = "ix_analytics_presence_audit_group_created"
            if composite_index not in indexes:
                dialect = connection.dialect.name
                if dialect == "sqlite":
                    connection.execute(
                        text(
                            f"CREATE INDEX IF NOT EXISTS {composite_index} "
                            "ON analytics_presence_audits (audit_group_id, created_date)"
                        )
                    )
                else:
                    connection.execute(
                        text(
                            f"CREATE INDEX {composite_index} "
                            "ON analytics_presence_audits (audit_group_id, created_date)"
                        )
                    )
                connection.commit()
                logger.info(f" Added index {composite_index}")
        logger.info(
            f" analytics_presence_audits.audit_group_id schema check completed. "
            f"(Took {time.time() - ensure_group_id_start:.2f}s)"
        )
        
        end_time = time.time()
        logger.info(f" Database initialization completed successfully in {end_time - start_time:.2f} seconds!")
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
            logger.info(" Connection successful!")
            logger.info(f"   MySQL Version: {version[0]}")
            
            result = connection.execute(text("SELECT DATABASE()"))
            db = result.fetchone()
            logger.info(f"   Current Database: {db[0]}")
            
        # Log connection pool status
        pool = engine.pool
        logger.info("📊 Connection Pool Status:")
        logger.info(f"   Pool Size: {pool.size()}")
        logger.info(f"   Checked Out: {pool.checkedout()}")
        logger.info(f"   Max Overflow: {pool.overflow()}")
        logger.info(f"   Total Available: {pool.size() + pool.overflow()}")
            
        return True
        
    except Exception as e:
        logger.error(f"❌ Connection test failed: {str(e)}")
        logger.error(MSG_FULL_STACK_TRACE)
        logger.error(traceback.format_exc())
        return False

def monitor_pool_overflow():
    """
    Monitor connection pool for warning signs.
    Call this periodically or in health checks.
    """
    try:
        pool = engine.pool
        total = pool.size() + pool.overflow()
        checked_out = pool.checkedout()
        utilization = (checked_out / total * 100) if total > 0 else 0
        
        if utilization > 90:
            logger.critical(f"🚨 CRITICAL: Pool at {utilization:.1f}% capacity!")
        elif utilization > 75:
            logger.warning(f"⚠️ WARNING: Pool at {utilization:.1f}% capacity")
        
        return {
            "total_connections": total,
            "in_use": checked_out,
            "available": total - checked_out,
            "utilization_pct": round(utilization, 2)
        }
    except Exception as e:
        logger.error(f"Pool monitoring error: {e}")
        return None

def get_connection_pool_status():
    """Get current connection pool status for monitoring"""
    try:
        pool = engine.pool
        
        # SQLAlchemy 2.0 compatible pool metrics
        pool_size = pool.size()
        max_overflow = pool.overflow()
        total_connections = pool_size + max_overflow
        checked_out = pool.checkedout()
        
        # Calculate available connections (approximate)
        # In SQLAlchemy 2.0, we don't have direct access to checked_in count
        # So we estimate: available = total - checked_out
        available_connections = total_connections - checked_out
        
        utilization_percentage = (checked_out / total_connections * 100) if total_connections > 0 else 0
        
        # Determine health status
        if utilization_percentage > 90:
            status = "critical"
        elif utilization_percentage > 75:
            status = "warning"
        else:
            status = "healthy"
        
        return {
            "pool_size": pool_size,
            "max_overflow": max_overflow,
            "total_connections": total_connections,
            "checked_out": checked_out,
            "in_use": checked_out,  # alias for compatibility with load test script
            "available": available_connections,
            "utilization_percentage": round(utilization_percentage, 2),
            "status": status,
            "environment": os.getenv('ENVIRONMENT', 'development'),
            "database_url": SQLALCHEMY_DATABASE_URL.split('@')[-1] if '@' in SQLALCHEMY_DATABASE_URL else "sqlite",
            "timestamp": utc_now().isoformat()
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
            "timestamp": utc_now().isoformat()
        }
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {
            "database": "unhealthy",
            "connection_test": "failed",
            "error": str(e),
            "timestamp": utc_now().isoformat()
        }
    
    
