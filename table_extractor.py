"""
table_extractor.py - Extracts tables from PDF pages using pdfplumber.

Tables are detected via pdfplumber's grid-detection algorithm.
Results are stored as a mapping of (page_number → list[TableData])
so the docx_builder can insert them at the right position.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from utils import get_logger

logger = get_logger(__name__)

try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    _PDFPLUMBER_AVAILABLE = False
    logger.warning("pdfplumber not installed – table extraction disabled.")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class TableData:
    """Represents one extracted table."""
    page_number: int
    bbox: tuple           # (x0, y0, x1, y1) in PDF coordinates
    rows: List[List[str]] = field(default_factory=list)   # [row][col]

    @property
    def num_rows(self) -> int:
        return len(self.rows)

    @property
    def num_cols(self) -> int:
        return max((len(r) for r in self.rows), default=0)


# ---------------------------------------------------------------------------
# Table extractor
# ---------------------------------------------------------------------------

class TableExtractor:
    """
    Opens the PDF with pdfplumber and extracts all detected tables.
    Returns a dict: page_number (1-based) → List[TableData].
    """

    def __init__(self, pdf_path: str) -> None:
        self._path = pdf_path
        self._tables: Dict[int, List[TableData]] = {}

    def extract_all(self) -> Dict[int, List[TableData]]:
        """Extract tables from every page and return the mapping."""
        if not _PDFPLUMBER_AVAILABLE:
            return {}

        try:
            with pdfplumber.open(self._path) as pdf:
                for page_index, page in enumerate(pdf.pages):
                    page_number = page_index + 1
                    tables = self._extract_page_tables(page, page_number)
                    if tables:
                        self._tables[page_number] = tables
                        logger.info(
                            f"Page {page_number}: found {len(tables)} table(s)"
                        )
        except Exception as exc:
            logger.error(f"Table extraction failed: {exc}")

        return self._tables

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_page_tables(
        self, page, page_number: int
    ) -> List[TableData]:
        results: List[TableData] = []
        try:
            raw_tables = page.extract_tables()
        except Exception as exc:
            logger.warning(f"Page {page_number}: extract_tables error – {exc}")
            return results

        # pdfplumber.Page.extract_tables() returns a list of 2-D lists
        # (strings or None).  We also need bounding boxes.
        try:
            table_objects = page.find_tables()
        except Exception:
            table_objects = []

        for idx, raw_table in enumerate(raw_tables):
            if not raw_table:
                continue

            # Sanitize cells: None → empty string, strip whitespace
            clean_rows = []
            for row in raw_table:
                clean_row = [
                    (cell or "").replace("\n", " ").strip()
                    if isinstance(cell, str) else ""
                    for cell in row
                ]
                clean_rows.append(clean_row)

            # Get bbox if available
            bbox = (0, 0, 0, 0)
            if idx < len(table_objects):
                try:
                    bbox = tuple(table_objects[idx].bbox)
                except Exception:
                    pass

            td = TableData(
                page_number=page_number,
                bbox=bbox,
                rows=clean_rows,
            )
            results.append(td)

        return results
