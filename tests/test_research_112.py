from types import SimpleNamespace
import pytest
from curiosity_reference_dossiers import exact_kind, SOURCES
from fact_checked_topics import ground_verified_documentary
from science_sources import discover_evidence, screen_narration
from question_grounding import reference_relevant, narration_relevant
from research_fallback import research_queries
from topic_footage import related_to_topic

@pytest.mark.parametrize("topic,count",[
    ("Why Do Cats Stare at Nothing?",3),
    ("What Happens Inside a Black Hole?",2),
    ("Why Do We Forget Our Dreams?",2),
    ("Why Do Crows Remember Human Faces?",3)])
def test_112_exact_dossiers(topic,count,tmp_path):
    for language in ("en","de"):
        evidence=discover_evidence(topic,language)
        assert evidence.method=="curated_editor_reviewed"
        assert len(evidence.sources)>=2
        raw=ground_verified_documentary({},topic,language,scene_count=count)
        script=SimpleNamespace(scenes=[SimpleNamespace(**s) for s in raw["scenes"]])
        screen_narration(script,evidence,None,path=tmp_path/"review.json")
        assert all(related_to_topic(topic,s["object"],s["visual_search_query"]) for s in raw["scenes"])
        script.scenes[0].narration="A totally invented story."
        with pytest.raises(RuntimeError,match="science_claim_unverified"):
            screen_narration(script,evidence,None,path=tmp_path/"review.json")

def test_wrong_domain_and_generic_crow_rejected():
    assert not reference_relevant("Why do cats stare at nothing?","Kilkenny cats","An Irish legend about cats.")
    assert not narration_relevant("Why do crows remember human faces?",["Crows eat seeds and have dark plumage."])
    assert research_queries("Why do we forget our dreams?")
    assert exact_kind("Why do cats like boxes?") is None
