import json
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


def test_montage_duration_is_independent_of_narration_count():
    from theme_montage import allocate_durations, ThemePalette
    caps=[4.5,8,10,9]
    result=allocate_durations(26,caps)
    assert len(result)==4 and sum(result)==pytest.approx(26)
    assert all(0 < length <= cap for length,cap in zip(result,caps))
    assert result[0]==4.5
    with pytest.raises(RuntimeError,match="insufficient_verified_seconds"):
        allocate_durations(40,caps)
    palette=ThemePalette("test",[],[SimpleNamespace(duration=c) for c in caps],set(),[],caps,26)
    from media_first import validate_narration_timing
    validate_narration_timing(palette,SimpleNamespace(scenes=[SimpleNamespace(narration="A different number of speech blocks.")]*3))

def test_montage_uses_whole_topic_and_recovers_after_failed_opening(monkeypatch,tmp_path):
    from theme_montage import prepare_theme_pool, opening_fallback
    from types import SimpleNamespace
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    topic="Why Do Flamingos Stand on One Leg?"
    script=SimpleNamespace(scenes=[SimpleNamespace(narration="A long approved narration about the surprising balance of flamingos in water.")]*3)
    original=[s.narration for s in script.scenes]
    calls=[]
    class Visuals:
        def __init__(self):
            self.report={"scenes":[]}
            self.credits=set()
        def _save(self): pass
        def for_scene(self,idx,query,payload,topic,need,dest):
            calls.append((idx,query,opening_fallback()))
            if len(calls)==1:
                self.report["scenes"].append({"index":idx+1,"status":"failed"})
                raise RuntimeError("No suitable verified REAL VIDEO")
            self.report["scenes"].append({"index":idx+1,"status":"selected","plan":json.loads(payload)})
            return SimpleNamespace(duration=need+.5,source="test",id=str(len(calls)))
    v=Visuals()
    with patch("media_first._grounded_candidates",return_value=[]),patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        result=prepare_theme_pool(topic,SimpleNamespace(language="en"),Mock(),script,visuals=v)
    assert calls[0][0]==calls[1][0]==0 and calls[0][2] and calls[1][2]
    assert len(result.items)>=2 and all("flamingo" in c[1] for c in calls)
    assert sum(result.capacities)>=result.target_seconds
    assert [s.narration for s in script.scenes]==original
    assert v.report["strategy"]=="theme_montage"
    assert all(row["status"]=="selected" for row in v.report["scenes"])


def test_independent_montage_adapter_preserves_speech_timeline_and_restores_renderer(monkeypatch,tmp_path):
    import sys
    from dataclasses import dataclass
    from theme_montage import ThemePalette,use_independent_montage
    @dataclass
    class Shot:
        index:int
        start:float
        end:float
        part:int=0
        @property
        def duration(self): return self.end-self.start
    original=Mock()
    pipeline=SimpleNamespace(SceneTiming=Shot,split_shots=original)
    monkeypatch.setitem(sys.modules,"purffle_shorts",SimpleNamespace(pipeline=pipeline))
    report=tmp_path/"footage.json"
    report.write_text("{}")
    monkeypatch.setenv("FOOTAGE_REPORT",str(report))
    palette=ThemePalette("test",[],[object() for _ in range(3)],set(),[],[5.,9.,8.],18)
    spoken=[Shot(0,0,12),Shot(1,12,18)]
    with use_independent_montage(palette):
        shots=pipeline.split_shots(spoken,[],0)
        assert len(shots)==3 and [s.index for s in shots]==[0,1,2]
        assert shots[-1].end==18 and spoken[0].end==12
        assert sum(s.duration for s in shots)==pytest.approx(18)
        assert all(s.duration<=c for s,c in zip(shots,palette.capacities))
    assert pipeline.split_shots is original
    assert len(json.loads(report.read_text())["visual_timeline"])==3


def test_production_122_wrong_species_and_distant_subject():
    from hybrid_subject_guard import profile_for, caption_state, animal_metadata_conflict, subject_too_small
    from topic_footage import deterministic_stock_shots
    zebra="Why Do Zebras Have Stripes?"
    dolphin="Why Do Dolphins Jump Out of the Water?"
    assert animal_metadata_conflict(zebra,"horses, animals, herd, mountains, grazing")
    assert animal_metadata_conflict(zebra,"sheep, shepherd, grazing, herd")
    assert animal_metadata_conflict(zebra,"wildlife, elk, herd, antlers")
    assert not animal_metadata_conflict(zebra,"zebras and horses")
    assert caption_state(profile_for(zebra),"A flock of sheep in a pasture.")=="contradicted"
    assert caption_state(profile_for(dolphin),"A large sperm whale in the ocean.")=="contradicted"
    assert profile_for("Why Do Giraffes Have Long Necks?")["generic_animal"]
    assert subject_too_small({"object_framing":{"sampled_boxes":[[.225,.66,.306,.766],[.325,.346,.359,.535]]}})
    assert not subject_too_small({"object_framing":{"sampled_boxes":[[.1,.2,.8,.7],[.3,.2,.8,.6]]}})
    assert not subject_too_small({})
    assert len(deterministic_stock_shots(zebra))>=4
    assert deterministic_stock_shots(dolphin)[0]["visual_search_query"]=="dolphin jumping"
    assert all("landscape" not in x["visual_search_query"] for x in deterministic_stock_shots(dolphin))


