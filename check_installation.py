#!/usr/bin/env python3
"""
Installation and Setup Verification Script

This script checks if all required components are properly installed
and configured for the Novel Translation Microservice.
"""

import sys
import os

def check_imports():
    """Check if all required packages can be imported"""
    print("Checking Python packages...")
    
    errors = []
    
    # Core packages
    packages = [
        ('psycopg', 'PostgreSQL client'),
        ('googletrans', 'Google Translate'),
        ('tqdm', 'Progress bars'),
        ('pydantic', 'Data validation'),
    ]
    
    for package, description in packages:
        try:
            __import__(package)
            print(f"  ✓ {package:20s} - {description}")
        except ImportError:
            print(f"  ✗ {package:20s} - {description} (MISSING)")
            errors.append(package)
    
    # Optional packages
    try:
        import redis
        print(f"  ✓ {'redis':20s} - Redis client (optional)")
    except ImportError:
        print(f"  ⚠ {'redis':20s} - Redis client (optional - not installed)")
    
    return errors


def check_project_structure():
    """Check if project files exist"""
    print("\nChecking project structure...")
    
    # base_path = os.path.dirname(os.path.abspath(__file__))
    # parent_path = os.path.dirname(base_path)
    parent_path = os.path.dirname(os.path.abspath(__file__))  # <-- keep only this

    required_files = [
        'translator/postgres_client.py',
        'translator/novel_job_parser.py',
        'translator/data_parser.py',
        'configs/novel_translation_config.py',
        'providers/google_provider.py',
    ]
    
    errors = []
    
    for file_path in required_files:
        full_path = os.path.join(parent_path, file_path)
        if os.path.exists(full_path):
            print(f"  ✓ {file_path}")
        else:
            print(f"  ✗ {file_path} (MISSING)")
            errors.append(file_path)
    
    return errors


def check_imports_work():
    """Try importing the main components"""
    print("\nChecking translator imports...")
    
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        
        from translator import NovelTranslationParser, PostgresClient
        print("  ✓ NovelTranslationParser")
        print("  ✓ PostgresClient")
        
        from configs import NovelTranslationConfig
        print("  ✓ NovelTranslationConfig")
        
        from providers import GoogleProvider
        print("  ✓ GoogleProvider")
        
        return True
    except Exception as e:
        print(f"  ✗ Import failed: {e}")
        return False


def check_database_connection():
    """Check if database connection works"""
    print("\nChecking database connection...")
    
    # Try to get connection string from environment
    db_dsn = os.getenv('DATABASE_DSN')
    
    if not db_dsn:
        print("  ⚠ DATABASE_DSN not set in environment")
        print("    Set it with: export DATABASE_DSN='postgresql://user:pass@host:5432/db'")
        return False
    
    try:
        import psycopg
        conn = psycopg.connect(db_dsn)
        conn.close()
        print(f"  ✓ Database connection successful")
        return True
    except Exception as e:
        print(f"  ✗ Database connection failed: {e}")
        return False


def check_google_translate():
    """Check if Google Translate works"""
    print("\nChecking Google Translate...")
    
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from providers import GoogleProvider
        
        provider = GoogleProvider()
        result = provider.translate("Hello", src="en", dest="es")
        
        if result and isinstance(result, str):
            print(f"  ✓ Translation test: 'Hello' → '{result}'")
            return True
        else:
            print(f"  ✗ Translation returned unexpected result: {result}")
            return False
    except Exception as e:
        print(f"  ✗ Translation test failed: {e}")
        return False


def main():
    print("="*70)
    print("Novel Translation Microservice - Installation Check")
    print("="*70)
    print()
    
    all_good = True
    
    # Check packages
    missing_packages = check_imports()
    if missing_packages:
        all_good = False
        print(f"\n⚠ Missing packages: {', '.join(missing_packages)}")
        print(f"   Install with: pip install -r requirements.txt")
    
    # Check project structure
    missing_files = check_project_structure()
    if missing_files:
        all_good = False
        print(f"\n⚠ Missing files detected")
    
    # Check imports
    if not check_imports_work():
        all_good = False
    
    # Check database (optional)
    check_database_connection()
    
    # Check Google Translate
    check_google_translate()
    
    print()
    print("="*70)
    
    if all_good:
        print("✅ All checks passed! System is ready to use.")
        print()
        print("Next steps:")
        print("  1. Set DATABASE_DSN environment variable")
        print("  2. Create a translation job in your database")
        print("  3. Run: python examples/NovelTranslation/novel_translation_worker.py --job-id <uuid>")
    else:
        print("❌ Some checks failed. Please fix the issues above.")
        print()
        print("Installation:")
        print("  pip install -r requirements.txt")
        print()
        print("Configuration:")
        print("  export DATABASE_DSN='postgresql://user:pass@host:5432/dbname'")
    
    print("="*70)
    
    return 0 if all_good else 1


if __name__ == '__main__':
    sys.exit(main())
