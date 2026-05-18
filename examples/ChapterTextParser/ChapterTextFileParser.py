# import os
# import re
# import sys
# from typing import Union
#
# sys.path.insert(0, r'./')
#
# from configs import CorpusConfig
# from translator import DataParser
#
#
# PARSER_NAME = "ChapterTextParser"
#
# CHAPTER_PATTERNS = [
#     # Web novel decorated Chinese chapters
#     re.compile(r"^[^\w\u4e00-\u9fff]*第\s*[一二三四五六七八九十百千万0-9]+\s*[章节回卷部篇].*$"),
#     re.compile(r"^\s*(\d+\.)?\s*第.{0,30}?章"),
#     re.compile(r"^\s*第.{0,50}?[章回]"),
#     re.compile(r"^Chapter\s+\d+", re.IGNORECASE),
#     re.compile(r"^CHAPTER\s+\d+"),
#     re.compile(r"^Bab\s+\d+", re.IGNORECASE),
#     re.compile(r"^\s*[A-Z]{2}\d{4}", re.IGNORECASE),
# ]
#
# BOOK_NAME = "女儿你懂不懂什么叫孝义啊"
#
# class ChapterTextParser(DataParser):
#     def __init__(self):
#         base_dir = os.path.dirname(os.path.abspath(__file__))
#
#         candidates = [
#             f for f in os.listdir(base_dir)
#             if f.startswith(BOOK_NAME) and os.path.isfile(os.path.join(base_dir, f))
#         ]
#
#         if not candidates:
#             raise FileNotFoundError(f"No file found starting with: {BOOK_NAME}")
#
#         if len(candidates) > 1:
#             print("⚠️ Multiple matches found, using:", candidates[0])
#
#         file_path = os.path.join(base_dir, candidates[0])
#
#         self.input_basename = os.path.splitext(os.path.basename(file_path))[0]
#
#         super().__init__(
#             file_path=file_path,
#             output_dir=base_dir,
#             parser_name=PARSER_NAME,
#             target_config=CorpusConfig,
#             target_fields=["orig_corpus_texts"],
#             do_translate=True,
#             source_lang="zh",
#             target_lang="en",
#             max_example_length=1000,
#             max_example_per_thread=50,
#             large_chunks_threshold=20000,
#             max_list_length_per_thread=3,
#             average_string_length_in_list=1600,
#         )
#
#     def read(self) -> Union[str, None]:
#         super().read()
#         with open(self.file_path, "r", encoding="utf-8") as f:
#             self.data_read = f.read()
#         return self.data_read
#
#     def convert(self) -> None:
#         super().convert()
#
#         lines = self.data_read.splitlines()
#
#         chapters = []
#         current_title = None
#         current_lines = []
#
#         # 🔥 Keep everything before the first chapter
#         preface_lines = []
#
#         def is_chapter_title(line: str) -> bool:
#             return any(p.match(line) for p in CHAPTER_PATTERNS)
#
#         for line in lines:
#             if is_chapter_title(line):
#                 # Flush previous chapter
#                 if current_title and current_lines:
#                     chapters.append({
#                         "title": current_title.strip(),
#                         "content": "\n".join(current_lines).strip()
#                     })
#
#                 current_title = line.strip()
#                 current_lines = []
#
#             else:
#                 if current_title:
#                     current_lines.append(line)
#                 else:
#                     preface_lines.append(line)   # 🔥 preserve top-of-book
#
#         # Flush last chapter
#         if current_title and current_lines:
#             chapters.append({
#                 "title": current_title.strip(),
#                 "content": "\n".join(current_lines).strip()
#             })
#
#         # 🔥 Insert preface if it exists
#         preface_text = "\n".join(preface_lines).strip()
#         if preface_text:
#             chapters.insert(0, {
#                 "title": "PREFACE",
#                 "content": preface_text
#             })
#
#         if not chapters:
#             raise ValueError("No chapters detected — check CHAPTER_PATTERNS")
#
#         self.converted_data = []
#
#         # 🔥 Stable IDs for parallel translation
#         for idx, ch in enumerate(chapters, start=1):
#             full_text = f"{ch['title']}\n\n{ch['content']}".strip()
#
#             self.converted_data.append({
#                 "qas_id": f"chapter_{idx:05d}",
#                 "chapter_index": idx,
#                 "orig_corpus_texts": full_text
#             })
#
#         print(f"Prepared {len(self.converted_data)} chapter examples")
#
#     def save(self) -> None:
#         self.pre_translate_validate()
#         self.translate_converted()
#         self.post_translate_validate()
#
#         assert self.converted_data_translated is not None
#
#         # 🔥 Restore original order (parallel-safe)
#         self.converted_data_translated.sort(
#             key=lambda x: int(x["qas_id"].split("_")[1])
#         )
#
#         out_dir = os.path.join(self.output_dir, self.input_basename)
#         os.makedirs(out_dir, exist_ok=True)
#
#         for idx, ex in enumerate(self.converted_data_translated, start=1):
#             filename = f"chapter_{idx:03d}.txt"
#             out_path = os.path.join(out_dir, filename)
#
#             with open(out_path, "w", encoding="utf-8") as f:
#                 f.write(ex["orig_corpus_texts"])
#
#         print(f"\n✅ Saved {len(self.converted_data_translated)} translated chapters to:")
#         print(f"📁 {out_dir}")
#
#
# if __name__ == "__main__":
#     parser = ChapterTextParser()
#     parser.read()
#     parser.convert()
#     parser.save()

