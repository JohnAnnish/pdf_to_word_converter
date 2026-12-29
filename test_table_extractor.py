import unittest
from unittest.mock import Mock

from table_extractor import TableExtractor


class TableExtractorTests(unittest.TestCase):
    def test_rows_and_bounds_share_one_detection_pass(self):
        page = Mock()
        broken = Mock()
        broken.extract.side_effect = ValueError("unreadable")
        valid = Mock(bbox=(10, 20, 30, 40))
        valid.extract.return_value = [[" A\nB ", None], [" C "]]
        page.find_tables.return_value = [broken, valid]

        tables = TableExtractor("unused.pdf")._extract_page_tables(page, 3)

        page.find_tables.assert_called_once_with()
        page.extract_tables.assert_not_called()
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].page_number, 3)
        self.assertEqual(tables[0].bbox, (10, 20, 30, 40))
        self.assertEqual(tables[0].rows, [["A B", ""], ["C"]])

    def test_detection_error_returns_no_tables(self):
        page = Mock()
        page.find_tables.side_effect = ValueError("malformed PDF")
        self.assertEqual(TableExtractor("unused.pdf")._extract_page_tables(page, 1), [])

    def test_invalid_table_bounds_are_skipped_without_losing_later_tables(self):
        page = Mock()
        invalid = Mock(bbox=(10, 10, 5, 20))
        invalid.extract.return_value = [["bad bounds"]]
        valid = Mock(bbox=(0, 0, 20, 30))
        valid.extract.return_value = [["kept"]]
        page.find_tables.return_value = [invalid, valid]

        tables = TableExtractor("unused.pdf")._extract_page_tables(page, 2)

        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].bbox, (0, 0, 20, 30))
        self.assertEqual(tables[0].rows, [["kept"]])

    def test_non_finite_or_non_numeric_bounds_are_skipped(self):
        for bounds in ((0, 0, float("nan"), 10), (0, 0, "20", 10), (0, 0, 10)):
            with self.subTest(bounds=bounds):
                page = Mock()
                table = Mock(bbox=bounds)
                table.extract.return_value = [["invalid"]]
                page.find_tables.return_value = [table]
                self.assertEqual(
                    TableExtractor("unused.pdf")._extract_page_tables(page, 1), []
                )
