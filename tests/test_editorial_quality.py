import json
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from editorial_quality import assess,DIMENSIONS
from science_sources import Evidence,_validate_model_scene_checks
from question_grounding import narration_relevant, reference_relevant
from theme_story import draft_theme_story

def story(*lines):
    return SimpleNamespace(scenes=[SimpleNamespace(narration=line) for line in lines])

def good():
    return {"scores":{key:10 for key in DIMENSIONS},"exact_question_answered":True,
            "has_concrete_supported_surprise":True,"no_unsupported_or_misleading_claims":True,"revision":""}

def test_one_weak_dimension_cannot_be_averaged_away():
    result=good()
    result["scores"]["curiosity"]=6
    result["revision"]="Replace the textbook opening with a concrete surprise."
    llm=Mock()
    llm.complete_json.return_value=result
    review=assess(llm,"Why?", "en",story("Test words"),Evidence("Why?",(),"model_screened_reference"))
    assert review["state"]=="revision_required"

def test_exciting_but_wrong_answer_cannot_pass():
    result=good()
    result["exact_question_answered"]=False
    llm=Mock()
    llm.complete_json.return_value=result
    assert assess(llm,"Why?", "en",story("Test words"),Evidence("Why?",(),"model_screened_reference"))["state"]=="revision_required"

def test_bad_json_is_not_an_approval():
    llm=Mock()
    llm.complete_json.return_value={"scores":{"hook":10}}
    assert assess(llm,"Why?", "en",story("Test words"),Evidence("Why?",(),"model_screened_reference"))["state"]=="unavailable"

def test_real_mantis_failure_requires_light_outcome():
    question="How Can a Mantis Shrimp Produce a Flash of Light Underwater?"
    old=["Mantis shrimp strikes are so fast they trigger the collapse of bubbles in the water, which releases a burst of energy.",
         "This extreme process is called cavitation, and it produces stress waves that could easily shatter their own limbs.",
         "To survive these forces, the shrimp has a built-in shield in its exoskeleton that filters out damaging energy waves.",
         "This armor lets the shrimp strike again and again, utilizing a spring-loaded mechanism that creates these powerful underwater impacts."]
    assert not narration_relevant(question,old)
    assert not reference_relevant(question,"Mantis shrimp armor","Mantis shrimp use armor to withstand cavitation bubbles.")
    assert narration_relevant(question,["A mantis shrimp strike creates vapor bubbles. Their collapse can produce light."])

def test_actual_ant_universal_claim_not_supported_by_partial_quote():
    quote="The fungus grows from the ant's head and releases spores."
    evidence=Evidence("ants",({"id":"s","excerpt":quote},),"model_screened_reference")
    checks=[dict(scene=1,source_id="s",quote=quote,supported=True,reason="Source supports spore release.")]
    assert not _validate_model_scene_checks(checks,story("Spores infect every ant that walks below.").scenes,evidence)[0]["supported"]

@pytest.mark.parametrize("unavailable",[False,True])
def test_quality_repair_or_stop_before_footage(monkeypatch,tmp_path,unavailable):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science-report.json"))
    draft=story("The animal has an unusual mechanism.","This fact provides a complete explanation.")
    calls=[]
    from science_sources import review_feedback
    feedbacks=[]
    def draft_once(*a,**kw):
        calls.append("draft")
        feedbacks.append(review_feedback())
        return draft,None,None
    studio=SimpleNamespace(llm=Mock(),draft=draft_once)
    evidence=Evidence("test",(),"model_screened_reference")
    palette=SimpleNamespace(items=[SimpleNamespace(duration=20)]*2)
    fail={"state":"unavailable"} if unavailable else {"state":"revision_required","scores":{"hook":6},"revision":"Improve the hook"}
    ok={"state":"passed"}
    with patch("editorial_quality.assess",side_effect=[fail,ok]),patch("science_sources.screen_narration"),patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"),patch("media_first.prepare_verified_palette",return_value=palette) as search:
        if unavailable:
            with pytest.raises(RuntimeError,match="editorial_quality_unavailable"):
                draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence)
            search.assert_not_called()
            assert calls==["draft"]
        else:
            draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence)
            search.assert_called_once()
            assert calls==["draft","draft"]
            assert "Improve the hook" in feedbacks[1] and "The animal has an unusual mechanism." in feedbacks[1]
            report=json.loads((tmp_path/"editorial-quality-report.json").read_text())
            assert report["state"]=="passed" and report["selected_attempt"]==2


