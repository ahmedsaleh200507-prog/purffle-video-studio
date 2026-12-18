"""V9.13 opt-in recovery regressions. Real render gates are not mocked here."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from v9_quality import bounded_reference_catalog,compact_model_order,recovery_long_searches,retry_short_plans
from local_llm import model_read_timeout,team_attempt_seconds
from long_coverage import clear_round_downloads,MIN_SECONDS,MAX_SECONDS,MIN_CHAPTERS
from long_story_v6 import reserve_chapters

class RecoveryTests(unittest.TestCase):
    def test_literal_passages_are_bounded_and_diverse(self):
        passages={"p1":("a","One whole source excerpt."),"p2":("a","Another excerpt."),"p3":("b","Independent source excerpt."),"p4":("b","x"*7000)}
        selected=bounded_reference_catalog(passages,130)
        self.assertEqual([x["id"] for x in selected],["p1","p3"])
        for row in selected:
            self.assertEqual(row["text"],passages[row["id"]][1])

    def test_recovery_models_keep_independence_and_finite_deadlines(self):
        with patch.dict(os.environ,{"PURFFLE_V913_RECOVERY":"1","PURFFLE_V9_PILOT":"1"}):
            self.assertEqual(compact_model_order("writer")[0],"gemma4e4b")
            self.assertNotIn("gemma4e4b",compact_model_order("fact_reviewer",["local:gemma4e4b"]))
            self.assertNotIn("fast",compact_model_order("fact_reviewer",["local:fast"]))
            self.assertEqual(compact_model_order("fact_reviewer",["local-qwen"]),[])
            self.assertEqual(model_read_timeout("quality"),490)
            self.assertEqual(team_attempt_seconds(321,"writer",True),321)
            self.assertEqual(team_attempt_seconds(1500,"writer",True),500)
        with patch.dict(os.environ,{"PURFFLE_V913_RECOVERY":"0","PURFFLE_V9_PILOT":"1"}):
            self.assertEqual(compact_model_order("writer")[0],"quality")
            self.assertEqual(model_read_timeout("quality"),235)

    def test_round_cleanup_never_removes_active_or_checkpoint_files(self):
        with tempfile.TemporaryDirectory() as root:
            work=Path(root); downloads=work/"downloads";downloads.mkdir()
            chosen=downloads/("a"*64+".bin"); side=chosen.with_suffix(".json")
            rejected=downloads/("b"*64+".segment.mp4")
            unrelated=downloads/"keep.txt"; checkpoint=work/"verified.mp4"
            for f in (chosen,side,rejected,unrelated,checkpoint): f.write_bytes(b"fixture")
            clear_round_downloads(work,[chosen])
            self.assertTrue(chosen.exists() and side.exists() and unrelated.exists() and checkpoint.exists())
            self.assertFalse(rejected.exists())
            clear_round_downloads(work)
            self.assertFalse(chosen.exists() or side.exists())
            self.assertTrue(checkpoint.exists() and unrelated.exists())

    def test_search_recovery_and_reserve_require_real_sources(self):
        with patch.dict(os.environ,{"PURFFLE_V913_RECOVERY":"1"}):
            self.assertGreater(len(retry_short_plans("Why are some beaches made of pink sand?")),6)
            self.assertTrue(all(x["object"]=="lightning" for x in retry_short_plans("Why does lightning flash before thunder is heard?")))
            for subject in ("wolf","dolphin","penguin","owl","crocodile","lion","horse","giraffe","river","forest","cloud","mountain"):
                self.assertTrue(recovery_long_searches(subject))
            for subject in ("lion","horse"):
                rows=reserve_chapters(subject)
                self.assertEqual(len(rows),6)
                self.assertEqual(len({i for i,_ in rows}),6)
                self.assertTrue(all(s["reference_titles"] and s["research_query"] and "narration" not in s for _,s in rows))
        with patch.dict(os.environ,{"PURFFLE_V913_RECOVERY":"0"}):
            self.assertFalse(reserve_chapters("horse"))
        self.assertEqual((MIN_SECONDS,MAX_SECONDS,MIN_CHAPTERS),(540,660,10))

if __name__=="__main__":
    unittest.main()
