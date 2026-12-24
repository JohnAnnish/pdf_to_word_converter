import unittest
from unittest.mock import MagicMock, patch
from table_extractor import TableData, TableExtractor


class TableFailureIsolationTests(unittest.TestCase):
    @patch("table_extractor.pdfplumber.open")
    def test_later_page_survives_failure(self, open_pdf):
        open_pdf.return_value.__enter__.return_value.pages = [MagicMock(), MagicMock()]
        extractor = TableExtractor("synthetic.pdf")
        table = TableData(2, (0, 0, 10, 10), [["value"]])
        with patch.object(extractor, "_extract_page_tables", side_effect=[RuntimeError("bad page"), [table]]):
            self.assertEqual(extractor.extract_all(), {2: [table]})

    def test_invalid_rows_do_not_destroy_valid_rows(self):
        page = MagicMock()
        detected = MagicMock(bbox=(0, 0, 10, 10))
        detected.extract.return_value = [17, ["valid"], "bad"]
        page.find_tables.return_value = [detected]
        result = TableExtractor("synthetic.pdf")._extract_page_tables(page, 1)
        self.assertEqual(result[0].rows, [["valid"]])