@pytest.mark.parametrize("dimension", DIMENSIONS)
def test_nine_out_of_ten_never_passes(dimension):
    result = good()
    result["scores"][dimension] = 9
    result["revision"] = "Improve " + dimension
    llm = Mock()
    llm.complete_json.return_value = result
    review = assess(llm, "Why?", "en", story("Test words"),
                    Evidence("Why?", (), "model_screened_reference"))
    assert review["state"] == "revision_required"
    assert review["minimum_each"] == 10
    assert review["scores"][dimension] == 9

def test_every_dimension_ten_and_all_flags_required():
    llm = Mock()
    llm.complete_json.return_value = good()
    review = assess(llm, "Why?", "en", story("Test words"),
                    Evidence("Why?", (), "model_screened_reference"))
    assert review["state"] == "passed"
    assert review["minimum_each"] == 10
    assert all(score == 10 for score in review["scores"].values())

def test_five_nine_point_drafts_never_start_footage(monkeypatch, tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT", str(tmp_path / "science-report.json"))
    draft = story("The animal has an unusual mechanism.", "This fact provides a complete explanation.")
    studio = SimpleNamespace(llm=Mock(), draft=Mock(return_value=(draft, None, None)))
    evidence = Evidence("test", (), "model_screened_reference")
    result = good()
    result["scores"]["curiosity"] = 9
    result["revision"] = "Strengthen the curiosity gap without hype."
    studio.llm.complete_json.return_value = result
    with patch("science_sources.screen_narration"), patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script") as save, patch("media_first.prepare_verified_palette") as search:
        with pytest.raises(RuntimeError, match="curiosity=9/10"):
            draft_theme_story(studio, SimpleNamespace(language="en"), "test", evidence)
        assert studio.draft.call_count == 5
        search.assert_not_called()
        save.assert_not_called()
    report = json.loads((tmp_path / "editorial-quality-report.json").read_text())
    assert report["state"] == "revision_required"
    assert report["selected_attempt"] is None
    assert len(report["attempts"]) == 5


def test_worse_revision_returns_to_best_science_screened_draft(monkeypatch, tmp_path):
    from science_sources import review_feedback
    monkeypatch.setenv("SCIENCE_REPORT", str(tmp_path / "science-report.json"))
    original = story("Strong original opening about an unexpected natural event.", "The complete supported explanation reveals its surprising cause.")
    worse = story("Worse generic opening about an ordinary natural event.", "The complete supported explanation reveals its surprising cause.")
    improved = story("Improved opening reveals an unexpected and interesting natural event.", "The complete supported explanation reveals its surprising cause.")
    feedbacks = []
    def draft(*a, **k):
        feedbacks.append(review_feedback())
        return (original if len(feedbacks) == 1 else improved), None, None
    def edit(llm, topic, language, evidence, candidate, feedback):
        assert candidate[0] is original
        assert "Strong original opening" in feedback
        return worse, None, "targeted_editorial_revision"
    studio = SimpleNamespace(llm=Mock(), draft=draft)
    best_score = {**good(), "state":"revision_required", "scores":{k:9 for k in DIMENSIONS}, "revision":"Polish the opening."}
    worse_score = {**good(), "state":"revision_required", "scores":{k:7 for k in DIMENSIONS}, "revision":"Rewrite the story."}
    passed = {**good(), "state":"passed"}
    evidence = Evidence("test", (), "model_screened_reference")
    palette = SimpleNamespace(items=[SimpleNamespace(duration=30)]*2)
    with patch("editorial_quality.assess",side_effect=[best_score,worse_score,passed]), patch("editorial_quality.revise_scenes",side_effect=edit) as revise, patch("science_sources.screen_narration"), patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script"), patch("media_first.prepare_verified_palette",return_value=palette):
        result = draft_theme_story(studio, SimpleNamespace(language="en"), "test", evidence)
    revise.assert_called_once()
    assert len(feedbacks) == 2
    assert "Strong original opening" in feedbacks[1]
    assert "Worse generic opening" not in feedbacks[1]
    assert result[1] is improved
    report = json.loads((tmp_path / "editorial-quality-report.json").read_text())
    assert report["selected_attempt"] == 3


def test_targeted_revision_preserves_other_scenes_and_visual_plan():
    from editorial_quality import revise_scenes
    original = story("Original weak opening.", "Strong factual explanation.", "Strong final payoff.")
    original.scenes[0].visual_search_query = "real moon footage"
    llm = Mock()
    llm.complete_json.return_value = {"edits":[{"scene":1,"narration":"A specific surprising opening."}]}
    updated, pick, writer = revise_scenes(llm, "test", "en", Evidence("test", (), "model_screened_reference"), (original, "pick", "writer"), "Improve the opening.")
    assert original.scenes[0].narration == "Original weak opening."
    assert updated.scenes[0].narration == "A specific surprising opening."
    assert updated.scenes[0].visual_search_query == "real moon footage"
    assert [x.narration for x in updated.scenes[1:]] == [x.narration for x in original.scenes[1:]]
    assert pick == "pick" and writer == "targeted_editorial_revision"

@pytest.mark.parametrize("edits", [
    [],
    [{"scene":0,"narration":"wrong index"}],
    [{"scene":1,"narration":"new opening"},{"scene":1,"narration":"duplicate"}],
    [{"scene":1,"narration":"Original weak opening."}],
])
def test_targeted_revision_rejects_bad_edits(edits):
    from editorial_quality import revise_scenes
    llm = Mock()
    llm.complete_json.return_value = {"edits":edits}
    original = story("Original weak opening.", "Strong factual explanation.")
    with pytest.raises(ValueError):
        revise_scenes(llm, "test", "en", Evidence("test", (), "model_screened_reference"), (original,None,None), "Improve.")
    assert original.scenes[0].narration == "Original weak opening."


def test_audience_first_accepts_strong_nine_without_inflating_scores():
    llm = Mock()
    result = good()
    result["scores"] = {k:9 for k in DIMENSIONS}
    llm.complete_json.return_value = result
    review = assess(llm,"Why?","en",story("A strong answer."),Evidence("Why?",(),"model_screened_reference"),audience_first=True)
    assert review["state"] == "passed" and review["minimum_each"] == 8
    assert review["target_score"] == 10 and all(v == 9 for v in review["scores"].values())

@pytest.mark.parametrize("flag", ["exact_question_answered","has_concrete_supported_surprise","no_unsupported_or_misleading_claims"])
def test_audience_first_never_accepts_material_false_flag(flag):
    llm=Mock()
    result=good()
    result[flag]=False
    llm.complete_json.return_value=result
    assert assess(llm,"Why?","en",story("A strong answer."),Evidence("Why?",(),"model_screened_reference"),audience_first=True)["state"]=="revision_required"

def test_audience_first_requires_engaging_hook_and_curiosity():
    llm=Mock()
    result=good()
    result["scores"]["curiosity"]=7
    llm.complete_json.return_value=result
    assert assess(llm,"Why?","en",story("A weak answer."),Evidence("Why?",(),"model_screened_reference"),audience_first=True)["state"]=="revision_required"

def test_audience_first_combines_review_and_keeps_source_report(monkeypatch,tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    draft=story("A surprising natural event has a clear explanation.","The evidence explains why the event really happens.")
    studio=SimpleNamespace(llm=Mock(),draft=Mock(return_value=(draft,None,None)))
    evidence=Evidence("test",({"id":"s","url":"https://example.test","title":"Source","excerpt":"A source passage supports the main explanation.","tier":"research_abstract"},),"model_screened_reference")
    result=good()
    result["scores"]={k:9 for k in DIMENSIONS}
    studio.llm.complete_json.return_value=result
    with patch("science_sources.screen_narration") as legacy,patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"),patch("media_first.prepare_verified_palette") as search:
        out=draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence,script_only=True,audience_first=True)
    assert out[1] is draft
    studio.llm.complete_json.assert_called_once()
    legacy.assert_not_called()
    search.assert_not_called()
    assert json.loads((tmp_path/"science.json").read_text())["state"]=="audience_editorial_review"


def test_audience_central_claim_must_have_actual_passage(monkeypatch):
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    quote="Passive support can maintain the one-legged posture without active muscular force."
    source={"id":"s1","excerpt":quote}
    evidence=Evidence("Why? ",(source,),"model_screened_reference")
    draft=story("Flamingos can use passive support to stand on one leg.")
    result=good()
    result["anchors"]=[{"scene":1,"claim":"use passive support to stand on one leg","source_id":"s1","quote":quote,"role":"mechanism"}]
    llm=Mock()
    llm.complete_json.return_value=result
    review=assess(llm,"Why?","en",draft,evidence,audience_first=True)
    assert review["state"]=="passed" and review["claim_anchors"][0]["quote"]==quote
    result["anchors"][0]["quote"]="The animal uses no energy at all while standing."
    review=assess(llm,"Why?","en",draft,evidence,audience_first=True)
    assert review["state"]=="revision_required"
    assert not review["no_unsupported_or_misleading_claims"]


def test_125_real_but_irrelevant_quote_cannot_support_mechanism():
    from editorial_quality import validate_claim_anchors
    line="Hummingbirds can adjust their wings to fly backwards."
    quote="It uses its bill to drink nectar from flowers with long corollas."
    anchors=[{"scene":1,"claim":line,"quote":quote,"source_id":"s","role":"mechanism"}]
    assert not validate_claim_anchors(anchors,[line],[{"id":"s","excerpt":quote}],topic="Why do hummingbirds fly backwards?")


def test_independent_claim_review_cannot_skip_final_narration_block():
    from editorial_quality import audit_claim_support
    draft=story("A horse can doze standing using a stay apparatus.", "It needs two hours of REM sleep every few days.")
    evidence=Evidence("Why do horses sleep standing up?",({"id":"s","excerpt":"Horses can doze standing using a stay apparatus."},),"model_screened_reference")
    llm=Mock()
    result={"exact_answer_supported":True,"all_material_claims_supported":True,"reason":"The stay apparatus is supported.",
        "scene_checks":[{"scene":1,"material_claims_supported":True,"reason":"Source names the stay apparatus."}]}
    llm.complete_json.return_value=result
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[{"claim":"stay apparatus"}])["state"]=="unavailable"
    result["scene_checks"].append({"scene":2,"material_claims_supported":False,"reason":"No REM duration or frequency in source."})
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[{"claim":"stay apparatus"}])["state"]=="rejected"