def test_123_dolphin_sources_must_address_leaping():
    from question_grounding import reference_relevant, narration_relevant, research_family
    from research_fallback import research_queries
    topic="Why Do Dolphins Jump Out of the Water?"
    assert research_family(topic)=="dolphin_leap"
    assert not reference_relevant(topic,"Dolphin","Dolphins are aquatic mammals with streamlined bodies and a dorsal fin.")
    assert reference_relevant(topic,"Dolphin swimming","At high swimming speeds, porpoising can reduce energetic costs of travel and breathing.")
    assert narration_relevant(topic,["Dolphins sometimes leap out of water during fast travel because it can save energy."])
    assert "porpoising" in research_queries(topic)[0]



def test_measured_voice_extends_only_picture_pool(monkeypatch, tmp_path):
    import sys
    from theme_montage import ThemePalette, use_independent_montage
    from dataclasses import dataclass

    @dataclass
    class Shot:
        index: int
        start: float
        end: float
        @property
        def duration(self):
            return self.end - self.start

    pipeline = SimpleNamespace(SceneTiming=Shot, split_shots=Mock())
    monkeypatch.setitem(sys.modules, "purffle_shorts", SimpleNamespace(pipeline=pipeline))
    monkeypatch.setenv("FOOTAGE_REPORT", str(tmp_path / "absent.json"))
    palette = ThemePalette("test", [], [object(), object()], set(), [], [7., 7.], 14)
    original_map = palette.media_map
    def extend(total):
        assert total == 20
        palette.items.append(object())
        palette.capacities.append(8.)
    palette.extend = Mock(side_effect=extend)
    with use_independent_montage(palette, original_map):
        shots = pipeline.split_shots([Shot(0, 0, 20)], [], 0)
    palette.extend.assert_called_once_with(20)
    assert len(shots) == len(original_map) == 3
    assert shots[-1].end == 20


def test_audience_review_missing_answer_refreshes_sources_before_rewriting(monkeypatch, tmp_path):
    from science_sources import Evidence
    from theme_story import draft_theme_story
    from editorial_quality import DIMENSIONS
    monkeypatch.setenv("SCIENCE_REPORT", str(tmp_path / "science.json"))
    initial = Evidence("test", ({"id":"s","url":"https://example.test/old","excerpt":"A related but incomplete source."},), "model_screened_reference")
    alternate = Evidence("test", ({"id":"s","url":"https://example.test/new","excerpt":"A source explaining the actual cause."},), "model_screened_reference")
    draft = SimpleNamespace(scenes=[SimpleNamespace(narration="The surprising answer is explained here."), SimpleNamespace(narration="The mechanism has a specific consequence.")])
    writer = Mock(return_value=(draft, None, "writer"))
    studio = SimpleNamespace(llm=Mock())
    verdict = {"scores":{k:9 for k in DIMENSIONS},"exact_question_answered":False,"has_concrete_supported_surprise":True,"no_unsupported_or_misleading_claims":True,"revision":"Explain the missing cause."}
    with patch("editorial_quality.assess", side_effect=[dict(verdict,state="revision_required"),dict(verdict,state="passed",exact_question_answered=True)]), patch("science_sources.discover_evidence",return_value=alternate) as search, patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script"):
        result = draft_theme_story(studio, SimpleNamespace(language="en"), "test", initial, script_only=True, draft_writer=writer, audience_first=True)
    search.assert_called_once_with("test","en",exclude_urls={"https://example.test/old"})
    assert writer.call_count == 2
    assert writer.call_args.args[3].sources[0]["url"] == "https://example.test/new"
    assert result[4].sources[0]["url"] == "https://example.test/new"



