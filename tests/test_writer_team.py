import json
import unittest
from unittest.mock import patch
from cloud_model_router import model_role,current_model_role
from simple_story import choose_writer_team
from local_llm import WRITER_TEAM,local_model_id

class FakeLLM:
    def __init__(self,fail=(),verdict="1"):
        self.fail=set(fail)
        self.verdict=verdict
        self.calls=[]
    def complete_json(self,system,user,schema):
        role=current_model_role()
        data=json.loads(user)
        self.calls.append((role["role"],role["exact_tier"],data))
        if role["role"]=="writer":
            tier=role["exact_tier"]
            if tier in self.fail:
                raise RuntimeError("test model failure")
            role["accepted"].append(local_model_id(tier))
            return {"title":"A lion's call","narration":["A roar carries far.","It signals territory."]}
        assert set(role["exclude"])=={local_model_id(t) for t in WRITER_TEAM}
        role["accepted"].append("local:gemma426b")
        ranking=[{"id":x["id"],"score":95 if x["id"]==self.verdict else 85,
                  "eligible":self.verdict!="none","strength":"hook","weakness":"none",
                  "scientific_risk":"none","repair_scenes":[]} for x in data["anonymous_candidates"]]
        return {"winner":self.verdict,"reason":"supported hook","ranking":ranking}

