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


def test_short_intervals_are_tried_before_long_round_exhausts_budget():
    from theme_montage import interval_requests
    rows=list(interval_requests(["first","second","third"],9))
    assert rows[:4]==[("first",9),("first",4.5),("second",7.),("second",4.5)]
    assert all(need<=9 for _,need in rows)

def test_autumn_waterfall_is_not_colorful_foliage():
    from hybrid_subject_guard import caption_state
    topic="Why do leaves turn colorful in autumn?"
    profile=profile_for(topic)
    assert caption_state(profile,"A waterfall in a lush green forest.")=="contradicted"
    assert caption_state(profile,"Yellow leaves covering the ground.")=="corroborated"
    assert profile_for("Warum färben sich Blätter im Herbst bunt?")==profile
    review={"models":{"florence":{"state":"observed","caption":"A waterfall."},
                      "qwen":{"state":"observed","caption":"A waterfall in a lush green forest."}}}
    spec=SimpleNamespace(object="Autumn forest",visual_search_query="autumn forest path")
    theme={"state":"observed","matching_frames":0,"sampled_frames":3}
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"uncertain"}),patch("event_theme_review.observe_theme",return_value=theme),patch("visual_language_review.observe",return_value=review):
        result=review_shortlisted(topic,spec,"clip",6,{"hybrid_subject_guard":{"state":"corroborated"}})
    assert result["state"]=="rejected"


def test_finalist_theme_budget_is_separate(monkeypatch):
    import event_theme_review as review
    monkeypatch.setenv("PURFFLE_EVENT_THEME_REVIEW","1")
    monkeypatch.setattr(review,"_COUNTS",{"event":0,"theme":6,"finalist_theme":0})
    result=review.observe("finalist_theme",[1,2,3],["target","alternative"],scorer=lambda f,p:[[.4,.1]]*3)
    assert result["state"]=="observed" and result["matching_frames"]==3
    assert review._COUNTS["finalist_theme"]==1


def test_zebra_predation_metadata_and_caption_are_not_safe_stock():
    from staged_visual_review import graphic_wildlife_metadata,graphic_wildlife_caption
    topic="Why do zebras have stripes?"
    assert graphic_wildlife_metadata(topic,"lion, zebra, hunting, predator, prey, feast, kill, brutal")
    assert not graphic_wildlife_metadata(topic,"zebra, wildlife, grass, stripes")
    assert graphic_wildlife_caption(topic,"The main visible subject is a lion as it feeds on a zebra.")
    assert not graphic_wildlife_caption(topic,"A zebra grazing with no blood or wounds.")
    spec=SimpleNamespace(object="zebra",visual_search_query="zebra")
    review={"models":{"qwen":{"state":"observed","caption":"The main visible subject is a lion as it feeds on a zebra."}}}
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"uncertain"}),patch("event_theme_review.observe_theme",return_value={"state":"observed","matching_frames":3,"sampled_frames":3}),patch("visual_language_review.observe",return_value=review):
        result=review_shortlisted(topic,spec,"clip",6,{"hybrid_subject_guard":{"state":"corroborated"}})
    assert result["state"]=="rejected"
    assert result["reason"]=="graphic_or_predation_caption"


def test_specific_lookalike_conflict_cannot_be_erased_by_generic_positive():
    from staged_visual_review import named_subject_conflict
    review = {"models": {"florence": {"state": "observed", "caption": "A seal in water."},
                         "qwen": {"state": "observed", "caption": "A sea lion swimming."}}}
    assert named_subject_conflict("Why do seals clap underwater?", review) == "unresolved_measured_visual_conflict"


def test_seal_lookalike_requires_detailed_review_even_after_cheap_agreement(monkeypatch):
    monkeypatch.setenv("PURFFLE_STABLE_QUALITY","1")
    spec=SimpleNamespace(object="seal",visual_search_query="seal swimming")
    topic="Why do seals clap underwater?"
    positive={"state":"observed","agrees":True,"matching_frames":3,"sampled_frames":3}
    match={"hybrid_subject_guard":{"state":"corroborated"},"crop_subject_proof":{"siglip_shadow_review":positive}}
    review={"models":{"florence":{"state":"observed","caption":"A seal in water."},"qwen":{"state":"observed","caption":"A sea lion swimming."}}}
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"visible"}),patch("event_theme_review.observe_theme",return_value=positive),patch("visual_language_review.observe",return_value=review) as slow:
        result=review_shortlisted(topic,spec,"clip",6,match)
    assert slow.call_args.kwargs["force_qwen"] is True
    assert result["state"]=="rejected"


