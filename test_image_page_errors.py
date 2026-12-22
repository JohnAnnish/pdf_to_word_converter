import unittest
from unittest.mock import MagicMock, patch
from image_extractor import ImageExtractor, ExtractedImage


class ImagePageFailureTests(unittest.TestCase):
    @patch("image_extractor.fitz.open")
    def test_later_pages_survive_one_page_failure(self, open_pdf):
        doc = open_pdf.return_value
        doc.__len__.return_value = 2
        extractor = ImageExtractor("sample.pdf")
        image = ExtractedImage(2, 10, "png", b"data")
        with patch.object(extractor, "_extract_page_images", side_effect=[RuntimeError("bad page"), [image]]):
            self.assertEqual(extractor.extract_all(), {2: [image]})
        doc.close.assert_called_once()
