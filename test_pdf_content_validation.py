import tempfile
import unittest
from pathlib import Path

import fitz
from parser import PDFParser


class PdfContentValidationTests(unittest.TestCase):
    def test_disguised_image_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.pdf"
            pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 3, 3), False)
            pixmap.clear_with(255)
            path.write_bytes(pixmap.tobytes("png"))
            with self.assertRaisesRegex((ValueError, fitz.FileDataError), "PDF|document|broken|format|open"):
                with PDFParser(str(path)):
                    self.fail("Non-PDF content was accepted")

    def test_valid_pdf_still_parses(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.pdf"
            with fitz.open() as document:
                document.new_page().insert_text((50, 50), "Hello")
                document.save(str(path))
            with PDFParser(str(path)) as parser:
                self.assertEqual(parser.page_count, 1)
                self.assertEqual(len(list(parser.iter_pages())), 1)
