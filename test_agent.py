import json
import unittest

from agent import ROOT, validate


class StoryValidationTests(unittest.TestCase):
    def setUp(self):
        self.story = json.loads((ROOT / "sample.json").read_text())

    def test_demo_meets_contract(self):
        self.assertEqual(validate(self.story), self.story)

    def test_missing_beat(self):
        with self.assertRaises(ValueError):
            validate(self.story[:-1])

    def test_caption_word_limit(self):
        self.story[1]["caption"] = "word " * 19
        with self.assertRaises(ValueError):
            validate(self.story)

    def test_empty_title(self):
        self.story[0]["title"] = " "
        with self.assertRaises(ValueError):
            validate(self.story)


if __name__ == "__main__":
    unittest.main()
