"""Offline tests for the visual-first policy, not proof of live video production."""
from types import SimpleNamespace
from hybrid_visual import active,use_hybrid,rank_candidate,synthetic_metadata,seed_plans
from hybrid_studio import editorial_evidence
from science_sources import discover_evidence,evidence_prompt
import pytest

def test_context_is_scoped():
    assert not active()
    with use_hybrid():
        assert active()
    assert not active()

def test_actual_visual_rank_beats_metadata():
    good={"object_score":.33,"crop_subject_proof":{"matching_frames":3,"sample_count":3,
          "siglip_shadow_review":{"state":"observed","agrees":True}}}
    bad={"object_score":.21,"crop_subject_proof":{"matching_frames":2,"sample_count":3}}
    q={"portrait_crop_scale":1}
    assert rank_candidate(good,q,{"impact":80,"motion":12},0)["score"] > rank_candidate(bad,q,{"impact":25,"motion":2},1)["score"]
    assert not synthetic_metadata("cat nature close up")
    assert synthetic_metadata("CGI animated illustration")

@pytest.mark.parametrize("topic",["Why Do Cats Stare at Nothing?","Why Do Crows Remember Human Faces?",
                                  "What Happens Inside a Black Hole?","Why Do We Forget Our Dreams?"])
def test_broad_filmable_queries_and_editorial_fact_provenance(topic):
    assert len(seed_plans(topic))>=2
    original=discover_evidence(topic,"en")
    bundle=editorial_evidence(topic,"en",original)
    assert bundle.method=="model_screened_editorial_dossier"
    assert bundle.sources[0]["tier"]=="prior_editorial_dossier"
    assert "NOT verbatim external publications" in evidence_prompt(bundle)


@pytest.mark.parametrize("topic",["Warum starren Katzen ins Leere?",
                                  "Warum merken sich Krähen menschliche Gesichter?"])
def test_german_questions_use_english_stock_queries(topic):
    plans=seed_plans(topic)
    assert len(plans)>=2
    assert all(p["object"] in {"cat","crow"} for p in plans)

def test_empty_palette_preserves_failure_report(tmp_path,monkeypatch):
    import json
    from media_first import prepare_verified_palette
    from hybrid_visual import use_hybrid
    class NoFootage:
        def __init__(self):
            self.report={"scenes":[]}
            self.credits=set()
        def _save(self):
            pass
        def for_scene(self,idx,query,prompt,topic,need,dest_dir):
            self.report["scenes"].append({"index":idx+1,"status":"failed","plan":json.loads(prompt)})
            raise RuntimeError("No suitable verified REAL VIDEO")
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"work"))
    visuals=NoFootage()
    with use_hybrid():
        with pytest.raises(RuntimeError,match="media_preflight_insufficient_footage: verified 0"):
            prepare_verified_palette("Why Do Cats Stare at Nothing?",object(),visuals=visuals,min_scenes=2,max_scenes=3)
    assert visuals.report["state"]=="failed"
    assert visuals.report["opening_review"]["state"]=="not_selected_incomplete_palette"
    assert json.loads((tmp_path/"plan.json").read_text())["verified"]==0

def test_hybrid_studio_calls_footage_before_writer(monkeypatch,tmp_path):
    import media_first
    import science_sources
    from hybrid_studio import draft_from_verified_footage
    from science_sources import Evidence,active_evidence
    from media_first import VerifiedPalette,active_palette
    topic="Why Do Cats Stare at Nothing?"
    evidence=Evidence(topic,({"id":"1","title":"test","url":"https://example.org","excerpt":"Cats may detect faint sounds."},),"model_screened_reference")
    plans=seed_plans(topic)[:2]
    items=[SimpleNamespace(duration=8,extra={"match":{}}) for _ in plans]
    palette=VerifiedPalette(topic,plans,items,set(),[])
    events=[]
    def preflight(*args,**kwargs):
        assert active()
        events.append("footage")
        return palette
    def draft(*args,**kwargs):
        assert active_palette() is palette and active_evidence() is evidence
        events.append("writer")
        return SimpleNamespace(scenes=[
            SimpleNamespace(narration="Your cat may hear something you cannot."),
            SimpleNamespace(narration="A faint sound can explain that mysterious stare.")]),"pick","writer"
    def review(*args,**kwargs):
        events.append("review")
    monkeypatch.setattr(media_first,"prepare_verified_palette",preflight)
    monkeypatch.setattr(science_sources,"screen_narration",review)
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    result=draft_from_verified_footage(SimpleNamespace(llm=object(),draft=draft),SimpleNamespace(language="en"),topic,evidence)
    assert result[0] is palette
    assert events==["footage","writer","review"]
    assert active_palette() is None and not active()