def test_missing_editor_quote_repaired_by_fact_review_without_rewriting(monkeypatch):
    from editorial_quality import audit_claim_support
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    line="A bird can fly using thrust from its wings."
    quote="Thrust generated by wing movement enables flight."
    evidence=Evidence("How do birds fly?",({"id":"s","excerpt":quote},),"model_screened_reference")
    draft=story(line)
    edit=good()
    edit["anchors"]=[{"scene":1,"passage_id":"p999","role":"mechanism"}]
    llm=Mock()
    llm.complete_json.return_value=edit
    review=assess(llm,evidence.topic,"en",draft,evidence,audience_first=True)
    assert review["state"]=="passed" and review["anchor_state"]=="needs_fact_review_repair"
    audit={"exact_answer_supported":True,"all_material_claims_supported":True,"reason":"Supported",
        "scene_checks":[{"scene":1,"material_claims_supported":True,"reason":"The excerpt identifies the mechanism."}],
        "anchors":[{"scene":1,"passage_id":"p1","role":"mechanism"}]}
    llm.complete_json.return_value=audit
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[])["state"]=="passed"
    audit["anchors"][0]["passage_id"]="p999"
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[])["state"]=="unavailable"
    audit["all_material_claims_supported"]=False
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[])["state"]=="rejected"


