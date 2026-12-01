from types import SimpleNamespace
from unittest.mock import patch
import time
from topic_footage import opening_subject_prompts
from hybrid_subject_guard import profile_for,caption_state
from footage_search import TopicCandidateCatalog

def test_whale_does_not_have_to_breach_in_theme_montage():
    topic="Why do whales jump out of water?"
    literal=opening_subject_prompts(topic)
    general=opening_subject_prompts(topic,theme_only=True)
    assert "breaching" in literal["positive"]
    assert "swimming" in general["positive"] and "breaching" not in general["positive"]
    assert "dolphin or shark" in general["negatives"][1]

def test_normal_flamingo_and_cat_are_valid_theme_subjects():
    assert caption_state(profile_for("Why do flamingos stand on one leg?",opening=True,theme_only=True),"A pink flamingo walking.")=="corroborated"
    assert caption_state(profile_for("Why do cats eyes glow in the dark?",opening=True,theme_only=True),"A cat in daylight.")=="corroborated"
    assert caption_state(profile_for("Why do cats eyes glow in the dark?",opening=True,theme_only=True),"A lion.")=="contradicted"

def test_lava_context_is_allowed_but_empty_ocean_is_not():
    p=profile_for("What happens when lava hits the ocean?",theme_only=True)
    assert caption_state(p,"Lava flows over volcanic rocks.")=="corroborated"
    assert caption_state(p,"Empty ocean.")=="contradicted"
    assert caption_state(p,"A lava lamp.")=="contradicted"

def test_legacy_exact_opening_remains_available():
    topic="Why do volcanoes suddenly erupt?"
    assert "eruption" in opening_subject_prompts(topic)["positive"]
    assert "crater" in opening_subject_prompts(topic,theme_only=True)["positive"]
    assert "erupt" not in opening_subject_prompts(topic,theme_only=True)["positive"]

def test_cached_candidates_do_not_starve_other_providers():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"dolphin")
    for source,count in [("pixabay",24),("wikimedia-video",8)]:
        for i in range(count):
            key=f"{source}:{i}"
            c.entries[("dolphin",source,key)]=SimpleNamespace(key=key,width=1080,height=1920,rank=i,text="dolphin")
    with patch("footage_search.discover",return_value=iter(())):
        batches=list(c.batches("dolphin",["dolphin"],["pixabay","wikimedia-video"],time.monotonic()+10))
    assert batches[0][0]=="pixabay" and batches[1][0]=="wikimedia-video"
    assert sum(len(row[1]) for row in batches)==32
