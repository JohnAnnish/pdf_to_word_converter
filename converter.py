"""
converter.py - Orchestrates the end-to-end PDF → DOCX conversion pipeline.

Pipeline stages:
  1. Parse  – PDFParser reads all pages into ParsedPage objects
  2. Detect – LayoutDetector classifies blocks into semantic elements
  3. Extract text – TextExtractor groups elements into Paragraphs
  4. Extract tables – TableExtractor pulls tables via pdfplumber
  5. Extract images – ImageExtractor pulls embedded images via PyMuPDF
  6. Post-process – PostProcessor cleans up the paragraph list
  7. Build  – DocxBuilder assembles the final .docx file
"""
from __future__ import annotations

import time
import os
from statistics import mean
from typing import Optional
from parser import PDFParser
from layout_detector import LayoutDetector
from text_extractor import TextExtractor
from table_extractor import TableExtractor
from image_extractor import ImageExtractor
from docx_builder import DocxBuilder
from postprocess import PostProcessor
from utils import get_logger, validate_input_path, ensure_output_path

logger = get_logger(__name__)


class ConversionResult:
    """Lightweight summary returned after a conversion run."""

    def __init__(
        self,
        output_path: str,
        page_count: int,
        paragraph_count: int,
        table_count: int,
        image_count: int,
        elapsed_seconds: float,
        warnings: list[str],
    ) -> None:
        self.output_path     = output_path
        self.page_count      = page_count
        self.paragraph_count = paragraph_count
        self.table_count     = table_count
        self.image_count     = image_count
        self.elapsed_seconds = elapsed_seconds
        self.warnings        = warnings

    def __str__(self) -> str:
        return (
            f"Conversion complete in {self.elapsed_seconds:.1f}s → {self.output_path}\n"
            f"  Pages: {self.page_count} | Paragraphs: {self.paragraph_count} | "
            f"Tables: {self.table_count} | Images: {self.image_count}"
        )


class Converter:
    """
    High-level PDF-to-DOCX converter.

    Parameters
    ----------
    keep_headers_footers : bool
        Whether to include detected running page headers/footers in the output.
    extract_images : bool
        Whether to extract and embed images (can be slow for image-heavy PDFs).
    extract_tables : bool
        Whether to attempt table extraction via pdfplumber.
    """

    def __init__(
        self,
        keep_headers_footers: bool = False,
        extract_images: bool = True,
        extract_tables: bool = True,
    ) -> None:
        self.keep_headers_footers = keep_headers_footers
        self.extract_images       = extract_images
        self.extract_tables       = extract_tables

    def convert(self, input_path: str, output_path: str) -> ConversionResult:
        """
        Convert *input_path* (PDF) to *output_path* (DOCX).

        Raises
        ------
        FileNotFoundError  – if input PDF does not exist.
        ValueError         – if paths are invalid.
        RuntimeError       – for unrecoverable pipeline errors.
        """
        t0 = time.monotonic()
        warnings: list[str] = []

        # -- Validate paths -------------------------------------------------
        validate_input_path(input_path)
        output_path = ensure_output_path(output_path)
        if (os.path.exists(output_path) and os.path.samefile(input_path, output_path)):
            raise ValueError("Input and output must be different files.")

        logger.info(f"Starting conversion: {input_path} → {output_path}")

        # ==================================================================
        # Stage 1: Parse PDF
        # ==================================================================
        all_pages = []
        with PDFParser(input_path) as parser:
            page_count = parser.page_count
            for page in parser.iter_pages():
                all_pages.append(page)

        if not all_pages:
            raise RuntimeError("PDF parser returned no pages.")

        logger.info(f"Parsed {len(all_pages)} pages")

        # ==================================================================
        # Stage 2: Layout detection
        # ==================================================================
        detector = LayoutDetector(all_pages)
        elements = detector.detect()
        body_size = detector.body_size

        logger.info(f"Layout detection: {len(elements)} elements detected")

        # ==================================================================
        # Stage 3: Text extraction / paragraph grouping
        # ==================================================================
        extractor = TextExtractor(
            elements,
            keep_headers_footers=self.keep_headers_footers,
            body_line_height=body_size * 1.2,   # approximate line height
        )
        paragraphs = extractor.extract()

        logger.info(f"Text extraction: {len(paragraphs)} paragraphs")

        # ==================================================================
        # Stage 4: Table extraction
        # ==================================================================
        tables_by_page = {}
        total_tables   = 0
        if self.extract_tables:
            try:
                te = TableExtractor(input_path)
                tables_by_page = te.extract_all()
                total_tables = sum(len(v) for v in tables_by_page.values())
                logger.info(f"Tables extracted: {total_tables}")
            except Exception as exc:
                msg = f"Table extraction error (skipping): {exc}"
                logger.warning(msg)
                warnings.append(msg)

        # ==================================================================
        # Stage 5: Image extraction
        # ==================================================================
        images_by_page = {}
        total_images   = 0
        if self.extract_images:
            try:
                ie = ImageExtractor(input_path)
                images_by_page = ie.extract_all()
                total_images = sum(len(v) for v in images_by_page.values())
                logger.info(f"Images extracted: {total_images}")
            except Exception as exc:
                msg = f"Image extraction error (skipping): {exc}"
                logger.warning(msg)
                warnings.append(msg)

        # ==================================================================
        # Stage 6: Post-processing
        # ==================================================================
        pp = PostProcessor(paragraphs, keep_headers_footers=self.keep_headers_footers)
        paragraphs = pp.process()

        # ==================================================================
        # Stage 7: Build DOCX
        # ==================================================================
        builder = DocxBuilder()
        builder.build(paragraphs, tables_by_page, images_by_page, page_count=page_count)
        builder.save(output_path)

        elapsed = time.monotonic() - t0
        result = ConversionResult(
            output_path=output_path,
            page_count=page_count,
            paragraph_count=len([p for p in paragraphs if not p.is_page_break]),
            table_count=total_tables,
            image_count=total_images,
            elapsed_seconds=elapsed,
            warnings=warnings,
        )
        logger.info(str(result))
        return result
