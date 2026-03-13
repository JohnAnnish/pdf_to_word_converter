"""
utils.py - Shared helper functions for the PDF-to-DOCX converter.
"""

import logging
import os
import re
from typing import List, Optional, Tuple

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def get_logger(name: str) -> logging.Logger:
    """Return a consistently-configured logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "[%(levelname)s] %(name)s: %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def validate_input_path(path: str) -> None:
    """Raise ValueError if the file does not exist or is not a PDF."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Input file not found: {path}")
    if not path.lower().endswith(".pdf"):
        raise ValueError(f"Input file must be a .pdf file: {path}")


def ensure_output_path(path: str) -> str:
    """
    Ensure the output path ends with .docx.
    Creates parent directories if needed.
    Returns the (possibly corrected) output path.
    """
    if not path.lower().endswith(".docx"):
        path = os.path.splitext(path)[0] + ".docx"
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def clean_text(text: str) -> str:
    """Strip control characters and normalize whitespace."""
    # Remove null bytes and non-printable chars (except newline/tab)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Collapse multiple spaces into one
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def normalize_spaces(text: str) -> str:
    """Replace various Unicode spaces with a plain ASCII space."""
    text = re.sub(r"[\u00a0\u2009\u200a\u202f\u205f\u3000]", " ", text)
    return text


def is_mostly_whitespace(text: str) -> bool:
    """Return True if the string contains no meaningful characters."""
    return len(text.strip()) == 0


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def bbox_overlap_x(bbox1: Tuple, bbox2: Tuple) -> float:
    """
    Return the horizontal overlap fraction (0..1) between two bounding boxes.
    Each bbox is (x0, y0, x1, y1).
    """
    x_start = max(bbox1[0], bbox2[0])
    x_end = min(bbox1[2], bbox2[2])
    overlap = max(0.0, x_end - x_start)
    width1 = max(bbox1[2] - bbox1[0], 1e-6)
    return overlap / width1


def vertical_gap(bbox_above: Tuple, bbox_below: Tuple) -> float:
    """
    Return the vertical gap (in points) between two bounding boxes where
    bbox_above is higher on the page (smaller y1) than bbox_below (larger y0).
    """
    return bbox_below[1] - bbox_above[3]


def bbox_height(bbox: Tuple) -> float:
    return bbox[3] - bbox[1]


def bbox_width(bbox: Tuple) -> float:
    return bbox[2] - bbox[0]


# ---------------------------------------------------------------------------
# Font helpers
# ---------------------------------------------------------------------------

def is_bold(font_name: Optional[str]) -> bool:
    """Heuristic: check if a font name implies bold."""
    if not font_name:
        return False
    name_lower = font_name.lower()
    return any(token in name_lower for token in ("bold", "heavy", "black", "demi"))


def is_italic(font_name: Optional[str]) -> bool:
    """Heuristic: check if a font name implies italic."""
    if not font_name:
        return False
    name_lower = font_name.lower()
    return any(token in name_lower for token in ("italic", "oblique", "slant"))


def round_size(size: float, step: float = 0.5) -> float:
    """Round a font size to the nearest `step` to reduce noise."""
    return round(size / step) * step


# ---------------------------------------------------------------------------
# Miscellaneous
# ---------------------------------------------------------------------------

def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def deduplicate_lines(lines: List[str]) -> List[str]:
    """Remove consecutive duplicate lines (e.g. repeated headers/footers)."""
    result: List[str] = []
    prev = None
    for line in lines:
        if line != prev:
            result.append(line)
        prev = line
    return result
