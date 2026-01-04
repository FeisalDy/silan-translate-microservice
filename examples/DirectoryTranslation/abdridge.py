#!/usr/bin/env python

import sys
import os
sys.path.insert(0, r'./')

from DirectoryTranslationParser import DirectoryTranslationParser


def example_basic():
    """Basic usage with conservative chunking for maximum reliability"""
    print("\n" + "="*60)
    print("Example 1: Basic Usage with Safe Chunking")
    print("="*60 + "\n")

    parser = DirectoryTranslationParser(
        base_dir='/home/shilan/Projects/abridge-novel/data/chapters_condensed',
        folder_name='RH',
        source_lang='auto',  # Use auto-detect with chunking for better accuracy
        target_lang='en',    # Translate to English
        verbose=True
    )



    parser.read()
    parser.convert()
    parser.save()

    print(f"\n✓ Translation completed! Check: {parser.output_dir}\n")


def example_custom_chunking():
    """Example with custom chunk size for very small files"""
    print("\n" + "="*60)
    print("Example 2: Custom Chunking for Small Files")
    print("="*60 + "\n")

    parser = DirectoryTranslationParser(
        base_dir='./sample_data',
        folder_name='test_documents',
        source_lang='auto',
        target_lang='en',
        verbose=True
    )

    parser.read()
    parser.convert()
    parser.save()

    print(f"\n✓ Translation completed! Check: {parser.output_dir}\n")


def example_large_chunks():
    """Example with large chunks for better throughput"""
    print("\n" + "="*60)
    print("Example 3: Large Chunks for Maximum Throughput")
    print("="*60 + "\n")

    parser = DirectoryTranslationParser(
        base_dir='./sample_data',
        folder_name='test_documents',
        verbose=True
    )

    parser.read()
    parser.convert()
    parser.save()

    print(f"\n✓ Translation completed! Check: {parser.output_dir}\n")


if __name__ == '__main__':
    # Change to the correct directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    print("\n" + "="*60)
    print("DirectoryTranslationParser - Chunking Examples")
    print("="*60)
    print("\nNEW: Intelligent chunking merges small files into")
    print("larger translation units for dramatic speed improvements!")
    print("="*60)

    # Run examples
    try:
        example_basic()

        # Uncomment to run other examples:
        # example_custom_chunking()
        # example_large_chunks()

    except Exception as e:
        print(f"\n❌ Error: {e}\n")
        import traceback
        traceback.print_exc()

