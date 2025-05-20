from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import warnings

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# MySQL Configuration
MYSQL_CONFIG = {
    'host': '10.100.21.159',
    'user': 'francis',
    'password': 'Francis$531',
    'database': 'acc_xdr',
    'port': 3301  # Change if needed
}

# Create MySQL connection string
SQLALCHEMY_DATABASE_URL = f"mysql+pymysql://{MYSQL_CONFIG['user']}:{MYSQL_CONFIG['password']}@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"

# Create engine without the SQLite-specific connect_args
engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()