import os
import re
import sys
from collections import defaultdict
from typing import Union

sys.path.insert(0, r'./')

from configs import CorpusConfig
from translator import DataParser


PARSER_NAME = "ChapterTextParser"

CHAPTER_PATTERNS = [
    # Web novel decorated Chinese chapters
    re.compile(r"^[^\w\u4e00-\u9fff]*第\s*[一二三四五六七八九十百千万0-9]+\s*[章节回卷部篇].*$"),
    re.compile(r"^\s*(\d+\.)?\s*第.{0,30}?章"),
    re.compile(r"^\s*第.{0,50}?[章回]"),
    re.compile(r"^Chapter\s+\d+", re.IGNORECASE),
    re.compile(r"^CHAPTER\s+\d+"),
    re.compile(r"^Bab\s+\d+", re.IGNORECASE),
    re.compile(r"^\s*[A-Z]{2}\d{4}", re.IGNORECASE),
]

BOOK_NAME = "女儿你懂不懂什么叫孝义啊"


class ChapterTextParser(DataParser):

    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))

        candidates = [
            f for f in os.listdir(base_dir)
            if f.startswith(BOOK_NAME)
            and os.path.isfile(os.path.join(base_dir, f))
        ]

        if not candidates:
            raise FileNotFoundError(
                f"No file found starting with: {BOOK_NAME}"
            )

        if len(candidates) > 1:
            print("⚠️ Multiple matches found, using:", candidates[0])

        file_path = os.path.join(base_dir, candidates[0])

        self.input_basename = os.path.splitext(
            os.path.basename(file_path)
        )[0]

        super().__init__(
            file_path=file_path,
            output_dir=base_dir,
            parser_name=PARSER_NAME,
            target_config=CorpusConfig,
            target_fields=["orig_corpus_texts"],
            do_translate=True,
            source_lang="zh",
            target_lang="en",

            # KEEP EXISTING CONFIG
            max_example_length=1000,
            max_example_per_thread=50,
            large_chunks_threshold=20000,
            max_list_length_per_thread=3,
            average_string_length_in_list=1600,
        )

    def read(self) -> Union[str, None]:
        super().read()

        with open(self.file_path, "r", encoding="utf-8") as f:
            self.data_read = f.read()

        return self.data_read

    @staticmethod
    def split_text_safely(text: str, max_len: int):
        """
        Split long text into chunks smaller than max_example_length.

        Priority:
        1. paragraph break
        2. newline
        3. sentence punctuation
        4. hard cut
        """

        if len(text) <= max_len:
            return [text]

        chunks = []
        start = 0

        while start < len(text):

            end = min(start + max_len, len(text))

            if end >= len(text):
                chunks.append(text[start:].strip())
                break

            split_pos = -1

            # Prefer paragraph boundary
            for marker in ["\n\n", "\n", "。", "！", "？"]:
                pos = text.rfind(marker, start, end)

                if pos != -1:
                    split_pos = pos + len(marker)
                    break

            # fallback hard cut
            if split_pos <= start:
                split_pos = end

            chunk = text[start:split_pos].strip()

            if chunk:
                chunks.append(chunk)

            start = split_pos

        return chunks

    def convert(self) -> None:
        super().convert()

        lines = self.data_read.splitlines()

        chapters = []

        current_title = None
        current_lines = []

        preface_lines = []

        def is_chapter_title(line: str) -> bool:
            return any(p.match(line) for p in CHAPTER_PATTERNS)

        for line in lines:

            if is_chapter_title(line):

                # flush previous chapter
                if current_title and current_lines:
                    chapters.append({
                        "title": current_title.strip(),
                        "content": "\n".join(current_lines).strip()
                    })

                current_title = line.strip()
                current_lines = []

            else:
                if current_title:
                    current_lines.append(line)
                else:
                    preface_lines.append(line)

        # flush final chapter
        if current_title and current_lines:
            chapters.append({
                "title": current_title.strip(),
                "content": "\n".join(current_lines).strip()
            })

        # preserve preface
        preface_text = "\n".join(preface_lines).strip()

        if preface_text:
            chapters.insert(0, {
                "title": "PREFACE",
                "content": preface_text
            })

        if not chapters:
            raise ValueError(
                "No chapters detected — check CHAPTER_PATTERNS"
            )

        self.converted_data = []

        # IMPORTANT:
        # split BEFORE translation
        # merge AFTER translation

        for chapter_idx, ch in enumerate(chapters, start=1):

            full_text = (
                f"{ch['title']}\n\n{ch['content']}"
            ).strip()

            chunks = self.split_text_safely(
                full_text,
                self.max_example_length
            )

            for part_idx, chunk in enumerate(chunks, start=1):

                self.converted_data.append({
                    "qas_id":
                        f"chapter_{chapter_idx:05d}_part_{part_idx:04d}",

                    "chapter_index": chapter_idx,
                    "part_index": part_idx,

                    "orig_corpus_texts": chunk
                })

        print(
            f"Prepared {len(self.converted_data)} "
            f"chapter chunks for translation"
        )

    def save(self) -> None:

        self.pre_translate_validate()

        self.translate_converted()

        self.post_translate_validate()

        assert self.converted_data_translated is not None

        # restore deterministic order
        self.converted_data_translated.sort(
            key=lambda x: (
                x["chapter_index"],
                x["part_index"]
            )
        )

        # merge translated chunks back into chapters
        merged_chapters = defaultdict(list)

        for ex in self.converted_data_translated:

            merged_chapters[
                ex["chapter_index"]
            ].append(ex)

        out_dir = os.path.join(
            self.output_dir,
            self.input_basename
        )

        os.makedirs(out_dir, exist_ok=True)

        total_saved = 0

        for chapter_idx in sorted(merged_chapters.keys()):

            parts = sorted(
                merged_chapters[chapter_idx],
                key=lambda x: x["part_index"]
            )

            merged_text = "\n".join(
                p["orig_corpus_texts"].strip()
                for p in parts
            ).strip()

            filename = f"chapter_{chapter_idx:03d}.txt"

            out_path = os.path.join(out_dir, filename)

            with open(out_path, "w", encoding="utf-8") as f:
                f.write(merged_text)

            total_saved += 1

        print(
            f"\n✅ Saved {total_saved} translated chapters to:"
        )

        print(f"📁 {out_dir}")


if __name__ == "__main__":

    parser = ChapterTextParser()

    parser.read()

    parser.convert()

    parser.save()
