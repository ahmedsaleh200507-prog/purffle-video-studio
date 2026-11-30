from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from theme_story import theme_candidates, draft_theme_story, use_theme, active, enabled
from science_sources import _validate_model_scene_checks, Evidence

def test_theme_default_and_context(monkeypatch):
    monkeypatch.delenv("PURFFLE_THEME_SCRIPT_FIRST", raising=False)
    assert enabled() and not active()
    with use_theme():
        assert active()
    assert not active()

def test_theme_query_does_not_require_invisible_mechanism():
    scene = SimpleNamespace(object="heart", visual_search_query="octopus microscopic hearts")
    common=[dict(main_character="",object="octopus",action="swimming",location="",time="",visual_search_query="octopus underwater")]
    result=theme_candidates("Why do octopuses have three hearts?",scene,common,0)
    assert result[0]["visual_search_query"]=="octopus underwater"
    assert result[0]["action"]=="ambient"

def test_contradictory_positive_science_verdict_rejected():
    quote="The animal has three hearts and circulates blood."
    e=Evidence("octopus",({"id":"s1","excerpt":quote},),"model_screened_reference")
    checks=[dict(scene=1,source_id="s1",quote=quote,supported=True,reason="The swimming claim is not supported by the source.")]
    assert not _validate_model_scene_checks(checks,[SimpleNamespace(narration="Octopuses have three hearts.")],e)[0]["supported"]

def test_draft_and_science_precede_footage(monkeypatch,tmp_path):
    calls=[]
    scenes=[SimpleNamespace(narration="A surprising fact explains this unusual animal."),SimpleNamespace(narration="The complete answer is a simple biological mechanism.")]
    story=SimpleNamespace(scenes=scenes)
    studio=SimpleNamespace(llm=Mock(),draft=lambda *a,**k:(calls.append("draft") or (story,None,None)))
    evidence=Evidence("octopus",(),"model_screened_reference")
    palette=SimpleNamespace(items=[SimpleNamespace(duration=20),SimpleNamespace(duration=20)])
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    def footage(*a,**kw):
        calls.append("footage")
        assert kw["storyboard"] is story and kw["theme_storyboard"] is True
        return palette
    with patch("editorial_quality.assess",return_value={"state":"passed"}), patch("science_sources.screen_narration",side_effect=lambda *a,**kw:calls.append("science")), patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script"), patch("media_first.prepare_verified_palette",side_effect=footage):
        result=draft_theme_story(studio,SimpleNamespace(language="en"),"octopus",evidence)
    assert calls==["draft","science","footage"]
    assert result[1] is story

def test_octopus_and_geyser_explicit_conflicts():
    from hybrid_subject_guard import profile_for, caption_state
    assert caption_state(profile_for("Why do octopuses have three hearts?"),"a cuttlefish")=="contradicted"
    assert caption_state(profile_for("Wie entstehen Geysire?"),"rain on a window")=="contradicted"


def test_script_only_uses_same_quality_gates_but_never_searches_or_renders(monkeypatch,tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    screenplay=SimpleNamespace(scenes=[SimpleNamespace(narration="An unusual natural event has a surprising explanation."),
                                       SimpleNamespace(narration="The complete explanation connects the facts to the question.")])
    studio=SimpleNamespace(llm=Mock(),draft=Mock(return_value=(screenplay,None,None)))
    evidence=Evidence("test",(),"model_screened_reference")
    with patch("editorial_quality.assess",return_value={"state":"passed"}) as editor, patch("science_sources.screen_narration") as science, patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script") as save, patch("media_first.prepare_verified_palette") as search:
        result=draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence,script_only=True)
    assert result[0] is None and result[1] is screenplay
    science.assert_called_once()
    editor.assert_called_once()
    save.assert_called_once()
    search.assert_not_called()


