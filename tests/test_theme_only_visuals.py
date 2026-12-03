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


def test_catalog_discovers_other_indexes_before_repeating_query_variants():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"seal")
    calls=[]
    sources=["pixabay","wikimedia-video","coverr-video","archive-video"]
    def discover_new(registry, providers, queries, deadline):
        calls.extend((source, queries[0]) for source in providers)
        for source in providers:
            key=f"{source}:{queries[0]}"
            yield source,[SimpleNamespace(key=key,width=1080,height=1920,rank=0,text="seal")]
    with patch("footage_search.discover",side_effect=discover_new):
        batches=list(c.batches("seal",["seal","seal swimming"],sources,time.monotonic()+10))
    assert {source for source,query in calls[:4] if query=="seal"}==set(sources)
    assert sum(len(row[1]) for row in batches)==8


def test_catalog_offers_fresh_results_before_draining_cached_candidates():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"seal")
    for i in range(20):
        key=f"old:{i}"
        c.entries[("seal","pixabay",key)]=SimpleNamespace(key=key,width=1080,height=1920,rank=i,text="seal")
    c.searched.add(("pixabay","seal"))
    new=SimpleNamespace(key="new",width=1080,height=1920,rank=100,text="seal")
    with patch("footage_search.discover",return_value=iter([("pixabay",[new])])) as search:
        batches=list(c.batches("seal",["seal","seal swimming"],["pixabay"],time.monotonic()+10))
    assert search.call_args.args[2]==["seal swimming"]
    assert batches[0][1][0].key=="new"
    assert len(batches[0][1])==21  # full metadata list reaches the existing ranker
    assert sum(len(row[1]) for row in batches)==21


def test_new_species_query_reaches_provider_before_cached_generic_results():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"Why do seals clap underwater?")
    for i in range(20):
        key=f"old:{i}"
        c.entries[("seal","pixabay",key)]=SimpleNamespace(key=key,width=1080,height=1920,rank=i,text="seal")
    c.searched.add(("pixabay","seal"))
    new=SimpleNamespace(key="harbor",width=1080,height=1920,rank=100,text="harbor seal")
    with patch("footage_search.discover",return_value=iter([("pixabay",[new])])) as search:
        batches=c.batches("seal",["harbor seal","seal"],["pixabay"],time.monotonic()+10)
        first=next(batches)
        assert search.call_args.args[2]==["harbor seal"]
        assert first[1][0].key=="harbor"


def test_animal_search_prioritizes_wildlife_indexes_not_space():
    from footage_search import topic_source_order
    sources=["nasa-video","archive-video","nps-video","pixabay","wikimedia-video"]
    assert topic_source_order("Why do seals clap underwater?",sources)==["pixabay","wikimedia-video","nps-video","archive-video"]
    assert topic_source_order("Why is Mars red?",sources)[0]=="nasa-video"
    assert topic_source_order("Why is Venus hot?",sources)[0]=="nasa-video"


def test_all_provider_metadata_is_collected_before_first_expensive_candidate():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"Why do octopuses change color?")
    sources=["pixabay","wikimedia-video","nps-video","archive-video"]
    searched=[]
    def discover_new(registry,providers,queries,deadline):
        for source in providers:
            searched.append(source)
            yield source,[SimpleNamespace(key=source+":1",width=1080,height=1920,rank=0,
                text="octopus" if source=="archive-video" else "ocean, underwater")]
    with patch("footage_search.discover",side_effect=discover_new):
        first=next(c.batches("octopus",["octopus"],sources,time.monotonic()+10))
    assert set(searched)==set(sources)
    assert first[0]=="archive-video"


def test_archive_description_mentions_are_not_title_corroboration():
    from scene_relevance import metadata_evidence
    plan={"object":"landslide"}
    evidence=metadata_evidence(plan,"Typhoon causes flooding and landslides",source_title="Typhoon makes landfall")
    assert evidence["score"]==1.
    assert evidence["source_title_subject_match"] is False
    assert metadata_evidence(plan,"Landslide from heavy rain",source_title="Landslide footage")["source_title_subject_match"] is True



