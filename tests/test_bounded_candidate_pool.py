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


def test_comparison_stats_record_gain_and_actual_elapsed():
    pool = CandidatePool()
    pool.add(52, "first", 100)
    pool.add(81, "second", 104)
    assert pool.comparison_stats(121) == {
        "candidate_count": 2, "stop_reason": "time_budget",
        "extra_comparison_seconds": 21.0, "first_verified_score": 52,
        "winner_score": 81, "gain_over_first": 29,
        "verification_elapsed_seconds": [0, 4],
    }
    assert pool.best() == (81, "second")


def test_comparison_stats_distinguish_cap_exhaustion_and_empty():
    pool = CandidatePool()
    assert pool.comparison_stats(100)["stop_reason"] == "no_verified_candidate"
    pool.add(80, "first", 101)
    assert pool.comparison_stats(103)["stop_reason"] == "batches_exhausted"
    pool.add(70, "second", 104)
    pool.add(60, "third", 105)
    stats = pool.comparison_stats(105)
    assert stats["stop_reason"] == "candidate_cap"
    assert stats["gain_over_first"] == 0
    assert stats["verification_elapsed_seconds"] == [0, 3, 4]
