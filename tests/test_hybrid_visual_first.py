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