def test_incomplete_fact_quote_retry_uses_existing_literal_passage_ids():
    from editorial_quality import audit_claim_support
    line="A bird can fly using thrust from its wings."
    quote="Thrust generated by wing movement enables flight."
    evidence=Evidence("How do birds fly?",({"id":"s","excerpt":quote},),"model_screened_reference")
    draft=story(line)
    llm=Mock()
    llm.complete_json.return_value={"exact_answer_supported":True,"all_material_claims_supported":True,
        "reason":"Supported","scene_checks":[{"scene":1,"material_claims_supported":True,"reason":"The excerpt identifies the mechanism."}],
        "anchors":[{"scene":1,"claim":line,"passage_id":"p1","role":"mechanism"}]}
    review=audit_claim_support(llm,evidence.topic,draft,evidence,[],retry_reason="No literal quotation")
    assert review["state"]=="passed" and review["claim_anchors"][0]["quote"]==quote
    llm.complete_json.return_value["anchors"][0]["passage_id"]="p999"
    assert audit_claim_support(llm,evidence.topic,draft,evidence,[],retry_reason="No literal quotation")["state"]=="unavailable"


def test_blanket_outcome_claim_cannot_expand_specific_study_even_with_yes_verdict():
    from editorial_quality import audit_claim_support
    line="The supplement has zero influence on human health."
    quote="The trial found no effect on resting pulse during the observation period."
    evidence=Evidence("What is the effect of this supplement?",({"id":"s","excerpt":quote},),"model_screened_reference")
    draft=story(line)
    anchors=[{"scene":1,"claim":line,"source_id":"s","quote":quote,"role":"mechanism"}]
    llm=Mock()
    llm.complete_json.return_value={"exact_answer_supported":True,"all_material_claims_supported":True,"reason":"Supported",
        "scene_checks":[{"scene":1,"material_claims_supported":True,"reason":"Trial measured pulse."}]}
    verdict=audit_claim_support(llm,evidence.topic,draft,evidence,anchors)
    assert verdict["state"]=="rejected"
    assert verdict["all_material_claims_supported"] is False


