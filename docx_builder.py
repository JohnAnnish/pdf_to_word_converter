"""
docx_builder.py - Builds the output .docx file from the structured content
                  produced by the text, table, and image extractors.
"""

from __future__ import annotations

import io
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt, RGBColor
# NOTE: DocxPt alias removed – use Pt() from docx.shared throughout

from layout_detector import Alignment, ElementType
from text_extractor import Paragraph
from table_extractor import TableData
from image_extractor import ExtractedImage
from utils import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Alignment mapping
# ---------------------------------------------------------------------------

_ALIGN_MAP = {
    Alignment.LEFT:    WD_ALIGN_PARAGRAPH.LEFT,
    Alignment.CENTER:  WD_ALIGN_PARAGRAPH.CENTER,
    Alignment.RIGHT:   WD_ALIGN_PARAGRAPH.RIGHT,
    Alignment.JUSTIFY: WD_ALIGN_PARAGRAPH.JUSTIFY,
}

# Maximum image width in inches (A4/Letter safe zone)
MAX_IMAGE_WIDTH_INCHES = 6.0


# ---------------------------------------------------------------------------
# DOCX builder
# ---------------------------------------------------------------------------

class DocxBuilder:
    """
    Assembles a python-docx Document from the pipeline's content objects
    and saves it to the specified path.
    """

    def __init__(self) -> None:
        self._doc = Document()
        self._setup_default_styles()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(
        self,
        paragraphs: List[Paragraph],
        tables_by_page: Dict[int, List[TableData]],
        images_by_page: Dict[int, List[ExtractedImage]],
        page_count: Optional[int] = None,
    ) -> None:
        """
        Populate the internal Document from the given content.

        paragraphs    – ordered list from TextExtractor
        tables_by_page – {page_number: [TableData, ...]}
        images_by_page – {page_number: [ExtractedImage, ...]}
        """
        if page_count is not None:
            # Text extraction may omit blank or image-only pages. Build a
            # complete sequence of page boundaries from the source count.
            grouped = {}
            for para in paragraphs:
                if not para.is_page_break:
                    grouped.setdefault(para.page_number, []).append(para)
            paragraphs = []
            for page_number in range(1, page_count + 1):
                if page_number > 1:
                    paragraphs.append(Paragraph(ElementType.BODY, "", Alignment.LEFT,
                                                12.0, False, False, page_number, True))
                paragraphs.extend(grouped.get(page_number, []))

        # Track which tables/images we have already inserted
        inserted_tables:  Dict[int, int] = {}   # page_number → next index
        inserted_images:  Dict[int, int] = {}   # page_number → next index

        # Flush unreferenced assets before leaving their original page.
        asset_pages = sorted(set(tables_by_page) | set(images_by_page))
        flushed = set()

        def flush_assets(page_number):
            if page_number in flushed:
                return
            for td in tables_by_page.get(page_number, [])[inserted_tables.get(page_number, 0):]:
                self._add_table(td)
            for img in images_by_page.get(page_number, [])[inserted_images.get(page_number, 0):]:
                self._add_image(img)
            flushed.add(page_number)

        for para in paragraphs:
            pn = para.page_number

            # ---- Page break ------------------------------------------------
            if para.is_page_break:
                for previous_page in asset_pages:
                    if previous_page >= pn:
                        break
                    flush_assets(previous_page)
                self._add_page_break()
                continue

            # ---- Image placeholder -----------------------------------------
            if para.etype == ElementType.IMAGE:
                self._insert_next_image(images_by_page, inserted_images, pn)
                continue

            # ---- Table placeholder -----------------------------------------
            if para.etype == ElementType.TABLE:
                self._insert_next_table(tables_by_page, inserted_tables, pn)
                continue

            # ---- Headings --------------------------------------------------
            if para.etype == ElementType.HEADING1:
                self._add_heading(para.text, level=1, alignment=para.alignment)
                continue
            if para.etype == ElementType.HEADING2:
                self._add_heading(para.text, level=2, alignment=para.alignment)
                continue
            if para.etype == ElementType.HEADING3:
                self._add_heading(para.text, level=3, alignment=para.alignment)
                continue

            # ---- Regular body / caption ------------------------------------
            self._add_body_paragraph(para)

        for page_number in asset_pages:
            flush_assets(page_number)

    def save(self, output_path: str) -> None:
        """Save to a temporary sibling before atomically replacing the destination."""
        destination = Path(output_path).resolve()
        fd, temporary = tempfile.mkstemp(suffix=".docx", dir=destination.parent)
        os.close(fd)
        try:
            self._doc.save(temporary)
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        logger.info(f"Saved DOCX: {output_path}")

    # ------------------------------------------------------------------
    # Document defaults
    # ------------------------------------------------------------------

    def _setup_default_styles(self) -> None:
        """Apply sensible global defaults to the Document."""
        style = self._doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(11)

        # Set A4-ish page margins
        for section in self._doc.sections:
            section.top_margin    = Inches(1.0)
            section.bottom_margin = Inches(1.0)
            section.left_margin   = Inches(1.15)
            section.right_margin  = Inches(1.15)

    # ------------------------------------------------------------------
    # Heading
    # ------------------------------------------------------------------

    def _add_heading(
        self,
        text: str,
        level: int,
        alignment: Alignment = Alignment.LEFT,
    ) -> None:
        if not text.strip():
            return
        style_name = f"Heading {level}"
        try:
            p = self._doc.add_heading(text, level=level)
        except Exception:
            p = self._doc.add_paragraph(text, style="Normal")
        p.alignment = _ALIGN_MAP.get(alignment, WD_ALIGN_PARAGRAPH.LEFT)
        # Ensure the heading run is bold
        for run in p.runs:
            run.bold = True

    # ------------------------------------------------------------------
    # Body paragraph
    # ------------------------------------------------------------------

    def _add_body_paragraph(self, para: Paragraph) -> None:
        if not para.text.strip():
            return

        p = self._doc.add_paragraph()

        # Never apply CENTER alignment to a paragraph that contains soft line
        # breaks (i.e. multi-segment address blocks or merged body lines).
        # CENTER is only meaningful for genuinely short single-line elements.
        # Full-width body paragraphs whose layout_detector alignment was
        # misdetected as CENTER are corrected to LEFT here.
        segments = para.text.split("\n")
        is_multiline = len(segments) > 1
        if is_multiline and para.alignment == Alignment.CENTER:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        else:
            p.alignment = _ALIGN_MAP.get(para.alignment, WD_ALIGN_PARAGRAPH.LEFT)

        # Base spacing for all paragraphs
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after  = Pt(3)

        # Give letter-structure label lines (From, To, Subject, standalone
        # closing lines) extra space_after so blocks are visually separated.
        # A label line is: short, ends with colon OR is a bare keyword,
        # OR is a closing word like "Thank you." / "Yours faithfully,".
        text_stripped = para.text.strip()
        _LABEL_LINE = re.compile(
            r"^(From|To|Subject|Date|Re|Ref|Attn|CC|BCC|Dear|Regards|"
            r"Sincerely|Yours|Thank\s+you|Respected)\b.*$",
            re.IGNORECASE,
        )
        if _LABEL_LINE.match(text_stripped) or text_stripped.endswith(":"):
            p.paragraph_format.space_after = Pt(6)

        # Split on newlines — soft line break preserves address-block grouping
        from docx.enum.text import WD_BREAK
        for idx, segment in enumerate(segments):
            if not segment:
                continue
            if idx > 0:
                p.add_run().add_break(WD_BREAK.LINE)
            run = p.add_run(segment)
            run.bold   = para.is_bold
            run.italic = para.is_italic
            if para.font_size and abs(para.font_size - 11.0) > 0.5:
                run.font.size = Pt(para.font_size)
            if para.etype == ElementType.CAPTION:
                run.font.size      = Pt(9)
                run.font.color.rgb = RGBColor(0x60, 0x60, 0x60)

    # ------------------------------------------------------------------
    # Page break
    # ------------------------------------------------------------------

    def _add_page_break(self) -> None:
        p = self._doc.add_paragraph()
        run = p.add_run()
        run.add_break(
            __import__(
                "docx.enum.text",
                fromlist=["WD_BREAK"],
            ).WD_BREAK.PAGE
        )

    # ------------------------------------------------------------------
    # Table
    # ------------------------------------------------------------------

    def _insert_next_table(
        self,
        tables_by_page: Dict[int, List[TableData]],
        inserted: Dict[int, int],
        page_number: int,
    ) -> None:
        table_list = tables_by_page.get(page_number, [])
        idx = inserted.get(page_number, 0)
        if idx < len(table_list):
            self._add_table(table_list[idx])
            inserted[page_number] = idx + 1

    def _add_table(self, td: TableData) -> None:
        if td.num_rows == 0 or td.num_cols == 0:
            return

        cols = td.num_cols
        rows = td.num_rows

        table = self._doc.add_table(rows=rows, cols=cols)
        table.style = "Table Grid"

        for r_idx, row_data in enumerate(td.rows):
            row = table.rows[r_idx]
            for c_idx in range(cols):
                cell_text = row_data[c_idx] if c_idx < len(row_data) else ""
                cell = row.cells[c_idx]
                cell.text = cell_text
                # Bold the first row as header
                if r_idx == 0:
                    for para in cell.paragraphs:
                        for run in para.runs:
                            run.bold = True

        # Add spacing after the table
        self._doc.add_paragraph()

    # ------------------------------------------------------------------
    # Image
    # ------------------------------------------------------------------

    def _insert_next_image(
        self,
        images_by_page: Dict[int, List[ExtractedImage]],
        inserted: Dict[int, int],
        page_number: int,
    ) -> None:
        img_list = images_by_page.get(page_number, [])
        idx = inserted.get(page_number, 0)
        if idx < len(img_list):
            self._add_image(img_list[idx])
            inserted[page_number] = idx + 1

    def _add_image(self, img: ExtractedImage) -> None:
        """Insert an image into the document, scaled to fit the page width."""
        if not img.data:
            return
        try:
            buf = io.BytesIO(img.data)

            # Determine display width (cap at MAX_IMAGE_WIDTH_INCHES)
            if img.width_pt > 0 and img.height_pt > 0:
                width_in = min(img.width_pt / 72, MAX_IMAGE_WIDTH_INCHES)
            else:
                width_in = MAX_IMAGE_WIDTH_INCHES / 2

            p = self._doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run()
            run.add_picture(buf, width=Inches(width_in))
        except Exception as exc:
            logger.warning(f"Could not insert image (xref={img.xref}): {exc}")
 
