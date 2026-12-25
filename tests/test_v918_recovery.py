"""V9.18 recovery contracts; no synthetic footage, replay or license bypass."""
import os
import unittest
from unittest.mock import patch
from v918_recovery import enabled, picture_limit, compact_word_target, exact_retry_row, retry_queries, source_order
from v9_quality import retention_duration_ok, retention_pool_ready, retention_spans, validate_retention_output, retention_words_ok, commons_category_search, commons_wildlife_queries, retry_short_plans
from theme_montage import choose_best_theme_indices, usable_picture_pool
from v914_topics import short_plans
from footage_search import topic_source_order

class V918RecoveryTests(unittest.TestCase):
    def setUp(self):
        flags=patch.dict(os.environ,{"PURFFLE_V918_RECOVERY":"1","PURFFLE_V93_RETENTION":"1"})
        flags.start()
        self.addCleanup(flags.stop)

    def test_real_picture_limit_uses_capped_not_raw_seconds(self):
        self.assertAlmostEqual(picture_limit([4.73]*5),22.38)
        self.assertAlmostEqual(picture_limit([4.73]*6),26.88)
        self.assertAlmostEqual(picture_limit([4.73]*4),17.88)
        self.assertIsNone(picture_limit([4.73]))
        self.assertIsNone(picture_limit([4.73]*3))
        self.assertIsNone(picture_limit([float("nan")]*4))
        self.assertFalse(retention_pool_ready([4.73]*5,23.6))
        self.assertTrue(retention_pool_ready([4.73]*5,22))
        self.assertTrue(retention_pool_ready([4.73]*4,17.4))
        self.assertFalse(retention_pool_ready([4.73]*3,16))
        self.assertLess(compact_word_target(90,31,22.38),90)

    def test_montage_and_final_output_enforce_unique_clips(self):
        caps=[4.73]*4
        total=17.4
        self.assertTrue(usable_picture_pool(caps,total))
        keep=choose_best_theme_indices(total,caps,[80,75,72,81],["a","b","c","d"],{0})
        self.assertEqual(len(keep),4)
        spans=retention_spans(total,caps)
        self.assertAlmostEqual(sum(spans),total)
        self.assertLessEqual(max(spans),4.5)
        footage={"scenes":[{"source":"pixabay","id":str(i),"sha256":str(i)} for i in range(4)],
                 "visual_timeline":[{"duration":d} for d in spans]}
        self.assertTrue(validate_retention_output(total,footage)["compact_recovery"])
        footage["scenes"][1]["sha256"]=footage["scenes"][0]["sha256"]
        with self.assertRaises(RuntimeError):
            validate_retention_output(total,footage)

    def test_existing_profile_is_unchanged(self):
        with patch.dict(os.environ,{"PURFFLE_V918_RECOVERY":"0"}):
            self.assertFalse(enabled())
            self.assertFalse(retention_duration_ok(17.4))
            self.assertFalse(retention_pool_ready([4.73]*5,22))

    def test_translated_topics_get_same_specific_queries(self):
        de="Warum sind Bananen krumm?"
        en="Why do bananas grow curved?"
        self.assertEqual(exact_retry_row(de),exact_retry_row(en))
        self.assertEqual(short_plans(de),short_plans(en))
        self.assertIn("banana fruit",retry_queries(en))
        self.assertEqual(retry_short_plans(en)[0]["object"],"banana")
        sources=["pixabay","nasa-video","archive-video","wikimedia-video"]
        self.assertEqual(topic_source_order(en,sources),["pixabay","wikimedia-video"])
        self.assertIn("wikimedia-video",source_order("Why do sloths move so slowly?",sources))
        self.assertTrue(commons_category_search(commons_wildlife_queries("sloth")[0]).endswith("filetype:video"))

if __name__=="__main__":
    unittest.main()
