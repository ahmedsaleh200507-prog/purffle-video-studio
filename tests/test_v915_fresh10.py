"""Regression coverage for the ten genuinely new V9.15 Shorts."""
import unittest
from unittest.mock import patch
import os
from v914_topics import SHORTS,V915_FRESH_SHORTS,short_plans
from audience_text import LOOKUPS,practical_review

class FreshBatchTests(unittest.TestCase):
    def test_exactly_ten_distinct_new_subjects(self):
        titles=[r["topic"] for r in V915_FRESH_SHORTS]
        self.assertEqual(len(titles),10)
        self.assertEqual(len(set(titles)),10)
        self.assertFalse(set(titles)&{r[0] for r in SHORTS})
        self.assertEqual(len({r["subject"] for r in V915_FRESH_SHORTS}),10)

    def test_all_topics_have_reference_and_shot_hints(self):
        with patch.dict(os.environ,{"PURFFLE_V915_TEXT":"1"}):
            for row in V915_FRESH_SHORTS:
                self.assertTrue(practical_review(row["topic"]))
                self.assertEqual(LOOKUPS[row["topic"].casefold()][0],tuple(row["reference_titles"]))
                self.assertGreaterEqual(len(set(row["queries"])),10)
                plans=short_plans(row["topic"])
                self.assertTrue(all(p["object"]==row["subject"] and p["visual_search_query"] in row["queries"] for p in plans))
                self.assertEqual(len(plans),10)
            self.assertFalse(practical_review("How should I treat an illness?"))

if __name__=="__main__":
    unittest.main()
