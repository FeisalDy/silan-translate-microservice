#!/usr/bin/env python3
"""
Create Translation Job - Helper script to create test translation jobs

This script creates a translation job in your PostgreSQL database for testing.
It will:
1. Create a parent translation_jobs record
2. Create translation_subtasks for novel, volumes, and chapters
3. Display the job ID for use with the worker

Usage:
    python create_test_job.py --novel-id <uuid> --from-lang en --target-lang es
"""

import argparse
import os
import sys
import uuid
from datetime import datetime

sys.path.insert(0, r'./')


def parse_args():
    parser = argparse.ArgumentParser(description='Create a translation job for testing')
    parser.add_argument(
        '--novel-id',
        type=str,
        required=True,
        help='UUID of the novel to translate'
    )
    parser.add_argument(
        '--from-lang',
        type=str,
        default='en',
        help='Source language code (default: en)'
    )
    parser.add_argument(
        '--target-lang',
        type=str,
        required=True,
        help='Target language code (e.g., es, fr, id, ja)'
    )
    parser.add_argument(
        '--db-dsn',
        type=str,
        default=os.getenv('DATABASE_DSN'),
        help='PostgreSQL connection string'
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
        '--created-by',
        type=str,
        help='UUID of user creating the job (optional)'
    )
    
    return parser.parse_args()


def create_job(conn, novel_id, from_lang, target_lang, created_by=None):
    """Create the parent translation job"""
    
    job_id = str(uuid.uuid4())
    
    cursor = conn.execute(
        """
        INSERT INTO translation_jobs (
            id, novel_id, from_lang, target_lang, status, 
            progress, total_subtasks, completed_subtasks,
            created_by, created_at, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            job_id,
            novel_id,
            from_lang,
            target_lang,
            'PENDING',
            0,
            0,  # Will be updated after subtasks created
            0,
            created_by,
            datetime.now(),
            datetime.now()
        )
    )
    
    result = cursor.fetchone()
    return result['id'] if result else job_id


def fetch_novel_structure(conn, novel_id):
    """Fetch novel, volumes, and chapters"""
    
    # Check if novel exists
    novel = conn.execute(
        "SELECT id, original_language FROM novels WHERE id = %s",
        (novel_id,)
    ).fetchone()
    
    if not novel:
        raise ValueError(f"Novel {novel_id} not found in database")
    
    # Fetch volumes
    volumes = conn.execute(
        """
        SELECT id, number 
        FROM volumes 
        WHERE novel_id = %s 
        ORDER BY number
        """,
        (novel_id,)
    ).fetchall()
    
    # Fetch chapters
    chapters = conn.execute(
        """
        SELECT c.id, c.volume_id, c.number, v.number as volume_number
        FROM chapters c
        JOIN volumes v ON v.id = c.volume_id
        WHERE v.novel_id = %s
        ORDER BY v.number, c.number
        """,
        (novel_id,)
    ).fetchall()
    
    return novel, volumes, chapters


def create_subtasks(conn, job_id, novel_id, volumes, chapters):
    """Create subtasks for novel, volumes, and chapters"""
    
    subtask_count = 0
    
    # Novel subtask (lowest priority, runs last)
    conn.execute(
        """
        INSERT INTO translation_subtasks (
            id, job_id, entity_type, entity_id, seq, priority,
            status, created_at, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(uuid.uuid4()),
            job_id,
            'NOVEL',
            novel_id,
            99999,  # Run last
            250,    # Lowest priority
            'PENDING',
            datetime.now(),
            datetime.now()
        )
    )
    subtask_count += 1
    
    # Volume subtasks (medium priority)
    for volume in volumes:
        conn.execute(
            """
            INSERT INTO translation_subtasks (
                id, job_id, entity_type, entity_id, seq, priority,
                status, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                str(uuid.uuid4()),
                job_id,
                'VOLUME',
                volume['id'],
                volume['number'],
                150,  # Medium priority
                'PENDING',
                datetime.now(),
                datetime.now()
            )
        )
        subtask_count += 1
    
    # Chapter subtasks (highest priority, run first)
    for chapter in chapters:
        conn.execute(
            """
            INSERT INTO translation_subtasks (
                id, job_id, entity_type, entity_id, 
                parent_volume_id, seq, priority,
                status, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                str(uuid.uuid4()),
                job_id,
                'CHAPTER',
                chapter['id'],
                chapter['volume_id'],
                chapter['number'],
                200,  # High priority
                'PENDING',
                datetime.now(),
                datetime.now()
            )
        )
        subtask_count += 1
    
    # Update job with total subtasks
    conn.execute(
        """
        UPDATE translation_jobs 
        SET total_subtasks = %s, updated_at = %s
        WHERE id = %s
        """,
        (subtask_count, datetime.now(), job_id)
    )
    
    return subtask_count


