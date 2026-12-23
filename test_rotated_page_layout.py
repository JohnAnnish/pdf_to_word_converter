import tempfile
import unittest
from pathlib import Path
import fitz
from parser import PDFParser
from layout_detector import LayoutDetector, ElementType


class RotatedPageTests(unittest.TestCase):
    def test_rotated_pdf_uses_unrotated_text_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            pdf = Path(directory) / "rotated.pdf"
            with fitz.open() as doc:
                page = doc.new_page(width=400, height=700)
                page.insert_text((40, 600), "Body text")
                page.set_rotation(90)
                doc.save(str(pdf))
            with PDFParser(str(pdf)) as parser:
                pages = list(parser.iter_pages())
            self.assertEqual((pages[0].width, pages[0].height), (400, 700))
            self.assertEqual(LayoutDetector(pages).detect()[0].etype, ElementType.BODY)
