import unittest
from unittest.mock import MagicMock, patch

from table_extractor import TableData, TableExtractor


class TableExtractionReuseTests(unittest.TestCase):
    @patch("table_extractor.pdfplumber.open")
    def test_each_extraction_returns_an_independent_snapshot(self, open_pdf):
        pdf = open_pdf.return_value.__enter__.return_value
        pdf.pages = [MagicMock()]
        extractor = TableExtractor("example.pdf")
        table = TableData(1, (0, 0, 10, 10), [["value"]])
        with patch.object(extractor, "_extract_page_tables", side_effect=[[table], []]):
            first = extractor.extract_all()
            second = extractor.extract_all()
        self.assertEqual(first, {1: [table]})
        self.assertEqual(second, {})

    @patch("table_extractor.pdfplumber.open")
    def test_failed_retry_does_not_return_old_tables(self, open_pdf):
        pdf = open_pdf.return_value.__enter__.return_value
        pdf.pages = [MagicMock()]
        extractor = TableExtractor("example.pdf")
        with patch.object(extractor, "_extract_page_tables", return_value=[TableData(1, (0, 0, 1, 1))]):
            self.assertTrue(extractor.extract_all())
        open_pdf.side_effect = OSError("unreadable PDF")
        self.assertEqual(extractor.extract_all(), {})
