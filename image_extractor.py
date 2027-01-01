"""
image_extractor.py - Extracts images embedded in PDF pages using PyMuPDF.
 
For each page, images are extracted as raw bytes plus an extension string.
The results are keyed by (page_number, xref) so docx_builder can look them up.
"""
 
from __future__ import annotations
import io
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from utils import get_logger
 
logger = get_logger(__name__)
 
try:
    import fitz  # PyMuPDF
    _FITZ_AVAILABLE = True
except ImportError:
    _FITZ_AVAILABLE = False
 
try:
    from PIL import Image as PILImage
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
 
 
# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
 
@dataclass
class ExtractedImage:
    """One extracted image ready for insertion into the DOCX."""
    page_number: int
    xref: int                       # PyMuPDF cross-reference ID
    ext: str                        # file extension, e.g. "png", "jpeg"
    data: bytes                     # raw image bytes
    width_pt: float = 0.0           # width in PDF points
    height_pt: float = 0.0          # height in PDF points
 
 
# ---------------------------------------------------------------------------
# Image extractor
# ---------------------------------------------------------------------------
 
class ImageExtractor:
    """
    Extracts images from a PDF using PyMuPDF.
 
    Usage:
        extractor = ImageExtractor(pdf_path)
        image_map = extractor.extract_all()
        # image_map: Dict[page_number, List[ExtractedImage]]
    """
 
    # Minimum pixel dimension — images smaller than this in either axis are
    # almost certainly decorators, bullets, or PDF artefacts, not real images.
    # Raised from 30 to 50 to eliminate false positives on letter-type PDFs.
    MIN_DIMENSION = 50
 
    # Minimum total pixel area — even if both sides pass MIN_DIMENSION,
    # an image this small is still likely noise.
    MIN_AREA_PX = 4000   # e.g. 80 x 50 px minimum
 
    def __init__(self, pdf_path: str) -> None:
        self._path = pdf_path
 
    def extract_all(self) -> Dict[int, List[ExtractedImage]]:
        """Return a mapping of page_number → list of ExtractedImage."""
        result: Dict[int, List[ExtractedImage]] = {}
        if not _FITZ_AVAILABLE:
            logger.warning("PyMuPDF not available – image extraction disabled.")
            return result
 
        try:
            doc = fitz.open(self._path)
        except Exception as exc:
            logger.error(f"Cannot open PDF for image extraction: {exc}")
            return result
 
        try:
            for page_index in range(len(doc)):
                page_number = page_index + 1
                try:
                    page = doc[page_index]
                    images = self._extract_page_images(doc, page, page_number)
                except Exception:
                    logger.warning("Skipping unreadable images on page %s", page_number)
                    continue
                if images:
                    result[page_number] = images
                    logger.info(
                        f"Page {page_number}: extracted {len(images)} image(s)"
                    )
        finally:
            doc.close()
 
        return result
 
    # ------------------------------------------------------------------
    # Per-page extraction
    # ------------------------------------------------------------------
 
    def _extract_page_images(
        self,
        doc: "fitz.Document",
        page: "fitz.Page",
        page_number: int,
    ) -> List[ExtractedImage]:
        images: List[ExtractedImage] = []
        seen_xrefs = set()
 
        raw_list = page.get_images(full=True)
        for item in raw_list:
            xref = item[0]
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
 
            extracted = self._extract_single_image(doc, xref, page_number)
            if extracted:
                # PDF point dimensions describe rendered size, not pixel resolution.
                try:
                    rects = page.get_image_rects(xref)
                    rect = next((r for r in rects if not r.is_empty and not r.is_infinite), None)
                    if rect is not None:
                        extracted.width_pt = rect.width
                        extracted.height_pt = rect.height
                except Exception:
                    pass  # Retain the pixel-based fallback for unreadable placements.
                images.append(extracted)
 
        return images
 
    def _extract_single_image(
        self,
        doc: "fitz.Document",
        xref: int,
        page_number: int,
    ) -> Optional[ExtractedImage]:
        """Extract one image by its cross-reference ID."""
        try:
            img_dict = doc.extract_image(xref)
        except Exception as exc:
            logger.debug(f"Cannot extract xref {xref}: {exc}")
            return None
 
        if not img_dict:
            return None
 
        data: bytes = img_dict.get("image", b"")
        ext: str = img_dict.get("ext", "png")
        width_px: int = img_dict.get("width", 0)
        height_px: int = img_dict.get("height", 0)
 
        if not data:
            return None
        # Reject images that are too small in any single dimension OR too small
        # in total area — both checks are needed to catch narrow banner/line artefacts.
        if width_px < self.MIN_DIMENSION or height_px < self.MIN_DIMENSION:
            return None
        if width_px * height_px < self.MIN_AREA_PX:
            return None
 
        # Reject solid-color images — these are almost always PDF mask objects,
        # alpha channels, or invisible artefacts that render as black boxes in Word.
        # We use Pillow to check pixel variance: a real image has std > threshold.
        if _PIL_AVAILABLE:
            try:
                from PIL import ImageStat

                with PILImage.open(io.BytesIO(data)) as source:
                    sample = source.convert("RGB")
                    sample.thumbnail((200, 200))
                    # Compare spatial variation within each channel, not
                    # differences between channels in a single solid color.
                    std_val = max(ImageStat.Stat(sample).stddev)
                if std_val < 8.0:
                    logger.debug(
                        f"Skipping solid-color image xref={xref} (std={std_val:.1f})"
                    )
                    return None
            except Exception as exc:
                logger.debug(f"Pixel check failed for xref={xref}: {exc}")
 
        # Optionally convert to PNG for maximum DOCX compatibility
        if _PIL_AVAILABLE and ext.lower() not in ("png", "jpeg", "jpg"):
            data, ext = self._convert_to_png(data, ext)
 
        # Estimate placement at 96 pixels per inch, with 72 PDF points per inch.
        # A valid placement rectangle overrides this estimate.
        width_pt  = width_px  * 72 / 96   # assume screen resolution
        height_pt = height_px * 72 / 96
 
        return ExtractedImage(
            page_number=page_number,
            xref=xref,
            ext=ext,
            data=data,
            width_pt=width_pt,
            height_pt=height_pt,
        )
 
    # ------------------------------------------------------------------
    # Format helpers
    # ------------------------------------------------------------------
 
    @staticmethod
    def _convert_to_png(data: bytes, ext: str) -> Tuple[bytes, str]:
        """Convert unusual image formats to PNG using Pillow."""
        try:
            buf_in = io.BytesIO(data)
            img = PILImage.open(buf_in).convert("RGBA")
            buf_out = io.BytesIO()
            img.save(buf_out, format="PNG")
            return buf_out.getvalue(), "png"
        except Exception as exc:
            logger.debug(f"Image format conversion failed ({ext}→png): {exc}")
            return data, ext
