"""
Redis Queue Worker for Novel Translation

This worker continuously polls Redis queue for translation jobs and processes them.
It follows the microservice pattern described in the requirements.

Usage:
    python redis_queue_worker.py

Environment Variables:
    DATABASE_DSN: PostgreSQL connection string
    REDIS_URL: Redis connection URL (default: redis://localhost:6379/0)
    TRANSLATION_QUEUE: Redis queue name (default: translation_jobs)
    WORKER_ID: Unique worker identifier (default: auto-generated)
"""

import json
import os
import sys
import time
import uuid
sys.path.insert(0, r'./')

from translator import NovelTranslationParser
from providers import GoogleProvider


def get_redis_connection():
    """Get Redis connection - placeholder for actual Redis implementation"""
    try:
        import redis
        redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
        return redis.from_url(redis_url, decode_responses=True)
    except ImportError:
        print("Warning: redis package not installed. Install with: pip install redis")
        return None


def process_job(job_data: dict) -> bool:
    """
    Process a single translation job.
    
    Args:
        job_data: Dictionary containing job_id and optional configuration
        
    Returns:
        True if successful, False otherwise
    """
    job_id = job_data.get('job_id')
    if not job_id:
        print("❌ Invalid job data: missing job_id")
        return False
    
    print(f"\n{'='*60}")
    print(f"Processing translation job: {job_id}")
    print(f"{'='*60}")
    
    # Get database connection info
    db_dsn = os.getenv('DATABASE_DSN')
    db_kwargs = None
    
    if not db_dsn:
        db_kwargs = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', '5432')),
            'dbname': os.getenv('DB_NAME', 'noveldb'),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', ''),
        }
    
    try:
        # Initialize parser with job configuration
        parser = NovelTranslationParser(
            job_id=job_id,
            db_dsn=db_dsn,
            db_connect_kwargs=db_kwargs,
            output_dir=job_data.get('output_dir', 'outputs/novel_jobs'),
            translator_provider=GoogleProvider,
            target_fields=job_data.get('target_fields', ["title", "description", "content"]),
            enable_code_filter=job_data.get('enable_code_filter', False),
            target_lang_override=job_data.get('target_lang'),
            source_lang_override=job_data.get('source_lang'),
            max_example_per_thread=job_data.get('max_workers', 300),
            large_chunks_threshold=job_data.get('large_threshold', 20000),
        )
        
        # Execute translation workflow
        translated_results = parser.run()
        
        print(f"✅ Job {job_id} completed: {len(translated_results)} entities translated")
        return True
        
    except Exception as e:
        print(f"❌ Job {job_id} failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    worker_id = os.getenv('WORKER_ID', f"worker-{uuid.uuid4().hex[:8]}")
    queue_name = os.getenv('TRANSLATION_QUEUE', 'translation_jobs')
    
    print(f"Starting Novel Translation Worker: {worker_id}")
    print(f"Queue: {queue_name}")
    print(f"Using Google Translate Provider")
    print("-" * 60)
    
    redis_client = get_redis_connection()
    
    if redis_client is None:
        print("\n⚠️  Redis not available - running in demo mode")
        print("To enable Redis queue: pip install redis")
        print("Then set REDIS_URL environment variable")
        return 1
    
    print(f"✓ Connected to Redis")
    print(f"✓ Waiting for translation jobs on queue: {queue_name}\n")
    
    # Main worker loop
    while True:
        try:
            # Blocking pop from Redis queue (30 second timeout)
            result = redis_client.blpop(queue_name, timeout=30)
            
            if result is None:
                # Timeout - no jobs available
                print(".", end="", flush=True)
                continue
            
            # Parse job data
            _, job_json = result
            job_data = json.loads(job_json)
            
            # Process the job
            success = process_job(job_data)
            
            if success:
                print(f"Worker {worker_id}: Job completed successfully\n")
            else:
                print(f"Worker {worker_id}: Job failed\n")
                
        except KeyboardInterrupt:
            print(f"\n\nShutting down worker {worker_id}...")
            break
            
        except Exception as e:
            print(f"Worker error: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(5)  # Wait before retrying
    
    print(f"Worker {worker_id} stopped")
    return 0


if __name__ == '__main__':
    sys.exit(main())
