from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import Mock
import sys
import pytest
from coverage_first import initial_word_budget,measure_candidate,use_prepared_voice

def test_real_coverage_limits_words_not_fake_30_second_target():
    assert 30<=initial_word_budget(17.7,"en")<=39
    assert initial_word_budget(22,"en")>initial_word_budget(17.7,"en")
    with pytest.raises(RuntimeError,match="less than 12"):
        initial_word_budget(4.4,"en")

@dataclass
class Speech:
    audio: object
    duration:float

def test_real_piper_duration_must_fit_then_exact_audio_reused(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,"purffle_shorts.pipeline",SimpleNamespace(END_PAD=.6))
    studio=SimpleNamespace()
    settings=SimpleNamespace(language="en",tts_engine="piper")
    script=SimpleNamespace(narration=" ".join(["word"]*36))
    def synth(script,work,settings):
        audio=work/"voice.wav";audio.write_bytes(b"exact audio")
        return Speech(audio,20.0)
    studio._speak=Mock(side_effect=synth)
    bad,prepared=measure_candidate(studio,settings,script,tmp_path/"bad",17.7)
    assert bad["state"]=="too_long" and bad["next_word_budget"]<36 and prepared is None
    original=studio._speak
    def fits(script,work,settings):
        audio=work/"voice.wav";audio.write_bytes(b"same audio")
        return Speech(audio,16.0)
    original.side_effect=fits
    result,prepared=measure_candidate(studio,settings,script,tmp_path/"good",17.7)
    assert result["state"]=="fits" and prepared.total==16.6
    with use_prepared_voice(studio,prepared):
        with pytest.raises(RuntimeError,match="mismatch"):
            studio._speak(SimpleNamespace(narration="changed"),tmp_path/"render",settings)
        reused=studio._speak(script,tmp_path/"render",settings)
        assert reused.audio.read_bytes()==b"same audio"
    assert studio._speak is original and original.call_count==2

def test_elephant_bee_real_research_family():
    from question_grounding import research_family,reference_relevant
    topic="Why Do Elephants Fear Bees?"
    assert research_family(topic)=="elephant_bees"
    assert reference_relevant(topic,"Bee threat elicits alarm call in African elephants","The sound of disturbed African honeybees causes African elephants to retreat and produce warning vocalizations.")
    assert not reference_relevant(topic,"Elephant habitat","Elephants inhabit savannahs and forests.")


def test_picture_pool_is_collected_before_narration_and_can_extend_only_if_needed(monkeypatch,tmp_path):
    import json
    from unittest.mock import patch
    from theme_montage import prepare_theme_pool,use_independent_montage
    @dataclass
    class Shot:
        index:int
        start:float
        end:float
        @property
        def duration(self): return self.end-self.start
    pipeline=SimpleNamespace(SceneTiming=Shot,split_shots=Mock())
    monkeypatch.setitem(sys.modules,"purffle_shorts",SimpleNamespace(pipeline=pipeline))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    monkeypatch.setenv("FOOTAGE_REPORT",str(tmp_path/"footage.json"))
    monkeypatch.setenv("PURFFLE_VLM_REUSE","0")
    class Visuals:
        credits=set()
        def __init__(self): self.report={"scenes":[]}
        def _save(self): (tmp_path/"footage.json").write_text(json.dumps(self.report))
        def for_scene(self,idx,query,raw,topic,need,dest):
            if idx>=3:
                raise RuntimeError("No suitable verified REAL VIDEO")
            self.report["scenes"].append({"index":idx+1,"status":"selected","plan":json.loads(raw),"required_seconds":6.02})
            return SimpleNamespace(duration=6.4,source="fixture",id=str(idx))
    with patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        palette=prepare_theme_pool("How can camels survive without water?",SimpleNamespace(language="en"),None,None,visuals=Visuals(),coverage_first=True)
        assert sum(palette.capacities)==pytest.approx(17.7)
        assert palette.start is None and callable(palette.extend)
        media=palette.media_map
        with use_independent_montage(palette,media):
            shots=pipeline.split_shots([Shot(0,0,16.6)],[],0)
        assert shots[-1].end==16.6 and len(shots)==len(media)>=2

def test_measured_voice_can_extend_existing_pool_without_resynthesizing(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,"purffle_shorts.pipeline",SimpleNamespace(END_PAD=.6))
    settings=SimpleNamespace(language="en",tts_engine="piper")
    script=SimpleNamespace(narration="A complete supported answer.")
    def synth(script,work,settings):
        audio=work/"voice.wav";audio.write_bytes(b"exact audio")
        return Speech(audio,20.0)
    studio=SimpleNamespace(_speak=Mock(side_effect=synth))
    extend=Mock(return_value=22.0)
    result,prepared=measure_candidate(studio,settings,script,tmp_path/"extended",17.7,extend=extend)
    assert result["state"]=="fits" and prepared.total==20.6
    extend.assert_called_once_with(20.6)
    studio._speak.assert_called_once()


