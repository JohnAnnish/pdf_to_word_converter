"""
text_extractor.py - Merges individual DocumentElements (lines) into
                    coherent paragraphs and manages reading order.
 
v1.1 changes
------------
- Lines are no longer blindly space-joined.  A line is kept as its own
  paragraph ("hard break") when it:
    * is preceded by a significant vertical gap  (> GAP_MULTIPLIER x line-height)
    * ends with a label colon  ("From:", "To:", "Subject:" ...)
    * is itself a single-word label ("From", "To", "Subject", "Date" ...)
    * looks like an address component  (comma/dash, short, mixed case)
- Consecutive lines with a *small* gap are merged into one paragraph,
  joined with newlines so the DOCX builder can insert soft line breaks.
- GAP_MULTIPLIER lowered from 1.4 to 0.8 to catch tighter letter spacing.
"""
 
from __future__ import annotations
 
import re
from dataclasses import dataclass
from typing import List
 
from layout_detector import DocumentElement, ElementType, Alignment
from utils import clean_text, is_mostly_whitespace, get_logger
 
logger = get_logger(__name__)
 
# ---------------------------------------------------------------------------
# Hard-break patterns: lines that should always be their own paragraph
# ---------------------------------------------------------------------------
 
_LABEL_PATTERN = re.compile(
    r"^(From|To|Subject|Date|Re|Ref|Attn|CC|BCC|Regards|Sincerely"
    r"|Dear|Yours|Signature|Name|Place|Address|Phone|Email|Fax"
    r"|Encl|Enclosure|P\.S|PS)[\s:,.]?$",
    re.IGNORECASE,
)
 
# Short lines containing a comma or dash — address components
# "SF3, Haripriyaa Avenue"  /  "Tamil Nadu - 620017"
_ADDRESS_LINE = re.compile(r"^.{2,40}[,\-\u2013]\s*.{1,40}$")
 
# Labels that, when they appear ALONE ending with a colon, should try to
# absorb the very next line as inline content ("Subject: Request to ...")
# rather than being a hard break.  Only "From" and "To" stay as true
# standalone hard breaks (they introduce address blocks, not single values).
_INLINE_COLON_LABEL = re.compile(
    r"^(Subject|Date|Re|Ref|Attn|CC|BCC|Dear|Place|Phone|Email|Fax"
    r"|Encl|Enclosure|P\.S|PS)\s*:\s*$",
    re.IGNORECASE,
)
 
 
def _is_hard_break_line(text: str) -> bool:
    """Return True when this line must always be its own standalone paragraph.
 
    CHANGED in v1.2:
    - Removed the generic _COLON_LABEL rule that matched ANY line ending with
      a colon.  That rule was splitting "Subject: Request to Allow ..." into
      "Subject:" + "Request to Allow ..." as two separate paragraphs.
    - Colon-label lines are now handled by lookahead merging in extract()
      instead, so "Subject:" absorbs its value onto the same line.
    - Only _LABEL_PATTERN (bare words like "From", "To") and _ADDRESS_LINE
      (address components) remain as unconditional hard breaks.
    """
    t = text.strip()
    if not t:
        return False
    if _LABEL_PATTERN.match(t):
        return True
    if _ADDRESS_LINE.match(t):
        return True
    return False
 
 
# ---------------------------------------------------------------------------
# Paragraph dataclass
# ---------------------------------------------------------------------------
 
@dataclass
class Paragraph:
    """A fully merged paragraph ready for DOCX output."""
    etype: ElementType
    text: str
    alignment: Alignment
    font_size: float
    is_bold: bool
    is_italic: bool
    page_number: int
    is_page_break: bool = False
 
 
# ---------------------------------------------------------------------------
# TextExtractor
# ---------------------------------------------------------------------------
 
