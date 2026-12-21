import unittest
from postprocess import PostProcessor
from layout_detector import Alignment, ElementType
from text_extractor import Paragraph


class HyphenPreservationTests(unittest.TestCase):
    def para(self, text, page=1, page_break=False):
        return Paragraph(ElementType.BODY, text, Alignment.LEFT, 12, False, False, page, page_break)

    def test_literal_hyphens_remain(self):
        result = PostProcessor._fix_hyphenation([self.para("Part-"), self.para("time")])
        self.assertEqual([p.text for p in result], ["Part-", "time"])

    def test_soft_hyphen_is_repaired(self):
        result = PostProcessor._fix_hyphenation([self.para("con\u00ad"), self.para("version")])
        self.assertEqual([p.text for p in result], ["conversion"])

    def test_break_is_preserved(self):
        result = PostProcessor._fix_hyphenation([self.para("con\u00ad"), self.para("", page_break=True)])
        self.assertTrue(result[-1].is_page_break)
