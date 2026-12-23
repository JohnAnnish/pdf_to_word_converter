import unittest
from layout_detector import Alignment, ElementType
from text_extractor import Paragraph
from postprocess import PostProcessor


class PostprocessIsolationTests(unittest.TestCase):
    def test_cleanup_preserves_original_records(self):
        original = Paragraph(ElementType.BODY, "  Sample   text  ", Alignment.LEFT, 12, False, False, 1)
        processor = PostProcessor([original])
        result = processor.process()
        self.assertEqual(result[0].text, "Sample text")
        self.assertEqual(original.text, "  Sample   text  ")
        self.assertIsNot(result[0], original)
        result[0].text = "Changed"
        self.assertEqual(processor.process()[0].text, "Sample text")
