# Novel Translation Microservice

This example demonstrates how to build a translation microservice that:

1. Reads translation jobs from PostgreSQL database
2. Translates novels, volumes, and chapters to target language
3. Saves translations back to the database
4. Uses Google Translate provider

## Architecture

The microservice follows the design described in `translation_microservice.md`:

- **Entities**: Novel, Volume, Chapter (all have separate translations)
- **Job Model**: Parent `translation_jobs` table with `translation_subtasks` for each entity
- **Worker Pattern**: Reads jobs from database, processes in order, writes back atomically
- **Provider**: Uses Google Translate for translation

## Database Schema

The system expects these tables (from your Go models):

### Core Tables
- `novels` - Novel metadata
- `volumes` - Volume metadata (belongs to novel)
- `chapters` - Chapter content (belongs to volume)

### Translation Tables
- `novel_translations` - Translated novel metadata (title, description)
- `volume_translations` - Translated volume metadata (title, description)
- `chapter_translations` - Translated chapter content (title, content)

### Job Tables
- `translation_jobs` - Parent job tracking
- `translation_subtasks` - Individual translation tasks (novel/volume/chapter)

## Usage

### Option 1: Direct Job Execution

Process a single job by ID:

```bash
python novel_translation_worker.py \
    --job-id "550e8400-e29b-41d4-a716-446655440000" \
    --db-dsn "postgresql://user:pass@localhost:5432/noveldb"
```

Or using individual connection parameters:

```bash
python novel_translation_worker.py \
    --job-id "550e8400-e29b-41d4-a716-446655440000" \
    --db-host localhost \
    --db-port 5432 \
    --db-name noveldb \
    --db-user myuser \
    --db-password mypass
```

### Option 2: Redis Queue Worker (Recommended for Production)

Run a persistent worker that polls Redis queue:

```bash
# Install Redis client
pip install redis

# Set environment variables
export DATABASE_DSN="postgresql://user:pass@localhost:5432/noveldb"
export REDIS_URL="redis://localhost:6379/0"
export TRANSLATION_QUEUE="translation_jobs"

# Run worker
python redis_queue_worker.py
```

The main Go service pushes jobs to Redis:
```go
// In your Go service
jobData := map[string]interface{}{
    "job_id": job.ID,
    "output_dir": "outputs/novel_jobs",
}
jsonData, _ := json.Marshal(jobData)
redis.RPush(ctx, "translation_jobs", jsonData)
```

## Configuration

### Environment Variables

- `DATABASE_DSN` - Full PostgreSQL connection string
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` - Individual DB parameters
- `REDIS_URL` - Redis connection URL (for queue worker)
- `TRANSLATION_QUEUE` - Redis queue name (default: `translation_jobs`)
- `WORKER_ID` - Unique worker identifier

### Command Line Arguments

For `novel_translation_worker.py`:

- `--job-id` (required) - Translation job UUID
- `--db-dsn` - PostgreSQL connection string
- `--db-host`, `--db-port`, `--db-name`, `--db-user`, `--db-password` - DB connection
- `--output-dir` - Output directory for staging files
- `--target-lang` - Override target language
- `--source-lang` - Override source language
- `--no-code-filter` - Disable code content filtering
- `--max-workers` - Max examples per thread (default: 300)
- `--large-threshold` - Large chunk threshold (default: 20000)

## How It Works

### 1. Job Initialization (Your Go Service)

When a user requests translation, your Go service:

```go
// 1. Create parent job
job := &TranslationJob{
    NovelID:    novelID,
    FromLang:   "en",
    TargetLang: "es",
    Status:     "PENDING",
}
db.Create(job)

// 2. Create subtasks for all entities
// Chapters (priority 200)
for _, chapter := range chapters {
    db.Create(&TranslationSubtask{
        JobID:      job.ID,
        EntityType: "CHAPTER",
        EntityID:   chapter.ID,
        Priority:   200,
        Seq:        chapter.Number,
    })
}

// Volumes (priority 150)
for _, volume := range volumes {
    db.Create(&TranslationSubtask{
        JobID:      job.ID,
        EntityType: "VOLUME",
        EntityID:   volume.ID,
        Priority:   150,
        Seq:        volume.Number,
    })
}

// Novel (priority 250)
db.Create(&TranslationSubtask{
    JobID:      job.ID,
    EntityType: "NOVEL",
    EntityID:   novel.ID,
    Priority:   250,
    Seq:        99999,
})

