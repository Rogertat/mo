import logging

logger = logging.getLogger(__name__)

"""
Script to run database migrations
"""
import os
import sys
import importlib.util

def run_migration(migration_file):
    """Run a specific migration file"""
    try:
        # Get the absolute path to the migration file
        migration_path = os.path.join(os.path.dirname(__file__), 'migrations', migration_file)
        
        if not os.path.exists(migration_path):
            logger.info(f"Migration file {migration_path} not found")
            return False
        
        # Load the migration module
        spec = importlib.util.spec_from_file_location("migration_module", migration_path)
        migration_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration_module)
        
        # Run the migration
        if hasattr(migration_module, 'run_migration'):
            logger.info(f"Running migration: {migration_file}")
            migration_module.run_migration()
            logger.info(f"Migration {migration_file} completed")
            return True
        else:
            logger.info(f"Migration file {migration_file} does not have a run_migration function")
            return False
    except Exception as e:
        logger.info(f"Error running migration {migration_file}: {str(e)}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        logger.info("Usage: python run_migration.py <migration_file>")
        sys.exit(1)
    
    migration_file = sys.argv[1]
    success = run_migration(migration_file)
    
    if success:
        logger.info("Migration completed successfully")
        sys.exit(0)
    else:
        logger.info("Migration failed")
        sys.exit(1) 