def test_production_editor_combines_complete_material_check_in_one_call(monkeypatch):
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    quote="Passive support can maintain the one-legged posture without active muscular force."
    line="Flamingos can use passive support to stand on one leg."
    evidence=Evidence("Why do flamingos stand on one leg?",({"id":"s","excerpt":quote},),"model_screened_reference")
    draft=story(line,"That is the surprising part.")
    result=good()
    result["anchors"]=[{"scene":1,"passage_id":"p1","role":"mechanism"}]
    result["scene_checks"]=[{"scene":1,"material_claims_supported":True,"reason":"Supported posture mechanism"},
                            {"scene":2,"material_claims_supported":True,"reason":"Rhetorical closing"}]
    llm=Mock()
    llm.complete_json.return_value=result
    review=assess(llm,evidence.topic,"en",draft,evidence,audience_first=True)
    assert review["state"]=="passed"
    assert review["combined_claim_review"]["mode"]=="combined_editorial_and_material_fact_review"
    llm.complete_json.assert_called_once()
    assert "scene_checks" in llm.complete_json.call_args.args[2]["required"]
    assert review["claim_anchors"][0]["quote"]==quote
    assert review["claim_anchors"][0]["claim"]==line
    assert "claim" not in llm.complete_json.call_args.args[2]["properties"]["anchors"]["items"]["properties"]
    assert llm.complete_json.call_args.args[2]["properties"]["anchors"]["items"]["properties"]["passage_id"]["enum"]==["p1"]
    result["scene_checks"][1]["material_claims_supported"]=False
    review=assess(llm,evidence.topic,"en",draft,evidence,audience_first=True)
    assert review["state"]=="revision_required"
    assert "combined_claim_review" not in review
    result["no_unsupported_or_misleading_claims"]=True
    result["scene_checks"]=result["scene_checks"][:1]
    review=assess(llm,evidence.topic,"en",draft,evidence,audience_first=True)
    assert "combined_claim_review" not in review
    result["no_unsupported_or_misleading_claims"]=True
    result["scene_checks"][0]["material_claims_supported"]=False
    review=assess(llm,evidence.topic,"en",draft,evidence,audience_first=True)
    assert review["state"]=="revision_required"
    assert review["no_unsupported_or_misleading_claims"] is False
    assert "combined_claim_review" not in review


