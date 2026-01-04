"""
Directory Translation Parser with Intelligent Chunking

This parser:
1. Reads all .txt files from a specified folder
2. Merges multiple files into larger translation chunks
3. Uses deterministic delimiters to preserve file boundaries
4. Splits translated chunks back into individual files
5. Maintains original filenames and ordering

Key Features:
- Configurable chunk sizes for optimal throughput
- Translation-safe delimiters that survive translation unchanged
- Lossless reconstruction of original files
- Compatible with DataParser's parallel translation system
"""

import sys
import os
import argparse
import re
from tqdm.auto import tqdm
from typing import List, Dict, Tuple

sys.path.insert(0, r'./')

from configs import CorpusConfig
from translator import DataParser

PARSER_NAME = "DirectoryTranslation"
DUMMY_FILENAME = "__directory_parser__.txt"

# Translation-safe delimiters using unique markers
FILE_START_MARKER = "<<<FILE_START:{filename}>>>"
FILE_END_MARKER = "<<<FILE_END:{filename}>>>"


class DirectoryTranslationParser(DataParser):
    def __init__(self,
                 base_dir: str,
                 folder_name: str,
                 output_dir: str = None,
                 source_lang: str = "auto",
                 target_lang: str = "en",
                 chunk_size: int = 1000,  # Characters per chunk (conservative for translation)
                 max_files_per_chunk: int = 15,  # Maximum files to merge
                 max_example_length: int = 5000,  # Max length before DataParser splits
                 verbose: bool = False):
        """
        Initialize the chunked directory translation parser.

        Args:
            base_dir: Base directory containing folders
            folder_name: Target folder name to process
            output_dir: Output directory (default: translated_{folder_name})
            source_lang: Source language (default: auto-detect)
            target_lang: Target language (default: en)
            chunk_size: Target size for each chunk in characters (keep conservative)
            max_files_per_chunk: Maximum number of files to merge into one chunk
            max_example_length: Maximum length before DataParser auto-splits (important!)
            verbose: Enable verbose logging

        Note:
            max_example_length controls DataParser's automatic chunking for translation.
            Keep chunk_size < max_example_length for best results.
            DataParser will split chunks exceeding max_example_length automatically.
        """
        # Normalize paths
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

        # Chunking configuration
        self.chunk_size = chunk_size
        self.max_files_per_chunk = max_files_per_chunk

        # Validate chunk_size vs max_example_length
        if chunk_size >= max_example_length:
            print(f"⚠️  Warning: chunk_size ({chunk_size}) >= max_example_length ({max_example_length})")
            print(f"   Reducing chunk_size to {max_example_length - 1000} for safety")
            self.chunk_size = max_example_length - 1000

        # Create REQUIRED dummy file for DataParser
        self.dummy_file_path = os.path.join(self.input_folder_path, DUMMY_FILENAME)
        if not os.path.exists(self.dummy_file_path):
            with open(self.dummy_file_path, "w", encoding="utf-8") as f:
                f.write("")

        # Chunk metadata: maps qas_id → list of (filename, start_offset, end_offset)
        self.chunk_metadata: Dict[str, List[Tuple[str, int, int]]] = {}

        super().__init__(
            file_path=self.dummy_file_path,
            output_dir=self.output_dir,
            parser_name=PARSER_NAME,
            target_config=CorpusConfig,
            target_fields=["orig_corpus_texts"],
            do_translate=True,
            no_translated_code=False,
            verbose=verbose,
            source_lang=source_lang,
            target_lang=target_lang,
            max_example_length=max_example_length,  # Let DataParser handle large chunks
            enable_sub_task_thread=True,  # Enable DataParser's list splitting
            max_list_length_per_thread=3,  # For list fields
            average_string_length_in_list=1500  # For list fields
        )

    def read(self) -> None:
        """Read all .txt files from the target folder"""
        super().read()

        txt_files = [
            f for f in sorted(os.listdir(self.input_folder_path))
            if f.endswith(".txt")
            and f != DUMMY_FILENAME
            and os.path.isfile(os.path.join(self.input_folder_path, f))
        ]

        if not txt_files:
            raise ValueError(f"No .txt files found in: {self.input_folder_path}")

        print(f"\nFound {len(txt_files)} text file(s)")

        # Read all files with their content
        self.data_read = []
        for filename in tqdm(txt_files, desc="Reading text files"):
            path = os.path.join(self.input_folder_path, filename)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
                self.data_read.append({
                    "filename": filename,
                    "content": content,
                    "size": len(content)
                })

        total_size = sum(item["size"] for item in self.data_read)
        print(f"Total content size: {total_size:,} characters")

    def convert(self) -> None:
        """
        Convert files into chunked translation units.

        Strategy:
        1. Group files into chunks based on chunk_size and max_files_per_chunk
        2. Add translation-safe delimiters to mark file boundaries
        3. Store metadata for later reconstruction
        """
        super().convert()

        print(f"\nChunking files (target: {self.chunk_size} chars, max {self.max_files_per_chunk} files/chunk)")
        print(f"DataParser will auto-split chunks exceeding {self.max_example_length} characters")

        chunks = self._create_chunks()

        print(f"Created {len(chunks)} chunk(s) from {len(self.data_read)} file(s)")

        self.converted_data = []
        for chunk_idx, chunk_data in enumerate(tqdm(chunks, desc="Converting chunks")):
            qas_id = f"{self.folder_name}_chunk{chunk_idx}_{self.id_generator()}"

            # Build the merged content with delimiters
            merged_content, metadata = self._merge_files_with_delimiters(chunk_data["files"])

            # Store metadata for reconstruction
            self.chunk_metadata[qas_id] = metadata

            self.converted_data.append({
                "qas_id": qas_id,
                "orig_corpus_texts": merged_content,
                "corpus_lengths": len(merged_content)
            })

        if self.verbose:
            print(f"\nChunk statistics:")
            for idx, data in enumerate(self.converted_data):
                file_count = len(self.chunk_metadata[data["qas_id"]])
                print(f"  Chunk {idx}: {data['corpus_lengths']:,} chars, {file_count} files")

    def _create_chunks(self) -> List[Dict]:
        """
        Group files into optimal chunks.

        Strategy:
        - Keep chunks under chunk_size for efficient translation
        - DataParser will automatically split chunks exceeding max_example_length
        - This provides a balance between batching and translation limits

        Returns:
            List of chunk dictionaries containing file lists
        """
        chunks = []
        current_chunk = []
        current_size = 0

        for file_data in self.data_read:
            file_size = file_data["size"]

            # Check if adding this file would exceed limits
            would_exceed_size = current_size + file_size > self.chunk_size
            would_exceed_count = len(current_chunk) >= self.max_files_per_chunk

            if current_chunk and (would_exceed_size or would_exceed_count):
                # Finalize current chunk and start new one
                chunks.append({"files": current_chunk})
                current_chunk = []
                current_size = 0

            current_chunk.append(file_data)
            current_size += file_size

        # Add remaining files
        if current_chunk:
            chunks.append({"files": current_chunk})

        return chunks

    def _merge_files_with_delimiters(self, files: List[Dict]) -> Tuple[str, List[Tuple[str, int, int]]]:
        """
        Merge files with translation-safe delimiters.

        Args:
            files: List of file data dictionaries

        Returns:
            Tuple of (merged_content, metadata)
            metadata: List of (filename, start_marker_pos, end_marker_pos)
        """
        parts = []
        metadata = []
        current_pos = 0

        for file_data in files:
            filename = file_data["filename"]
            content = file_data["content"]

            # Create markers
            start_marker = FILE_START_MARKER.format(filename=filename)
            end_marker = FILE_END_MARKER.format(filename=filename)

            # Build the delimited content
            delimited_content = f"{start_marker}\n{content}\n{end_marker}"

            # Record positions (relative to merged content)
            start_pos = current_pos + len(start_marker) + 1  # +1 for newline
            end_pos = start_pos + len(content)

            metadata.append((filename, start_pos, end_pos))

            parts.append(delimited_content)
            current_pos += len(delimited_content) + 1  # +1 for separator newline

        merged_content = "\n".join(parts)
        return merged_content, metadata

    def _extract_files_from_translated(self, translated_text: str,
                                       original_metadata: List[Tuple[str, int, int]]) -> Dict[str, str]:
        """
        Extract individual files from translated chunk using delimiters.

        Args:
            translated_text: The translated chunk
            original_metadata: Original file metadata (for reference)

        Returns:
            Dictionary mapping filename → translated_content
        """
        extracted_files = {}

        if self.verbose:
            print(f"\n--- Extracting {len(original_metadata)} files from chunk ---")
            print(f"Chunk length: {len(translated_text)} chars")

        # Extract files using regex patterns
        for filename, _, _ in original_metadata:
            # Escape filename for regex
            safe_filename = re.escape(filename)

            # Pattern to match content between markers
            # The markers should survive translation unchanged
            pattern = (
                rf"<<<FILE_START:{safe_filename}>>>\s*\n"
                rf"(.*?)"
                rf"\n\s*<<<FILE_END:{safe_filename}>>>"
            )

            match = re.search(pattern, translated_text, re.DOTALL)

            if match:
                content = match.group(1).strip()
                extracted_files[filename] = content
                if self.verbose:
                    print(f"✔ Extracted {filename}: {len(content)} chars")
            else:
                # Fallback: try without strict newlines
                pattern_fallback = (
                    rf"<<<FILE_START:{safe_filename}>>>"
                    rf"(.*?)"
                    rf"<<<FILE_END:{safe_filename}>>>"
                )
                match_fallback = re.search(pattern_fallback, translated_text, re.DOTALL)

                if match_fallback:
                    content = match_fallback.group(1).strip()
                    extracted_files[filename] = content
                    if self.verbose:
                        print(f"✔ Extracted {filename} (fallback): {len(content)} chars")
                else:
                    # Check if markers exist at all
                    start_marker = f"<<<FILE_START:{filename}>>>"
                    end_marker = f"<<<FILE_END:{filename}>>>"

                    has_start = start_marker in translated_text
                    has_end = end_marker in translated_text

                    if self.verbose:
                        print(f"❌ Failed to extract {filename}")
                        print(f"   Start marker present: {has_start}")
                        print(f"   End marker present: {has_end}")

                        if not has_start and not has_end:
                            print(f"   → Markers missing - translation may have removed them")
                            # Show a snippet of what's there
                            snippet = translated_text[:500]
                            print(f"   Chunk preview: {snippet}...")

                    # Save empty to trigger failure tracking
                    extracted_files[filename] = ""

        return extracted_files

    def save(self) -> None:
        """
        Save translated files by:
        1. Performing translation via parent class
        2. Splitting translated chunks back into individual files
        3. Writing each file with its original filename

        Note: We override pre/post validate to prevent filtering
        """
        # Invoke parent callbacks for conversion
        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_convert(self)
                cb.on_start_save_converted(self)
                cb.on_finish_save_converted(self)

        # Perform translation
        if not self.do_translate:
            return

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_start_translate(self)

        # Skip pre_translate_validate - we don't want to filter anything
        print("\n⚠️  Skipping pre-translation validation to preserve all files")

        # Translate
        self.translate_converted()

        # Skip post_translate_validate - we don't want to filter failed translations
        print("⚠️  Skipping post-translation validation to preserve all files")
        print("   (Files with translation failures will still be saved)\n")

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_translate(self)
                cb.on_start_save_translated(self)

        # Split translated chunks back into individual files
        print(f"Extracting and saving translated files to {self.output_dir}...")

        # Track statistics
        all_files_saved = {}
        failed_extractions = []

        for chunk_data in tqdm(self.converted_data_translated, desc="Processing translated chunks"):
            qas_id = chunk_data["qas_id"]
            translated_chunk = chunk_data["orig_corpus_texts"]

            # Get original metadata
            metadata = self.chunk_metadata.get(qas_id)
            if not metadata:
                print(f"⚠️  Warning: No metadata found for {qas_id}")
                continue

            # Extract individual files
            extracted_files = self._extract_files_from_translated(translated_chunk, metadata)

            # Save each file
            for filename, content in extracted_files.items():
                out_path = os.path.join(self.output_dir, filename)

                # Check if extraction failed
                if not content or content == "":
                    failed_extractions.append(filename)
                    # Still save the file, but mark it
                    content = f"[EXTRACTION FAILED FOR {filename}]\n\nOriginal chunk_id: {qas_id}\n"
                    if self.verbose:
                        print(f"⚠️  Failed to extract: {filename}")

                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(content)

                all_files_saved[filename] = len(content)

        if self.parser_callbacks:
            for cb in self.parser_callbacks:
                cb.on_finish_save_translated(self)

        # Summary
        print(f"\n{'='*70}")
        print(f"Translation Summary")
        print(f"{'='*70}")
        print(f"✔ Files saved: {len(all_files_saved)}")
        print(f"✔ Expected files: {len(self.data_read)}")
        print(f"✔ Chunks processed: {len(self.converted_data_translated)}")
        print(f"✔ Original chunks: {len(self.converted_data)}")

        # Check for missing files
        original_filenames = {item["filename"] for item in self.data_read}
        saved_filenames = set(all_files_saved.keys())
        missing_files = original_filenames - saved_filenames

        if missing_files:
            print(f"\n⚠️  WARNING: {len(missing_files)} files are MISSING from output:")
            for filename in sorted(missing_files)[:20]:  # Show first 20
                print(f"   - {filename}")
            if len(missing_files) > 20:
                print(f"   ... and {len(missing_files) - 20} more")

            print(f"\n   DIAGNOSIS:")
            print(f"   - Expected chunks after convert: {len(self.converted_data)}")
            print(f"   - Chunks after translation: {len(self.converted_data_translated)}")

            if len(self.converted_data) != len(self.converted_data_translated):
                print(f"   → Some chunks were filtered during translation!")
                print(f"   → This is why files are missing")

        if failed_extractions:
            print(f"\n⚠️  WARNING: {len(failed_extractions)} files failed extraction:")
            for filename in failed_extractions[:10]:  # Show first 10
                print(f"   - {filename}")
            if len(failed_extractions) > 10:
                print(f"   ... and {len(failed_extractions) - 10} more")
            print(f"\n   These files contain placeholder text. Check delimiters in chunks.")

        if not missing_files and not failed_extractions:
            print(f"✔ All files extracted successfully!")

        print(f"{'='*70}\n")

        if self.verbose and all_files_saved:
            print("File sizes (characters):")
            for filename, size in sorted(all_files_saved.items()):
                status = "⚠️ FAILED" if filename in failed_extractions else "✔"
                print(f"  {status} {filename}: {size:,}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Directory Translation Parser with Intelligent Chunking",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage with auto-detection
  python %(prog)s --folder-name my_docs
  
  # Custom chunk size for better throughput
  python %(prog)s --folder-name my_docs --chunk-size 10000
  
  # Limit files per chunk
  python %(prog)s --folder-name my_docs --max-files-per-chunk 10
  
  # Verbose mode with custom output
  python %(prog)s --folder-name my_docs --output-dir ./output --verbose
        """
    )

    parser.add_argument("--folder-name", required=True,
                       help="Name of the folder containing .txt files")
    parser.add_argument("--base-dir", default="./data",
                       help="Base directory containing folders (default: ./data)")
    parser.add_argument("--output-dir", default=None,
                       help="Output directory (default: translated_{folder_name})")
    parser.add_argument("--source-lang", default="auto",
                       help="Source language (default: auto)")
    parser.add_argument("--target-lang", default="en",
                       help="Target language (default: en)")
    parser.add_argument("--chunk-size", type=int, default=3000,
                       help="Target chunk size in characters (default: 3000, keep < max-example-length)")
    parser.add_argument("--max-files-per-chunk", type=int, default=15,
                       help="Maximum files per chunk (default: 15)")
    parser.add_argument("--max-example-length", type=int, default=10000,
                       help="Max length before DataParser auto-splits (default: 10000)")
    parser.add_argument("--verbose", action="store_true",
                       help="Enable verbose output")

    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    print("\n" + "="*70)
    print("Directory Translation Parser with Intelligent Chunking")
    print("="*70)
    print(f"\nConfiguration:")
    print(f"  Folder: {args.folder_name}")
    print(f"  Base directory: {args.base_dir}")
    print(f"  Translation: {args.source_lang} → {args.target_lang}")
    print(f"  Chunk size: {args.chunk_size:,} characters")
    print(f"  Max files/chunk: {args.max_files_per_chunk}")
    print(f"  Max example length: {args.max_example_length:,} (DataParser auto-split threshold)")
    print("="*70 + "\n")

    parser = DirectoryTranslationParser(
        base_dir=args.base_dir,
        folder_name=args.folder_name,
        output_dir=args.output_dir,
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        chunk_size=args.chunk_size,
        max_files_per_chunk=args.max_files_per_chunk,
        max_example_length=args.max_example_length,
        verbose=args.verbose
    )

    parser.read()
    parser.convert()
    parser.save()

    print("\n✅ Translation completed successfully")
    print(f"📁 Output directory: {parser.output_dir}\n")