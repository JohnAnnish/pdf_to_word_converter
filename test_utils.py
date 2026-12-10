"""Regression tests for the converter's dependency-free utility helpers."""
import logging
import tempfile
import unittest
from pathlib import Path

from utils import (
    bbox_overlap_x,
    clean_text,
    deduplicate_lines,
    ensure_output_path,
    get_logger,
    normalize_spaces,
    validate_input_path,
)


class UtilityTests(unittest.TestCase):
    def test_logger_inherits_configuration(self):
        logger = get_logger("converter.utility.test")
        self.assertEqual(logger.level, logging.NOTSET)
        self.assertEqual(logger.handlers, [])
        self.assertTrue(logger.propagate)
        with self.assertLogs(logger, level="DEBUG") as records:
            logger.debug("debug message")
        self.assertEqual(len(records.output), 1)

    def test_input_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "sample.PDF"
            source.touch()
            validate_input_path(str(source))
            wrong = root / "sample.txt"
            wrong.touch()
            with self.assertRaises(ValueError):
                validate_input_path(str(wrong))
            with self.assertRaises(FileNotFoundError):
                validate_input_path(str(root / "missing.pdf"))

    def test_output_extension_and_parent_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "report.txt"
            result = Path(ensure_output_path(str(target)))
            self.assertEqual(result, target.with_suffix(".docx"))
            self.assertTrue(result.parent.is_dir())
            self.assertFalse(result.exists())

    def test_text_cleanup(self):
        self.assertEqual(clean_text("  A\x00   B\nC  "), "A B\nC")
        self.assertEqual(normalize_spaces("A\u00a0B\u202fC"), "A B C")

    def test_consecutive_duplicates_only(self):
        self.assertEqual(deduplicate_lines(["a", "a", "b", "a"]), ["a", "b", "a"])

    def test_horizontal_overlap(self):
        self.assertAlmostEqual(bbox_overlap_x((0, 0, 10, 10), (5, 0, 15, 10)), 0.5)
        self.assertEqual(bbox_overlap_x((0, 0, 10, 10), (10, 0, 20, 10)), 0.0)


if __name__ == "__main__":
    unittest.main()