def test_initial_coverage_recovery_keeps_verified_clips_and_tries_fresh_query(monkeypatch,tmp_path):
    import json
    from unittest.mock import patch
    import theme_montage
    clock=[0.]
    monkeypatch.setattr(theme_montage,"time",SimpleNamespace(monotonic=lambda:clock[0]))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    queries=[]
    class Visuals:
        credits=set()
        def __init__(self): self.report={"scenes":[]}
        def _save(self): pass
        def for_scene(self,idx,query,raw,topic,need,dest):
            queries.append(query)
            clock[0]+=16 if idx<2 else 40
            if idx>=3:
                raise RuntimeError("No suitable verified REAL VIDEO")
            seconds=(4.5,7.,5.5)[idx]
            self.report["scenes"].append({"index":idx+1,"status":"selected","plan":json.loads(raw),"required_seconds":seconds})
            return SimpleNamespace(duration=seconds+.5,source="fixture",id=str(idx))
    with patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        palette=theme_montage.prepare_theme_pool("Why do horses sleep standing up?",SimpleNamespace(language="en"),None,None,visuals=Visuals(),coverage_first=True,budget_seconds=30)
    assert [item.id for item in palette.items]==["0","1","2"]
    assert sum(palette.capacities)==pytest.approx(16.64)
    assert queries[:3]==["horse","horse close up","horse wildlife"]
    assert json.loads((tmp_path/"plan.json").read_text())["initial_coverage_recovery"] is True


def test_story_callback_runs_before_picture_completion(monkeypatch):
    from threading import Event
    import science_sources,theme_montage,coverage_first,media_first
    from types import SimpleNamespace
    entered=Event()
    story_started=Event()
    monkeypatch.setattr(science_sources,"plan_research_search",lambda *a:("Why do horses sleep standing up?",()))
    monkeypatch.setattr(science_sources,"discover_answer_evidence",lambda *a,**k:("evidence","plan"))
    monkeypatch.setattr(media_first,"_grounded_candidates",lambda *a:[])
    def pictures(*a,**kw):
        entered.set()
        assert story_started.wait(3)
        return SimpleNamespace(items=[1,2],capacities=[12.,12.])
    monkeypatch.setattr(theme_montage,"prepare_theme_pool",pictures)
    def story(evidence,plan,get_palette,checkpoint_context):
        assert entered.wait(3)
        assert evidence=="evidence" and plan=="plan"
        story_started.set()
        return get_palette()
    result=coverage_first.prepare_inputs(SimpleNamespace(llm=None),SimpleNamespace(language="en"),
        "Why do horses sleep standing up?",story_callback=story)
    assert result.capacities==[12.,12.]


def test_shot_count_is_not_a_failure_when_one_long_real_take_covers_story():
    from theme_montage import usable_picture_pool,candidate_interval
    assert usable_picture_pool([20.4],20.)
    assert usable_picture_pool([18.4],18.)
    assert not usable_picture_pool([8.4],18.)
    assert not usable_picture_pool([8.4])
    assert not usable_picture_pool([20.4],25.)
    assert usable_picture_pool([6.1,6.1])
    assert candidate_interval(20.5,0)==9.
    assert candidate_interval(20.5,25.)==20.5
    assert candidate_interval(20.5,8.5)==8.25
    assert candidate_interval(9.,3.546)==pytest.approx(3.296)


def test_measured_recovery_accepts_shorter_single_take_without_loop(monkeypatch,tmp_path):
    import json
    from unittest.mock import patch
    import theme_montage
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    clock=[0.]
    monkeypatch.setattr(theme_montage,"time",SimpleNamespace(monotonic=lambda:clock[0]))
    class Visuals:
        credits=set()
        def __init__(self): self.report={"scenes":[]}
        def _save(self): pass
        def for_scene(self,idx,query,raw,topic,need,dest):
            clock[0]+=31
            self.report["scenes"].append({"index":idx+1,"status":"selected","plan":json.loads(raw),"required_seconds":8.5 if idx==0 else 10.})
            return SimpleNamespace(duration=11.,source="fixture",id=str(idx))
    with patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        palette=theme_montage.prepare_theme_pool("Why do horses sleep standing up?",SimpleNamespace(language="en"),None,None,visuals=Visuals(),coverage_first=True,budget_seconds=30,allow_incomplete=True)
        assert [x.id for x in palette.items]==["0"]
        palette.extend(18.)
        requested = palette.attempts[-1]["requested_seconds"]
        assert requested == 18. - palette.capacities[0] + .25
        assert [x.id for x in palette.items]==["0","1"]
        assert sum(palette.capacities)>=18.
        palette.finalize(18.)
        assert len(palette.items)==2