def test_simple_production_writer_does_not_call_legacy_draft(monkeypatch,tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    screenplay=SimpleNamespace(scenes=[SimpleNamespace(narration="A natural event has a surprising explanation."),
                                       SimpleNamespace(narration="The complete answer explains the mechanism in plain words.")])
    studio=SimpleNamespace(llm=Mock(),draft=Mock(side_effect=AssertionError("legacy draft must never be called")))
    evidence=Evidence("test",(),"model_screened_reference")
    direct=Mock(return_value=(screenplay,None,"simple_source_story"))
    with patch("editorial_quality.assess",return_value={"state":"passed"}),patch("science_sources.screen_narration") as science,patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"):
        result=draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence,script_only=True,draft_writer=direct)
    direct.assert_called_once_with(studio,"test","en",evidence,"")
    science.assert_called_once()
    studio.draft.assert_not_called()
    assert result[1] is screenplay

def test_simple_writer_one_call_uses_source_and_preserves_narration():
    import json
    from simple_story import story_payload
    topic="Why does the Moon turn blood red during an eclipse?"
    evidence=Evidence(topic,({"id":"nasa","url":"https://example.test/source","excerpt":"During a lunar eclipse, sunlight passing through the atmosphere can make the Moon look red."},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"title":"A red Moon","scenes":[
        {"narration":"The Moon can glow red during an eclipse.","object":"unrelated bird","query":"bird on tree"},
        {"narration":"Sunlight passing through the atmosphere can make it look red.","object":"moon","query":"moon"}]}
    payload=story_payload(llm,topic,"en",evidence)
    llm.complete_json.assert_called_once()
    system,prompt,schema=llm.complete_json.call_args.args
    data=json.loads(prompt)
    assert data["question"]==topic and data["references"][0]["excerpt"]==evidence.sources[0]["excerpt"]
    assert "SEO" not in system and "image_prompt" not in schema["properties"]
    assert [row["narration"] for row in payload["scenes"]]==[row["narration"] for row in llm.complete_json.return_value["scenes"]]
    assert all(row["object"]=="moon" for row in payload["scenes"])

def test_simple_writer_fails_without_source_before_call():
    from simple_story import story_payload
    llm=Mock()
    with pytest.raises(RuntimeError,match="science_sources_unavailable"):
        story_payload(llm,"test","en",Evidence("test",(),"model_screened_reference"))
    llm.complete_json.assert_not_called()


def test_121_sources_and_visuals_keep_exact_phenomenon():
    from question_grounding import reference_relevant
    from topic_footage import deterministic_stock_shots
    from hybrid_subject_guard import profile_for, PROFILES, caption_state
    from theme_story import theme_candidates
    cat = "Why Do Cats' Eyes Glow in the Dark?"
    flamingo = "Why Do Flamingos Stand on One Leg?"
    assert not reference_relevant(cat,"Cat's eye (road)","A cat's eye is a reflective road safety device.")
    assert not reference_relevant(cat,"Black-footed cat","The black-footed cat hunts at night.")
    assert reference_relevant(cat,"The morphology of the cat tapetum lucidum","The tapetum lucidum reflects light back through the retina for night vision in cats.")
    assert reference_relevant(flamingo,"Flamingo balance","Flamingos stand on one leg using passive joint support.")
    assert not reference_relevant(flamingo,"Flamingo range","Flamingos inhabit lakes and wetlands.")
    for topic,subject in [(cat,"cat"),(flamingo,"flamingo")]:
        seeds=deterministic_stock_shots(topic)
        assert seeds and all(s["object"]==subject for s in seeds)
        scene=SimpleNamespace(object="bird",visual_search_query="bird heat loss diagram")
        common=[{"object":"bird","visual_search_query":"bird standing","action":"ambient"}]
        alternatives=theme_candidates(topic,scene,common,0)
        assert alternatives and all(s["object"]==subject for s in alternatives)
    assert profile_for(cat,opening=True) is PROFILES["cat_eyeshine"]
    assert profile_for(flamingo,opening=True) is PROFILES["flamingo_one_leg"]
    assert caption_state(profile_for(cat,opening=True),"a sleeping cat with closed eyes")=="contradicted"
