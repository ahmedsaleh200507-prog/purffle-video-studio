"""V9.14 new batch catalogue and independent quality-gate regressions."""
import os
import unittest
from unittest.mock import patch
from v914_topics import SHORTS,DOCUMENTARIES,short_plans,chapter_rows,documentary
from long_coverage import pool_profile,anchor_pattern,stock_subject,MIN_SECONDS,MAX_SECONDS,MIN_CHAPTERS
from long_story_v6 import research_plan,reserve_chapters
from v9_quality import recovery_long_searches,SHORT_MIN_SHOTS,SHORT_MAX_SHOTS
import re
class BatchTests(unittest.TestCase):
    def test_exactly_twenty_unique_new_topics(self):
        titles=[r[0] for r in SHORTS]+[r["topic"] for r in DOCUMENTARIES]
        self.assertEqual(len(SHORTS),10)
        self.assertEqual(len(DOCUMENTARIES),10)
        self.assertEqual(len(set(titles)),20)
        for topic,obj,queries in SHORTS:
            plans=short_plans(topic)
            self.assertGreaterEqual(len(plans),10)
            self.assertTrue(all(p["object"]==obj and p["visual_search_query"] in queries for p in plans))
        self.assertEqual(short_plans("Unlisted question"),[])
    def test_documentaries_get_subject_scoped_search_and_source_plan(self):
        with patch.dict(os.environ,{"PURFFLE_V914_NEW_BATCH":"1"}):
            for row in DOCUMENTARIES:
                topic,subject=row["topic"],row["subject"]
                actual,queries=pool_profile(topic)
                self.assertEqual(actual,subject)
                self.assertEqual(len(set(queries)),16)
                self.assertEqual(anchor_pattern(topic),row["anchor"])
                self.assertEqual(stock_subject(topic,queries[0]),subject)
                self.assertIsNone(stock_subject(topic,"unrelated animation of a toy"))
                self.assertTrue(recovery_long_searches(subject))
                plan=research_plan(subject,14)
                reserve=reserve_chapters(subject)
                self.assertEqual(len(plan),14)
                self.assertEqual(len(reserve),6)
                titles=[r["title"] for r in plan]+[r["title"] for _,r in reserve]
                self.assertEqual(len(set(titles)),20)
                self.assertTrue(all("narration" not in p and p["reference_titles"] and p["research_query"] for p in plan))
        with patch.dict(os.environ,{"PURFFLE_V914_NEW_BATCH":"0"}):
            self.assertIsNone(pool_profile(DOCUMENTARIES[0]["topic"]))
    def test_quality_limits_unchanged(self):
        self.assertEqual((MIN_SECONDS,MAX_SECONDS,MIN_CHAPTERS),(540,660,10))
        self.assertEqual((SHORT_MIN_SHOTS,SHORT_MAX_SHOTS),(7,12))
if __name__=="__main__":
    unittest.main()
