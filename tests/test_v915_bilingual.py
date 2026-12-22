"""Prove the two V9.15 launch groups are distinct and correctly language scoped."""
import os
import unittest
from unittest.mock import patch
from v914_topics import SHORTS,V915_FRESH_SHORTS,V915_BILINGUAL_SHORTS,short_plans
from audience_text import LOOKUPS,REFERENCE_TOPIC,practical_review,readable_sources

class BilingualBatchTests(unittest.TestCase):
    def test_exactly_ten_per_language(self):
        titles=[r["topic"] for r in V915_BILINGUAL_SHORTS]
        self.assertEqual(len(titles),20)
        self.assertEqual(len(set(titles)),20)
        self.assertEqual(sum(r["language"]=="en" for r in V915_BILINGUAL_SHORTS),10)
        self.assertEqual(sum(r["language"]=="de" for r in V915_BILINGUAL_SHORTS),10)
        self.assertFalse(set(titles)&({r[0] for r in SHORTS}|{r["topic"] for r in V915_FRESH_SHORTS}))

    def test_reference_and_visual_seeds(self):
        with patch.dict(os.environ,{"PURFFLE_V915_TEXT":"1"}):
            for row in V915_BILINGUAL_SHORTS:
                self.assertTrue(practical_review(row["topic"]))
                self.assertEqual(LOOKUPS[row["topic"].casefold()][0],tuple(row["reference_titles"]))
                self.assertEqual(REFERENCE_TOPIC[row["topic"].casefold()],row["english_topic"])
                plans=short_plans(row["topic"])
                self.assertEqual(len(plans),10)
                self.assertTrue(all(x["object"]==row["subject"] and x["visual_search_query"] in row["queries"] for x in plans))
            self.assertFalse(practical_review("Wie behandle ich eine Krankheit?"))

    def test_german_question_uses_english_reference_lookup(self):
        row=next(r for r in V915_BILINGUAL_SHORTS if r["language"]=="de")
        fixture={"title":"Fixture","url":"https://example.org/reference","excerpt":"Retrieved fixture excerpt."}
        with patch.dict(os.environ,{"PURFFLE_V915_TEXT":"1"}),patch("long_story_v6.retrieved_articles",return_value=[fixture]) as retrieve:
            self.assertEqual(readable_sources(row["topic"])[0]["excerpt"],fixture["excerpt"])
            self.assertEqual(retrieve.call_args.args[2],row["english_topic"])

if __name__=="__main__":
    unittest.main()
