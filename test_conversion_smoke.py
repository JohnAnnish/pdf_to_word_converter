import tempfile
import unittest
from pathlib import Path

import fitz
from docx import Document
from converter import Converter


class ConversionSmokeTests(unittest.TestCase):
    def test_generated_pdf_converts_to_readable_docx(self):
        with tempfile.TemporaryDirectory() as directory:
            pdf = Path(directory) / "input.pdf"
            output = Path(directory) / "output.docx"
            with fitz.open() as source:
                page = source.new_page()
                page.insert_text((72, 150), "Synthetic conversion test", fontsize=12)
                source.save(str(pdf))
            result = Converter(extract_images=False, extract_tables=False).convert(str(pdf), str(output))
            self.assertEqual(result.page_count, 1)
            self.assertIn("Synthetic conversion test", "\n".join(p.text for p in Document(output).paragraphs))
