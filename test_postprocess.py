import unittest
from layout_detector import Alignment, ElementType
from text_extractor import Paragraph
from postprocess import PostProcessor


def paragraph(text, page=1, kind=ElementType.BODY):
    return Paragraph(kind, text, Alignment.LEFT, 11, False, False, page)


class PostprocessTests(unittest.TestCase):
    def test_same_page_repetitions_are_not_headers(self):
        items = [paragraph("42") for _ in range(3)]
        self.assertEqual(len(PostProcessor(items).process()), 3)

    def test_only_body_repetitions_across_pages_are_removed(self):
        items = [paragraph("42", page) for page in range(1, 4)]
        items.append(paragraph("42", kind=ElementType.HEADING1))
        result = PostProcessor(items).process()
        self.assertEqual([item.etype for item in result], [ElementType.HEADING1])

    def test_keep_headers_preserves_repeated_lines(self):
        items = [paragraph("42", page) for page in range(1, 4)]
        self.assertEqual(len(PostProcessor(items, keep_headers_footers=True).process()), 3)

    def test_preserves_image_and_table_placeholders(self):
        items = [paragraph("", kind=ElementType.IMAGE), paragraph("", kind=ElementType.TABLE),
                 paragraph(""), paragraph(""), paragraph("", kind=ElementType.IMAGE)]
        result = PostProcessor(items).process()
        self.assertEqual([p.etype for p in result],
                         [ElementType.IMAGE, ElementType.TABLE, ElementType.BODY, ElementType.IMAGE])
