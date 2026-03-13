"""
text_extractor.py - Merges individual DocumentElements (lines) into
                    coherent paragraphs and manages reading order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from layout_detector import DocumentElement, ElementType, Alignment
from utils import clean_text, is_mostly_whitespace, get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Merged paragraph element
# ---------------------------------------------------------------------------

@dataclass
class Paragraph:
    """
    A fully merged paragraph ready for DOCX output.
    """
    etype: ElementType
    text: str
    alignment: Alignment
    font_size: float
    is_bold: bool
    is_italic: bool
    page_number: int
    is_page_break: bool = False   # synthetic element for page breaks


# ---------------------------------------------------------------------------
# Text extractor / paragraph grouper
# ---------------------------------------------------------------------------

class TextExtractor:
    """
    Takes the flat list of DocumentElements from LayoutDetector and groups
    adjacent body lines into paragraphs.

    Rules:
    - Heading elements are always their own paragraph.
    - Header/footer elements are optionally kept (configurable).
    - Consecutive BODY lines on the same page with small vertical gap
      are merged into one paragraph.
    - A large vertical gap forces a paragraph break.
    - Page number changes insert a synthetic page-break paragraph.
    """

    # Vertical gap threshold (in points) to force a new paragraph.
    # Gaps larger than this multiple of body line height trigger a new para.
    GAP_MULTIPLIER = 1.4

    def __init__(
        self,
        elements: List[DocumentElement],
        keep_headers_footers: bool = False,
        body_line_height: float = 14.0,
    ) -> None:
        self._elements = elements
        self._keep_hf = keep_headers_footers
        self._line_height = body_line_height

    def extract(self) -> List[Paragraph]:
        """Return a merged, ordered list of Paragraph objects."""
        paragraphs: List[Paragraph] = []
        current_page = 0
        buffer: List[DocumentElement] = []   # accumulate BODY lines

        def flush_buffer():
            if not buffer:
                return
            merged_text = " ".join(
                clean_text(e.text) for e in buffer
                if not is_mostly_whitespace(e.text)
            )
            if merged_text:
                rep = buffer[0]
                paragraphs.append(Paragraph(
                    etype=ElementType.BODY,
                    text=merged_text,
                    alignment=rep.alignment,
                    font_size=rep.font_size,
                    is_bold=rep.is_bold,
                    is_italic=rep.is_italic,
                    page_number=rep.page_number,
                ))
            buffer.clear()

        for elem in self._elements:
            # ---- Page break detection -----------------------------------
            if elem.page_number != current_page:
                if current_page != 0:
                    flush_buffer()
                    paragraphs.append(Paragraph(
                        etype=ElementType.BODY,
                        text="",
                        alignment=Alignment.LEFT,
                        font_size=12.0,
                        is_bold=False,
                        is_italic=False,
                        page_number=elem.page_number,
                        is_page_break=True,
                    ))
                current_page = elem.page_number

            # ---- Skip header/footer if not requested -------------------
            if elem.etype in (ElementType.HEADER, ElementType.FOOTER):
                if not self._keep_hf:
                    continue

            # ---- Image placeholder (handled by image_extractor) --------
            if elem.etype == ElementType.IMAGE:
                flush_buffer()
                paragraphs.append(Paragraph(
                    etype=ElementType.IMAGE,
                    text="",
                    alignment=Alignment.LEFT,
                    font_size=0,
                    is_bold=False,
                    is_italic=False,
                    page_number=elem.page_number,
                ))
                continue

            # ---- Table placeholder (handled by table_extractor) --------
            if elem.etype == ElementType.TABLE:
                flush_buffer()
                paragraphs.append(Paragraph(
                    etype=ElementType.TABLE,
                    text="",
                    alignment=Alignment.LEFT,
                    font_size=0,
                    is_bold=False,
                    is_italic=False,
                    page_number=elem.page_number,
                ))
                continue

            # ---- Headings are standalone --------------------------------
            if elem.etype in (
                ElementType.HEADING1,
                ElementType.HEADING2,
                ElementType.HEADING3,
            ):
                flush_buffer()
                text = clean_text(elem.text)
                if text:
                    paragraphs.append(Paragraph(
                        etype=elem.etype,
                        text=text,
                        alignment=elem.alignment,
                        font_size=elem.font_size,
                        is_bold=elem.is_bold,
                        is_italic=elem.is_italic,
                        page_number=elem.page_number,
                    ))
                continue

            # ---- BODY / CAPTION accumulation ----------------------------
            if is_mostly_whitespace(elem.text):
                # Blank line → paragraph break
                flush_buffer()
                continue

            if buffer:
                # Check vertical gap between last buffered element and this one
                last = buffer[-1]
                if last.page_number == elem.page_number:
                    gap = self._vertical_gap(last, elem)
                    if gap > self._line_height * self.GAP_MULTIPLIER:
                        flush_buffer()

            buffer.append(elem)

        flush_buffer()

        # Post-process: remove duplicate consecutive page-break markers
        paragraphs = self._clean_page_breaks(paragraphs)
        return paragraphs

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _vertical_gap(a: DocumentElement, b: DocumentElement) -> float:
        """Gap between bottom of element `a` and top of element `b`."""
        return b.bbox[1] - a.bbox[3]

    @staticmethod
    def _clean_page_breaks(paragraphs: List[Paragraph]) -> List[Paragraph]:
        """Remove consecutive or leading/trailing page-break markers."""
        result: List[Paragraph] = []
        last_was_pb = False
        for p in paragraphs:
            if p.is_page_break:
                if last_was_pb or not result:
                    continue  # skip duplicate
                last_was_pb = True
            else:
                last_was_pb = False
            result.append(p)
        # Remove trailing page break
        while result and result[-1].is_page_break:
            result.pop()
        return result
