import os
from typing import Dict, List, Optional, Tuple

from configs import NovelTranslationConfig
from providers import GoogleProvider

from .data_parser import DataParser
from .postgres_client import (
    PostgresClient,
    TranslationJobStatus,
    TranslationSubtaskStatus,
)
from .utils import safe_tqdm_write


class NovelTranslationParser(DataParser):
    """Parse translation jobs stored in PostgreSQL and push translated text back."""

    ENTITY_NOVEL = "NOVEL"
    ENTITY_VOLUME = "VOLUME"
    ENTITY_CHAPTER = "CHAPTER"

    def __init__(
        self,
        job_id: str,
        *,
        db_dsn: Optional[str] = None,
        db_connect_kwargs: Optional[Dict[str, str]] = None,
        output_dir: str = "outputs/novel_jobs",
        translator_provider=GoogleProvider,
        target_fields: Optional[List[str]] = None,
        enable_code_filter: bool = False,
        target_lang_override: Optional[str] = None,
        source_lang_override: Optional[str] = None,
        max_example_length: int = 1000,
        max_example_per_thread: int = 50,
        large_chunks_threshold: int = 20000,
        max_list_length_per_thread: int = 3,
        average_string_length_in_list: int = 1600,
    ) -> None:
        connect_kwargs = db_connect_kwargs or {}
        self.db_client = PostgresClient(dsn=db_dsn, **connect_kwargs)
        self.job_id = job_id
        self.job_descriptor = self.db_client.fetch_job_descriptor(job_id)
        if not self.job_descriptor:
            raise ValueError(f"Translation job {job_id} not found")

        self.source_lang = source_lang_override or self.job_descriptor["from_lang"]
        self.target_lang = target_lang_override or self.job_descriptor["target_lang"]

        os.makedirs(output_dir, exist_ok=True)
        self._placeholder_path = os.path.join(output_dir, f".{job_id}.placeholder")
        if not os.path.exists(self._placeholder_path):
            with open(self._placeholder_path, "w", encoding="utf-8"):
                pass

        parser_name = f"translation_job_{job_id}"
        self.subtask_index: Dict[Tuple[str, str], Dict] = {}
        self.total_subtasks: int = 0

        super().__init__(
            file_path=self._placeholder_path,
            output_dir=output_dir,
            parser_name=parser_name,
            target_config=NovelTranslationConfig,
            target_fields=target_fields or ["title", "description", "content"],
            do_translate=True,
            translator=translator_provider,
            source_lang=self.source_lang,
            target_lang=self.target_lang,
            no_translated_code=enable_code_filter,
            max_example_length=max_example_length,
            max_example_per_thread=max_example_per_thread,
            large_chunks_threshold=large_chunks_threshold,
            max_list_length_per_thread=max_list_length_per_thread,
            average_string_length_in_list=average_string_length_in_list,
        )

    def read(self) -> None:
        super(NovelTranslationParser, self).read()

        with self.db_client.connection() as conn:
            job = self.db_client.get_job(conn, self.job_id, for_update=True)
            if not job:
                raise ValueError(f"Translation job {self.job_id} disappeared before processing")
            if job["status"] not in {TranslationJobStatus.PENDING, TranslationJobStatus.IN_PROGRESS}:
                raise ValueError(
                    f"Job {self.job_id} has status {job['status']} and cannot be processed"
                )
            self.db_client.mark_job_in_progress(conn, self.job_id)

            novel_row = self.db_client.fetch_novel_translation(conn, job["novel_id"], job["from_lang"])
            if not novel_row:
                raise ValueError(
                    f"No source translation found for novel {job['novel_id']} in language {job['from_lang']}"
                )

            volume_rows = self.db_client.fetch_volume_translations(conn, job["novel_id"], job["from_lang"])
            chapter_rows = self.db_client.fetch_chapter_translations(conn, job["novel_id"], job["from_lang"])
            subtasks = self.db_client.fetch_subtasks(conn, self.job_id)

            self.data_read = {
                "job": job,
                "novel": novel_row,
                "volumes": volume_rows,
                "chapters": chapter_rows,
                "subtasks": subtasks,
            }

    def convert(self) -> None:
        super(NovelTranslationParser, self).convert()
        if not self.data_read:
            raise ValueError("read() must be called before convert()")

        job = self.data_read["job"]
        subtasks = self.data_read.get("subtasks", [])
        self.subtask_index = {
            (subtask["entity_type"], subtask["entity_id"]): subtask for subtask in subtasks
        }

        converted_examples: List[Dict] = []

        novel_row = self.data_read.get("novel")
        if novel_row:
            converted_examples.append(
                NovelTranslationConfig(
                    qas_id=f"{self.job_id}::{self.ENTITY_NOVEL}::{novel_row['novel_id']}",
                    entity_type=self.ENTITY_NOVEL,
                    entity_id=novel_row["novel_id"],
                    source_translation_id=novel_row["id"],
                    source_lang=job["from_lang"],
                    target_lang=job["target_lang"],
                    title=novel_row.get("title", "") or "",
                    description=novel_row.get("description", "") or "",
                    content="",
                    metadata={"job_id": self.job_id},
                ).get_dict
            )

        for volume_row in self.data_read.get("volumes", []):
            if not volume_row.get("translation_id"):
                safe_tqdm_write(
                    f"Skipping volume {volume_row['volume_id']} - no source translation for lang {job['from_lang']}"
                )
                continue
            converted_examples.append(
                NovelTranslationConfig(
                    qas_id=f"{self.job_id}::{self.ENTITY_VOLUME}::{volume_row['volume_id']}",
                    entity_type=self.ENTITY_VOLUME,
                    entity_id=volume_row["volume_id"],
                    source_translation_id=volume_row["translation_id"],
                    source_lang=job["from_lang"],
                    target_lang=job["target_lang"],
                    title=volume_row.get("title", "") or "",
                    description=volume_row.get("description", "") or "",
                    content="",
                    metadata={
                        "job_id": self.job_id,
                        "volume_number": str(volume_row.get("number", "")),
                    },
                ).get_dict
            )

        for chapter_row in self.data_read.get("chapters", []):
            if not chapter_row.get("translation_id"):
                safe_tqdm_write(
                    f"Skipping chapter {chapter_row['chapter_id']} - no source translation for lang {job['from_lang']}"
                )
                continue
            converted_examples.append(
                NovelTranslationConfig(
                    qas_id=f"{self.job_id}::{self.ENTITY_CHAPTER}::{chapter_row['chapter_id']}",
                    entity_type=self.ENTITY_CHAPTER,
                    entity_id=chapter_row["chapter_id"],
                    source_translation_id=chapter_row["translation_id"],
                    source_lang=job["from_lang"],
                    target_lang=job["target_lang"],
                    title=chapter_row.get("title", "") or "",
                    description="",
                    content=chapter_row.get("content", "") or "",
                    metadata={
                        "job_id": self.job_id,
                        "volume_id": chapter_row.get("volume_id", ""),
                        "chapter_number": str(chapter_row.get("number", "")),
                    },
                ).get_dict
            )

        self.converted_data = converted_examples
        self.total_subtasks = len(converted_examples)

        with self.db_client.connection() as conn:
            self.db_client.set_job_totals(conn, self.job_id, self.total_subtasks)
            self.db_client.update_job_progress(conn, self.job_id, 0, self.total_subtasks)

    def persist_translations(self, translated_payload: Optional[List[Dict]] = None) -> None:
        payload = translated_payload or self.converted_data_translated
        if payload is None:
            raise ValueError("No translated data available to persist")

        if not payload:
            with self.db_client.connection() as conn:
                self.db_client.complete_job(conn, self.job_id, 0)
            return

        payload_by_qas_id = {item["qas_id"]: item for item in payload if "qas_id" in item}
        failed_examples: List[str] = []

        with self.db_client.connection() as conn:
            completed = 0
            baseline_total = self.total_subtasks or len(self.converted_data)
            for original in self.converted_data:
                qas_id = original["qas_id"]
                translated = payload_by_qas_id.get(qas_id)
                entity_type = original["entity_type"].upper()
                entity_id = original["entity_id"]

                if translated is None:
                    failed_examples.append(qas_id)
                    subtask = self.subtask_index.get((entity_type, entity_id))
                    if subtask:
                        self.db_client.update_subtask(
                            conn,
                            self.job_id,
                            entity_type,
                            entity_id,
                            TranslationSubtaskStatus.FAILED,
                            "Translation result missing",
                        )
                    continue

                lang = translated.get("target_lang", original.get("target_lang", self.target_lang))
                title = translated.get("title", "") or ""
                description = translated.get("description", "") or ""
                content = translated.get("content", "") or ""

                if entity_type == self.ENTITY_NOVEL:
                    translation_id = self.db_client.upsert_novel_translation(
                        conn,
                        entity_id,
                        lang,
                        title,
                        description,
                    )
                elif entity_type == self.ENTITY_VOLUME:
                    translation_id = self.db_client.upsert_volume_translation(
                        conn,
                        entity_id,
                        lang,
                        title,
                        description,
                    )
                elif entity_type == self.ENTITY_CHAPTER:
                    translation_id = self.db_client.upsert_chapter_translation(
                        conn,
                        entity_id,
                        lang,
                        title,
                        content,
                    )
                else:
                    raise ValueError(f"Unsupported entity type {entity_type}")

                completed += 1
                self.db_client.update_job_progress(
                    conn,
                    self.job_id,
                    completed,
                    baseline_total,
                )

                subtask = self.subtask_index.get((entity_type, entity_id))
                if subtask:
                    self.db_client.update_subtask(
                        conn,
                        self.job_id,
                        entity_type,
                        entity_id,
                        TranslationSubtaskStatus.DONE,
                        f"Stored translation {translation_id}",
                    )

            if not failed_examples:
                self.db_client.complete_job(conn, self.job_id, completed)

        if failed_examples:
            missing_str = ", ".join(failed_examples[:5])
            extra = "" if len(failed_examples) <= 5 else " ..."
            self.db_client.mark_job_failed(
                self.job_id,
                f"Missing translated payload for examples: {missing_str}{extra}",
            )

    def run(self) -> List[Dict]:
        try:
            self.read()
            self.convert()

            if not self.converted_data:
                safe_tqdm_write(f"Job {self.job_id} produced no convertible records")
                self.persist_translations([])
                return []

            self.pre_translate_validate()
            self.translate_converted()
            self.post_translate_validate()

            translated_payload = self.converted_data_translated or []
            self.persist_translations(translated_payload)
            return translated_payload
        except Exception as exc:
            self.db_client.mark_job_failed(self.job_id, str(exc))
            raise