def test_media_deadline_nested_budget_and_expiry(monkeypatch):
    import media_validation as media
    clock=[100.]
    monkeypatch.setattr(media.time,"monotonic",lambda:clock[0])
    with media.use_media_deadline(110):
        assert media.remaining_media_time(30)==10
        with media.use_media_deadline(120):
            assert media.remaining_media_time(30)==10
        clock[0]=111.
        import pytest
        with pytest.raises(media.ValidationError,match="visual_stage_budget_exhausted"):
            media.remaining_media_time(30)
    assert media.remaining_media_time(30)==30


def test_independent_montage_preflight_accepts_one_verified_take():
    from media_first import validate_narration_timing
    palette=SimpleNamespace(independent_visual_timeline=True,items=[object()],capacities=[28.])
    validate_narration_timing(palette,SimpleNamespace(scenes=[object(),object()]),"en")
    with pytest.raises(RuntimeError,match="theme_montage_invalid_palette"):
        validate_narration_timing(SimpleNamespace(independent_visual_timeline=True,items=[],capacities=[]),None)


def test_combined_editor_owns_style_not_arbitrary_block_word_counts():
    from retention_storyboard import audit_storyboard
    script=SimpleNamespace(scenes=[SimpleNamespace(narration="Light cannot escape."),SimpleNamespace(narration="Not even a single photon.")])
    result=audit_storyboard("What is a black hole?",script,editorial_reviewed_path=True)
    assert result["scene_count"]==2
    with pytest.raises(RuntimeError,match="retention_storyboard_invalid"):
        audit_storyboard("What is a black hole?",script)


def test_measured_frame_reserve_uses_only_the_verified_source_interval():
    from theme_montage import verified_capacity,usable_picture_pool
    capacity=verified_capacity(59.192467,20.5,29.97)
    assert 20.418<=capacity<20.5
    assert usable_picture_pool([capacity],20.418)
    assert verified_capacity(20.3,20.5,29.97)<20.3
    assert verified_capacity(59.192467,20.5,24.)<20.418
    assert verified_capacity(20.5,20.5)==pytest.approx(20.38)


def test_candidate_catalog_retains_attempt_scope_and_skips_disabled_providers(monkeypatch):
    from footage_search import TopicCandidateCatalog
    from types import SimpleNamespace
    from unittest.mock import Mock
    monkeypatch.setenv("PURFFLE_NO_ATTRIBUTION","1")
    registry=SimpleNamespace(enabled=["pixabay","coverr-video"],search=Mock(return_value=[]))
    catalog=TopicCandidateCatalog(registry,"Why do ships float?")
    list(catalog.batches("ship",["ship"],["pixabay","coverr-video","nasa-video"],
                         deadline=10**12))
    registry.search.assert_called_once_with("pixabay","ship")
    scope=("ship","ambient","null","asset",8.0,False)
    catalog.attempted_scopes.add(scope)
    assert catalog.stats()["unique_validation_scopes"]==1


def test_known_voice_gap_does_not_stop_at_five_short_clips(monkeypatch,tmp_path):
    import json
    from unittest.mock import patch
    import theme_montage
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    class Visuals:
        credits=set()
        def __init__(self): self.report={"scenes":[]}
        def _save(self): pass
        def for_scene(self,idx,query,raw,topic,need,dest):
            self.report["scenes"].append({"index":idx+1,"status":"selected",
                "plan":json.loads(raw),"required_seconds":4.5})
            return SimpleNamespace(duration=4.8,source="fixture",id=str(idx))
    with patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        palette=theme_montage.prepare_theme_pool("Why do octopuses have three hearts?",
            SimpleNamespace(language="en"),None,None,visuals=Visuals(),coverage_first=True,
            budget_seconds=120,allow_incomplete=True,measured_target=lambda:30.)
    assert len(palette.items)>=7 and sum(palette.capacities)>=30.


def test_catalog_prefers_cached_eligible_candidates_before_new_api_round(monkeypatch):
    from footage_search import TopicCandidateCatalog
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    registry=SimpleNamespace(enabled=["pixabay"],search=Mock(return_value=[]))
    catalog=TopicCandidateCatalog(registry,"Why do ships float?")
    for n in range(4):
        item=SimpleNamespace(key=f"pixabay:{n}",source="pixabay",width=1080,height=1920,rank=n,text="ship",duration=8)
        catalog.entries[("ship","pixabay",item.key)]=item
    with patch("footage_search.discover") as discover:
        batches=catalog.batches("ship",["ship at sea"],["pixabay"],deadline=10**12)
        _,items,_,_=next(batches)
        assert len(items)==4
        discover.assert_not_called()
        batches.close()



