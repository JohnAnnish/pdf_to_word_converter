import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from docx_builder import DocxBuilder


class SaveTests(unittest.TestCase):
    def test_atomic_save_preserves_old_file_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.docx"
            path.write_bytes(b"original")
            builder = DocxBuilder()
            with patch.object(type(builder._doc), "save", side_effect=OSError("simulated failure")):
                with self.assertRaises(OSError):
                    builder.save(str(path))
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_successful_save_produces_readable_docx(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.docx"
            builder = DocxBuilder()
            builder.save(str(path))
            self.assertIsNotNone(Document(path))
