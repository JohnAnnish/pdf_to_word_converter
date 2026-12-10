"""Parser regression checks using synthetic PDFs only."""
import tempfile
import unittest
from pathlib import Path

import fitz
from parser import PDFParser, RawLine, RawSpan


class ParserTests(unittest.TestCase):
    def test_span_spacing(self):
        def span(text):
            return RawSpan(text, "Test", 12, 0, 0, (0, 0), (0, 0, 1, 1))
        line = RawLine(spans=[span(t) for t in ("", "Subject:", "", "Request", " ", "well-", "known")])
        self.assertEqual(line.text, "Subject: Request well-known")

    def test_password_protected_pdf_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "locked.pdf")
            with fitz.open() as doc:
                doc.new_page()
                doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256,
                         owner_pw="owner-test", user_pw="user-test")
            parser = PDFParser(path)
            with self.assertRaisesRegex(ValueError, "Password-protected"):
                with parser:
                    self.fail("Locked document should not open")
            self.assertIsNone(parser._doc)

    def test_unencrypted_pdf_opens(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "plain.pdf")
            with fitz.open() as doc:
                doc.new_page()
                doc.save(path)
            with PDFParser(path) as parser:
                self.assertEqual(parser.page_count, 1)