class WriterTeamTests(unittest.TestCase):
    def test_three_independent_writers_blind_selector_and_provenance(self):
        llm=FakeLLM()
        prompt={"question":"Why roar?","language":"en","references":[{"excerpt":"A roar signals territory."}]}
        with model_role("writer") as outer:
            result=choose_writer_team(llm,prompt)
        self.assertEqual(len(result["narration"]),2)
        self.assertEqual([x[1] for x in llm.calls[:3]],list(WRITER_TEAM))
        self.assertTrue(all(x[2]==prompt for x in llm.calls[:3]))
        self.assertEqual(set(outer["accepted"]),{local_model_id(t) for t in WRITER_TEAM}|{"local:gemma426b"})
        self.assertEqual(len(llm.calls[3][2]["anonymous_candidates"]),3)
        self.assertTrue(all(set(x)=={"id","title","narration"} for x in llm.calls[3][2]["anonymous_candidates"]))
    def test_no_single_writer_bypass(self):
        llm=FakeLLM(fail=WRITER_TEAM[:2])
        with self.assertRaisesRegex(RuntimeError,"insufficient_candidates"):
            choose_writer_team(llm,{"question":"test"})
        self.assertEqual(len(llm.calls),3)
    def test_editor_can_reject_every_draft(self):
        with self.assertRaisesRegex(RuntimeError,"all_drafts_rejected"):
            choose_writer_team(FakeLLM(verdict="none"),{"question":"test"})
    def test_one_failed_writer_still_needs_two_drafts(self):
        llm=FakeLLM(fail=WRITER_TEAM[:1])
        choose_writer_team(llm,{"question":"test"})
        self.assertEqual(len(llm.calls[-1][2]["anonymous_candidates"]),2)

    def test_compact_reviewers_available_without_writer_reuse(self):
        from local_llm import ranked_order
        with patch.dict("os.environ",{"PURFFLE_WRITER_TEAM":"1"}):
            order=ranked_order([],512,role="creative_reviewer",excluded={local_model_id(t) for t in WRITER_TEAM})
        self.assertIn("gemma4e4b",order)
        self.assertIn("qwen35",order)
        self.assertFalse(set(order)&set(WRITER_TEAM))

    def test_exact_drafts_survive_failed_selector_and_recovery(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            with patch.dict("os.environ",{"SCIENCE_REPORT":str(Path(root)/"science-report.json"),"PURFFLE_TEXT_RECOVERY":"0"}):
                with self.assertRaisesRegex(RuntimeError,"all_drafts_rejected"):
                    choose_writer_team(FakeLLM(verdict="none"),{"question":"test"})
                report=json.loads((Path(root)/"writer-team-drafts.json").read_text())
                self.assertEqual(len(next(iter(report["rounds"].values()))["drafts"]),3)
                with patch.dict("os.environ",{"PURFFLE_TEXT_RECOVERY":"1"}):
                    llm=FakeLLM()
                    choose_writer_team(llm,{"question":"test"})
                    self.assertEqual([x[0] for x in llm.calls],["writer_selection_reviewer"])

    def test_fact_review_has_compact_first_and_time_for_fallback(self):
        from local_llm import team_review_order,team_attempt_seconds
        options=["inkling2mini","gemma327b","qwen35","gemma4e4b","quality"]
        self.assertEqual(team_review_order(options,"fact_reviewer")[:3],["qwen35","gemma4e4b","quality"])
        self.assertEqual(team_review_order(options,"creative_reviewer")[:2],["inkling2mini","qwen35"])
        self.assertNotIn("qwen35",team_review_order(["gemma327b","quality"],"fact_reviewer"))
        self.assertLessEqual(team_attempt_seconds(900,"fact_reviewer",True),660)
        self.assertLessEqual(team_attempt_seconds(400,"fact_reviewer",True),160)
        self.assertEqual(team_attempt_seconds(1050,"writer",False),900)

    def test_wrong_language_detected_before_selector(self):
        from simple_story import draft_language_matches
        german={"narration":["Die Löwen können nicht flüstern und sie rufen mit ihrem Gebrüll die anderen Löwen."]}
        english={"narration":["A lion uses its roar to tell other lions that this is its territory."]}
        self.assertFalse(draft_language_matches(german,"en"))
        self.assertFalse(draft_language_matches(english,"de"))
        self.assertTrue(draft_language_matches(english,"en"))
        self.assertTrue(draft_language_matches(german,"de"))
        class Mixed(FakeLLM):
            def complete_json(self,system,user,schema):
                result=super().complete_json(system,user,schema)
                if current_model_role()["exact_tier"]==WRITER_TEAM[0]:
                    return {"title":"Löwen","narration":german["narration"]*2}
                return result
        llm=Mixed()
        choose_writer_team(llm,{"question":"Why roar?","language":"en"})
        self.assertEqual(len(llm.calls[-1][2]["anonymous_candidates"]),2)


    def test_mixed_language_and_duplicate_never_reach_selector(self):
        class Broken(FakeLLM):
            def complete_json(self,system,user,schema):
                result=super().complete_json(system,user,schema)
                tier=current_model_role()["exact_tier"]
                if tier==WRITER_TEAM[0]:
                    return {"title":"A lion's call","narration":[
                        "Lions use their roar to tell other lions that they are nearby.",
                        "Löwen brüllen, um ihre Präsenz in der Savanne zu verkünden."]}
                if tier==WRITER_TEAM[1]:
                    block="A lion's roar carries far and it signals its territory."
                    return {"title":"A lion's call","narration":[block,block]}
                return result
        llm=Broken()
        with self.assertRaisesRegex(RuntimeError,"insufficient_candidates"):
            choose_writer_team(llm,{"question":"Why do lions roar?","language":"en"})
        self.assertFalse(any(c[0]=="writer_selection_reviewer" for c in llm.calls))

    def test_sentence_mixed_language_and_scientific_name(self):
        from writer_preflight import preflight_issues
        draft={"title":"The lion's call","narration":[
            "Panthera leo uses its roar to signal territory. Die Löwen rufen, weil sie ihr Revier verteidigen."]}
        self.assertTrue(any("sentence:" in issue for issue in preflight_issues(draft,"en")))
        self.assertEqual(preflight_issues({"title":"Panthera leo","narration":[
            "Panthera leo uses its roar to signal territory.","The sound carries across the savanna."]},"en"),[])

    def test_named_operation_is_not_animal_evidence(self):
        from question_grounding import named_domain_collision, reference_relevant
        title="Multidisciplinary Operational Leadership and Proactive Risk Management for Safe Hospital Relocation During Operation Roaring Lion."
        excerpt="During Operation Roaring Lion, Carmel Medical Center relocated inpatient activity to a fortified hospital."
        self.assertTrue(named_domain_collision("Why do lions roar?",title,excerpt))
        self.assertFalse(reference_relevant("Why do lions roar?",title,excerpt))
        self.assertFalse(named_domain_collision("Why do lions roar?","Roar Data: Redefining a Lion's Roar Using Machine Learning.","African lions emit a roaring bout for territorial advertisement."))


    def test_ranked_fallback_uses_no_new_model_calls(self):
        from simple_story import use_writer_pool
        llm=FakeLLM()
        prompt={"question":"Why roar?","language":"en"}
        pool={}
        with use_writer_pool(pool):
            with model_role("writer") as first:
                choose_writer_team(llm,prompt)
            calls=len(llm.calls)
            with model_role("writer") as second:
                choose_writer_team(llm,{**prompt,"previous_draft_feedback":"repair failed"})
            self.assertEqual(len(llm.calls),calls)
            self.assertNotEqual(first["team_selection"]["selected_model"],second["team_selection"]["selected_model"])
            self.assertTrue(second["team_selection"]["fallback"])

    def test_incomplete_ranking_cannot_select_candidate(self):
        from simple_story import ranked_candidates
        with self.assertRaisesRegex(RuntimeError,"incomplete_ranking"):
            ranked_candidates({"winner":"1","ranking":[{"id":"1","score":95,"eligible":True}]},
                              [{"id":"1"},{"id":"2"}])


    def test_citation_mismatch_remapped_without_rewrite_but_reverified(self):
        from editorial_quality import repair_citation_mismatch
        original={"state":"rejected","failure_category":"citation_mismatch"}
        calls=[]
        def remap():
            calls.append("remap")
            return {"state":"passed","claim_anchors":[{"source_id":"right"}]}
        def reverify(anchors):
            calls.append("verify")
            self.assertEqual(anchors[0]["source_id"],"right")
            return {"state":"rejected","failure_category":"unsupported_claim"}
        result=repair_citation_mismatch(original,remap,reverify)
        self.assertEqual(calls,["remap","verify"])
        self.assertEqual(result["state"],"rejected")
        self.assertEqual(result["citation_repair"]["state"],"failed")

    def test_missing_evidence_is_not_a_citation_repair(self):
        from editorial_quality import repair_citation_mismatch
        original={"state":"rejected","failure_category":"missing_evidence"}
        def forbidden(*args):
            self.fail("missing evidence must not be approved via citation remapping")
        self.assertEqual(repair_citation_mismatch(original,forbidden,forbidden),original)
