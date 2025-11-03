"""
Example: Testing the Novel Translation System

This script demonstrates the complete translation workflow for testing purposes.
It shows how to manually create a test job and process it.
"""

import sys
sys.path.insert(0, r'./')

from translator import NovelTranslationParser, PostgresClient
from providers import GoogleProvider


def example_direct_translation():
    """
    Example: Direct translation without Redis queue
    
    This is useful for testing and development.
    """
    
    # Connection parameters (adjust for your environment)
    DB_CONFIG = {
        'host': 'localhost',
        'port': 5432,
        'dbname': 'noveldb',
        'user': 'postgres',
        'password': 'yourpassword',
    }
    
    # Replace with actual job ID from your database
    JOB_ID = "550e8400-e29b-41d4-a716-446655440000"
    
    print("="*70)
    print("Novel Translation System - Direct Execution Example")
    print("="*70)
    print(f"\nJob ID: {JOB_ID}")
    print(f"Database: {DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}")
    print(f"Provider: Google Translate")
    print()
    
    try:
        # Create the parser
        parser = NovelTranslationParser(
            job_id=JOB_ID,
            db_connect_kwargs=DB_CONFIG,
            output_dir='outputs/test_job',
            translator_provider=GoogleProvider,
            target_fields=["title", "description", "content"],
            enable_code_filter=False,  # Disable for novels (usually no code)
            max_example_per_thread=300,
            large_chunks_threshold=20000,
        )
        
        print("Step 1: Reading job and source translations from database...")
        parser.read()
        print(f"  ✓ Job loaded: {parser.job_descriptor['status']}")
        print(f"  ✓ Novel: {parser.data_read['novel']['title']}")
        print(f"  ✓ Volumes: {len(parser.data_read['volumes'])}")
        print(f"  ✓ Chapters: {len(parser.data_read['chapters'])}")
        
        print("\nStep 2: Converting to translation format...")
        parser.convert()
        print(f"  ✓ Total entities to translate: {len(parser.converted_data)}")
        print(f"  ✓ Subtasks tracked: {len(parser.subtask_index)}")
        
        print("\nStep 3: Pre-translation validation...")
        parser.pre_translate_validate()
        print(f"  ✓ Validated: {len(parser.converted_data)} entities")
        
        print("\nStep 4: Translating content...")
        print(f"  Source: {parser.source_lang} → Target: {parser.target_lang}")
        parser.translate_converted()
        print(f"  ✓ Translation completed")
        
        print("\nStep 5: Post-translation validation...")
        parser.post_translate_validate()
        print(f"  ✓ Valid translations: {len(parser.converted_data_translated)}")
        
        print("\nStep 6: Persisting to database...")
        parser.persist_translations()
        print(f"  ✓ Saved to database")
        
        print("\n" + "="*70)
        print("✅ Translation completed successfully!")
        print("="*70)
        
        # Show results
        print("\nTranslation Results:")
        for item in parser.converted_data_translated[:3]:  # Show first 3
            entity_type = item['entity_type']
            title = item.get('title', '(no title)')
            print(f"  - {entity_type}: {title[:60]}")
        
        if len(parser.converted_data_translated) > 3:
            print(f"  ... and {len(parser.converted_data_translated) - 3} more")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True


def example_check_job_status():
    """
    Example: Check status of a translation job
    """
    
    DB_CONFIG = {
        'host': 'localhost',
        'port': 5432,
        'dbname': 'noveldb',
        'user': 'postgres',
        'password': 'yourpassword',
    }
    
    JOB_ID = "550e8400-e29b-41d4-a716-446655440000"
    
    print("\n" + "="*70)
    print("Checking Job Status")
    print("="*70 + "\n")
    
    try:
        client = PostgresClient(db_connect_kwargs=DB_CONFIG)
        job_info = client.fetch_job_descriptor(JOB_ID)
        
        if not job_info:
            print(f"❌ Job {JOB_ID} not found")
            return False
        
        print(f"Job ID: {job_info['id']}")
        print(f"Novel ID: {job_info['novel_id']}")
        print(f"Status: {job_info['status']}")
        print(f"Progress: {job_info.get('completed_subtasks', 0)}/{job_info.get('total_subtasks', 0)}")
        print(f"Languages: {job_info['from_lang']} → {job_info['target_lang']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def example_translation_workflow():
    """
    Example: Complete workflow using the run() method
    
    This is the simplest way to process a job.
    """
    
    DB_CONFIG = {
        'host': 'localhost',
        'port': 5432,
        'dbname': 'noveldb',
        'user': 'postgres',
        'password': 'yourpassword',
    }
    
    JOB_ID = "550e8400-e29b-41d4-a716-446655440000"
    
    print("\n" + "="*70)
    print("Simple Translation Workflow")
    print("="*70 + "\n")
    
    try:
        parser = NovelTranslationParser(
            job_id=JOB_ID,
            db_connect_kwargs=DB_CONFIG,
            output_dir='outputs/simple_test',
            translator_provider=GoogleProvider,
        )
        
        # Single method call does everything
        results = parser.run()
        
        print(f"\n✅ Completed: {len(results)} entities translated")
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    print("\n" + "="*70)
    print("Novel Translation System - Examples")
    print("="*70)
    print("\nNote: Update DB_CONFIG and JOB_ID in the script before running")
    print("\nAvailable examples:")
    print("  1. Direct translation (step-by-step)")
    print("  2. Check job status")
    print("  3. Simple workflow (one call)")
    print()
    
    choice = input("Select example (1-3) or 'all': ").strip()
    
    if choice == '1':
        example_direct_translation()
    elif choice == '2':
        example_check_job_status()
    elif choice == '3':
        example_translation_workflow()
    elif choice.lower() == 'all':
        example_check_job_status()
        example_translation_workflow()
    else:
        print("Invalid choice. Running example 3 (simple workflow)...")
        example_translation_workflow()