// 3. Push to Redis queue
redis.RPush("translation_jobs", job.ID)
```

### 2. Worker Processing

The Python worker:

1. **Reads** job from database with `FOR UPDATE` lock
2. **Fetches** source translations (novel, volumes, chapters) from `*_translations` tables
3. **Converts** to internal format matching `NovelTranslationConfig`
4. **Translates** using Google Translate provider:
   - Novels: title + description
   - Volumes: title + description
   - Chapters: title + content
5. **Persists** translations atomically:
   - Upserts to `novel_translations`
   - Upserts to `volume_translations`
   - Upserts to `chapter_translations`
6. **Updates** job status and progress

### 3. Translation Flow

```
┌─────────────────────────────────────────────────┐
│ 1. Read Job from DB (mark IN_PROGRESS)         │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│ 2. Fetch Source Translations                    │
│    - novel_translations (from_lang)             │
│    - volume_translations (from_lang)            │
│    - chapter_translations (from_lang)           │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│ 3. Convert to NovelTranslationConfig            │
│    - Novel entity                               │
│    - Volume entities (all volumes)              │
│    - Chapter entities (all chapters)            │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│ 4. Translate (Google Provider)                  │
│    - Parallel processing for large datasets     │
│    - Code filtering (optional)                  │
│    - Validation & error handling                │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│ 5. Persist Translations (Atomic Transaction)    │
│    - Upsert novel_translations                  │
│    - Upsert volume_translations                 │
│    - Upsert chapter_translations                │
│    - Update subtask status                      │
│    - Update job progress                        │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│ 6. Mark Job COMPLETED                           │
└─────────────────────────────────────────────────┘
```

## Example: Complete Integration

### Step 1: Install Dependencies

```bash
cd /home/sesasi/project/silan-no/translator
pip install -r requirements.txt
pip install redis  # For queue worker
```

### Step 2: Set Up Environment

```bash
export DATABASE_DSN="postgresql://user:pass@localhost:5432/noveldb"
export REDIS_URL="redis://localhost:6379/0"
```

### Step 3: Run Worker

```bash
# Option A: Direct execution (testing)
python examples/NovelTranslation/novel_translation_worker.py \
    --job-id "YOUR_JOB_ID"

# Option B: Queue worker (production)
python examples/NovelTranslation/redis_queue_worker.py
```

### Step 4: Monitor Progress

Query the database to check progress:

```sql
-- Check job status
SELECT id, novel_id, status, progress, completed_subtasks, total_subtasks
FROM translation_jobs
WHERE id = 'YOUR_JOB_ID';

-- Check subtask details
SELECT entity_type, entity_id, status, result_text
FROM translation_subtasks
WHERE job_id = 'YOUR_JOB_ID'
ORDER BY priority, seq;

-- Check translations
SELECT * FROM novel_translations WHERE novel_id = 'YOUR_NOVEL_ID' AND lang = 'es';
SELECT * FROM volume_translations WHERE volume_id = 'YOUR_VOLUME_ID' AND lang = 'es';
SELECT * FROM chapter_translations WHERE chapter_id = 'YOUR_CHAPTER_ID' AND lang = 'es';
```

## Customization

### Using Different Translation Provider

To use a different provider, modify the worker:

```python
from providers import MultipleProviders  # or other provider

parser = NovelTranslationParser(
    job_id=job_id,
    translator_provider=MultipleProviders,  # Change here
    ...
)
```

### Custom Translation Fields

To translate only specific fields:

```python
parser = NovelTranslationParser(
    job_id=job_id,
    target_fields=["title"],  # Only translate titles
    ...
)
```

### Adjusting Performance

```python
parser = NovelTranslationParser(
    job_id=job_id,
    max_example_per_thread=500,        # More per thread
    large_chunks_threshold=50000,      # Larger chunks
    max_list_length_per_thread=5,      # More list items
    ...
)
```

## Error Handling

The system handles errors at multiple levels:

1. **Job Level**: If job fails, status set to `FAILED` with error message
2. **Subtask Level**: Individual subtasks can fail independently
3. **Transaction Level**: Database writes are atomic (all or nothing)
4. **Network Level**: Translation provider retries with exponential backoff

Failed jobs can be retried by resetting the status:

```sql
UPDATE translation_jobs 
SET status = 'PENDING', 
    error_message = NULL,
    started_at = NULL
WHERE id = 'YOUR_JOB_ID';
```

## Production Considerations

1. **Multiple Workers**: Run multiple `redis_queue_worker.py` instances for parallel processing
2. **Monitoring**: Track job status, success rate, processing time
3. **Rate Limiting**: Google Translate has rate limits - consider throttling
4. **Error Alerting**: Set up alerts for failed jobs
5. **Logging**: Workers log to stdout - capture with logging system
6. **Resource Management**: Monitor memory usage for large novels
7. **Database Connections**: Use connection pooling for better performance

## Troubleshooting

### Worker can't connect to database
```bash
# Test connection
python -c "import psycopg; psycopg.connect('postgresql://user:pass@host/db')"
```

### Translation provider errors
```bash
# Test Google Translate
python -c "from providers import GoogleProvider; p = GoogleProvider(); print(p.translate('Hello', 'en', 'es'))"
```

### Job stuck in IN_PROGRESS
```sql
-- Reset stuck jobs (older than 1 hour)
UPDATE translation_jobs 
SET status = 'PENDING'
WHERE status = 'IN_PROGRESS' 
  AND updated_at < NOW() - INTERVAL '1 hour';
```

## Further Reading

- See `translation_microservice.md` for detailed architecture design
- See `configs/novel_translation_config.py` for data schema
- See `translator/postgres_client.py` for database operations
- See parent `DataParser` class for translation engine details
