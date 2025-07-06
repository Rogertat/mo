#!/usr/bin/env python3
"""
Backend Server Startup Script with Environment Support
Starts the main FastAPI server with all validation services
"""

import os
import sys
import subprocess
import platform
import socket
import argparse

def check_port_available(port):
    """Check if a port is available"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        return result != 0
    except:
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
        print("✅ Required dependencies found")
        return True
    except ImportError as e:
        print(f"❌ Missing dependency: {e}")
        print("\n💡 Install dependencies with:")
        print("   pip install -r requirements.txt")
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
    
    print("🚀 Accelerator XDR Backend Server Startup")
    print("=" * 60)
    
    # Check if we're in the right directory
    if not os.path.exists("main.py"):
        print("❌ Error: main.py not found. Make sure you're in the backend directory.")
        sys.exit(1)
    
    # Detect environment
    environment = args.env or get_environment()
    print(f"🔧 Environment: {environment}")
    print(f"🐍 Python: {platform.python_version()}")
    print(f"🖥️  Platform: {platform.system()}")
    
    # Set up environment variables
    settings = setup_environment_variables(environment)
    port = args.port
    
    # Check port availability
    if not check_port_available(port):
        print(f"⚠️  Port {port} is already in use!")
        
        if platform.system() == "Windows":
            print(f"   Find process: netstat -ano | findstr :{port}")
        else:
            print(f"   Find process: lsof -i :{port}")
            
        choice = input("\nContinue anyway? (y/N): ").lower()
        if choice != 'y':
            sys.exit(1)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Display configuration
    print("\n📋 Configuration:")
    print(f"   🌐 Host: {args.host}")
    print(f"   🔌 Port: {port}")
    print(f"   🗄️  Database: {'SQLite' if settings.get('USE_SQLITE') == 'true' else 'MySQL'}")
    print(f"   🔍 Debug: {settings.get('DEBUG')}")
    print(f"   📝 Log Level: {settings.get('LOG_LEVEL')}")
    
    print(f"\n🌐 Server URLs:")
    print(f"   API: http://localhost:{port}")
    print(f"   Docs: http://localhost:{port}/docs")
    print(f"   Health: http://localhost:{port}/health")
    print(f"   Validation: http://localhost:{port}/api/validation/status")
    
    if environment == "development":
        print(f"   Admin: http://localhost:{port}/admin")
    
    print("\n🔍 Services:")
    print("   ✅ Python Validation Service")
    print("   ✅ Analytics Testing")
    print("   ✅ Adobe AEP Integration")
    print("   ✅ Project Management API")
    
    if args.check_only:
        print("\n✅ Configuration check complete!")
        return
    
    print("\n" + "=" * 60)
    
    try:
        # Determine if we should use reload
        use_reload = args.reload or (environment == "development" and platform.system() != "Windows")
        
        if use_reload:
            print("🔄 Auto-reload enabled")
        
        print("🚀 Starting server...")
        print("   Press Ctrl+C to stop")
        print("=" * 60)
        
        # Start the server using main.py
        cmd = [sys.executable, "main.py"]
        
        # Set environment variables for the subprocess
        env = os.environ.copy()
        env.update(settings)
        env["PORT"] = str(port)
        env["HOST"] = args.host
        
        subprocess.run(cmd, env=env, check=True)
        
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user")
    except subprocess.CalledProcessError as e:
        print(f"❌ Server failed to start: {e}")
        
        print("\n🔧 Troubleshooting:")
        print("   1. Check if all dependencies are installed:")
        print("      pip install -r requirements.txt")
        print("   2. Check if the port is available")
        print("   3. Check the error logs above")
        
        if environment == "development":
            print("   4. For local development, make sure you have:")
            print("      - Python 3.8+")
            print("      - All required packages installed")
            
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main() 