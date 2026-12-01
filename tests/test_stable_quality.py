"""Replay selected observations from production #125 and #126.
These are logged observations, not live inference or human review.
"""
from types import SimpleNamespace
import pytest
from staged_visual_review import stable_visual_evidence,audit_rendered
from footage_search import TopicCandidateCatalog

def measurement(n):
    return {"state":"observed","matching_frames":n,"sampled_frames":3,"agrees":n>=2}

def review(a,b):
    return {"models":{"florence":{"state":"observed","caption":a},"qwen":{"state":"observed","caption":b}}}

@pytest.mark.parametrize("topic,subject,n,m,a,b,expected",[
    ("Why Do Hummingbirds Fly Backwards?","hummingbird",0,0,"In this image we can see a waterfall. There are many trees.","The main visible subject is a waterfall in a lush, green forest.","rejected"),
    ("Why Do Hummingbirds Fly Backwards?","hummingbird",3,3,"In this image we can see a bird on the plant.","The main visible subject is a hummingbird perched on a branch with red flowers.","passed"),
    ("How Can Camels Survive Without Water for So Long?","camel",0,0,"In this image we can see lions in the water.","The main visible subject is a group of lions, including at least one adult lioness and several cubs.","rejected"),
    ("How Can Camels Survive Without Water for So Long?","camel",3,3,"In this image we can see a monkey.","The main visible subject is a camel, shown in a close-up profile view.","passed"),
    ("Why Do Fireflies Glow in the Dark?","firefly swarm",0,0,"In this image we can see a building with lights.","The main visible subject in all three frames is the illuminated Osaka Castle at night.","rejected"),
    ("Why Do Fireflies Glow in the Dark?","firefly swarm",1,0,"In this image we can see the water.","The main visible subject is a night scene of a starry sky with the Milky Way galaxy prominently featured.","rejected"),
    ("Why Do Fireflies Glow in the Dark?","male firefly chasing female flash",0,0,"In this image we can see a bird on the branch of a tree.","The main visible subject is a small, blue bird perched on a branch of a coniferous tree.","rejected"),
    ("Why Do Fireflies Glow in the Dark?","Photuris firefly mimicking flash",0,3,"In this image we can see a black color object and a green color object on the pink color surface.","The main visible subject is a camera lens and a green RAM stick on a pink and light blue background.","rejected"),
    ("How Do Chameleons Really Change Color?","chameleon",3,3,"In this image we can see a reptile.","The main visible subject is a close-up of a chameleon's head, focusing on its eye.","passed"),
])
def test_recorded_candidate_evidence(topic,subject,n,m,a,b,expected):
    match={"crop_subject_proof":{"siglip_shadow_review":measurement(n)},"theme_review":measurement(m)}
    assert stable_visual_evidence(topic,subject,match,review(a,b))["state"]==expected

def test_unavailable_not_positive_but_caption_budget_does_not_veto_frame_support():
    topic="Why do mushrooms glow?"
    assert stable_visual_evidence(topic,"mushroom",{}, {})["state"]=="rejected"
    match={"crop_subject_proof":{"siglip_shadow_review":measurement(3)}}
    assert stable_visual_evidence(topic,"mushroom",match,{})["state"]=="passed"
    match["theme_review"]=measurement(0)
    assert stable_visual_evidence(topic,"mushroom",match,{})["state"]=="rejected"

def test_interval_rejection_does_not_rule_out_different_verified_window():
    catalog=TopicCandidateCatalog(SimpleNamespace(),"camel")
    catalog.reject_interval("camel","pixabay:1",6.5)
    assert catalog.interval_rejected("Camel","pixabay:1",6.5)
    assert not catalog.interval_rejected("camel","pixabay:1",3.5)
    assert not catalog.interval_rejected("lion","pixabay:1",6.5)

def test_final_actual_decode_failure_is_not_an_approval(monkeypatch):
    monkeypatch.setenv("PURFFLE_STABLE_QUALITY","1")
    footage={"scenes":[{"index":1,"plan":{"object":"camel"},"match":{"stable_visual_evidence":{"state":"passed"}}}],"visual_timeline":[{"start":0,"duration":4}]}
    result=audit_rendered("video","Why do camels survive without water?",footage,
        matcher=SimpleNamespace(),frame_reader=lambda *a,**k:[],secondary=lambda *a:{})
    assert result["state"]=="rejected" and result["shots"][0]["reason"]=="rendered_frame_decode_failed"

def test_final_actual_checks_cannot_approve_missing_selection_evidence(monkeypatch):
    monkeypatch.setenv("PURFFLE_STABLE_QUALITY","1")
    footage={"scenes":[{"index":1,"plan":{"object":"camel"},"match":{}}],"visual_timeline":[{"start":0,"duration":4}]}
    matcher=SimpleNamespace(_similarities=lambda frames,captions:[[.32,.31]+[.20]*(len(captions)-2)]*3)
    result=audit_rendered("video","Why do camels survive without water?",footage,
        matcher=matcher,frame_reader=lambda *a,**k:[1,2,3],secondary=lambda *a:measurement(3))
    assert result["state"]=="rejected"