def test_factual_repair_keeps_other_narration_exactly_unchanged():
    from editorial_quality import revise_scenes
    original=story("A strong original opening.", "It is all about coordination.")
    llm=Mock()
    llm.complete_json.return_value={"edits":[{"scene":2,"narration":"Much of it is about coordination."}]}
    revised,_,_=revise_scenes(llm,"test","en",Evidence("test",(),"model_screened_reference"),(original,None,None),"Fix exclusive claim only.",target_scenes=[2])
    assert revised.scenes[0].narration==original.scenes[0].narration
    assert revised.scenes[1].narration=="Much of it is about coordination."
    llm.complete_json.return_value={"edits":[{"scene":1,"narration":"An unwanted rewrite."}]}
    with pytest.raises(ValueError):
        revise_scenes(llm,"test","en",Evidence("test",(),"model_screened_reference"),(original,None,None),"Fix exclusive claim only.",target_scenes=[2])


def test_optional_unsupported_measurement_sentence_removed_without_rewriting():
    from science_fact_guard import validate_unsourced_quantities
    draft=story("Ein Geysir schießt 27 Meter hoch. Heißes Wasser steht unter Druck.", "Dampf treibt das Wasser nach oben.")
    evidence=Evidence("Wie entstehen Geysire?",({"id":"s","url":"https://example.test/geyser","excerpt":"Hot water under pressure erupts as steam expands."},),"model_screened_reference")
    validate_unsourced_quantities(draft,evidence.topic,evidence=evidence,repair_optional_sentences=True)
    assert draft.scenes[0].narration=="Heißes Wasser steht unter Druck."
    assert draft.scenes[1].narration=="Dampf treibt das Wasser nach oben."


def test_factual_combined_review_treats_style_number_as_advisory(monkeypatch):
    from unittest.mock import patch
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    line="A ship floats by displacing water."
    quote="A floating object displaces water equal to its own weight."
    evidence=Evidence("Why do ships float?",({"id":"s1","title":"Buoyancy","url":"https://example.org","excerpt":quote},),"test")
    result=good()
    result["scores"]["hook"]=7
    result["anchors"]=[{"scene":1,"passage_id":"p1","role":"mechanism"}]
    result["scene_checks"]=[{"scene":1,"material_claims_supported":True,"reason":"Supported by source."}]
    llm=Mock()
    llm.complete_json.return_value=result
    with patch("science_sources.literal_source_passages",return_value={"p1":("s1",quote)}):
        review=assess(llm,evidence.topic,"en",story(line),evidence,audience_first=True)
    assert review["state"]=="passed" and review["style_advisory"]==["hook"]
    assert review["combined_claim_review"]["state"]=="passed"


