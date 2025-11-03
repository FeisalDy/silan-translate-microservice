# Novel Translation Microservice - Quick Start

## ✅ What Has Been Built

A complete translation microservice for your novel platform that:

1. **Connects to PostgreSQL** - Shares database with your main Go service
2. **Custom DataParser** - `NovelTranslationParser` for novel/volume/chapter translation
3. **Database Integration** - `PostgresClient` for all database operations
4. **Translation Pipeline** - Reads from DB, translates, writes back atomically
5. **Google Translate** - Uses Google Translate provider (as requested)
6. **Worker Scripts** - Ready-to-use workers for direct execution and Redis queue

## 📁 Files Created

### Core Implementation
- `translator/postgres_client.py` - Database operations for jobs, subtasks, and translations
- `translator/novel_job_parser.py` - Custom DataParser for novel translation jobs
- `configs/novel_translation_config.py` - Data schema for novel/volume/chapter entities

### Example Workers
- `examples/NovelTranslation/novel_translation_worker.py` - Direct job execution
- `examples/NovelTranslation/redis_queue_worker.py` - Redis queue-based worker
- `examples/NovelTranslation/example_usage.py` - Testing examples
- `examples/NovelTranslation/README.md` - Complete documentation

### Updated Files
- `translator/__init__.py` - Exports new classes
- `configs/__init__.py` - Exports NovelTranslationConfig
- `requirements.txt` - Added psycopg for PostgreSQL

## 🚀 Quick Start

### Step 1: Install Dependencies

```bash
cd /home/sesasi/project/silan-no/translator
pip install -r requirements.txt
```

### Step 2: Set Database Credentials

```bash
# Option A: Using DSN
export DATABASE_DSN="postgresql://user:password@localhost:5432/noveldb"

# Option B: Using individual parameters
export DB_HOST="localhost"
export DB_PORT="5432"
export DB_NAME="noveldb"
export DB_USER="postgres"
export DB_PASSWORD="yourpassword"
```

### Step 3: Run a Translation Job

```bash
# Replace with actual job ID from your database
python examples/NovelTranslation/novel_translation_worker.py \
    --job-id "YOUR_JOB_UUID_HERE"
```

## 📋 How It Works

### 1. Your Go Service Creates the Job

```go
// Create parent job
job := &TranslationJob{
    NovelID:    novelID,
    FromLang:   "en",      // Source language
    TargetLang: "es",      // Target language (customize as needed)
    Status:     "PENDING",
}
db.Create(job)

// Create subtasks for novel, volumes, and chapters
// (See translation_microservice.md for details)

// Optional: Push to Redis for worker pickup
redis.RPush("translation_jobs", jobJSON)
```

### 2. Python Worker Processes the Job

The worker:
1. **Reads** the job and fetches source translations from database
2. **Converts** novel/volume/chapter data to translation format
3. **Translates** using Google Translate:
   - Novel: title + description
   - Volumes: title + description (for each volume)
   - Chapters: title + content (for each chapter)
4. **Validates** translations (removes failures)
5. **Persists** to database atomically:
   - `novel_translations` table
   - `volume_translations` table
   - `chapter_translations` table
6. **Updates** job status to COMPLETED

### 3. Results Available in Database

Query the translations:

```sql
-- Novel translation
SELECT title, description 
FROM novel_translations 
WHERE novel_id = 'xxx' AND lang = 'es';

-- Volume translations
SELECT v.number, vt.title, vt.description
FROM volumes v
JOIN volume_translations vt ON vt.volume_id = v.id
WHERE v.novel_id = 'xxx' AND vt.lang = 'es'
ORDER BY v.number;

-- Chapter translations
SELECT c.number, ct.title, ct.content
FROM chapters c
JOIN chapter_translations ct ON ct.chapter_id = c.id
JOIN volumes v ON v.id = c.volume_id
WHERE v.novel_id = 'xxx' AND ct.lang = 'es'
ORDER BY v.number, c.number;
```

## 🔧 Configuration Options

### Translation Settings

```python
parser = NovelTranslationParser(
    job_id="job-uuid",
    
    # Database connection (choose one)
    db_dsn="postgresql://...",  # Full DSN
    # OR
    db_connect_kwargs={...},    # Individual parameters
    
    # Translation provider
    translator_provider=GoogleProvider,  # Uses Google Translate
    
    # What to translate
    target_fields=["title", "description", "content"],
    
    # Language overrides (optional)
    source_lang_override="en",  # Override source language
    target_lang_override="es",  # Override target language
    
    # Performance tuning
    max_example_per_thread=300,        # Parallel processing
    large_chunks_threshold=20000,      # Chunk size
    
    # Filtering
    enable_code_filter=False,  # Skip code blocks (set True for tech docs)
)
```