def test_research_native_failure_uses_translated_question_without_replacing_user_topic():
    from science_sources import Evidence, discover_production_evidence
    topic = "Warum färben sich Blätter im Herbst bunt?"
    llm = Mock()
    llm.complete_json.return_value = {"english_question":"Why do leaves change color in autumn?",
                                      "queries":["autumn leaf color","leaf pigments chlorophyll"]}
    actual = Evidence("Why do leaves change color in autumn?",
                      ({"url":"https://example.test/actual","excerpt":"Retrieved reference"},),
                      "model_screened_reference")
    with patch("science_sources.discover_evidence",side_effect=[
            RuntimeError("science_sources_unavailable: no topic-relevant reference extracts"),actual]) as search:
        result,plan = discover_production_evidence(topic,"de",llm)
    assert result.topic==topic and result.sources==actual.sources
    assert search.call_args.args==("Why do leaves change color in autumn?","en")
    assert search.call_args.kwargs["extra_queries"]==("autumn leaf color","leaf pigments chlorophyll")


def test_actual_duration_drops_low_quality_surplus_picture():
    from theme_montage import choose_montage_indices
    capacities=[11.702,4.88,11.702,4.88,4.88,4.88]
    scores=[89.41,87.8,90.98,87.24,69.84,57.54]
    keep=choose_montage_indices(37.032,capacities,scores)
    assert keep==[0,1,2,3,4]
    assert sum(capacities[i] for i in keep)>=37.032

def test_actual_voice_is_authoritative_over_word_estimate(monkeypatch,tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    story=SimpleNamespace(scenes=[SimpleNamespace(narration=" ".join(["word"]*30)),
                                  SimpleNamespace(narration=" ".join(["word"]*31))])
    studio=SimpleNamespace(llm=Mock())
    writer=Mock(return_value=(story,None,"simple_source_story"))
    evidence=Evidence("test",(),"model_screened_reference")
    duration=Mock(return_value={"state":"fits","duration":25.0})
    with patch("editorial_quality.assess",return_value={"state":"passed"}),patch("science_sources.screen_narration"),patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"):
        result=draft_theme_story(studio,SimpleNamespace(language="en"),"test",evidence,script_only=True,draft_writer=writer,word_budget=58,duration_check=duration)
    duration.assert_called_once_with(story)
    writer.assert_called_once()
    assert result[1] is story


def test_coverage_does_not_measure_editorially_rejected_drafts(monkeypatch, tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT", str(tmp_path / "science.json"))
    story = SimpleNamespace(scenes=[SimpleNamespace(narration="A natural and complete answer."),
                                    SimpleNamespace(narration="A supported explanation with a specific payoff.")])
    studio = SimpleNamespace(llm=Mock())
    writer = Mock(return_value=(story, None, "simple_source_story"))
    evidence = Evidence("test", (), "model_screened_reference")
    duration = Mock(return_value={"state": "fits", "duration": 12.0})
    rejected = {"state": "revision_required", "scores": {"hook": 5}, "revision": "Improve hook"}
    with patch("editorial_quality.assess", side_effect=[rejected, {"state": "passed"}]), patch("science_sources.screen_narration"), patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script"):
        result = draft_theme_story(studio, SimpleNamespace(language="en"), "test", evidence, script_only=True, draft_writer=writer, word_budget=58, duration_check=duration)
    assert result[1] is story
    assert writer.call_count == 2
    duration.assert_called_once_with(story)


def test_editorial_review_gets_actual_first_eight_spoken_words():
    import json
    from editorial_quality import assess,DIMENSIONS
    llm=Mock()
    llm.complete_json.return_value={"scores":{k:9 for k in DIMENSIONS},
        "exact_question_answered":True,"has_concrete_supported_surprise":True,
        "no_unsupported_or_misleading_claims":True,"revision":""}
    narration="One two three four five six seven eight nine ten."
    script=SimpleNamespace(scenes=[SimpleNamespace(narration=narration)])
    assess(llm,"test","en",script,Evidence("test",(),"model_screened_reference"),audience_first=True)
    data=json.loads(llm.complete_json.call_args.args[1])
    assert data["opening_spoken_words"]=="One two three four five six seven eight"
    assert data["narration"]==[narration]


def test_active_writer_uses_compact_narration_without_visual_metadata(monkeypatch):
    from simple_story import story_payload
    monkeypatch.setenv("PURFFLE_SINGLE_SHORTS_PIPELINE","1")
    topic="Why do wolves howl at night?"
    evidence=Evidence(topic,({"id":"s","url":"https://example.test","excerpt":"Wolves communicate using howls."},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"title":"Wolves","narration":["Wolves communicate using howls.","The calls can carry through the night."]}
    payload=story_payload(llm,topic,"en",evidence)
    assert set(llm.complete_json.call_args.args[2]["properties"])=={"title","narration"}
    assert [s["narration"] for s in payload["scenes"]]==llm.complete_json.return_value["narration"]
    assert all(s["object"]=="wolf" for s in payload["scenes"])
