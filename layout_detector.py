"""
layout_detector.py - Analyses raw page blocks and classifies them into
                      semantic elements: headings (H1/H2/H3), body paragraphs,
                      captions, etc.  Also detects text alignment.
"""
 
from __future__ import annotations
 
from dataclasses import dataclass, field
from enum import Enum, auto
from statistics import median, mean
from typing import List, Optional, Tuple
 
from parser import ParsedPage, RawBlock, RawLine
from utils import get_logger, is_bold, round_size
 
logger = get_logger(__name__)
 
# ---------------------------------------------------------------------------
# Element types
# ---------------------------------------------------------------------------
 
class ElementType(Enum):
    HEADING1   = auto()
    HEADING2   = auto()
    HEADING3   = auto()
    BODY       = auto()
    CAPTION    = auto()
    HEADER     = auto()   # page header (top margin zone)
    FOOTER     = auto()   # page footer (bottom margin zone)
    IMAGE      = auto()
    TABLE      = auto()   # placeholder – table_extractor fills this
 
 
class Alignment(Enum):
    LEFT   = "left"
    CENTER = "center"
    RIGHT  = "right"
    JUSTIFY = "justify"
 
 
# ---------------------------------------------------------------------------
# Detected element
# ---------------------------------------------------------------------------
 
@dataclass
class DocumentElement:
    """
    A single semantic element detected on one page.
    May span multiple RawLines / RawBlocks.
    """
    etype: ElementType
    lines: List[RawLine] = field(default_factory=list)
    text: str = ""
    alignment: Alignment = Alignment.LEFT
    font_size: float = 12.0
    is_bold: bool = False
    is_italic: bool = False
    page_number: int = 0
    bbox: Tuple[float, float, float, float] = (0, 0, 0, 0)
    # For image elements
    raw_block: Optional[RawBlock] = None
 
 
# ---------------------------------------------------------------------------
# Font-size statistics (per document)
# ---------------------------------------------------------------------------
 
class FontStats:
    """
    Collect font-size stats across all pages so we can set
    relative thresholds for heading detection.
    """
 
    def __init__(self) -> None:
        self._sizes: List[float] = []
 
    def feed(self, pages: List[ParsedPage]) -> None:
        for page in pages:
            for block in page.blocks:
                if block.block_type != 0:
                    continue
                for line in block.lines:
                    for span in line.spans:
                        if span.text.strip():
                            self._sizes.append(round_size(span.size))
 
    @property
    def body_size(self) -> float:
        """The most common (modal) font size – assumed to be body text."""
        if not self._sizes:
            return 12.0
        from collections import Counter
        most_common = Counter(self._sizes).most_common(1)
        return most_common[0][0] if most_common else 12.0
 
    @property
    def median_size(self) -> float:
        return median(self._sizes) if self._sizes else 12.0
 
 
# ---------------------------------------------------------------------------
# Layout detector
# ---------------------------------------------------------------------------
 
