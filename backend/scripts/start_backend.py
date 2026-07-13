#!/usr/bin/env python3
"""
Backend Server Startup Script with Environment Support
Starts the main FastAPI server with all validation services
"""

import logging
import os
import sys
import subprocess
import platform
import socket
import argparse

logger = logging.getLogger(__name__)

def check_port_available(port):
    """Check if a port is available"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        return result != 0
    except (OSError, socket.error, OverflowError, ValueError) as e:
        # If we can't check the port, assume it's available to avoid blocking startup
        logger.info(f"Warning: Could not check port {port} availability: {e}")
        return True

def get_environment():
    """Detect the current environment"""
    env = os.environ.get("ENVIRONMENT", "development").lower()
    
    # Map environment names
    env_mapping = {
        "dev": "development",
        "local": "development", 
        "prod": "production",
        "staging": "production"
    }
    
    return env_mapping.get(env, env)

def setup_environment_variables(environment):
    """Set up environment variables based on the detected environment"""
    
    # Common development settings
    common_dev_settings = {
        "USE_SQLITE": "true",
        "DEBUG": "true",
        "PORT": "8000",
        "LOG_LEVEL": "INFO"
    }
    
    # Environment-specific settings
    env_settings = {
        "development": {
            **common_dev_settings,
            "ENVIRONMENT": "development",
        },
        "test": {
            **common_dev_settings,
            "ENVIRONMENT": "test",
            "DEBUG": "false",
        },
        "production": {
            "USE_SQLITE": "false",
            "DEBUG": "false",
            "PORT": "8000",
            "LOG_LEVEL": "WARNING",
            "ENVIRONMENT": "production",
        }
    }
    
    settings = env_settings.get(environment, env_settings["development"])
    
    for key, value in settings.items():
        os.environ.setdefault(key, value)
    
    return settings

def check_dependencies():
    """Check if required dependencies are installed"""
    try:
        import uvicorn
        import fastapi
        import sqlmodel
        logger.info(" Required dependencies found")
        return True
    except ImportError as e:
        logger.error(f"❌ Missing dependency: {e}")
        logger.info("\n💡 Install dependencies with:")
        logger.info("   pip install -r requirements.txt")
        return False

def main():
    parser = argparse.ArgumentParser(description="Start the Accelerator XDR Backend Server")
    parser.add_argument("--env", choices=["development", "test", "production"], 
                       help="Override environment detection")
    parser.add_argument("--port", type=int, default=8000, help="Port to run the server on")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind the server to")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload in development")
    parser.add_argument("--check-only", action="store_true", help="Only check configuration, don't start server")
    
    args = parser.parse_args()
    
    logger.info("🚀 Accelerator XDR Backend Server Startup")
    logger.info("=" * 60)
    
    # Check if we're in the right directory
    if not os.path.exists("main.py"):
        logger.error("❌ Error: main.py not found. Make sure you're in the backend directory.")
        sys.exit(1)
    
    # Detect environment
    environment = args.env or get_environment()
    logger.info(f"🌍 Environment: {environment}")
    logger.info(f"🐍 Python: {platform.python_version()}")
    logger.info(f"💻 Platform: {platform.system()}")
    
    # Set up environment variables
    settings = setup_environment_variables(environment)
    port = args.port
    
    # Check port availability
    if not check_port_available(port):
        logger.warning(f"⚠️  Port {port} is already in use!")
        
        if platform.system() == "Windows":
            logger.info(f"   Find process: netstat -ano | findstr :{port}")
        else:
            logger.info(f"   Find process: lsof -i :{port}")
            
        choice = input("\nContinue anyway? (y/N): ").lower()
        if choice != 'y':
            sys.exit(1)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Display configuration
    logger.info("\n📋 Configuration:")
    logger.info(f"   🌐 Host: {args.host}")
    logger.info(f"   🔌 Port: {port}")
    logger.info(f"   🗄️  Database: {'SQLite' if settings.get('USE_SQLITE') == 'true' else 'MySQL'}")
    logger.info(f"   🔍 Debug: {settings.get('DEBUG')}")
    logger.info(f"   📝 Log Level: {settings.get('LOG_LEVEL')}")
    
    logger.info("\n🌐 Server URLs:")
    logger.info(f"   📡 API: http://localhost:{port}")
    logger.info(f"   📚 Docs: http://localhost:{port}/docs")
    logger.info(f"   💊 Health: http://localhost:{port}/health")
    logger.info(f"   ✔️ Validation: http://localhost:{port}/api/validation/status")
    
    if environment == "development":
        logger.info(f"   ⚙️ Admin: http://localhost:{port}/admin")
    
    logger.info("\n🔍 Services:")
    logger.info("    Python Validation Service")
    logger.info("    Analytics Testing")
    logger.info("    Adobe AEP Integration")
    logger.info("    Project Management API")
    
    if args.check_only:
        logger.info("\n Configuration check complete!")
        return
    
    logger.info("\n" + "=" * 60)
    
    try:
        # Determine if we should use reload
        use_reload = args.reload or (environment == "development" and platform.system() != "Windows")
        
        if use_reload:
            logger.info("🔄 Auto-reload enabled")
        
        logger.info("🚀 Starting server...")
        logger.info("   Press Ctrl+C to stop")
        logger.info("=" * 60)
        
        # Start the server using main.py from backend root
        backend_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cmd = [sys.executable, "main.py"]
        
        # Set environment variables for the subprocess
        env = os.environ.copy()
        env.update(settings)
        env["PORT"] = str(port)
        env["HOST"] = args.host
        
        subprocess.run(cmd, env=env, check=True, cwd=backend_root)
        
    except KeyboardInterrupt:
        logger.info("\n🛑 Server stopped by user")
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Server failed to start: {e}")
        
        logger.info("\n🔧 Troubleshooting:")
        logger.info("   1. Check if all dependencies are installed:")
        logger.info("      pip install -r requirements.txt")
        logger.info("   2. Check if the port is available")
        logger.info("   3. Check the error logs above")
        
        if environment == "development":
            logger.info("   4. For local development, make sure you have:")
            logger.info("      - Python 3.8+")
            logger.info("      - All required packages installed")
            
        sys.exit(1)
    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main() 