def test_source_verified_answer_without_surprise_retains_real_editorial_warning(monkeypatch):
    from unittest.mock import patch
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    quote="A floating object displaces water equal to its own weight."
    evidence=Evidence("Why do ships float?",({"id":"s1","title":"Buoyancy","url":"https://example.org","excerpt":quote},),"test")
    result=good()
    result["has_concrete_supported_surprise"]=False
    result["scores"]["hook"]=7
    result["anchors"]=[{"scene":1,"passage_id":"p1","role":"mechanism"}]
    result["scene_checks"]=[{"scene":1,"material_claims_supported":True,"reason":"Supported by source."}]
    llm=Mock()
    llm.complete_json.return_value=result
    with patch("science_sources.literal_source_passages",return_value={"p1":("s1",quote)}):
        review=assess(llm,evidence.topic,"en",story("A ship floats by displacing water."),evidence,audience_first=True)
        assert review["state"]=="passed" and not review["editorial_target_met"]
        assert not review["has_concrete_supported_surprise"]
        assert {"hook","curiosity","surprising_true_fact"}<=set(review["style_advisory"])
        result["scene_checks"][0]["material_claims_supported"]=False
        assert assess(llm,evidence.topic,"en",story("A ship floats by displacing water."),evidence,audience_first=True)["state"]=="revision_required"


def test_weak_style_with_missing_anchor_needs_same_draft_fact_review(monkeypatch):
    from unittest.mock import patch
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    quote="A floating object displaces water equal to its own weight."
    evidence=Evidence("Why do ships float?",({"id":"s1","title":"Buoyancy","url":"https://example.org","excerpt":quote},),"test")
    result=good()
    result["scores"]["hook"]=6
    result["anchors"]=[]
    result["scene_checks"]=[{"scene":1,"material_claims_supported":True,"reason":"Supported."}]
    llm=Mock()
    llm.complete_json.return_value=result
    with patch("science_sources.literal_source_passages",return_value={"p1":("s1",quote)}):
        review=assess(llm,evidence.topic,"en",story("A ship floats by displacing water."),evidence,audience_first=True)
        assert review["state"]=="revision_required" and review["fact_review_pending"]
        result["scene_checks"][0]["material_claims_supported"]=False
        review=assess(llm,evidence.topic,"en",story("A ship floats by displacing water."),evidence,audience_first=True)
        assert review["state"]=="revision_required" and not review.get("fact_review_pending")


def test_audience_rescue_prioritizes_weakest_viewer_dimension():
    from editorial_quality import audience_rank,severe_style_weakness
    base={"scores":dict(hook=5,curiosity=5,natural_spoken_language=7,coherent_story=5,memorable_payoff=5,complete_exact_answer=7)}
    better={"scores":dict(hook=8,curiosity=8,natural_spoken_language=9,coherent_story=8,memorable_payoff=8,complete_exact_answer=7)}
    assert severe_style_weakness(base)
    assert not severe_style_weakness(better)
    assert audience_rank(better)>audience_rank(base)


def test_audience_structure_catches_heading_final_and_generic_opening():
    from editorial_quality import audience_structure_feedback
    issues=audience_structure_feedback(["Dip a peacock feather in water and its shimmer disappears.","Why a feather's color can vanish and reappear just by submersion."])
    assert "memorable_payoff" in issues
    assert "hook" in audience_structure_feedback(["Did you know that a ball can curve?","Air pushes the spinning ball sideways."])
    assert not audience_structure_feedback(["A spinning ball can turn in midair.","The spin pushes the air one way, and the ball curves the other."])


def test_single_block_is_not_its_own_repeated_final():
    from editorial_quality import audience_structure_feedback
    assert not audience_structure_feedback(["A ship floats by displacing water."])