def test_coverage_reliability_budget_allows_real_verification():
    from coverage_first import VISUAL_BUDGET, RESUME_VISUAL_BUDGET
    from theme_montage import COVERAGE_SHOT_BUDGET, coverage_extension_budget
    assert VISUAL_BUDGET >= 3 * COVERAGE_SHOT_BUDGET
    assert RESUME_VISUAL_BUDGET >= COVERAGE_SHOT_BUDGET
    assert coverage_extension_budget(20,True) >= COVERAGE_SHOT_BUDGET
    assert coverage_extension_budget(20) >= COVERAGE_SHOT_BUDGET
    assert 60 <= coverage_extension_budget(.4) < coverage_extension_budget(20)
    assert RESUME_VISUAL_BUDGET + coverage_extension_budget(20,True) < 600


def test_extend_take_rejects_unverified_source_without_touching_proof():
    from theme_montage import extend_verified_take
    row={"required_seconds":8.5,"match":{"stable_visual_evidence":{"state":"passed"}}}
    before=dict(row)
    item=SimpleNamespace(duration=59.2,extra={"strict_validated":False})
    assert extend_verified_take("landslide",SimpleNamespace(),item,row,20.5) is None
    assert row==before


def test_failed_query_rotates_to_other_grounded_aliases():
    from theme_montage import interval_requests,rotate_failed_query
    rows=[{"visual_search_query":x} for x in ("first","second","third")]
    pending=iter(interval_requests(rows,8))
    assert next(pending)[0]==rows[0]
    pending=rotate_failed_query(pending,"first")
    assert next(pending)[0]==rows[1]
    pending=rotate_failed_query(pending,"second")
    assert next(pending)[0]==rows[2]


def test_source_black_interval_rejected_before_render(monkeypatch):
    import output_qa
    from media_validation import ValidationError
    monkeypatch.setattr(output_qa.subprocess,"run",Mock(return_value=SimpleNamespace(stderr="black_start:7.76667 black_end:8.5 black_duration:0.73333")))
    with pytest.raises(ValidationError,match="source_black_or_empty_interval"):
        output_qa.validate_source_black_interval("real-source.mp4",8.5,.5)
    monkeypatch.setattr(output_qa.subprocess,"run",Mock(return_value=SimpleNamespace(stderr="")))
    assert output_qa.validate_source_black_interval("real-source.mp4",8.5,.5)["state"]=="passed"


def test_perceptual_comparison_detects_reencoded_composition_not_just_file_hash():
    from PIL import Image
    from visual_diversity import visual_signature,compare_signatures
    one=Image.new("RGB",(120,200),(30,70,100))
    similar=Image.new("RGB",(240,400),(33,73,104))
    different=Image.new("RGB",(120,200),(180,140,20))
    signature=visual_signature([one,one,one])
    assert compare_signatures(visual_signature([similar,similar]),[signature])["state"]=="similar"
    assert compare_signatures(visual_signature([different,different]),[signature])["state"]=="distinct"


def test_small_picture_gap_keeps_exact_piper_voice_and_adjusts_only_end_padding(monkeypatch,tmp_path):
    import types
    from coverage_first import fit_end_padding,measure_candidate
    assert .34<=fit_end_padding(26.877,27.26,.6)<=.35
    assert fit_end_padding(26.877,27.05,.6) is None
    monkeypatch.setitem(sys.modules,"purffle_shorts.pipeline",SimpleNamespace(END_PAD=.6))
    original=Speech(tmp_path/"voice.wav",26.877)
    original.audio.write_bytes(b"fixture")
    studio=SimpleNamespace(_speak=Mock(return_value=original))
    screenplay=SimpleNamespace(narration="An approved compelling story")
    result,prepared=measure_candidate(studio,SimpleNamespace(language="en"),screenplay,tmp_path/"trial",27.26)
    assert result["state"]=="fits" and prepared.speech is original
    assert prepared.total<=27.26 and .25<=prepared.end_pad<.6
    assert studio._speak.call_count==1

def test_running_uses_visible_people_and_independent_search_aliases():
    from topic_footage import deterministic_stock_shots,related_to_topic,human_running_topic,camera_only_subject
    from media_first import _grounded_candidates
    topic="Why do you get a side stitch when running?"
    shots=_grounded_candidates(topic)
    assert len(shots)>=5 and all(p["object"]=="runner" for p in shots)
    assert len({p["visual_search_query"] for p in shots})==len(shots)
    assert not related_to_topic(topic,"side view","profile running silhouette")
    assert not related_to_topic("Why does water freeze?","close up","ice close up")
    assert not human_running_topic("Why do horses sweat when running?")
    assert not human_running_topic("Why does running water make noise?")
    assert camera_only_subject("side view")