@pytest.mark.parametrize("language", ["en","de"])
@pytest.mark.parametrize("successful_attempt", [3,None])
def test_production_115_bounded_source_repairs(monkeypatch,tmp_path,language,successful_attempt):
    import media_first
    import science_sources
    import retention_storyboard
    import science_fact_guard
    from hybrid_studio import draft_from_verified_footage
    from science_sources import Evidence, review_feedback
    from media_first import VerifiedPalette
    from cloud_model_router import Router
    import json
    topic = "Why Do Some Beaches Have Black Sand?"
    evidence = Evidence(topic,({"id":"1","title":"test","url":"https://example.org",
        "excerpt":"Black sand can form as volcanic rock breaks down."},),"model_screened_reference")
    palette = VerifiedPalette(topic,[{},{}],[SimpleNamespace(duration=12)]*2,set(),[])
    monkeypatch.setattr(media_first,"prepare_verified_palette",lambda *a,**k:palette)
    monkeypatch.setattr(media_first,"validate_narration_timing",lambda *a,**k:None)
    monkeypatch.setattr(retention_storyboard,"audit_storyboard",lambda *a,**k:None)
    monkeypatch.setattr(science_fact_guard,"validate_unsourced_quantities",lambda *a,**k:None)
    monkeypatch.setenv("PURFFLE_CREATIVE_COMPARE","0")
    monkeypatch.setenv("PURFFLE_ROLE_SEPARATION","0")
    monkeypatch.setenv("PURFFLE_CLOUD_MODEL_ROUTER","1")
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    calls=[]
    feedback=[]
    def send(url,**kw):
        calls.append(kw["json"]["model"])
        return SimpleNamespace(status_code=200,json=lambda:{"choices":[{"finish_reason":"stop","message":{"content":'{"ok":true}'}}]})
    router=Router({"GEMINI_API_KEY":"x","GROQ_API_KEY":"y"},send)
    def draft(*a,**k):
        feedback.append(review_feedback())
        router.complete([])
        return SimpleNamespace(scenes=[SimpleNamespace(narration="Volcanic rocks break down."),
                    SimpleNamespace(narration="Black sand can form.")]),"pick","writer"
    def review(*a,path=None,**k):
        if successful_attempt != len(calls):
            path.write_text(json.dumps({"state":"failed","scene_checks":[{"scene":1,"supported":False}]}))
            raise RuntimeError("science_claim_unverified: unsupported narration scene")
    monkeypatch.setattr(science_sources,"screen_narration",review)
    studio=SimpleNamespace(llm=object(),draft=draft)
    if successful_attempt:
        assert draft_from_verified_footage(studio,SimpleNamespace(language=language),topic,evidence)[0] is palette
    else:
        with pytest.raises(RuntimeError,match="unsupported narration scene"):
            draft_from_verified_footage(studio,SimpleNamespace(language=language),topic,evidence)
    assert len(calls)==(successful_attempt or 4)
    assert len(set(calls[:3]))==3
    if successful_attempt is None:
        # Last repair can reuse an already successful writer; no requirement
        # to exhaust distinct endpoints merely to rewrite the same facts.
        assert calls[-1] in calls[:3]
    assert "UNSUPPORTED" in feedback[1]
    assert "source fact cards" in feedback[2]


@pytest.mark.parametrize("topic,subject",[
    ("Warum entstehen Polarlichter?", "aurora"),
    ("Warum entstehen Geysire?", "geyser"),
    ("Why do octopuses have three hearts?", "octopus")])
def test_benchmark_bilingual_visible_subjects(topic,subject):
    from topic_footage import deterministic_stock_shots, related_to_topic
    from media_first import _grounded_candidates
    plans=deterministic_stock_shots(topic)
    assert len(plans)>=3
    assert all(p["object"]==subject and related_to_topic(topic,p["object"],p["visual_search_query"]) for p in plans)
    assert any(p["object"]==subject for p in _grounded_candidates(topic))


def test_benchmark_reject_synthetic_variants():
    from hybrid_visual import synthetic_metadata
    for text in ("animated heart illustration","heart animation","3D rendering","AI-generated ocean","computer generated video"):
        assert synthetic_metadata(text)
    assert not synthetic_metadata("octopus underwater camera footage")


def test_benchmark_ship_question_requires_physics():
    from fact_checked_topics import verified_documentary_kind
    from question_grounding import narration_relevant
    from topic_footage import is_steel_ship_floating_topic
    topic="Why do ships float?"
    assert verified_documentary_kind(topic)=="steel_ship_buoyancy"
    assert is_steel_ship_floating_topic(topic)
    assert not narration_relevant(topic,["A ship enters the water during a float out ceremony."])
    assert narration_relevant(topic,["The displaced water pushes upward with a buoyant force."])


def test_benchmark_music_volume_zero_preserves_dry_voice(tmp_path,monkeypatch):
    from curiosity_soundtrack import mix_soundtrack
    path=tmp_path/"clip.mp4"
    path.write_bytes(b"dry")
    monkeypatch.setenv("PURFFLE_SHORTS_SOUNDTRACK","1")
    monkeypatch.setenv("MUSIC_VOLUME","0")
    result=mix_soundtrack(path,10,validator=lambda p:pytest.fail("must not mix"))
    assert result["state"]=="disabled"
    assert path.read_bytes()==b"dry"
