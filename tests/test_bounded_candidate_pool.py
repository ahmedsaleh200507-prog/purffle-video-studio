"""Offline comparison budget contract; no downloads or model calls."""
from hybrid_visual import CandidatePool

def test_comparison_never_blocks_initial_search():
    pool = CandidatePool()
    assert not pool.should_stop(9999)
    assert pool.best() is None

def test_keep_best_across_sources():
    pool = CandidatePool()
    pool.add(52, "pexels", 100)
    pool.add(81, "pixabay", 104)
    assert pool.best() == (81, "pixabay")
    assert not pool.should_stop(104)
    assert pool.should_stop(118)
    assert pool.best() == (81, "pixabay")

def test_three_candidate_budget():
    pool = CandidatePool()
    for i in range(3):
        pool.add(i, str(i), 100+i)
    assert pool.should_stop(102)
    assert pool.best() == (2, "2")

def test_single_available_clip_is_kept():
    pool = CandidatePool()
    pool.add(33, "only-verified-clip", 0)
    assert pool.should_stop(19)
    assert pool.best() == (33, "only-verified-clip")
