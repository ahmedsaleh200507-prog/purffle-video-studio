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
