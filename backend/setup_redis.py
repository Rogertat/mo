#!/usr/bin/env python3
"""
Setup Redis for Celery (if not already running)
"""

import redis
import time

def check_redis_connection():
    """Check if Redis is running and accessible"""
    try:
        r = redis.Redis(host='localhost', port=6379, db=0)
        r.ping()
        print("SUCCESS: Redis is running and accessible")
        return True
    except redis.ConnectionError:
        print("ERROR: Redis is not running or not accessible")
        print("Please install and start Redis:")
        print("1. Download Redis from: https://github.com/microsoftarchive/redis/releases")
        print("2. Or use Docker: docker run -d -p 6379:6379 redis:alpine")
        print("3. Or install via package manager")
        return False
    except Exception as e:
        print(f"ERROR: Unexpected error connecting to Redis: {e}")
        return False

def test_redis_operations():
    """Test basic Redis operations"""
    try:
        r = redis.Redis(host='localhost', port=6379, db=0)
        
        # Test set/get
        r.set('test_key', 'test_value')
        value = r.get('test_key')
        assert value.decode() == 'test_value'
        
        # Test delete
        r.delete('test_key')
        
        print("SUCCESS: Redis operations working correctly")
        return True
        
    except Exception as e:
        print(f"ERROR: Redis operations failed: {e}")
        return False

if __name__ == "__main__":
    print("Checking Redis setup...")
    
    if check_redis_connection():
        test_redis_operations()
    else:
        print("\nRedis setup required for Celery to work properly.")
        print("The audit system will work without Celery, but async processing will be limited.")
