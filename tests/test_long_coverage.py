from pathlib import Path
import pytest
from long_coverage import capacity,fit_pool,word_budget,review_result

def test_voice_fit_never_exceeds_verified_motion():
    pool=[(Path("a.mp4"),8.,{"verified_capacity":7.5}),
          (Path("b.mp4"),12.,{"verified_capacity":11.5}),
          (Path("c.mp4"),9.,{"verified_capacity":8.5})]
    assert capacity(pool)==27.5
    assert fit_pool(pool,28.) is None
    fitted=fit_pool(pool,25.)
    assert sum(c["shot_seconds"] for _,_,c in fitted)==pytest.approx(25.)
    assert all(c["shot_seconds"]<=c["verified_capacity"] for _,_,c in fitted)
    assert all("shot_seconds" not in c for _,_,c in pool)

def test_shorter_coverage_reduces_word_budget():
    assert 45<=word_budget(22)<word_budget(42)<=105

def test_review_does_not_accept_string_boolean():
    with pytest.raises(ValueError):
        review_result({"passed":"yes","reason":"unsupported"})
    assert review_result({"passed":False,"reason":"unsupported"})["passed"] is False
