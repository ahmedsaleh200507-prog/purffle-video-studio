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
