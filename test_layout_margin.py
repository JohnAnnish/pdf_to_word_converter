import unittest
from layout_detector import LayoutDetector, ElementType
from parser import ParsedPage, RawBlock, RawLine, RawSpan


class LayoutMarginTests(unittest.TestCase):
    def test_block_crossing_header_boundary_preserves_body(self):
        def line(text, y):
            box = (50, y, 200, y + 10)
            return RawLine(spans=[RawSpan(text, "Helvetica", 12, 0, 0, (50, y), box)], bbox=box)
        page = ParsedPage(1, 600, 800, [RawBlock(0, (50, 45, 200, 100), [line("Header", 45), line("Body line", 90)])])
        elements = LayoutDetector([page]).detect()
        self.assertEqual([element.etype for element in elements], [ElementType.HEADER, ElementType.BODY])
