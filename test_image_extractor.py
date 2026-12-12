import io
import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw
from image_extractor import ImageExtractor


class ImageExtractorTests(unittest.TestCase):
    def extract(self, image):
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        doc = Mock()
        doc.extract_image.return_value = {
            "image": buffer.getvalue(), "ext": "png",
            "width": image.width, "height": image.height,
        }
        return ImageExtractor("unused.pdf")._extract_single_image(doc, 1, 1)

    def test_solid_rgb_image_is_filtered(self):
        self.assertIsNone(self.extract(Image.new("RGB", (100, 100), "red")))

    def test_image_with_spatial_variation_is_kept(self):
        image = Image.new("RGB", (100, 100), "red")
        ImageDraw.Draw(image).rectangle((50, 0, 99, 99), fill="blue")
        result = self.extract(image)
        self.assertIsNotNone(result)
        self.assertEqual(result.ext, "png")