class LayoutDetector:
    """
    Converts a list of ParsedPage objects into a flat list of DocumentElements.
    """
 
    # Margin zones: blocks whose top is within this fraction of page height
    # from top/bottom are considered headers/footers.
    HEADER_ZONE = 0.08   # top 8 %
    FOOTER_ZONE = 0.92   # bottom 8 %
 
    def __init__(self, pages: List[ParsedPage]) -> None:
        self._pages = pages
        self._stats = FontStats()
        self._stats.feed(pages)
        self.body_size = self._stats.body_size
        logger.info(f"Detected body font size: {self.body_size} pt")
 
    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
 
    def detect(self) -> List[DocumentElement]:
        """Run detection on all pages and return a flat element list."""
        elements: List[DocumentElement] = []
        for page in self._pages:
            page_elements = self._detect_page(page)
            elements.extend(page_elements)
        return elements
 
    # ------------------------------------------------------------------
    # Per-page detection
    # ------------------------------------------------------------------
 
    def _detect_page(self, page: ParsedPage) -> List[DocumentElement]:
        elements: List[DocumentElement] = []
        for block in page.blocks:
            if block.block_type == 1:
                # Image block – pass through for image_extractor
                elem = DocumentElement(
                    etype=ElementType.IMAGE,
                    page_number=page.page_number,
                    bbox=block.bbox,
                    raw_block=block,
                )
                elements.append(elem)
                continue
 
            if not block.lines:
                continue
 
            for line in block.lines:
                if not line.text.strip():
                    continue
 
                # Classify each line, not every line by its block's top edge.
                rel_top = line.bbox[1] / page.height if page.height > 0 else 0.5
                elem = self._classify_line(
                    line=line,
                    page=page,
                    is_header_zone=rel_top < self.HEADER_ZONE,
                    is_footer_zone=rel_top > self.FOOTER_ZONE,
                )
                elements.append(elem)
 
        return elements
 
    # ------------------------------------------------------------------
    # Line classification
    # ------------------------------------------------------------------
 
    def _classify_line(
        self,
        line: RawLine,
        page: ParsedPage,
        is_header_zone: bool,
        is_footer_zone: bool,
    ) -> DocumentElement:
 
        size = round_size(line.dominant_size)
        bold = line.is_bold or is_bold(line.dominant_font)
        italic = line.is_italic
        text = line.text.strip()
        alignment = self._detect_alignment(line, page.width)
 
        if is_header_zone:
            etype = ElementType.HEADER
        elif is_footer_zone:
            etype = ElementType.FOOTER
        elif self._is_heading1(size, bold, text):
            etype = ElementType.HEADING1
        elif self._is_heading2(size, bold, text):
            etype = ElementType.HEADING2
        elif self._is_heading3(size, bold, text):
            etype = ElementType.HEADING3
        elif size < self.body_size - 1.5 and not bold:
            etype = ElementType.CAPTION
        else:
            etype = ElementType.BODY
 
        return DocumentElement(
            etype=etype,
            lines=[line],
            text=text,
            alignment=alignment,
            font_size=size,
            is_bold=bold,
            is_italic=italic,
            page_number=page.page_number,
            bbox=line.bbox,
        )
 
    # ------------------------------------------------------------------
    # Heading heuristics
    # ------------------------------------------------------------------
 
    def _is_heading1(self, size: float, bold: bool, text: str) -> bool:
        """H1: ≥ 120 % of body size (e.g. 'Parental Consent Letter' at 14pt
        on a 12pt-body doc qualifies), or clearly oversized."""
        if len(text) > 150:
            return False
        # ← CHANGED: was body+6; now relative 20% threshold catches larger titles
        if size >= self.body_size * 1.20:
            return True
        if size >= self.body_size + 4 and bold:
            return True
        return False
 
    def _is_heading2(self, size: float, bold: bool, text: str) -> bool:
        if len(text) > 150:
            return False
        # ← CHANGED: was body+3/bold; relative 12% threshold
        if size >= self.body_size * 1.12 and bold:
            return True
        if size >= self.body_size * 1.15:
            return True
        return False
 
    def _is_heading3(self, size: float, bold: bool, text: str) -> bool:
        if len(text) > 150:
            return False
        # ← CHANGED: was body+1.5/bold; relative 8% threshold
        if size >= self.body_size * 1.08 and bold:
            return True
        if bold and size >= self.body_size and len(text) < 80:
            return True
        return False
 
    # ------------------------------------------------------------------
    # Alignment detection
    # ------------------------------------------------------------------
 
    def _detect_alignment(self, line: RawLine, page_width: float) -> Alignment:
        """
        Heuristic alignment detection based on x-position relative to page.
        """
        if not line.bbox or page_width <= 0:
            return Alignment.LEFT
 
        x0, _, x1, _ = line.bbox
        line_width = x1 - x0
        center_offset = abs((x0 + x1) / 2 - page_width / 2)
 
        # Generous margins (PDF pages can have various margins)
        left_margin  = x0
        right_margin = page_width - x1
 
        if center_offset < page_width * 0.05:
            return Alignment.CENTER
        if right_margin < page_width * 0.08 and left_margin > page_width * 0.08:
            return Alignment.RIGHT
        return Alignment.LEFT
 