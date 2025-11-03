# Testing the Translation Microservice

## Prerequisites

1. PostgreSQL database with your Go models/tables
2. At least one novel with volumes and chapters
3. Source translations already exist (e.g., English translations in `novel_translations`, `volume_translations`, `chapter_translations`)

## Step-by-Step Testing

### Step 1: Install Dependencies

```bash
cd /home/sesasi/project/silan-no/translator
pip install -r requirements.txt
```

### Step 2: Set Database Connection

```bash
# Option A: Use DSN
export DATABASE_DSN="postgresql://user:password@localhost:5432/noveldb"

# Option B: Use individual parameters
export DB_HOST="localhost"
export DB_PORT="5432"
export DB_NAME="noveldb"
export DB_USER="postgres"
export DB_PASSWORD="yourpassword"
```

### Step 3: Verify Installation

```bash
python check_installation.py
```

This will check:
- Python packages are installed
- Project files exist
- Database connection works
- Google Translate works

### Step 4: Check Your Novel Data

First, make sure you have a novel with source translations:

```sql
-- Find a novel with English translations
SELECT n.id, nt.title, nt.lang,
       (SELECT COUNT(*) FROM volumes WHERE novel_id = n.id) as volume_count,
       (SELECT COUNT(*) FROM chapters c 
        JOIN volumes v ON v.id = c.volume_id 
        WHERE v.novel_id = n.id) as chapter_count
FROM novels n
JOIN novel_translations nt ON nt.novel_id = n.id
WHERE nt.lang = 'en'  -- Or your source language
LIMIT 5;
```

Copy one of the novel IDs for testing.

### Step 5: Create a Translation Job

Use the helper script:

```bash
python create_test_job.py \
    --novel-id "YOUR_NOVEL_ID_HERE" \
    --from-lang en \
    --target-lang es
```

Example output:
```
✅ Translation Job Created Successfully!

Job ID: 550e8400-e29b-41d4-a716-446655440000

Next steps:
1. Run the translation worker:
   python examples/NovelTranslation/novel_translation_worker.py \
       --job-id 550e8400-e29b-41d4-a716-446655440000
```

**Save the Job ID!** You'll need it for the next step.

### Step 6: Run the Translation Worker

```bash
python examples/NovelTranslation/novel_translation_worker.py \
    --job-id "YOUR_JOB_ID_FROM_STEP_5"
```

You'll see output like:
```
Starting translation worker for job: 550e8400-e29b-41d4-a716-446655440000
Reading job data from database...
Step 1: Reading and marking job IN_PROGRESS...
Step 2: Converting entities to translation format...
  ✓ Total entities to translate: 25
Step 3: Pre-translation validation...
Step 4: Translating content...
  Translating novel metadata...
  Translating volume metadata...
  Translating chapter content...
Step 5: Post-translation validation...
Step 6: Persisting to database...
  ✓ Saved novel translation
  ✓ Saved volume translations
  ✓ Saved chapter translations

✅ Translation job completed successfully!
   Translated 25 entities
```

### Step 7: Verify Results

Check the translations in your database:

```sql
-- Check job status
SELECT id, novel_id, status, progress, 
       completed_subtasks, total_subtasks,
       from_lang, target_lang
FROM translation_jobs
WHERE id = 'YOUR_JOB_ID';

-- Should show: status='COMPLETED', progress=100

-- Check novel translation
SELECT title, description 
FROM novel_translations 
WHERE novel_id = 'YOUR_NOVEL_ID' 
  AND lang = 'es';  -- Your target language

-- Check volume translations
SELECT v.number, vt.title, vt.description
FROM volumes v
JOIN volume_translations vt ON vt.volume_id = v.id
WHERE v.novel_id = 'YOUR_NOVEL_ID'
  AND vt.lang = 'es'
ORDER BY v.number;

-- Check chapter translations (sample)
SELECT c.number, ct.title, 
       LEFT(ct.content, 100) as content_preview
FROM chapters c
JOIN volumes v ON v.id = c.volume_id
JOIN chapter_translations ct ON ct.chapter_id = c.id
WHERE v.novel_id = 'YOUR_NOVEL_ID'
  AND ct.lang = 'es'
ORDER BY v.number, c.number
LIMIT 5;
```