def test_consensus_uses_heavy_model_only_when_needed(monkeypatch):
    monkeypatch.setenv("PURFFLE_STABLE_QUALITY","1")
    positive={"state":"observed","agrees":True,"matching_frames":3,"sampled_frames":3}
    match={"hybrid_subject_guard":{"state":"corroborated"},"crop_subject_proof":{"siglip_shadow_review":positive}}
    review={"models":{"florence":{"state":"observed","caption":"A cat standing."}}}
    with patch("opening_impact._first_frames",return_value=[1,2,3]),patch("object_framing.review_visibility",return_value={"state":"visible"}),patch("event_theme_review.observe_theme",return_value=positive),patch("visual_language_review.observe",return_value=review) as slow:
        result=review_shortlisted(TOPIC,SPEC,"clip",6,match,opening=True)
    assert slow.call_args.kwargs["force_qwen"] is False
    assert slow.call_args.kwargs["positive_caption"] is not None
    assert result["state"]=="reviewed"


def test_one_zero_frame_model_requires_independent_support_not_automatic_rejection(monkeypatch):
    from staged_visual_review import stable_visual_evidence
    positive={"state":"observed","agrees":True,"matching_frames":3,"sampled_frames":3}
    zero={"state":"observed","agrees":False,"matching_frames":0,"sampled_frames":3}
    match={"crop_subject_proof":{"siglip_shadow_review":zero},"theme_review":positive}
    good={"models":{"florence":{"state":"observed","caption":"A cat standing."},"qwen":{"state":"observed","caption":"A domestic cat."}}}
    bad={"models":{"florence":{"state":"observed","caption":"A tiger."},"qwen":{"state":"observed","caption":"A tiger."}}}
    assert stable_visual_evidence(TOPIC,"cat",match,good)["state"]=="passed"
    assert stable_visual_evidence(TOPIC,"cat",match,bad)["state"]=="rejected"
    assert stable_visual_evidence(TOPIC,"cat",match,{})["state"]=="rejected"


def test_unlabeled_source_cannot_pass_on_embedding_consensus_alone(monkeypatch):
    monkeypatch.setenv("PURFFLE_STABLE_QUALITY","1")
    positive={"state":"observed","agrees":True,"matching_frames":3,"sampled_frames":3}
    match={"hybrid_subject_guard":{"state":"corroborated"},
           "crop_subject_proof":{"siglip_shadow_review":positive},
           "suitability":{"reasons":{"metadata":{"score":0.,"missing_terms":["geyser"]}}}}
    spec=SimpleNamespace(object="geyser",visual_search_query="geyser erupting")
    review={"models":{"florence":{"state":"observed","caption":"Steam over the ocean."},
                      "qwen":{"state":"observed","caption":"Lava enters the sea."}}}
    with patch("object_framing.review_visibility",return_value={"state":"visible"}),patch("event_theme_review.observe_theme",return_value=positive),patch("visual_language_review.observe",return_value=review) as captions:
        result=review_shortlisted("How do geysers form?",spec,"clip",6,match,frames=[1,2,3])
    captions.assert_called_once()
    assert result["state"]=="rejected"
    assert result["reason"]=="missing_subject_corroboration_for_unlabeled_source"


def test_explicit_non_subject_presentation_rejected():
    from scene_relevance import non_scene_metadata
    assert non_scene_metadata("Why are space telescopes in space?",
        "News Conference on the Engineering of the James Webb Space Telescope")
    assert non_scene_metadata("Why do octopuses have three hearts?","A woman standing behind a podium")
    assert non_scene_metadata("Why do geysers erupt?","A title card with a picture of a geyser")
    assert not non_scene_metadata("Why do geysers erupt?","Steamboat geyser Yellowstone National Park")
    assert not non_scene_metadata("How do press conferences work?","NASA press conference")


def test_actual_graphic_rejection_requires_independent_negative_camera_votes():
    from staged_visual_review import camera_origin_review
    frames=[object(),object(),object()]
    cgi=lambda frames,prompts:[[.11,.12,.35,.4]]*3
    camera=lambda frames,prompts:[[.4,.35,.1,.1]]*3
    assert camera_origin_review(frames,"soccer ball",cgi,cgi)["state"]=="uncertain" # secondary logits require a stronger margin
    negative=lambda frames,prompts:[[-5,-4,4,5]]*3
    assert camera_origin_review(frames,"soccer ball",cgi,negative)["state"]=="contradicted"
    assert camera_origin_review(frames,"lion",camera,negative)["state"]=="no_explicit_conflict"
