"""
postprocess.py - Post-processing pass on the paragraph list before DOCX
                 generation.
 
Handles:
  - Removal of duplicate / near-duplicate consecutive paragraphs
  - Stripping of repeated running headers/footers
  - Fixing broken hyphenated words at line boundaries
  - Collapsing excessive blank paragraphs
  - Normalising inconsistent whitespace
"""
 
from __future__ import annotations
 
import re
from dataclasses import replace
from typing import List, Set
from layout_detector import ElementType
from text_extractor import Paragraph
from utils import get_logger, normalize_spaces
 
logger = get_logger(__name__)
 
 
class PostProcessor:
    """
    Takes the ordered list of Paragraph objects from TextExtractor and
    returns a cleaned version.
    """
 
    # Short text ( ≤ these many chars) repeated 3+ times → header/footer
    REPEATED_LINE_THRESHOLD = 3
    SHORT_TEXT_MAX = 100
 
    def __init__(self, paragraphs: List[Paragraph], keep_headers_footers: bool = False) -> None:
        self._paragraphs = paragraphs
        self._keep_hf = keep_headers_footers
 
    def process(self) -> List[Paragraph]:
        # The normalization pass edits paragraph text in place; copy each
        # record so callers can retain and reuse the original extraction.
        result = [replace(paragraph) for paragraph in self._paragraphs]
        result = self._split_colon_sections(result)   # NEW: split "From:\nJohn" etc.
        result = self._fix_hyphenation(result)
        result = self._normalize_whitespace(result)
        if not self._keep_hf:
            result = self._remove_repeated_short_lines(result)
        result = self._collapse_blank_paragraphs(result)
        logger.info(
            f"Post-process: {len(self._paragraphs)} -> {len(result)} paragraphs"
        )
        return result
 
    # ------------------------------------------------------------------
    # Colon-section splitting
    # ------------------------------------------------------------------
 
    @staticmethod
    def _split_colon_sections(paragraphs: List[Paragraph]) -> List[Paragraph]:
        """
        Split address-block labels that were incorrectly merged with their
        multi-line values during extraction.
 
        Only "From" and "To" are split here because they introduce multi-line
        address blocks where the name/address naturally belongs on separate
        lines below the label.
 
        Example:
            "From: John Paulraj J"  ->  "From:"  +  "John Paulraj J"
            "To: The Dean of Scope" ->  "To:"    +  "The Dean of Scope"
 
        Labels like Subject, Date, Re, Ref, CC, BCC are intentionally excluded.
        They are single-line fields whose value belongs on the SAME line
        ("Subject: Request to Allow ...").  text_extractor._merge_inline_label_paragraphs
        already handles joining those correctly; splitting them here would
        directly undo that work and re-introduce the broken two-line output.
        """
        # Only From / To warrant a label-then-value split.
        _INLINE_LABEL = re.compile(
            r"^(From|To)\s*:\s+(.+)$",
            re.IGNORECASE | re.DOTALL,
        )
        result: List[Paragraph] = []
        for p in paragraphs:
            if p.etype != ElementType.BODY:
                result.append(p)
                continue
            m = _INLINE_LABEL.match(p.text.strip())
            if m:
                label_text = m.group(1) + ":"
                value_text = m.group(2).strip()
                result.append(Paragraph(
                    etype=ElementType.BODY,
                    text=label_text,
                    alignment=p.alignment,
                    font_size=p.font_size,
                    is_bold=True,
                    is_italic=p.is_italic,
                    page_number=p.page_number,
                ))
                if value_text:
                    result.append(Paragraph(
                        etype=ElementType.BODY,
                        text=value_text,
                        alignment=p.alignment,
                        font_size=p.font_size,
                        is_bold=p.is_bold,
                        is_italic=p.is_italic,
                        page_number=p.page_number,
                    ))
            else:
                result.append(p)
        return result
 
    # ------------------------------------------------------------------
    # Hyphenation repair
    # ------------------------------------------------------------------
 
    @staticmethod
    def _fix_hyphenation(paragraphs: List[Paragraph]) -> List[Paragraph]:
        """
        Merge a paragraph that ends with a soft-hyphen into the next one.
        Only applies to BODY paragraphs on the same page.
        """
        result: List[Paragraph] = []
        i = 0
        while i < len(paragraphs):
            p = paragraphs[i]
            if (
                p.etype == ElementType.BODY
                and p.text.endswith("\u00ad")
                and i + 1 < len(paragraphs)
                and paragraphs[i + 1].etype == ElementType.BODY
                and paragraphs[i + 1].page_number == p.page_number
                and not paragraphs[i + 1].is_page_break
                and bool(paragraphs[i + 1].text.strip())
            ):
                # Join: strip the trailing hyphen, attach next para
                joined_text = p.text[:-1] + paragraphs[i + 1].text
                merged = Paragraph(
                    etype=ElementType.BODY,
                    text=joined_text,
                    alignment=p.alignment,
                    font_size=p.font_size,
                    is_bold=p.is_bold,
                    is_italic=p.is_italic,
                    page_number=p.page_number,
                )
                result.append(merged)
                i += 2
            else:
                result.append(p)
                i += 1
        return result
 
    # ------------------------------------------------------------------
    # Whitespace normalisation
    # ------------------------------------------------------------------
 
    @staticmethod
    def _normalize_whitespace(paragraphs: List[Paragraph]) -> List[Paragraph]:
        for p in paragraphs:
            p.text = normalize_spaces(p.text)
            # Collapse multiple spaces
            p.text = re.sub(r" {2,}", " ", p.text).strip()
        return paragraphs
 
    # ------------------------------------------------------------------
    # Repeated short-line removal (running headers / footers / page numbers)
    # ------------------------------------------------------------------
 
    def _remove_repeated_short_lines(
        self, paragraphs: List[Paragraph]
    ) -> List[Paragraph]:
        from collections import defaultdict

        pages_by_text = defaultdict(set)
        for p in paragraphs:
            text = p.text.strip()
            if p.etype == ElementType.BODY and 0 < len(text) <= self.SHORT_TEXT_MAX:
                pages_by_text[text].add(p.page_number)
        # Only repetitions across distinct pages qualify
        repeated: Set[str] = {
            text
            for text, pages in pages_by_text.items()
            if len(pages) >= self.REPEATED_LINE_THRESHOLD
            and self._looks_like_header_footer(text)
        }
 
        if repeated:
            logger.info(f"Removing {len(repeated)} repeated header/footer line(s)")
 
        return [
            p for p in paragraphs
            if p.etype != ElementType.BODY or p.text.strip() not in repeated
        ]
 
    @staticmethod
    def _looks_like_header_footer(text: str) -> bool:
        """
        Heuristic: a short text is a candidate running header/footer if it
        looks like a page number, a document title snippet, or is very short.
        """
        stripped = text.strip()
        if not stripped:
            return False
        # Pure page number
        if re.fullmatch(r"\d{1,4}", stripped):
            return True
        # Very short (≤ 4 chars including punctuation)
        if len(stripped) <= 4:
            return True
        return False
 
    # ------------------------------------------------------------------
    # Collapse excessive blanks
    # ------------------------------------------------------------------
 
    @staticmethod
    def _collapse_blank_paragraphs(paragraphs: List[Paragraph]) -> List[Paragraph]:
        """
        Allow at most one consecutive blank/empty BODY paragraph
        (they act as visual spacers).
        """
        result: List[Paragraph] = []
        blank_run = 0
        for p in paragraphs:
            is_blank = p.etype == ElementType.BODY and not p.text.strip() and not p.is_page_break
            if is_blank:
                blank_run += 1
                if blank_run <= 1:
                    result.append(p)
            else:
                blank_run = 0
                result.append(p)
        return result
 