## Alternative: Use Example Script

For step-by-step testing with more control:

```bash
python examples/NovelTranslation/example_usage.py
```

Then select:
- Option 1: Direct translation (see each step)
- Option 2: Check job status
- Option 3: Simple workflow (one call)

## Testing Different Scenarios

### Test with Small Novel

Start with a novel that has few chapters (1-5) to test quickly:

```bash
python create_test_job.py \
    --novel-id "SMALL_NOVEL_ID" \
    --from-lang en \
    --target-lang id  # Indonesian
```

### Test with Different Languages

The system supports any language code that Google Translate supports:

```bash
# Spanish
--target-lang es

# French
--target-lang fr

# Indonesian
--target-lang id

# Japanese
--target-lang ja

# Korean
--target-lang ko

# Chinese (Simplified)
--target-lang zh-cn
```

### Test Only Titles

To translate only titles (faster for testing):

Modify `novel_translation_worker.py` to use:
```python
target_fields=["title"]  # Skip descriptions and content
```

## Troubleshooting

### Issue: "Novel not found"

Make sure the novel ID exists:
```sql
SELECT id, created_at FROM novels WHERE id = 'YOUR_ID';
```

### Issue: "No source translation found"

You need source translations to exist first:
```sql
-- Check if source translations exist
SELECT * FROM novel_translations 
WHERE novel_id = 'YOUR_ID' AND lang = 'en';

SELECT * FROM volume_translations vt
JOIN volumes v ON v.id = vt.volume_id
WHERE v.novel_id = 'YOUR_ID' AND vt.lang = 'en';

SELECT * FROM chapter_translations ct
JOIN chapters c ON c.id = ct.chapter_id
JOIN volumes v ON v.id = c.volume_id
WHERE v.novel_id = 'YOUR_ID' AND ct.lang = 'en';
```

If they don't exist, you need to create them in your main Go service first.

### Issue: "Job already exists"

Each novel can only have one job per target language:
```sql
-- Check existing jobs
SELECT id, status, target_lang 
FROM translation_jobs 
WHERE novel_id = 'YOUR_NOVEL_ID';

-- Delete old failed jobs if needed
DELETE FROM translation_jobs 
WHERE id = 'OLD_JOB_ID' AND status = 'FAILED';
```

### Issue: "Translation rate limit"

Google Translate has rate limits. If you hit them:
1. Wait a few minutes
2. Use smaller batches (reduce `--max-workers`)
3. Consider using a different provider

### Issue: Database connection fails

Test connection:
```bash
python -c "import psycopg; psycopg.connect('$DATABASE_DSN')"
```

## Production Testing

For production-like testing with Redis queue:

```bash
# Terminal 1: Start Redis
redis-server

# Terminal 2: Start worker
export DATABASE_DSN="postgresql://..."
export REDIS_URL="redis://localhost:6379/0"
python examples/NovelTranslation/redis_queue_worker.py

# Terminal 3: Create job and push to queue
python create_test_job.py --novel-id "..." --target-lang es
# Then manually push to Redis or let your Go service do it
```

## Success Criteria

A successful test should show:

✅ Job created with status 'PENDING'  
✅ Worker picks up job and marks 'IN_PROGRESS'  
✅ All entities translated (novel, volumes, chapters)  
✅ Translations saved to database  
✅ Job marked 'COMPLETED' with progress=100  
✅ Subtasks all marked 'DONE'  
✅ No error messages in job or subtasks  

## Next Steps After Testing

Once testing is successful:

1. **Integrate with Go Service**: Have your Go service create jobs and push to Redis
2. **Deploy Worker**: Run the worker as a systemd service or container
3. **Monitor**: Set up monitoring for job status and worker health
4. **Scale**: Run multiple workers for parallel processing
5. **Optimize**: Tune batch sizes and thread counts based on your load

## Quick Reference

```bash
# Create job
python create_test_job.py --novel-id <id> --target-lang es

# Run worker
python examples/NovelTranslation/novel_translation_worker.py --job-id <id>

# Check status
psql -d noveldb -c "SELECT status, progress FROM translation_jobs WHERE id='<id>'"

# View results
psql -d noveldb -c "SELECT title FROM novel_translations WHERE novel_id='<id>' AND lang='es'"
```
