import uuid
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

import psycopg
from psycopg.rows import dict_row

class TranslationJobStatus:
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class TranslationSubtaskStatus:
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    FAILED = "FAILED"


class PostgresClient:
    def __init__(self, dsn: Optional[str] = None, **connect_kwargs: Any) -> None:
        if not dsn and not connect_kwargs:
            raise ValueError("Provide either a DSN or explicit connection keyword arguments.")
        self._dsn = dsn
        self._connect_kwargs = connect_kwargs

    @contextmanager
    def connection(self):
        if self._dsn:
            conn = psycopg.connect(self._dsn, row_factory=dict_row)
        else:
            conn = psycopg.connect(row_factory=dict_row, **self._connect_kwargs)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def fetch_job_descriptor(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            cursor = conn.execute(
                """
                SELECT id, novel_id, from_lang, target_lang, status, total_subtasks, completed_subtasks
                FROM translation_jobs
                WHERE id = %s
                """,
                (job_id,),
            )
            return cursor.fetchone()

    def get_job(self, conn, job_id: str, for_update: bool = False) -> Optional[Dict[str, Any]]:
        query = (
            "SELECT * FROM translation_jobs WHERE id = %s FOR UPDATE"
            if for_update
            else "SELECT * FROM translation_jobs WHERE id = %s"
        )
        cursor = conn.execute(query, (job_id,))
        return cursor.fetchone()

    def mark_job_in_progress(self, conn, job_id: str) -> None:
        conn.execute(
            """
            UPDATE translation_jobs
            SET status = %s,
                started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                updated_at = CURRENT_TIMESTAMP,
                error_message = NULL
            WHERE id = %s
            """,
            (TranslationJobStatus.IN_PROGRESS, job_id),
        )

    def mark_job_failed(self, job_id: str, error_message: str) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE translation_jobs
                SET status = %s,
                    error_message = %s,
                    finished_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (TranslationJobStatus.FAILED, error_message, job_id),
            )

    def set_job_totals(self, conn, job_id: str, total_subtasks: int) -> None:
        conn.execute(
            """
            UPDATE translation_jobs
            SET total_subtasks = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (total_subtasks, job_id),
        )

    def update_job_progress(self, conn, job_id: str, completed: int, total_subtasks: int) -> None:
        if total_subtasks <= 0:
            progress = 100
        else:
            ratio = min(completed / total_subtasks, 1)
            progress = int(ratio * 100)
        conn.execute(
            """
            UPDATE translation_jobs
            SET completed_subtasks = %s,
                progress = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (completed, progress, job_id),
        )

    def complete_job(self, conn, job_id: str, completed: int) -> None:
        conn.execute(
            """
            UPDATE translation_jobs
            SET status = %s,
                completed_subtasks = %s,
                progress = 100,
                finished_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (TranslationJobStatus.COMPLETED, completed, job_id),
        )

    def fetch_subtasks(self, conn, job_id: str) -> List[Dict[str, Any]]:
        cursor = conn.execute(
            """
            SELECT *
            FROM translation_subtasks
            WHERE job_id = %s
            """,
            (job_id,),
        )
        return cursor.fetchall()

    def update_subtask(self, conn, job_id: str, entity_type: str, entity_id: str, status: str, result_text: Optional[str] = None) -> None:
        conn.execute(
            """
            UPDATE translation_subtasks
            SET status = %s,
                result_text = %s,
                finished_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_id = %s AND entity_type = %s AND entity_id = %s
            """,
            (status, result_text, job_id, entity_type, entity_id),
        )

    def fetch_novel_translation(self, conn, novel_id: str, lang: str) -> Optional[Dict[str, Any]]:
        cursor = conn.execute(
            """
            SELECT id, novel_id, lang, title, description
            FROM novel_translations
            WHERE novel_id = %s AND lang = %s
            """,
            (novel_id, lang),
        )
        return cursor.fetchone()

    def fetch_volume_translations(self, conn, novel_id: str, lang: str) -> List[Dict[str, Any]]:
        cursor = conn.execute(
            """
            SELECT v.id AS volume_id, v.number, vt.id AS translation_id, vt.title, vt.description
            FROM volumes v
            LEFT JOIN volume_translations vt
                ON vt.volume_id = v.id AND vt.lang = %s
            WHERE v.novel_id = %s
            ORDER BY v.number
            """,
            (lang, novel_id),
        )
        return cursor.fetchall()

    def fetch_chapter_translations(self, conn, novel_id: str, lang: str) -> List[Dict[str, Any]]:
        cursor = conn.execute(
            """
            SELECT c.id AS chapter_id,
                   c.volume_id,
                   c.number,
                   ct.id AS translation_id,
                   ct.title,
                   ct.content
            FROM chapters c
            JOIN volumes v ON v.id = c.volume_id
            LEFT JOIN chapter_translations ct
                ON ct.chapter_id = c.id AND ct.lang = %s
            WHERE v.novel_id = %s
            ORDER BY v.number, c.number
            """,
            (lang, novel_id),
        )
        return cursor.fetchall()

    def _upsert(self, conn, select_sql: str, insert_sql: str, update_sql: str, select_params: Tuple[Any, ...], insert_params: Tuple[Any, ...], update_params: Tuple[Any, ...]) -> str:
        existing = conn.execute(select_sql, select_params).fetchone()
        if existing:
            conn.execute(update_sql, update_params + (existing["id"],))
            return existing["id"]
        new_id = str(uuid.uuid4())
        conn.execute(insert_sql, (new_id,) + insert_params)
        return new_id

    def upsert_novel_translation(self, conn, novel_id: str, lang: str, title: str, description: Optional[str]) -> str:
        return self._upsert(
            conn,
            "SELECT id FROM novel_translations WHERE novel_id = %s AND lang = %s",
            """
            INSERT INTO novel_translations (id, novel_id, lang, title, description, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            """
            UPDATE novel_translations
            SET title = %s,
                description = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (novel_id, lang),
            (novel_id, lang, title, description),
            (title, description),
        )

    def upsert_volume_translation(self, conn, volume_id: str, lang: str, title: str, description: Optional[str]) -> str:
        return self._upsert(
            conn,
            "SELECT id FROM volume_translations WHERE volume_id = %s AND lang = %s",
            """
            INSERT INTO volume_translations (id, volume_id, lang, title, description, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            """
            UPDATE volume_translations
            SET title = %s,
                description = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (volume_id, lang),
            (volume_id, lang, title, description),
            (title, description),
        )

    def upsert_chapter_translation(self, conn, chapter_id: str, lang: str, title: str, content: str) -> str:
        return self._upsert(
            conn,
            "SELECT id FROM chapter_translations WHERE chapter_id = %s AND lang = %s",
            """
            INSERT INTO chapter_translations (id, chapter_id, lang, title, content, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            """
            UPDATE chapter_translations
            SET title = %s,
                content = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (chapter_id, lang),
            (chapter_id, lang, title, content),
            (title, content),
        )
