import tempfile
import unittest
from pathlib import Path
import fitz
from docx import Document
from converter import Converter


class BlankPageTests(unittest.TestCase):
    def test_blank_pages_preserve_source_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            pdf = Path(directory) / "source.pdf"
            output = Path(directory) / "output.docx"
            with fitz.open() as doc:
                doc.new_page()
                doc.new_page().insert_text((72, 150), "Middle content")
                doc.new_page()
                doc.save(str(pdf))
            Converter(extract_images=False, extract_tables=False).convert(str(pdf), str(output))
            xml = Document(output).element.xml
            self.assertEqual(xml.count('w:type="page"'), 2)
            self.assertIn("Middle content", xml)
            self.assertLess(xml.index('w:type="page"'), xml.index("Middle content"))
            self.assertGreater(xml.rindex('w:type="page"'), xml.index("Middle content"))
