"""Guard the new bilingual production manifest and actual discovery wiring."""
import unittest
from v917_topics import V917_AUDIENCE_SHORTS
from v914_topics import short_plans, SHORTS, V915_FRESH_SHORTS, V915_BILINGUAL_SHORTS, V915_CURIOSITY_SHORTS
from audience_text import catalog_plan

class V917Topics(unittest.TestCase):
    def test_batch_is_new_and_balanced(self):
        rows=V917_AUDIENCE_SHORTS
        self.assertEqual(len(rows),20)
        self.assertEqual(sum(r["language"]=="de" for r in rows),10)
        self.assertEqual(sum(r["language"]=="en" for r in rows),10)
        old={r[0].casefold() for r in SHORTS}
        old.update(r["topic"].casefold() for r in (*V915_FRESH_SHORTS,*V915_BILINGUAL_SHORTS,*V915_CURIOSITY_SHORTS))
        self.assertEqual(len({r["topic"].casefold() for r in rows}),20)
        self.assertFalse(old & {r["topic"].casefold() for r in rows})
    def test_each_topic_has_specific_search_hints(self):
        for row in V917_AUDIENCE_SHORTS:
            with self.subTest(topic=row["topic"]):
                self.assertEqual(catalog_plan(row["topic"]),(row["english_topic"],(row["research_query"],)))
                self.assertGreaterEqual(len(set(row["reference_titles"])),3)
                plans=short_plans(row["topic"])
                self.assertEqual(len(plans),10)
                self.assertEqual(len({p["visual_search_query"] for p in plans}),10)
                self.assertTrue(all(p["object"]==row["subject"] for p in plans))
