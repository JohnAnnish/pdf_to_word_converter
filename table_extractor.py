"""
table_extractor.py - Extracts tables from PDF pages using pdfplumber.

Tables are detected via pdfplumber's grid-detection algorithm.
Results are stored as a mapping of (page_number → list[TableData])
so the docx_builder can insert them at the right position.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict, List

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

    def extract_all(self) -> Dict[int, List[TableData]]:
        """Extract tables from every page and return the mapping."""
        if not _PDFPLUMBER_AVAILABLE:
            return {}

        # A fresh mapping keeps earlier results intact and prevents a failed
        # retry from returning tables from the previous run.
        tables_by_page: Dict[int, List[TableData]] = {}
        try:
            with pdfplumber.open(self._path) as pdf:
                for page_index, page in enumerate(pdf.pages):
                    page_number = page_index + 1
                    try:
                        tables = self._extract_page_tables(page, page_number)
                    except Exception:
                        logger.warning("Skipping unreadable tables on page %s", page_number)
                        continue
                    if tables:
                        tables_by_page[page_number] = tables
                        logger.info(
                            f"Page {page_number}: found {len(tables)} table(s)"
                        )
        except Exception as exc:
            logger.error(f"Table extraction failed: {exc}")

        return tables_by_page

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_page_tables(
        self, page, page_number: int
    ) -> List[TableData]:
        results: List[TableData] = []
        try:
            table_objects = page.find_tables()
        except Exception as exc:
            logger.warning(f"Page {page_number}: find_tables error – {exc}")
            return results

        # Extract rows and bounds from the same detected table so a failed
        # extraction cannot shift the bounding boxes of later tables.
        for table in table_objects:
            try:
                raw_table = table.extract()
                bbox = tuple(table.bbox)
                if (
                    len(bbox) != 4
                    or not all(
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and math.isfinite(value)
                        for value in bbox
                    )
                    or bbox[2] <= bbox[0]
                    or bbox[3] <= bbox[1]
                ):
                    logger.warning("Page %s: skipping table with invalid bounds", page_number)
                    continue
            except Exception:
                logger.warning("Page %s: skipping an unreadable table", page_number)
                continue
            if not raw_table:
                continue

            try:
                clean_rows = [
                    [(cell or "").replace("\n", " ").strip()
                     if isinstance(cell, str) else "" for cell in row]
                    for row in raw_table if isinstance(row, (list, tuple)) and row
                ]
            except Exception:
                logger.warning("Page %s: skipping malformed table rows", page_number)
                continue
            if not clean_rows:
                continue

            td = TableData(
                page_number=page_number,
                bbox=bbox,
                rows=clean_rows,
            )
            results.append(td)

        return results
