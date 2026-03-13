"""
parser.py - Opens a PDF with PyMuPDF and exposes raw per-page data
            (text blocks, images, page dimensions) to the rest of the pipeline.
"""
 
from __future__ import annotations
 
import fitz  # PyMuPDF
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
 
from utils import get_logger, validate_input_path
 
logger = get_logger(__name__)
 
 
# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
 
@dataclass
class RawSpan:
    """A single text span as returned by PyMuPDF."""
    text: str
    font: str
    size: float
    flags: int          # bit-field: bold=16, italic=2, superscript=1 …
    color: int          # packed RGB integer
    origin: Tuple[float, float]   # (x, y) baseline origin
    bbox: Tuple[float, float, float, float]  # x0, y0, x1, y1
 
 
@dataclass
class RawLine:
    """One line within a text block."""
    spans: List[RawSpan] = field(default_factory=list)
    bbox: Tuple[float, float, float, float] = (0, 0, 0, 0)
 
    @property
    def text(self) -> str:
        # ← CHANGED: naive join concatenated spans without spaces, causing
        # words to merge (e.g. "SF3,HaripriyaaAvenue").  Now we insert a
        # single space between adjacent spans when both boundary characters
        # are non-whitespace word characters.
        if not self.spans:
            return ""
        parts: list[str] = []
        for i, span in enumerate(self.spans):
            if i == 0:
                parts.append(span.text)
            else:
                prev_text = parts[-1] if parts else ""
                prev_end  = prev_text[-1] if prev_text else ""
                curr_start = span.text[0] if span.text else ""
                # Add a space only when both sides are non-whitespace and the
                # previous span did not already end with a space/hyphen.
                if (
                    prev_end
                    and curr_start
                    and prev_end  not in (" ", "\t", "\n", "-")
                    and curr_start not in (" ", "\t", "\n")
                ):
                    parts.append(" ")
                parts.append(span.text)
        return "".join(parts)
 
    @property
    def dominant_font(self) -> str:
        if not self.spans:
            return ""
        # largest span by character count
        return max(self.spans, key=lambda s: len(s.text)).font
 
    @property
    def dominant_size(self) -> float:
        if not self.spans:
            return 0.0
        return max(s.size for s in self.spans)
 
    @property
    def is_bold(self) -> bool:
        for s in self.spans:
            if s.flags & 16:  # PyMuPDF bold flag
                return True
        return False
 
    @property
    def is_italic(self) -> bool:
        for s in self.spans:
            if s.flags & 2:   # PyMuPDF italic flag
                return True
        return False
 
 
@dataclass
class RawBlock:
    """
    A block of text or an image block as returned by PyMuPDF.
    block_type: 0 = text, 1 = image
    """
    block_type: int
    bbox: Tuple[float, float, float, float]
    lines: List[RawLine] = field(default_factory=list)
    # For image blocks:
    image_data: Optional[bytes] = None
    image_ext: Optional[str] = None
    image_xref: Optional[int] = None
 
 
@dataclass
class ParsedPage:
    """All raw content extracted from a single PDF page."""
    page_number: int          # 1-based
    width: float
    height: float
    blocks: List[RawBlock] = field(default_factory=list)
    # raw image list from page.get_images() for the image extractor
    raw_images: List[Dict[str, Any]] = field(default_factory=list)
 
 
# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
 
class PDFParser:
    """
    Wraps a PyMuPDF Document and provides an iterator over ParsedPage objects.
    """
 
    def __init__(self, pdf_path: str) -> None:
        validate_input_path(pdf_path)
        self._path = pdf_path
        self._doc: Optional[fitz.Document] = None
 
    # ------------------------------------------------------------------
    # Context manager support
    # ------------------------------------------------------------------
 
    def __enter__(self) -> "PDFParser":
        self._doc = fitz.open(self._path)
        logger.info(f"Opened PDF: {self._path}  ({len(self._doc)} pages)")
        return self
 
    def __exit__(self, *_) -> None:
        if self._doc:
            self._doc.close()
            self._doc = None
 
    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
 
    @property
    def page_count(self) -> int:
        return len(self._doc) if self._doc else 0
 
    @property
    def metadata(self) -> Dict[str, str]:
        if not self._doc:
            return {}
        return self._doc.metadata or {}
 
    # ------------------------------------------------------------------
    # Page iteration
    # ------------------------------------------------------------------
 
    def iter_pages(self):
        """Yield ParsedPage objects for every page in the document."""
        if not self._doc:
            raise RuntimeError("PDFParser must be used as a context manager.")
 
        for page_index in range(len(self._doc)):
            page: fitz.Page = self._doc[page_index]
            parsed = self._parse_page(page, page_index + 1)
            yield parsed
 
    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
 
    def _parse_page(self, page: fitz.Page, page_number: int) -> ParsedPage:
        rect = page.rect
        parsed = ParsedPage(
            page_number=page_number,
            width=rect.width,
            height=rect.height,
        )
 
        # ---- Text blocks ------------------------------------------------
        # flags=TEXT_PRESERVE_WHITESPACE | TEXT_PRESERVE_SPANS
        try:
            raw_dict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
        except Exception as exc:
            logger.warning(f"Page {page_number}: get_text failed – {exc}")
            raw_dict = {"blocks": []}
 
        for raw_block in raw_dict.get("blocks", []):
            btype = raw_block.get("type", 0)
 
            if btype == 0:   # text block
                rb = RawBlock(
                    block_type=0,
                    bbox=tuple(raw_block["bbox"]),
                )
                for raw_line in raw_block.get("lines", []):
                    rl = RawLine(bbox=tuple(raw_line["bbox"]))
                    for raw_span in raw_line.get("spans", []):
                        span = RawSpan(
                            text=raw_span.get("text", ""),
                            font=raw_span.get("font", ""),
                            size=raw_span.get("size", 12.0),
                            flags=raw_span.get("flags", 0),
                            color=raw_span.get("color", 0),
                            origin=tuple(raw_span.get("origin", (0, 0))),
                            bbox=tuple(raw_span.get("bbox", (0, 0, 0, 0))),
                        )
                        rl.spans.append(span)
                    if rl.spans:
                        rb.lines.append(rl)
                parsed.blocks.append(rb)
 
            elif btype == 1:  # image block
                rb = RawBlock(
                    block_type=1,
                    bbox=tuple(raw_block["bbox"]),
                    image_xref=raw_block.get("xref"),
                    image_ext=raw_block.get("ext", "png"),
                )
                parsed.blocks.append(rb)
 
        # ---- Raw image list (for high-quality extraction) ---------------
        try:
            parsed.raw_images = page.get_images(full=True)
        except Exception:
            parsed.raw_images = []
 
        # Sort blocks top-to-bottom, then left-to-right (reading order)
        parsed.blocks.sort(key=lambda b: (round(b.bbox[1] / 5) * 5, b.bbox[0]))
 
        return parsed
 