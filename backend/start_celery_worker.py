#!/usr/bin/env python3
"""
Start Celery worker for audit system
"""

import os
import sys
import subprocess

def start_celery_worker():
    """Start Celery worker"""
    print("Starting Celery worker for audit system...")
    
    # Set environment variables
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    
    try:
        # Start Celery worker
        cmd = [
            'celery', 
            '-A', 'celery_config', 
            'worker', 
            '--loglevel=info',
            '--concurrency=2',
            '--pool=solo'  # Use solo pool for Windows compatibility
        ]
        
        print(f"Running command: {' '.join(cmd)}")
        subprocess.run(cmd, check=True)
        
    except subprocess.CalledProcessError as e:
        print(f"Error starting Celery worker: {e}")
        return False
    except FileNotFoundError:
        print("Celery not found. Please install it with: pip install celery")
        return False
    
    return True

if __name__ == "__main__":
    start_celery_worker()
