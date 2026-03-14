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

# Short lines containing a comma or dash — address components.
# Pattern requires: total length 4–45 chars, content on both sides of
# the separator, and no trailing period (sentences end with '.', addresses don't).
# "SF3, Haripriyaa Avenue" → match  |  "Re-CAT Examination" → no match
_ADDRESS_LINE = re.compile(r"^(?=.{4,45}$).{2,30}[,\-\u2013]\s*.{2,30}(?<!\.)$")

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

    # Raised from 0.8 to 1.0: at body_line_height=13.2pt this gives a
    # 13.2pt gap threshold, correctly separating lines like "Subject: …"
    # (ends y=277) from "Respected Sir," (starts y=284, gap=7pt — below
    # threshold, so they merge) vs the blank-line gap before the salutation
    # in properly spaced letters.  0.8 was too tight and merged those two.
    GAP_MULTIPLIER = 1.0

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
        paragraphs = self._clean_page_breaks(paragraphs)
        paragraphs = self._merge_inline_label_paragraphs(paragraphs)
        return paragraphs

    # ------------------------------------------------------------------

    @staticmethod
    def _vertical_gap(a: DocumentElement, b: DocumentElement) -> float:
        return b.bbox[1] - a.bbox[3]

    @staticmethod
    def _merge_inline_label_paragraphs(paragraphs: List[Paragraph]) -> List[Paragraph]:
        """
        Post-processing step: merge a bare colon-label paragraph into the
        following paragraph when both belong on the same page and the next
        paragraph is plain body content.

        Example
        -------
        Before:  ["Subject:", "Request to Allow My Son for Re-CAT Examination"]
        After:   ["Subject: Request to Allow My Son for Re-CAT Examination"]

        "From" and "To" are intentionally excluded — they introduce multi-line
        address blocks and must stay on their own lines.
        """
        # Labels eligible for inline merging (colon form only).
        # From / To are excluded deliberately.
        _MERGEABLE = re.compile(
            r"^(Subject|Date|Re|Ref|Attn|CC|BCC|Dear|Place|Phone|Email|Fax"
            r"|Encl|Enclosure|P\.S|PS)\s*:\s*$",
            re.IGNORECASE,
        )
        # Patterns that mark the next paragraph as NOT safe to absorb
        _NEXT_IS_HARD = re.compile(
            r"^(From|To|Subject|Date|Re|Ref|Attn|CC|BCC|Regards|Sincerely"
            r"|Dear|Yours|Signature|Name|Place|Address|Phone|Email|Fax"
            r"|Encl|Enclosure|P\.S|PS)[\s:,.]?$",
            re.IGNORECASE,
        )
        _NEXT_IS_ADDRESS = re.compile(r"^(?=.{4,45}$).{2,30}[,\-\u2013]\s*.{2,30}(?<!\.)$")

        result: List[Paragraph] = []
        i = 0
        while i < len(paragraphs):
            current = paragraphs[i]

            # Check if this paragraph is a mergeable label ("Subject:" etc.)
            if (
                current.etype == ElementType.BODY
                and not current.is_page_break
                and _MERGEABLE.match(current.text.strip())
                and i + 1 < len(paragraphs)
            ):
                nxt = paragraphs[i + 1]
                nxt_text = nxt.text.strip()

                can_merge = (
                    nxt.page_number == current.page_number
                    and not nxt.is_page_break
                    and nxt_text                               # not empty
                    and not _NEXT_IS_HARD.match(nxt_text)     # not another label
                    and not _NEXT_IS_ADDRESS.match(nxt_text)  # not an address line
                    and nxt.etype == ElementType.BODY
                )

                if can_merge:
                    label = current.text.strip().rstrip()   # e.g. "Subject:"
                    merged_text = label + " " + nxt_text
                    result.append(Paragraph(
                        etype=ElementType.BODY,
                        text=merged_text,
                        alignment=current.alignment,
                        font_size=current.font_size,
                        is_bold=current.is_bold,
                        is_italic=current.is_italic,
                        page_number=current.page_number,
                    ))
                    i += 2   # skip both current label and next paragraph
                    continue

            result.append(current)
            i += 1

        return result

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
