"""Verify the second bilingual batch and its scoped source/visual hints."""
import os
import unittest
from unittest.mock import patch
from v914_topics import SHORTS,V915_FRESH_SHORTS,V915_BILINGUAL_SHORTS,V915_CURIOSITY_SHORTS,short_plans
from audience_text import LOOKUPS,REFERENCE_TOPIC,practical_review

class CuriosityBatchTests(unittest.TestCase):
    def test_batch_is_distinct_and_balanced(self):
        titles=[r["topic"] for r in V915_CURIOSITY_SHORTS]
        self.assertEqual(len(titles),20)
        self.assertEqual(len(set(titles)),20)
        self.assertEqual(sum(r["language"]=="en" for r in V915_CURIOSITY_SHORTS),10)
        self.assertEqual(sum(r["language"]=="de" for r in V915_CURIOSITY_SHORTS),10)
        self.assertFalse(set(titles)&({r[0] for r in SHORTS}|{r["topic"] for r in (*V915_FRESH_SHORTS,*V915_BILINGUAL_SHORTS)}))

    def test_reference_and_visual_seeds(self):
        with patch.dict(os.environ,{"PURFFLE_V915_TEXT":"1"}):
            for row in V915_CURIOSITY_SHORTS:
                self.assertTrue(practical_review(row["topic"]))
                self.assertEqual(LOOKUPS[row["topic"].casefold()][0],tuple(row["reference_titles"]))
                self.assertEqual(REFERENCE_TOPIC[row["topic"].casefold()],row["english_topic"])
                plans=short_plans(row["topic"])
                self.assertEqual(len(plans),10)
                self.assertTrue(all(x["object"]==row["subject"] and x["visual_search_query"] in row["queries"] for x in plans))
            self.assertFalse(practical_review("Wie behandle ich eine Krankheit?"))
