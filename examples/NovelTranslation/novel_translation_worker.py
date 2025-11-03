"""
Novel Translation Worker - Microservice for translating novels from Redis queue

This worker:
1. Connects to PostgreSQL database (shared with main service)
2. Reads translation jobs from the database
3. Translates novel, volume, and chapter content to selected language
4. Saves translated content to chapter_translations, volume_translations, novel_translations tables

Usage:
    python novel_translation_worker.py --job-id <uuid> --db-dsn <postgres_connection_string>

Environment Variables:
    DATABASE_DSN: PostgreSQL connection string (e.g., postgresql://user:pass@host:5432/dbname)
    REDIS_URL: Redis connection URL for queue (optional, for future queue implementation)
"""

import argparse
import os
import sys
sys.path.insert(0, r'./')

from translator import NovelTranslationParser
from providers import GoogleProvider


def parse_args():
    parser = argparse.ArgumentParser(description='Novel Translation Worker')
    parser.add_argument(
        '--job-id',
        type=str,
        required=True,
        help='Translation job UUID to process'
    )
    parser.add_argument(
        '--db-dsn',
        type=str,
        default=os.getenv('DATABASE_DSN'),
        help='PostgreSQL connection string (can use DATABASE_DSN env var)'
    )
    parser.add_argument(
        '--db-host',
        type=str,
        default=os.getenv('DB_HOST', 'localhost'),
        help='Database host'
    )
    parser.add_argument(
        '--db-port',
        type=int,
        default=int(os.getenv('DB_PORT', '5432')),
        help='Database port'
    )
    parser.add_argument(
        '--db-name',
        type=str,
        default=os.getenv('DB_NAME', 'noveldb'),
        help='Database name'
    )
    parser.add_argument(
        '--db-user',
        type=str,
        default=os.getenv('DB_USER', 'postgres'),
        help='Database user'
    )
    parser.add_argument(
        '--db-password',
        type=str,
        default=os.getenv('DB_PASSWORD', ''),
        help='Database password'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default='outputs/novel_jobs',
        help='Directory for output files and staging'
    )
    parser.add_argument(
        '--target-lang',
        type=str,
        help='Override target language (optional, uses job config by default)'
    )
    parser.add_argument(
        '--source-lang',
        type=str,
        help='Override source language (optional, uses job config by default)'
    )
    parser.add_argument(
        '--no-code-filter',
        action='store_true',
        help='Disable code filtering for translations'
    )
    parser.add_argument(
        '--max-workers',
        type=int,
        default=300,
        help='Maximum examples per thread'
    )
    parser.add_argument(
        '--large-threshold',
        type=int,
        default=20000,
        help='Large chunks threshold'
    )
    
    return parser.parse_args()


def main():
    args = parse_args()
    
    # Build database connection
    if args.db_dsn:
        db_dsn = args.db_dsn
        db_kwargs = None
    else:
        db_dsn = None
        db_kwargs = {
            'host': args.db_host,
            'port': args.db_port,
            'dbname': args.db_name,
            'user': args.db_user,
            'password': args.db_password,
        }
    
    print(f"Starting translation worker for job: {args.job_id}")
    
    try:
        # Initialize the parser
        parser = NovelTranslationParser(
            job_id=args.job_id,
            db_dsn=db_dsn,
            db_connect_kwargs=db_kwargs,
            output_dir=args.output_dir,
            translator_provider=GoogleProvider,
            target_fields=["title", "description", "content"],
            enable_code_filter=not args.no_code_filter,
            target_lang_override=args.target_lang,
            source_lang_override=args.source_lang,
            max_example_per_thread=args.max_workers,
            large_chunks_threshold=args.large_threshold,
        )
        
        # Run the complete translation workflow
        print("Reading job data from database...")
        translated_results = parser.run()
        
        print(f"\n✅ Translation job {args.job_id} completed successfully!")
        print(f"   Translated {len(translated_results)} entities")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Translation job {args.job_id} failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
