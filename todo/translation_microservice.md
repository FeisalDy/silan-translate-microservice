
Great — thanks for the correction. You’re right: **volume translations are first-class** (title, description, maybe other metadata) and cannot be treated purely as aggregates of chapters. We need the job model to explicitly include **volume** and **novel-level** translation units in addition to chapter units, and control ordering/dependencies so the final published state is consistent.

Below I’ll give a concrete, corrected design you can use immediately:

1. revised DB schema (job + subtasks supporting entity types)
2. how to create subtasks when starting a novel-scoped job
3. worker selection & processing rules (ordering + concurrency)
4. promotion rules to publish translations atomically
5. a small example SQL + pseudo-code

---

# 1) Revised table schema

We keep `translation_jobs` (parent job) and make `translation_subtasks` generic to cover chapters, volumes, and the novel itself.

```sql
-- parent job
CREATE TABLE translation_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  novel_id UUID NOT NULL,
  from_lang VARCHAR(10) NOT NULL,
  target_lang VARCHAR(10) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'PENDING', -- PENDING, IN_PROGRESS, COMPLETED, FAILED
  progress INT DEFAULT 0,           -- percent 0..100
  total_subtasks INT DEFAULT 0,
  completed_subtasks INT DEFAULT 0,
  staging_prefix TEXT,             -- optional: path prefix or identifier for staging files
  error_message TEXT,
  created_by UUID,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP DEFAULT now(),
  -- ensure only one active job per novel+target
  UNIQUE (novel_id, target_lang)
);

-- generic subtask (chapter / volume / novel)
CREATE TABLE translation_subtasks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  job_id UUID NOT NULL REFERENCES translation_jobs(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL,       -- 'chapter', 'volume', 'novel'
  entity_id UUID NOT NULL,         -- id of the chapter/volume/novel
  parent_volume_id UUID,           -- optional: helpful to group chapter -> volume
  seq INT,                         -- execution order (smaller = higher priority)
  priority INT DEFAULT 100,        -- lower = higher priority (for tie-breaking)
  status VARCHAR(20) DEFAULT 'PENDING',  -- PENDING, IN_PROGRESS, DONE, FAILED
  result_path TEXT,                -- for large text files (recommended for chapters)
  result_text TEXT,                -- for small items (volume/novel titles)
  error_message TEXT,
  started_at TIMESTAMP,
  finished_at TIMESTAMP,
  UNIQUE (job_id, entity_type, entity_id)
);
```

Notes:

* `entity_type` + `entity_id` let a subtask represent any unit (chapter / volume / novel).
* `parent_volume_id` helps grouping chapters under their volume for ordering or reporting.
* `seq` + `priority` control processing order (explained next).
* `result_path` is recommended for chapters (large content); `result_text` is fine for small metadata (volume/novel titles/descriptions).

---

# 2) Creating subtasks for a novel job

When user requests `Translate Novel N to LANG` you:

1. insert the parent job (`translation_jobs`) — returns `job_id`.
2. query DB to get volumes and chapters for that novel (ordered).
3. create subtasks:
   * For each  **chapter** : `entity_type='chapter'`, `entity_id=chapter_id`, `parent_volume_id=volume_id`, `seq=chapter_sequence`, `priority=200`
   * For each  **volume** : `entity_type='volume'`, `entity_id=volume_id`, `seq=volume_sequence`, `priority=150`
   * One final **novel** subtask: `entity_type='novel'`, `entity_id=novel_id`, `seq=99999`, `priority=250` (or whatever ordering you prefer)
4. set `total_subtasks = N` for the job.

Important: choose ordering semantics. Common pattern:

* Translate all **chapters first** (they are largest, drive volume content).
* Translate **volume metadata** (title/description) after associated chapters or concurrently (volume titles are independent).
* Translate **novel metadata** last (after volumes finished) — to ensure novel-level summary can reference translated volume titles if needed.

Example insert order (pseudo-SQL):

