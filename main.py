#!/usr/bin/env python3
"""
main.py - Command-line entry point for the PDF → DOCX converter.

Usage
-----
    python main.py input.pdf output.docx [options]

Options
    --keep-headers-footers   Include running page headers/footers in output
    --no-images              Skip image extraction
    --no-tables              Skip table extraction
    --verbose                Show DEBUG-level log messages
    --help                   Show this help text

Examples
--------
    python main.py report.pdf report.docx
    python main.py slides.pdf slides.docx --no-images
    python main.py book.pdf book.docx --keep-headers-footers --verbose
"""

from __future__ import annotations

import argparse
import logging
import sys
import os

# Make sure the package root is on the path when running directly
sys.path.insert(0, os.path.dirname(__file__))

from converter import Converter


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pdf_to_docx",
        description="Layout-aware PDF → DOCX converter (v1.0)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("input",  metavar="INPUT.pdf",  help="Path to the source PDF file")
    p.add_argument("output", metavar="OUTPUT.docx", help="Path for the generated DOCX file")
    p.add_argument(
        "--keep-headers-footers",
        action="store_true",
        default=False,
        help="Include detected running page headers/footers (default: strip them)",
    )
    p.add_argument(
        "--no-images",
        action="store_true",
        default=False,
        help="Do not extract or embed images",
    )
    p.add_argument(
        "--no-tables",
        action="store_true",
        default=False,
        help="Do not attempt table extraction",
    )
    p.add_argument(
        "--verbose", "-v",
        action="store_true",
        default=False,
        help="Enable verbose (DEBUG) logging",
    )
    return p


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    args = build_parser().parse_args()

    # Configure logging level
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="[%(levelname)s] %(name)s: %(message)s",
    )

    converter = Converter(
        keep_headers_footers=args.keep_headers_footers,
        extract_images=not args.no_images,
        extract_tables=not args.no_tables,
    )

    try:
        result = converter.convert(args.input, args.output)
        print(result)
        if result.warnings:
            print("\nWarnings:")
            for w in result.warnings:
                print(f"  ⚠  {w}")
        return 0

    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    except ValueError as exc:
        print(f"Invalid argument: {exc}", file=sys.stderr)
        return 2

    except Exception as exc:
        print(f"Conversion failed: {exc}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
