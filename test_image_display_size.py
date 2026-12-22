import io
import tempfile
import unittest
from pathlib import Path
import fitz
from PIL import Image, ImageDraw
from image_extractor import ImageExtractor


class ImageDisplaySizeTests(unittest.TestCase):
    def test_placement_dimensions_override_pixel_estimate(self):
        picture = Image.new("RGB", (120, 80), "white")
        ImageDraw.Draw(picture).rectangle((0, 0, 59, 79), fill="black")
        buf = io.BytesIO()
        picture.save(buf, format="PNG")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.pdf"
            with fitz.open() as document:
                page = document.new_page()
                page.insert_image(fitz.Rect(40, 60, 100, 100), stream=buf.getvalue())
                document.save(str(path))
            extracted = ImageExtractor(str(path)).extract_all()[1][0]
            self.assertAlmostEqual(extracted.width_pt, 60)
            self.assertAlmostEqual(extracted.height_pt, 40)
