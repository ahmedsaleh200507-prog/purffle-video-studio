from types import SimpleNamespace
import pytest

from hybrid_subject_guard import profile_for, caption_state, apply_caption_votes
from staged_visual_review import named_subject_conflict
from footage_search import theme_provider_sequence


def test_generic_bird_is_uncertain_not_crow_or_wrong_species(monkeypatch):
    monkeypatch.setenv("PURFFLE_AUTONOMOUS_SHORTS","1")
    topic="Why do crows remember human faces?"
    profile=profile_for(topic,theme_only=True)
    assert caption_state(profile,"bird")=="uncertain"
    assert caption_state(profile,"two birds on a tree")=="uncertain"
    assert caption_state(profile,"crow")=="corroborated"
    assert caption_state(profile,"raven")=="contradicted"
    review={"models":{"florence":{"state":"observed","caption":"two birds on a tree"},
                      "qwen":{"state":"observed","caption":"bird"}}}
    assert named_subject_conflict(topic,review)==""
    assert apply_caption_votes(profile,{"state":"uncertain"},review)["state"]=="uncertain"


def test_explicit_wrong_species_still_rejected(monkeypatch):
    monkeypatch.setenv("PURFFLE_AUTONOMOUS_SHORTS","1")
    topic="Why do crows remember human faces?"
    profile=profile_for(topic,theme_only=True)
    review={"models":{"florence":{"state":"observed","caption":"raven"},
                      "qwen":{"state":"observed","caption":"raven"}}}
    assert named_subject_conflict(topic,review)=="two_caption_models_explicit_conflict"
    assert apply_caption_votes(profile,{"state":"corroborated"},review)["state"]=="contradicted"


def test_fair_provider_rotation_keeps_subject_relevance(monkeypatch):
    monkeypatch.setenv("PURFFLE_AUTONOMOUS_SHORTS","1")
    def item(text):
        return SimpleNamespace(text=text,extra={})
    sources=["pixabay","wikimedia-video","archive-video"]
    queues={"pixabay":[item("crow")],"wikimedia-video":[item("crow")],
            "archive-video":[item("forest")]}
    assert theme_provider_sequence(sources,queues,{"crow"},
        provider_attempts={"pixabay":3,"wikimedia-video":0,"archive-video":0})==[
        "wikimedia-video","pixabay","archive-video"]


def test_shortlist_does_not_start_slow_inference_after_deadline(monkeypatch):
    import time
    import visual_language_review as review
    from media_validation import use_media_deadline
    monkeypatch.setenv("PURFFLE_VLM_SHADOW","1")
    monkeypatch.setattr(review,"_caption_cache_key",lambda *a: None)
    monkeypatch.setattr(review,"_FAILED",set())
    monkeypatch.setattr(review,"_SHORTLIST_COUNTS",{"florence":0,"qwen":0})
    def forbidden(*args):
        pytest.fail("inference must not start with only two seconds remaining")
    monkeypatch.setattr(review,"_infer",forbidden)
    with use_media_deadline(time.monotonic()+2):
        result=review.observe([object()],"crow","crow",shortlisted=True)
    assert all(v["state"]=="budget_exhausted" for v in result["models"].values())
    assert review._SHORTLIST_COUNTS=={"florence":0,"qwen":0}
