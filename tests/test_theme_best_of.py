"""Regression coverage for independent theme composition and frozen speech."""
from theme_montage import (allocate_durations,choose_best_theme_indices,
                           preferred_theme_cuts,theme_search_requests)

def test_best_of_selects_high_rank_balanced_combination_not_first_acceptable():
    capacities=[14.88,3.491,6.2,6.2,6.2]
    scores=[20,65,90,88,86]
    queries=["lion cub","lion pride","lion face","lion savanna","lion walking"]
    keep=choose_best_theme_indices(18.201,capacities,scores,queries,{0,2,3})
    assert keep==[1,2,3,4]
    durations=allocate_durations(18.201,[capacities[i] for i in keep])
    assert max(durations)<=6.5
    assert abs(sum(durations)-18.201)<1e-6

def test_long_take_fallback_preserves_approved_duration():
    caps=[14.88,3.491]
    keep=choose_best_theme_indices(18.201,caps,[80,90],["lion","lion pride"],{0})
    assert keep==[0,1]
    d=allocate_durations(18.201,[caps[i] for i in keep])
    assert max(d)>6.5
    assert abs(sum(d)-18.201)<1e-6

def test_only_verified_opening_can_be_used():
    caps=[7.,7.,7.,7.]
    keep=choose_best_theme_indices(12,caps,[10,100,90,80],["a","b","c","d"],{0})
    assert 0 in keep

def test_theme_search_fans_out_before_retrying():
    rows=[{"visual_search_query":x} for x in ["lion","lion face","lion pride"]]
    first=list(theme_search_requests(rows,5.5))[:3]
    assert [r["visual_search_query"] for r,_ in first]==["lion","lion face","lion pride"]
    assert preferred_theme_cuts(18.201)==4

def test_no_fabricated_coverage():
    import pytest
    with pytest.raises(RuntimeError,match="insufficient_verified_seconds"):
        choose_best_theme_indices(18.,[5.,5.],[90,90],["lion","lion pride"],{0})


def test_baseline_store_is_read_only_copy_of_checkpoint(tmp_path):
    from production_checkpoint import Checkpoint
    from theme_montage import compatible_baseline_store
    source=Checkpoint(tmp_path,"lion","en","old-visual")
    target=Checkpoint(tmp_path,"lion","en","new-visual")
    source.put("clips","lion",[{"key":"approved"}])
    previous=compatible_baseline_store(target,source.root)
    assert previous.get("clips","lion")==[{"key":"approved"}]
    assert target.get("clips","lion") is None
    assert target.root!=previous.root
    assert compatible_baseline_store(target,target.root) is None


def test_compare_budget_reserves_other_theme_queries():
    from theme_montage import comparison_slice
    assert comparison_slice(180,0)==90
    assert comparison_slice(120,1)==120
    assert comparison_slice(60,2)==60
    assert comparison_slice(300,0)==120
    assert comparison_slice(-1,0)==0


def test_established_relevant_provider_precedes_unrelated_fresh_archive():
    from types import SimpleNamespace
    from footage_search import theme_provider_sequence
    sources=["pixabay","archive-video","wikimedia-video"]
    queues={"pixabay":[SimpleNamespace(text="lion mane wildlife")],
            "archive-video":[SimpleNamespace(text="random movie")],
            "wikimedia-video":[SimpleNamespace(text="lion")]}
    assert theme_provider_sequence(sources,queues,{"lion"})==["pixabay","wikimedia-video","archive-video"]