def test_priority_improvement_cannot_hide_a_lower_final():
    from editorial_quality import priority_regressions,audience_rank
    original={"scores":dict(hook=7,curiosity=8,natural_spoken_language=7,memorable_payoff=8)}
    revision={"scores":dict(hook=9,curiosity=9,natural_spoken_language=9,memorable_payoff=7)}
    assert audience_rank(revision)>audience_rank(original)
    assert priority_regressions(original,revision)==["memorable_payoff"]
    assert not priority_regressions(original,{"scores":dict(hook=8,curiosity=8,natural_spoken_language=8,memorable_payoff=8)})

def test_actual_output_quality_baseline_does_not_accept_model_ratings():
    import json
    from pathlib import Path
    from copy import deepcopy
    from quality_baseline import compare_actual_review
    baseline=json.loads((Path(__file__).resolve().parents[1]/"data"/"quality-baseline.json").read_text())
    candidate={**baseline["reference"],"review":deepcopy(baseline["review"])}
    assert compare_actual_review(baseline,candidate)["state"]=="held"
    candidate["review"]["scores"]["hook"]=9
    candidate["review"]["scores"]["memorable_payoff"]=6
    assert compare_actual_review(baseline,candidate)["state"]=="regressed"
    candidate["review"]["scores"]["memorable_payoff"]=8
    assert compare_actual_review(baseline,candidate)["state"]=="improved"
    candidate["review"]["kind"]="model_self_rating"
    assert compare_actual_review(baseline,candidate)["state"]=="pending_comparable_actual_review"
    candidate["mp4_validated"]=False
    assert compare_actual_review(baseline,candidate)["state"]=="technical_failure"

def test_side_stitch_uncertain_cause_cannot_be_approved_as_established(monkeypatch):
    from unittest.mock import patch
    monkeypatch.setenv("PURFFLE_EVIDENCE_ANCHORS","1")
    monkeypatch.setenv("PURFFLE_ANSWER_FIRST_RESEARCH","1")
    topic="Why do you get a side stitch when running?"
    quote="Exercise-related transient abdominal pain is common during running. The cause is unclear."
    evidence=Evidence(topic,({"id":"s1","title":"Exercise-related transient abdominal pain","url":"https://example.test","excerpt":quote},),"test")
    result=good()
    result["anchors"]=[{"scene":1,"passage_id":"p1","role":"mechanism"}]
    result["scene_checks"]=[{"scene":1,"material_claims_supported":True,"reason":"Supported"}]
    llm=Mock()
    llm.complete_json.return_value=result
    with patch("science_sources.literal_source_passages",return_value={"p1":("s1",quote)}):
        review=assess(llm,topic,"en",story("Running causes your organs to pull on the lining."),evidence,audience_first=True)
    assert review["state"]=="revision_required"
    assert not review["no_unsupported_or_misleading_claims"]


@pytest.mark.parametrize("opening",["You won't believe what comes next.","Das wird dich schockieren."])
def test_empty_hype_cannot_be_a_strong_hook(opening):
    from editorial_quality import audience_structure_feedback
    issues=audience_structure_feedback([opening,"The actual explanation is supported by evidence."])
    assert "hook" in issues and "curiosity" in issues

@pytest.mark.parametrize("dimension",["hook","curiosity","natural_spoken_language","memorable_payoff","coherent_story"])
def test_audience_floor_rejects_weak_style_even_with_factual_approval(dimension):
    from editorial_quality import enforce_audience_floor
    result={**good(),"state":"passed","combined_claim_review":{"state":"passed"}}
    result["scores"][dimension]=7
    assert enforce_audience_floor(result)["state"]=="revision_required"
    assert dimension in result["audience_floor_failed"]
    assert result["no_unsupported_or_misleading_claims"] is True

def test_audience_floor_preserves_strong_or_already_rejected_stories():
    from editorial_quality import enforce_audience_floor
    assert enforce_audience_floor({**good(),"state":"passed"})["state"]=="passed"
    assert enforce_audience_floor({"state":"science_review_unavailable"})["state"]=="science_review_unavailable"
    result={**good(),"state":"passed","has_concrete_supported_surprise":False}
    assert enforce_audience_floor(result)["state"]=="revision_required"