## 🎯 Usage Patterns

### Pattern 1: Direct Execution (Testing/Development)

```bash
python examples/NovelTranslation/novel_translation_worker.py \
    --job-id "job-uuid" \
    --db-host localhost \
    --db-name noveldb \
    --db-user postgres \
    --db-password pass
```

### Pattern 2: Redis Queue (Production)

```bash
# Install Redis support
pip install redis

# Set environment
export DATABASE_DSN="postgresql://..."
export REDIS_URL="redis://localhost:6379/0"

# Run persistent worker
python examples/NovelTranslation/redis_queue_worker.py
```

The worker will continuously poll Redis and process jobs.

### Pattern 3: Programmatic (Integration)

```python
from translator import NovelTranslationParser

parser = NovelTranslationParser(
    job_id="your-job-id",
    db_dsn="postgresql://...",
)

# Run complete workflow
results = parser.run()

# Or step-by-step
parser.read()
parser.convert()
parser.translate_converted()
parser.persist_translations()
```

## 📊 Monitoring

### Check Job Status

```python
from translator import PostgresClient

client = PostgresClient(dsn="postgresql://...")
job = client.fetch_job_descriptor("job-uuid")

print(f"Status: {job['status']}")
print(f"Progress: {job['completed_subtasks']}/{job['total_subtasks']}")
```

### Query from Database

```sql
-- Job status
SELECT id, novel_id, status, progress, 
       completed_subtasks, total_subtasks,
       from_lang, target_lang,
       error_message
FROM translation_jobs
WHERE id = 'job-uuid';

-- Subtask details
SELECT entity_type, entity_id, status, 
       started_at, finished_at, error_message
FROM translation_subtasks
WHERE job_id = 'job-uuid'
ORDER BY priority, seq;
```

## 🛠️ Customization

### Use Different Translation Provider

```python
from providers import MultipleProviders  # or create your own

parser = NovelTranslationParser(
    job_id="job-uuid",
    translator_provider=MultipleProviders,  # Change provider
    db_dsn="postgresql://...",
)
```

### Translate Only Specific Fields

```python
# Only translate titles
parser = NovelTranslationParser(
    job_id="job-uuid",
    target_fields=["title"],  # Skip descriptions and content
    db_dsn="postgresql://...",
)
```

### Add Custom Filters

See `translator/filters/` for examples. You can add:
- Code block filtering
- URL filtering
- Custom validation

## 🔍 Testing

Run the examples:

```bash
# Test with example script
python examples/NovelTranslation/example_usage.py

# Follow prompts to test different workflows
```

## 📚 Documentation

- **Complete Guide**: `examples/NovelTranslation/README.md`
- **Architecture Reference**: `todo/translation_microservice.md`
- **Config Schema**: `configs/novel_translation_config.py`
- **Database Client**: `translator/postgres_client.py`
- **Parser Implementation**: `translator/novel_job_parser.py`

## ✨ Key Features

✅ **PostgreSQL Integration** - Direct database connection with shared credentials  
✅ **Novel/Volume/Chapter Support** - Translates all entity types  
✅ **Atomic Transactions** - All-or-nothing database writes  
✅ **Google Translate** - Uses Google provider as requested  
✅ **Progress Tracking** - Real-time job progress in database  
✅ **Error Handling** - Comprehensive error tracking and recovery  
✅ **Parallel Processing** - Efficient handling of large novels  
✅ **Redis Queue Support** - Production-ready queue-based workers  

## 🚨 Important Notes

1. **Database Schema**: Ensure your PostgreSQL has the tables from your Go models
2. **Source Translations**: Jobs require source translations to exist (from_lang)
3. **Google Limits**: Google Translate has rate limits - add delays if needed
4. **Large Novels**: Very large novels are chunked automatically
5. **Job Uniqueness**: One active job per novel+target_lang combination

## 🐛 Troubleshooting

### Can't connect to database
```bash
# Test connection
python -c "import psycopg; psycopg.connect('postgresql://...')"
```

### Job not found
Check the job exists:
```sql
SELECT * FROM translation_jobs WHERE id = 'job-uuid';
```

### Translation failed
Check error message:
```sql
SELECT error_message FROM translation_jobs WHERE id = 'job-uuid';
```

## 📞 Next Steps

1. Update database credentials in worker scripts
2. Create a test translation job in your Go service
3. Run the worker to process it
4. Check results in `*_translations` tables
5. Integrate with your Redis queue for production

---

**Ready to use!** The microservice follows your requirements and the architecture from `translation_microservice.md`.
