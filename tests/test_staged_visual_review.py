from types import SimpleNamespace
from unittest.mock import patch
from staged_visual_review import reject_secondary, review_shortlisted, audit_rendered
from hybrid_subject_guard import profile_for, review_candidate
SPEC=SimpleNamespace(object="cat",visual_search_query="cat close up")
TOPIC="Why do cats stare at nothing?"
def test_cheap_stage_never_spends_caption_budget():
    profile=profile_for(TOPIC)
    matcher=SimpleNamespace(_similarities=lambda f,c:[[.32,.31]+[.20]*(len(c)-2)]*3)
    with patch("visual_language_review.observe") as slow:
        guard,review=review_candidate(profile,[1,2,3],matcher,SPEC,captions=False)
    assert guard["state"]=="corroborated" and review["state"]=="deferred_to_shortlist"
    slow.assert_not_called()

def test_secondary_zero_is_measured_not_missing():
    assert not reject_secondary(TOPIC,{})
    assert reject_secondary(TOPIC,{"crop_subject_proof":{"siglip_shadow_review":{
        "state":"observed","matching_frames":0,"sampled_frames":3}}})

def test_shortlist_tiny_native_portrait_does_not_spend_slow_budget():
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"tiny"}),patch("visual_language_review.observe") as slow:
        result=review_shortlisted(TOPIC,SPEC,"clip",6,{})
    assert result["state"]=="rejected"
    slow.assert_not_called()

def test_shortlist_two_caption_conflicts_reject():
    review={"models":{k:{"state":"observed","caption":"A tiger."} for k in ("florence","qwen")}}
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"visible"}),patch("visual_language_review.observe",return_value=review):
        result=review_shortlisted(TOPIC,SPEC,"clip",6,{"hybrid_subject_guard":{"state":"corroborated"}})
    assert result["state"]=="rejected"

def test_actual_mp4_samples_each_shot_and_rejects_joint_conflict():
    footage={"scenes":[{"index":1,"plan":{"object":"cat"}}],"visual_timeline":[{"start":5,"duration":4}]}
    matcher=SimpleNamespace(_similarities=lambda f,c:[[.20,.20]+[.32]*(len(c)-2)]*3)
    seen=[]
    def reader(path,seconds):
        seen.extend(seconds)
        return [1,2,3]
    review=audit_rendered("video",TOPIC,footage,matcher=matcher,frame_reader=reader,
        secondary=lambda *a:{"state":"observed","matching_frames":0,"sampled_frames":3})
    assert seen==[5.6,7,8.4]
    assert review["state"]=="rejected"
