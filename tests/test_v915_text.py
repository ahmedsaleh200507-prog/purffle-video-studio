"""V9.15 text only: everyday references, scoped independent review, length repair."""
import os
import unittest
from unittest.mock import patch
from audience_text import enabled, practical_review, readable_sources, short_target, compression_target, SHORT_REVIEW, LONG_REVIEW
from autonomous_shorts import fact_review_passed

class TestAudienceText(unittest.TestCase):
    def test_flag_is_opt_in(self):
        with patch.dict(os.environ, {"PURFFLE_V915_TEXT":"0"}):
            self.assertFalse(enabled())
            self.assertFalse(practical_review("Why does milk look white?"))

    def test_lighter_review_is_scoped(self):
        with patch.dict(os.environ, {"PURFFLE_V915_TEXT":"1"}):
            self.assertTrue(practical_review("Why does milk look white?"))
            self.assertFalse(practical_review("How should I treat an illness?"))

    def test_no_fabricated_reference(self):
        with patch.dict(os.environ, {"PURFFLE_V915_TEXT":"1"}), patch("long_story_v6.retrieved_articles", return_value=[]):
            self.assertEqual(readable_sources("Why does milk look white?"), [])

    def test_real_source_identity_and_exclusion(self):
        rows=[{"title":"Milk","url":"https://en.wikipedia.org/wiki/Milk","excerpt":"A real example reference excerpt."},
              {"title":"Casein","url":"https://en.wikipedia.org/wiki/Casein","excerpt":"A second example reference excerpt."}]
        with patch.dict(os.environ, {"PURFFLE_V915_TEXT":"1"}), patch("long_story_v6.retrieved_articles",return_value=rows) as retrieve:
            result=readable_sources("Why does milk look white?", [rows[0]["url"]])
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["url"],rows[1]["url"])
        self.assertEqual(result[0]["excerpt"],rows[1]["excerpt"])
        self.assertEqual(retrieve.call_args.args[0][0],"Milk")

    def test_unrelated_topic_no_direct_lookup(self):
        with patch.dict(os.environ, {"PURFFLE_V915_TEXT":"1"}), patch("long_story_v6.retrieved_articles") as retrieve:
            self.assertEqual(readable_sources("A different question"),[])
            retrieve.assert_not_called()

    def test_fact_review_remains_fail_closed(self):
        with patch.dict(os.environ, {"PURFFLE_V9_PILOT":"1","PURFFLE_V915_TEXT":"1"}):
            self.assertFalse(fact_review_passed({"state":"rejected","independent":True,"models":["independent"]}))
            self.assertFalse(fact_review_passed({"state":"passed","independent":False,"models":["writer"]}))
            self.assertFalse(fact_review_passed({"state":"passed","independent":True,"models":[]}))
            self.assertTrue(fact_review_passed({"state":"passed","independent":True,"models":["reviewer"]}))

    def test_short_targets_are_bounded(self):
        self.assertEqual(short_target(60),88)
        self.assertEqual(short_target(100),100)
        self.assertEqual(short_target(145),108)

    def test_compaction_preserves_minimum(self):
        self.assertIsNone(compression_target(145,48,541))
        self.assertIsNone(compression_target(100,33,570))
        target=compression_target(140,48,571)
        self.assertTrue(70<=target<140)
        self.assertGreaterEqual(571-48+48*target/140,540)

    def test_material_claims_still_audited(self):
        self.assertIn("Reject materially unsupported", SHORT_REVIEW)
        self.assertIn("Reject material misinformation", LONG_REVIEW)

if __name__=="__main__":
    unittest.main()

def test_audience_draft_preserves_prior_and_independent_review(monkeypatch,tmp_path):
    """Pinned upstream normalizer; deterministic writer/reviewer fixture, no real model."""
    import json
    from types import SimpleNamespace
    import autonomous_shorts as shorts
    import autonomous_editorial as editorial
    import science_sources
    from cloud_model_router import _ROLE
    from v9_quality import canonical_spoken_lines
    for key in ("PURFFLE_V9_PILOT","PURFFLE_V93_RETENTION","PURFFLE_V915_TEXT"):
        monkeypatch.setenv(key,"1")
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    monkeypatch.setenv("PURFFLE_REVIEWED_SCRIPT",str(tmp_path/"reviewed.json"))
    lines=[
        "Look at a glass of milk. Its white appearance is a little surprise hiding in something we see every day.",
        "The milk contains tiny particles that scatter the light coming toward them. That scattering changes what reaches your eyes.",
        "Imagine a beam of light meeting many tiny particles and bouncing in different directions instead of passing straight through.",
        "That is the interesting part of the glass of milk: what you see depends on how its particles interact with light."
    ]
    blocks=[{"narration":line,"passages":["p1"]} for line in lines]
    expected=canonical_spoken_lines(blocks)
    topic="Why does milk look white?"
    evidence=science_sources.Evidence(topic,({"id":"s1","title":"Fixture","url":"https://example.org","excerpt":"Milk contains particles that scatter light, giving it a white appearance."},),shorts.METHOD)
    monkeypatch.setattr(science_sources,"literal_source_passages",lambda *a,**kw:{"p1":("s1",evidence.sources[0]["excerpt"])})
    monkeypatch.setattr("writer_preflight.language_issues",lambda *a,**kw:[])
    monkeypatch.setattr("science_fact_guard.validate_unsourced_quantities",lambda *a,**kw:None)
    monkeypatch.setattr(editorial,"review",lambda *a,**kw:{"state":"reviewed","weighted_score":90,"scores":{k:9 for k in editorial.WEIGHTS}})
    calls=[]; measured=[]; reviews=[]
    def complete(system,user,schema):
        role=_ROLE.get()
        payload=json.loads(user)
        if role["role"]=="writer":
            model=next(m for m in ("local:quality","local:qwen35","local:gemma4e4b","local:fast") if m not in role["exclude"])
            role["accepted"].append(model)
            calls.append(payload)
            assert "curious friend" in system
            return {"title":"The color of milk","blocks":blocks}
        model=next(m for m in ("local:gemma4e4b","local:qwen35","local:fast","local:quality") if m not in role["exclude"])
        role["accepted"].append(model)
        reviews.append(system)
        return {"supported":True,"answers_question":True,"reason":"fixture approval only"}
    def probe(candidate):
        measured.append(candidate.narration)
        return 22.0 if len(measured)==1 else 32.0
    studio=SimpleNamespace(llm=SimpleNamespace(complete_json=complete))
    result=shorts.draft(studio,SimpleNamespace(language="en"),topic,evidence,tmp_path,word_limit=75,measure_voice=probe)
    assert len(calls)>=2 and calls[1]["previous_draft_to_repair"]==expected
    assert [s.narration for s in result[0].scenes]==expected
    assert reviews and all("material factual accuracy" in system for system in reviews)
    report=json.loads((tmp_path/"reviewed.json").read_text())
    assert report["publication_ready"] is False
    assert report["fact_review"]["review_policy"]=="audience_material_fact_independent"
    assert report["fact_review"]["independent"] is True
    assert len(report["fact_review"]["models"])==1
