from sqlmodel import create_engine, Session, SQLModel, text
import urllib.parse
import warnings
import os
from dotenv import load_dotenv

load_dotenv()

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# MySQL Configuration - Single database setup
MYSQL_CONFIG = {
     'host': os.getenv('DB_HOST'),
     'user': os.getenv('DB_USER'),
     'password': os.getenv('DB_PASSWORD'),  # Update this with your actual MySQL password
     'database': os.getenv('DB_NAME'),
     'port': os.getenv('DB_PORT')
}

def create_connection_string():
    """Create a properly formatted MySQL connection string."""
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

# Debug: Print the connection string (hide password)
debug_url = SQLALCHEMY_DATABASE_URL.replace(MYSQL_CONFIG['password'], '****') if MYSQL_CONFIG['password'] else SQLALCHEMY_DATABASE_URL
print(f"🔗 Database URL: {debug_url}")

# Create engine with proper configuration
try:
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=True,  # Verify connections before use
        pool_recycle=300,  # Recycle connections every 5 minutes
        pool_timeout=30,  # Wait up to 30 seconds for connection
        max_overflow=10,  # Allow up to 10 overflow connections
        connect_args={
            "connect_timeout": 10,  # Connection timeout
            "charset": "utf8mb4",   # Support full UTF-8
        }
    )
    print("✅ Database engine created successfully")
except Exception as e:
    print(f"❌ Error creating database engine: {str(e)}")
    raise

# Dependency to get DB session
def get_db():
    """Get database session with proper error handling."""
    try:
        with Session(engine) as session:
            yield session
    except Exception as e:
        print(f"❌ Database session error: {str(e)}")
        raise

# Function to create all tables
def create_db_and_tables():
    """Create all database tables with error handling."""
    try:
        print("🔧 Testing database connection...")
        
        # Test the connection first
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            test_result = result.fetchone()
            print("✅ Database connection test successful!")
        
        # Import all models to ensure they're registered with SQLModel
        print("📝 Loading all models...")
        from models import (
            UserDB, Industry, ProjectDB, GoalDB, KpiCategoryDB, KpiDB, 
            TypeDB, MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB,
            MapGoalKpiDB, MapGoalKpiCategoryDB, MapKpiCategoryKpiDB,
            MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB,
            MapDimensionEvarDB, MapDimensionPropertyDB, MapGoalKpiCategoryKpiDB,
            KpiStructuredDetailsDB, ProjectCompleteDetailsDB, MapGoalIndustryDB,
            AutotagDB
        )
        
        # Debug: Show which tables SQLModel knows about
        known_tables = list(SQLModel.metadata.tables.keys())
        print(f"🧠 SQLModel knows about {len(known_tables)} tables: {', '.join(known_tables)}")
        
        # Verify AutotagDB is in the metadata
        if 'autotag' in known_tables:
            print("✅ AutotagDB model properly registered")
        else:
            print("❌ AutotagDB model not found in SQLModel metadata")
        
        print("🏗️  Creating database tables...")
        SQLModel.metadata.create_all(engine)
        print("✅ All tables created successfully!")
        
        # Verify tables were created
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tables = [row[0] for row in result.fetchall()]
            print(f"📋 Created {len(tables)} tables: {', '.join(tables)}")
            
            # Specifically check for autotag table
            if 'autotag' in tables:
                print("✅ Autotag table confirmed in database")
            else:
                print("❌ Autotag table missing from database")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating tables: {str(e)}")
        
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
        return False
    
    
