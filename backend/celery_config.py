"""
Celery Configuration for Quantix Analytics Audit System
"""

import os
from celery import Celery
from kombu import Queue

# Redis configuration
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

# Create Celery instance
celery_app = Celery(
    'quantix_audit',
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=['services.celery_tasks']
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    
    # Worker settings
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    worker_max_tasks_per_child=1000,
    
    # Task routing
    task_routes={
        'services.celery_tasks.run_analytics_audit': {'queue': 'audit_queue'},
        'services.celery_tasks.run_comprehensive_audit': {'queue': 'audit_queue'},
        'services.celery_tasks.run_page_analysis': {'queue': 'analysis_queue'},
        'services.celery_tasks.run_scenario_validation': {'queue': 'validation_queue'},
    },
    
    # Queue configuration
    task_default_queue='default',
    task_queues=(
        Queue('default', routing_key='default'),
        Queue('audit_queue', routing_key='audit'),
        Queue('analysis_queue', routing_key='analysis'),
        Queue('validation_queue', routing_key='validation'),
    ),
    
    # Task time limits
    task_time_limit=300,  # 5 minutes
    task_soft_time_limit=240,  # 4 minutes
    
    # Result backend settings
    result_expires=3600,  # 1 hour
    result_persistent=True,
    
    # Monitoring
    worker_send_task_events=True,
    task_send_sent_event=True,
    
    # Retry settings
    task_default_retry_delay=60,
    task_max_retries=3,
    
    # Concurrency
    worker_concurrency=4,
)

# Optional: Configure logging
celery_app.conf.update(
    worker_log_format='[%(asctime)s: %(levelname)s/%(processName)s] %(message)s',
    worker_task_log_format='[%(asctime)s: %(levelname)s/%(processName)s][%(task_name)s(%(task_id)s)] %(message)s',
)

if __name__ == '__main__':
    celery_app.start()
