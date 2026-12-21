import unittest
from docx_builder import DocxBuilder
from layout_detector import Alignment, ElementType
from text_extractor import Paragraph
from table_extractor import TableData


class AssetOrderingTests(unittest.TestCase):
    def test_unreferenced_table_precedes_next_page(self):
        def paragraph(text, page, page_break=False):
            return Paragraph(ElementType.BODY, text, Alignment.LEFT, 12, False, False, page, page_break)
        builder = DocxBuilder()
        builder.build([paragraph("Page one", 1), paragraph("", 2, True), paragraph("Page two", 2)],
                      {1: [TableData(1, (0, 0, 10, 10), [["Table content"]])]}, {})
        xml = builder._doc.element.xml
        self.assertLess(xml.index("Page one"), xml.index("Table content"))
        self.assertLess(xml.index("Table content"), xml.index("Page two"))
        self.assertEqual(xml.count("Table content"), 1)