class TextExtractor:
    """
    Converts a flat list of DocumentElements into ordered Paragraph objects.
 
    Merge decision per BODY line
    ----------------------------
    1. Hard-break line  -> flush buffer, emit line alone, continue.
    2. Previous line was hard-break -> flush before adding current line.
    3. Vertical gap > GAP_MULTIPLIER x line_height -> new paragraph.
    4. Otherwise -> append to buffer (joined later with newline separator).
    """
 
    # Lowered from 1.4 to 0.8 to catch tighter line spacing in letters
    GAP_MULTIPLIER = 0.8
 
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
        buffer: List[DocumentElement] = []
        prev_was_hard_break = False
        self._consumed: set[int] = set()   # ids of elements already merged by lookahead
 
        def flush_buffer():
            nonlocal prev_was_hard_break
            if not buffer:
                return
            # Join with newline — docx_builder renders \n as a soft line break,
            # preserving address-block formatting in the output DOCX.
            merged_text = "\n".join(
                clean_text(e.text)
                for e in buffer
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
            prev_was_hard_break = False
 
        for elem in self._elements:
 
            # Skip elements already absorbed by a lookahead merge above
            if id(elem) in self._consumed:
                continue
 
            # -- Page change -----------------------------------------------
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
 
            # -- Skip header/footer ----------------------------------------
            if elem.etype in (ElementType.HEADER, ElementType.FOOTER):
                if not self._keep_hf:
                    continue
 
            # -- Image placeholder -----------------------------------------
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
 
            # -- Table placeholder -----------------------------------------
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
 
            # -- Headings always standalone --------------------------------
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
 
            # -- Blank line -> paragraph break -----------------------------
            if is_mostly_whitespace(elem.text):
                flush_buffer()
                continue
 
            # -- Inline-colon label lookahead (e.g. "Subject:") -----------
            # ADDED in v1.2: if the current line is a bare label ending in
            # a colon (Subject:, Date:, Re: …) AND the very next element is
            # on the same page with a small vertical gap AND is not itself a
            # hard-break line, merge them now into "Subject: <value>" and
            # emit as one paragraph.  This prevents the old _COLON_LABEL
            # rule from splitting "Subject: Request to Allow …" in two.
            if _INLINE_COLON_LABEL.match(elem.text.strip()):
                # Peek at the next non-whitespace element on the same page
                next_elem = self._peek_next(self._elements, self._elements.index(elem))
                if (
                    next_elem is not None
                    and next_elem.page_number == elem.page_number
                    and not _is_hard_break_line(next_elem.text)
                    and self._vertical_gap(elem, next_elem) <= self._line_height * self.GAP_MULTIPLIER * 2
                ):
                    flush_buffer()
                    merged = clean_text(elem.text).rstrip(": ") + ": " + clean_text(next_elem.text)
                    paragraphs.append(Paragraph(
                        etype=ElementType.BODY,
                        text=merged,
                        alignment=elem.alignment,
                        font_size=elem.font_size,
                        is_bold=elem.is_bold,
                        is_italic=elem.is_italic,
                        page_number=elem.page_number,
                    ))
                    # Advance the iterator past next_elem by marking it consumed
                    self._consumed.add(id(next_elem))
                    prev_was_hard_break = False
                    continue
                # No suitable next line — fall through to hard-break handling
 
            # -- Hard-break lines (labels, address components) -------------
            this_is_hard = _is_hard_break_line(elem.text)
            if this_is_hard:
                flush_buffer()
                text = clean_text(elem.text)
                if text:
                    paragraphs.append(Paragraph(
                        etype=ElementType.BODY,
                        text=text,
                        alignment=elem.alignment,
                        font_size=elem.font_size,
                        is_bold=elem.is_bold,
                        is_italic=elem.is_italic,
                        page_number=elem.page_number,
                    ))
                prev_was_hard_break = True
                continue
 
            # -- Gap-based break -------------------------------------------
            if buffer:
                last = buffer[-1]
                if last.page_number == elem.page_number:
                    gap = self._vertical_gap(last, elem)
                    if (
                        gap > self._line_height * self.GAP_MULTIPLIER
                        or prev_was_hard_break
                    ):
                        flush_buffer()
 
            buffer.append(elem)
            prev_was_hard_break = False
 
        flush_buffer()
        return self._clean_page_breaks(paragraphs)
 
    # ------------------------------------------------------------------
 
    @staticmethod
    def _vertical_gap(a: DocumentElement, b: DocumentElement) -> float:
        return b.bbox[1] - a.bbox[3]
 
    @staticmethod
    def _peek_next(elements: List[DocumentElement], current_index: int):
        """Return the next non-whitespace element after current_index, or None."""
        for i in range(current_index + 1, len(elements)):
            candidate = elements[i]
            if not is_mostly_whitespace(candidate.text):
                return candidate
        return None
 
    @staticmethod
    def _clean_page_breaks(paragraphs: List[Paragraph]) -> List[Paragraph]:
        result: List[Paragraph] = []
        last_was_pb = False
        for p in paragraphs:
            if p.is_page_break:
                if last_was_pb or not result:
                    continue
                last_was_pb = True
            else:
                last_was_pb = False
            result.append(p)
        while result and result[-1].is_page_break:
            result.pop()
        return result
 
