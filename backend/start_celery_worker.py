#!/usr/bin/env python3
"""
Celery Worker Startup Script for Quantix Analytics Audit System
"""

import os
import sys
import subprocess
import time
import signal
from pathlib import Path

def start_celery_worker():
    """Start Celery worker with proper configuration"""
    
    # Change to backend directory
    backend_dir = Path(__file__).parent
    os.chdir(backend_dir)
    
    print("🚀 Starting Celery Worker for Quantix Analytics Audit System...")
    
    # Check if Redis is running
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, db=0)
        r.ping()
        print("✅ Redis connection successful")
    except Exception as e:
        print(f"❌ Redis connection failed: {e}")
        print("Please start Redis server first:")
        print("  - Windows: Download Redis from https://github.com/microsoftarchive/redis/releases")
        print("  - Linux/Mac: sudo systemctl start redis or brew services start redis")
        return False
    
    # Start Celery worker
    try:
        print("🔄 Starting Celery worker...")
        
        # Celery worker command
        cmd = [
            sys.executable, "-m", "celery",
            "-A", "celery_config",
            "worker",
            "--loglevel=info",
            "--concurrency=4",
            "--queues=audit_queue,analysis_queue,validation_queue,default",
            "--hostname=quantix-worker@%h",
            "--without-gossip",
            "--without-mingle",
            "--without-heartbeat"
        ]
        
        print(f"Command: {' '.join(cmd)}")
        
        # Start worker process
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1
        )
        
        print("✅ Celery worker started successfully!")
        print("📊 Worker is processing tasks...")
        print("🛑 Press Ctrl+C to stop the worker")
        
        # Monitor worker output
        try:
            for line in iter(process.stdout.readline, ''):
                if line:
                    print(f"[WORKER] {line.strip()}")
        except KeyboardInterrupt:
            print("\n🛑 Stopping Celery worker...")
            process.terminate()
            process.wait()
            print("✅ Celery worker stopped")
            
    except Exception as e:
        print(f"❌ Failed to start Celery worker: {e}")
        return False
    
    return True

def start_celery_beat():
    """Start Celery beat scheduler (optional)"""
    
    print("🔄 Starting Celery Beat Scheduler...")
    
    try:
        cmd = [
            sys.executable, "-m", "celery",
            "-A", "celery_config",
            "beat",
            "--loglevel=info"
        ]
        
        process = subprocess.Popen(cmd)
        print("✅ Celery Beat started successfully!")
        return process
        
    except Exception as e:
        print(f"❌ Failed to start Celery Beat: {e}")
        return None

def start_celery_flower():
    """Start Celery Flower monitoring (optional)"""
    
    print("🔄 Starting Celery Flower Monitoring...")
    
    try:
        cmd = [
            sys.executable, "-m", "celery",
            "-A", "celery_config",
            "flower",
            "--port=5555"
        ]
        
        process = subprocess.Popen(cmd)
        print("✅ Celery Flower started successfully!")
        print("🌐 Flower UI available at: http://localhost:5555")
        return process
        
    except Exception as e:
        print(f"❌ Failed to start Celery Flower: {e}")
        return None

def main():
    """Main function to start Celery components"""
    
    print("=" * 60)
    print("🎯 Quantix Analytics Audit System - Celery Worker")
    print("=" * 60)
    
    # Check command line arguments
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == "worker":
            start_celery_worker()
        elif command == "beat":
            start_celery_beat()
        elif command == "flower":
            start_celery_flower()
        elif command == "all":
            # Start all components
            worker_process = None
            beat_process = None
            flower_process = None
            
            try:
                # Start worker
                if start_celery_worker():
                    worker_process = True
                
                # Start beat (optional)
                beat_process = start_celery_beat()
                
                # Start flower (optional)
                flower_process = start_celery_flower()
                
                print("\n🎉 All Celery components started!")
                print("📊 Worker: Processing tasks")
                if beat_process:
                    print("⏰ Beat: Scheduling tasks")
                if flower_process:
                    print("🌐 Flower: Monitoring at http://localhost:5555")
                
                print("\n🛑 Press Ctrl+C to stop all components")
                
                # Keep running
                while True:
                    time.sleep(1)
                    
            except KeyboardInterrupt:
                print("\n🛑 Stopping all Celery components...")
                
                if beat_process:
                    beat_process.terminate()
                if flower_process:
                    flower_process.terminate()
                
                print("✅ All components stopped")
        else:
            print(f"❌ Unknown command: {command}")
            print("Available commands: worker, beat, flower, all")
    else:
        # Default: start worker only
        start_celery_worker()

if __name__ == "__main__":
    main()