```sql
-- insert subtasks for chapters
INSERT INTO translation_subtasks(job_id, entity_type, entity_id, parent_volume_id, seq, priority)
VALUES
  (..., 'chapter', 'chap-1-uuid', 'vol-1-uuid', 1, 200),
  (..., 'chapter', 'chap-2-uuid', 'vol-1-uuid', 2, 200),
  ...
;

-- insert volume subtasks
INSERT INTO translation_subtasks(job_id, entity_type, entity_id, seq, priority)
VALUES
  (..., 'volume', 'vol-1-uuid', 1, 150),
  (..., 'volume', 'vol-2-uuid', 2, 150),
  ...
;

-- insert novel subtask last
INSERT INTO translation_subtasks(job_id, entity_type, entity_id, seq, priority)
VALUES (..., 'novel', 'novel-uuid', 99999, 250);
```

---

# 3) Worker selection & processing rules

Workers pick subtasks from `translation_subtasks` using a safe claim pattern (Postgres `FOR UPDATE SKIP LOCKED`) and a selection order that enforces dependencies as needed.

A recommended selection query:

```sql
SELECT id, entity_type, entity_id, parent_volume_id
FROM translation_subtasks
WHERE job_id = $1 AND status = 'PENDING'
ORDER BY priority ASC, seq ASC
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

Interpretation:

* `priority` lets you prefer volume subtasks (150) over chapter subtasks (200) or vice versa. Set priorities to enforce your desired ordering.
* `seq` ensures within each entity type you process in natural order (chapter order inside a volume).
* `FOR UPDATE SKIP LOCKED` lets multiple worker processes run safely in parallel (each gets different row).

**Suggested processing ordering for consistency:**

* Option A (safe & simple): process **chapters first** (priority lower number for chapters), then volumes, then novel. This ensures you have all chapter results available before promoting volume/novel translations.
* Option B (concurrent): allow volume subtasks to run in parallel if they don't semantically depend on chapter content. But if your volume translation must reflect chapters, keep volume after chapter.

Use priority values to implement chosen option.

---

# 4) Promotion rules (atomic publish)

You want to avoid partial visibility. Do this:

1. Worker writes chapter results to staging (S3 / shared volume) and updates its `translation_subtasks` row `status='DONE'` and `result_path=...`.
2. When **all subtasks** for the job are `DONE` (check `SELECT count(*) FROM translation_subtasks WHERE job_id=$1 AND status!='DONE'`), a promotion process runs:
   * Start a DB transaction.
   * For each chapter subtask: read staging content (S3 or local) and `INSERT ... ON CONFLICT (chapter_id, lang) DO UPDATE` into `chapter_translation`.
   * For each volume subtask: use `result_text` or aggregate translated chapter snippets and upsert into `volume_translation`.
   * Upsert novel translation.
   * Commit transaction.
3. If transaction fails, rollback and mark job `FAILED` (or leave for retry). Partial writes are prevented by the transaction.

Alternatively, use  **versioned translations** :

* Each inserted translation row gets a `run_id` (job_id) and production readers read the `latest_run_id` pointer from `novel`/`volume`/`chapter` or a separate `published_runs` table. Promotion simply flips the pointer in one transaction.

---

# 5) Failure & retry behavior

* If a  **subtask fails** , mark it `FAILED` and set the job `FAILED`. Keep staging artifacts for debugging. Optionally allow retrying failed subtasks.
* Implement a **watchdog** that resets subtasks `IN_PROGRESS` older than a threshold back to `PENDING` (for crashed workers).
* Allow re-run of the whole job by creating a new job (historic jobs preserved) or by resetting statuses.

---

# 6) Example: create job & subtasks (pseudo-code)

Go service when user requests translation:

1. BEGIN TRANSACTION
2. Insert `translation_jobs` row -> job_id
3. Query volumes and chapters for novel:
   * For each chapter, create a subtask (entity_type='chapter')
   * For each volume, create a subtask (entity_type='volume')
   * Create novel subtask (entity_type='novel')
4. UPDATE translation_jobs SET total_subtasks = X WHERE id = job_id
5. COMMIT
6. Push {job_id,...} to Redis queue

This is idempotent if guarded with `UNIQUE (novel_id,target_lang)`.

---

# 7) Worker pseudo-code (high level)

```python
while True:
    msg = redis.blpop("translate_queue")
    job_id = msg['job_id']

    # mark job in_progress
    db.execute("UPDATE translation_jobs SET status='IN_PROGRESS' WHERE id=%s", (job_id,))

    while True:
        sub = db.query_one("""
          SELECT id, entity_type, entity_id, parent_volume_id
          FROM translation_subtasks
          WHERE job_id=%s AND status='PENDING'
          ORDER BY priority ASC, seq ASC
          FOR UPDATE SKIP LOCKED
          LIMIT 1
        """, (job_id,))

        if not sub:
            break

        db.execute("UPDATE translation_subtasks SET status='IN_PROGRESS', started_at=now() WHERE id=%s", (sub.id,))
        try:
            if sub.entity_type == 'chapter':
                content = fetch_chapter_content(sub.entity_id)
                translated_path = translate_and_store(content)  # returns result_path (S3/local)
                db.execute("UPDATE translation_subtasks SET status='DONE', result_path=%s, finished_at=now() WHERE id=%s",
                           (translated_path, sub.id))
            else:  # volume or novel
                meta = fetch_meta(sub.entity_type, sub.entity_id)
                translated_text = translate_small_text(meta)  # returns small text
                db.execute("UPDATE translation_subtasks SET status='DONE', result_text=%s, finished_at=now() WHERE id=%s",
                           (translated_text, sub.id))

            # bump completed_subtasks and progress
            db.execute("UPDATE translation_jobs SET completed_subtasks = completed_subtasks + 1 WHERE id=%s", (job_id,))
            job = db.query_one("SELECT total_subtasks, completed_subtasks FROM translation_jobs WHERE id=%s", (job_id,))
            progress = int(job['completed_subtasks'] * 100 / job['total_subtasks'])
            db.execute("UPDATE translation_jobs SET progress=%s WHERE id=%s", (progress, job_id))
        except Exception as e:
            db.execute("UPDATE translation_subtasks SET status='FAILED', error_message=%s WHERE id=%s", (str(e), sub.id))
            db.execute("UPDATE translation_jobs SET status='FAILED', error_message=%s WHERE id=%s", (str(e), job_id))
            break  # or continue depending on policy

    # all subtasks processed => check all DONE
    remaining = db.query_one("SELECT count(*) FROM translation_subtasks WHERE job_id=%s AND status!='DONE'", (job_id,))
    if remaining == 0:
        promote_to_production(job_id)  # does transactionally the upserts for chapters/volumes/novel
        db.execute("UPDATE translation_jobs SET status='COMPLETED', progress=100 WHERE id=%s", (job_id,))
    else:
        # job failed or partially processed
        pass
```

---

## 8) Summary & rationale

* You *must* explicitly include **volume subtasks** because volumes have their own metadata translations.
* Keep chapter subtasks (for content) and volume subtasks (for titles/descriptions) separate but part of the same parent job so you can ensure consistency and do an atomic promotion.
* Use `priority`/`seq` to control execution order and dependencies (chapters first, then volume meta, then novel meta).
* Use staging (files or S3) for large chapter contents; keep small texts in DB `result_text`.
* Promote all results to production translation tables in one transaction to avoid inconsistent partial state.

---

If you want, I can now:

* produce the **exact SQL migrations** for `translation_jobs` + `translation_subtasks`, including the partial unique index for active jobs;
* produce a **Go function** that creates a parent job + all subtasks atomically;
* produce a **Python worker skeleton** that processes subtasks and performs promotion.

Which one would you like me to generate next?
