"""
Directory Translation Parser - Translates all text files in a specified folder

This parser:
1. Reads a directory containing folders with distinct names
2. Takes a folder name as argument
3. Reads all .txt files in that folder
4. Detects source language automatically (default: auto)
5. Translates to target language (default: en)
6. Saves output in a new directory with prefix "translated_"
7. Maintains original filenames in the output
"""

import sys
import os
import argparse
from tqdm.auto import tqdm

sys.path.insert(0, r'./')

from configs import CorpusConfig
from translator import DataParser

PARSER_NAME = "DirectoryTranslation"
DUMMY_FILENAME = "__directory_parser__.txt"


class DirectoryTranslationParser(DataParser):
    def __init__(self,
                 base_dir: str,
                 folder_name: str,
                 output_dir: str = None,
                 source_lang: str = "auto",
                 target_lang: str = "en",
                 verbose: bool = False):

        # Normalize base path
        self.base_dir = os.path.abspath(base_dir)
        self.folder_name = folder_name
        self.input_folder_path = os.path.join(self.base_dir, folder_name)

        # Validate input directory
        if not os.path.isdir(self.input_folder_path):
            raise ValueError(f"Input folder does not exist: {self.input_folder_path}")

        # Output directory
        if output_dir is None:
            output_dir = os.path.join(self.base_dir, f"translated_{folder_name}")
        self.output_dir = os.path.abspath(output_dir)
        os.makedirs(self.output_dir, exist_ok=True)

        # Create REQUIRED dummy file
        self.dummy_file_path = os.path.join(self.input_folder_path, DUMMY_FILENAME)
        if not os.path.exists(self.dummy_file_path):
            with open(self.dummy_file_path, "w", encoding="utf-8") as f:
                f.write("")

        # Mapping qas_id → original filename
        self.file_mapping = {}

        super().__init__(
            file_path=self.dummy_file_path,     # MUST be an existing file
            output_dir=self.output_dir,
            parser_name=PARSER_NAME,
            target_config=CorpusConfig,
            target_fields=["orig_corpus_texts"],
            do_translate=True,
            no_translated_code=False,
            verbose=verbose,
            source_lang=source_lang,
            target_lang=target_lang
        )

    def read(self) -> None:
        """Read all .txt files from the target folder"""
        super().read()

        txt_files = [
            f for f in os.listdir(self.input_folder_path)
            if f.endswith(".txt")
            and f != DUMMY_FILENAME
            and os.path.isfile(os.path.join(self.input_folder_path, f))
        ]

        if not txt_files:
            raise ValueError(f"No .txt files found in folder: {self.input_folder_path}")

        print(f"\nFound {len(txt_files)} text file(s)")

        self.data_read = []
        for filename in tqdm(txt_files, desc="Reading text files"):
            path = os.path.join(self.input_folder_path, filename)
            with open(path, "r", encoding="utf-8") as f:
                self.data_read.append({
                    "filename": filename,
                    "content": f.read()
                })

    def convert(self) -> None:
        """Convert to DataParser format"""
        super().convert()

        self.converted_data = []
        for idx, item in enumerate(tqdm(self.data_read, desc="Converting data")):
            qas_id = f"{self.folder_name}_{idx}_{self.id_generator()}"
            self.file_mapping[qas_id] = item["filename"]

            self.converted_data.append({
                "qas_id": qas_id,
                "orig_corpus_texts": item["content"],
                "corpus_lengths": len(item["content"])
            })

    def save(self) -> None:
        """
        Save translated files only (skip JSON)
        """
        # ---- callbacks: convert ----
        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_convert(self)
                cb.on_start_save_converted(self)
                cb.on_finish_save_converted(self)

        # ---- translation ----
        if not self.do_translate:
            return

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_start_translate(self)

        self.pre_translate_validate()
        self.translate_converted()
        self.post_translate_validate()

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_translate(self)
                cb.on_start_save_translated(self)

        # ---- save translated txt files ----
        print(f"\nSaving translated files to {self.output_dir}...")

        for data in tqdm(self.converted_data_translated, desc="Saving translated files"):
            filename = self.file_mapping[data["qas_id"]]
            out_path = os.path.join(self.output_dir, filename)

            with open(out_path, "w", encoding="utf-8") as f:
                f.write(data["orig_corpus_texts"])

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_save_translated(self)

        print(f"✔ Saved {len(self.converted_data_translated)} translated files")


def parse_args():
    parser = argparse.ArgumentParser("Directory Translation Parser")
    parser.add_argument("--folder-name", required=True)
    parser.add_argument("--base-dir", default="./data")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--source-lang", default="auto")
    parser.add_argument("--target-lang", default="en")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    parser = DirectoryTranslationParser(
        base_dir=args.base_dir,
        folder_name=args.folder_name,
        output_dir=args.output_dir,
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        verbose=args.verbose
    )

    parser.read()
    parser.convert()
    parser.save()

    print("\n✅ Translation completed successfully")
    print(f"📁 Output: {parser.output_dir}")
