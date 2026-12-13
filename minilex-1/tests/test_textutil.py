import unittest

from experiment.textutil import dominant_stem_share, is_cognate, is_garbage, stem


class TextUtilTest(unittest.TestCase):
    def test_garbage(self):
        self.assertTrue(is_garbage("ааа"))
        self.assertTrue(is_garbage("abc"))
        self.assertTrue(is_garbage("дом2"))
        self.assertTrue(is_garbage("а-а"))
        self.assertFalse(is_garbage("дом"))
        self.assertFalse(is_garbage("всё"))
        self.assertFalse(is_garbage("и"))

    def test_cognates(self):
        self.assertTrue(is_cognate("стол", "столик"))
        self.assertTrue(is_cognate("дом", "домик"))
        self.assertTrue(is_cognate("работа", "работать"))
        self.assertFalse(is_cognate("вода", "водить"))
        self.assertFalse(is_cognate("стол", "стул"))
        self.assertFalse(is_cognate("город", "гора"))

    def test_stem_share(self):
        share = dominant_stem_share(["стол", "столик", "столовый", "река"])
        self.assertGreaterEqual(share, 0.5)
        self.assertTrue(len(stem("столик")) >= 3)


if __name__ == "__main__":
    unittest.main()