def main():
    args = parse_args()
    
    print("="*70)
    print("Create Translation Job")
    print("="*70)
    print()
    
    # Build database connection
    try:
        import psycopg
        from psycopg.rows import dict_row
        
        if args.db_dsn:
            print(f"Connecting to database via DSN...")
            conn = psycopg.connect(args.db_dsn, row_factory=dict_row)
        else:
            print(f"Connecting to database at {args.db_host}:{args.db_port}/{args.db_name}...")
            conn = psycopg.connect(
                host=args.db_host,
                port=args.db_port,
                dbname=args.db_name,
                user=args.db_user,
                password=args.db_password,
                row_factory=dict_row
            )
        
        print("✓ Connected to database")
        print()
        
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        print()
        print("Make sure PostgreSQL is running and credentials are correct.")
        return 1
    
    try:
        # Fetch novel structure
        print(f"Fetching novel structure for: {args.novel_id}")
        novel, volumes, chapters = fetch_novel_structure(conn, args.novel_id)
        
        print(f"✓ Found novel (original language: {novel['original_language']})")
        print(f"✓ Found {len(volumes)} volume(s)")
        print(f"✓ Found {len(chapters)} chapter(s)")
        print()
        
        # Create job
        print(f"Creating translation job...")
        print(f"  Source language: {args.from_lang}")
        print(f"  Target language: {args.target_lang}")
        
        job_id = create_job(
            conn,
            args.novel_id,
            args.from_lang,
            args.target_lang,
            args.created_by
        )
        
        print(f"✓ Created job: {job_id}")
        print()
        
        # Create subtasks
        print(f"Creating subtasks...")
        subtask_count = create_subtasks(conn, job_id, args.novel_id, volumes, chapters)
        
        print(f"✓ Created {subtask_count} subtask(s):")
        print(f"  - 1 novel subtask")
        print(f"  - {len(volumes)} volume subtask(s)")
        print(f"  - {len(chapters)} chapter subtask(s)")
        print()
        
        # Commit transaction
        conn.commit()
        print("✓ Transaction committed")
        print()
        
        # Display summary
        print("="*70)
        print("✅ Translation Job Created Successfully!")
        print("="*70)
        print()
        print(f"Job ID: {job_id}")
        print()
        print("Next steps:")
        print()
        print("1. Run the translation worker:")
        print(f"   python examples/NovelTranslation/novel_translation_worker.py \\")
        print(f"       --job-id {job_id}")
        print()
        print("2. Or check job status:")
        print(f"   SELECT * FROM translation_jobs WHERE id = '{job_id}';")
        print()
        print("3. Monitor progress:")
        print(f"   SELECT entity_type, status, COUNT(*)")
        print(f"   FROM translation_subtasks")
        print(f"   WHERE job_id = '{job_id}'")
        print(f"   GROUP BY entity_type, status;")
        print()
        
        conn.close()
        return 0
        
    except Exception as e:
        conn.rollback()
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        conn.close()
        return 1


if __name__ == '__main__':
    sys.exit(main())