def test_fresh_alias_not_starved_by_known_duration_cache():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"Why do ships float?")
    for i in range(8):
        key=f"old:{i}"
        c.entries[("ship","pixabay",key)]=SimpleNamespace(key=key,width=1080,height=1920,rank=i,text="ship",duration=8)
    c.searched.add(("pixabay","ship"))
    new=SimpleNamespace(key="new",width=1080,height=1920,rank=100,text="ship",duration=8)
    with patch("footage_search.discover",return_value=iter([("pixabay",[new])])) as search:
        first=next(c.batches("ship",["ship","ship at sea"],["pixabay"],time.monotonic()+10))
        assert search.call_args.args[2]==["ship at sea"]
        assert first[1][0].key=="new"
        assert len(first[1])==9


def test_space_telescope_requires_specific_instrument_not_related_scene():
    from hybrid_subject_guard import profile_for,caption_state,explicit_subject_metadata_conflict
    from staged_visual_review import stable_visual_evidence
    topic="How does a space telescope work?"
    profile=profile_for(topic,theme_only=True)
    assert profile["strict_caption"]
    assert profile_for("Wie funktioniert ein Weltraumteleskop?",theme_only=True) is profile
    assert explicit_subject_metadata_conflict(topic,"Drone footage of the Space Telescope Science Institute Facility")
    assert explicit_subject_metadata_conflict(topic,"Radio telescope, radio antenna, sky, space")
    assert not explicit_subject_metadata_conflict(topic,"James Webb Space Telescope assembly")
    assert caption_state(profile,"A rocket launch.")=="contradicted"
    assert caption_state(profile,"The James Webb space telescope.")=="corroborated"
    positive={"state":"observed","agrees":True,"sampled_frames":3,"matching_frames":3}
    match={"crop_subject_proof":{"siglip_shadow_review":positive},"theme_review":positive}
    assert stable_visual_evidence(topic,"space telescope",match,{"models":{}})["state"]=="rejected"
    assert stable_visual_evidence(topic,"space telescope",match,{"models":{"florence":{"state":"observed","caption":"A radio telescope."}}})["state"]=="rejected"
    assert stable_visual_evidence(topic,"space telescope",match,{"models":{"florence":{"state":"observed","caption":"The Hubble Space Telescope."}}})["state"]=="passed"

def test_transient_candidate_can_retry_once_without_clearing_real_rejections():
    c=TopicCandidateCatalog(SimpleNamespace(_circuit=set()),"octopus")
    timed=("octopus","a",7)
    bad=("octopus","b",7)
    c.attempted_scopes.update((timed,bad))
    c.transient_scopes.add(timed)
    assert c.begin_recovery()==1
    assert timed not in c.attempted_scopes and bad in c.attempted_scopes
    c.attempted_scopes.add(timed)
    c.transient_scopes.add(timed)
    assert c.begin_recovery()==0 and timed in c.attempted_scopes


def test_missing_specific_caption_due_to_time_is_transient_not_semantic():
    from staged_visual_review import stable_visual_evidence
    from media_validation import transient_media_failure
    positive={"state":"observed","agrees":True,"sampled_frames":3,"matching_frames":3}
    match={"crop_subject_proof":{"siglip_shadow_review":positive},"theme_review":positive}
    verdict=stable_visual_evidence("How does a space telescope work?","space telescope",match,
        {"models":{"florence":{"state":"budget_exhausted"},"qwen":{"state":"budget_exhausted"}}})
    assert verdict["state"]=="rejected"
    assert transient_media_failure(verdict["reason"])


def test_named_animal_subjects_not_replaced_by_generic_objects():
    from topic_footage import deterministic_stock_shots,related_to_topic,specific_stock_queries
    from question_grounding import animal_subjects
    from hybrid_subject_guard import profile_for,caption_state,animal_metadata_conflict
    assert animal_subjects("Warum bauen Biber Dämme?")=={"beaver"}
    assert not related_to_topic("Why do beavers build dams?","dam","dam footage")
    assert animal_subjects("Warum rollen sich Igel zusammen?")=={"hedgehog"}
    assert animal_subjects("Why do peacock feathers shimmer?")=={"peacock"}
    topic="Warum haben Eisbären schwarze Haut?"
    assert all(p["object"]=="polar bear" for p in deterministic_stock_shots(topic))
    assert "bear" not in specific_stock_queries(topic,["bear"])
    assert animal_metadata_conflict(topic,"brown bear")
    assert caption_state(profile_for(topic,theme_only=True),"A brown bear.")=="contradicted"
