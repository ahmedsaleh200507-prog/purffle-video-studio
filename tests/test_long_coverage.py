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


def test_topic_guard_rejects_unrelated_animal():
    from long_coverage import check_outline_topic
    rows=[dict(title=f"Elephant observation {i}",visual_subject="elephant",
               visual_search_query="elephant herd") for i in range(8)]
    assert len(check_outline_topic({"sections":rows},"The secret world of elephants"))==8
    rows[3]["visual_subject"]="jellyfish"
    rows[3]["visual_search_query"]="jellyfish swimming"
    with pytest.raises(ValueError,match="unrelated visible subject"):
        check_outline_topic({"sections":rows},"The secret world of elephants")

def test_landscape_black_detection_blocks_checkpoint(monkeypatch):
    from long_coverage import check_landscape_black
    from types import SimpleNamespace
    import subprocess
    monkeypatch.setattr(subprocess,"run",lambda *a,**kw: SimpleNamespace(
        returncode=0,stderr="black_start:1.0 black_end:2.1 black_duration:1.1"))
    with pytest.raises(RuntimeError,match="long_landscape_black"):
        check_landscape_black("example.mp4")
    monkeypatch.setattr(subprocess,"run",lambda *a,**kw: SimpleNamespace(
        returncode=0,stderr="frame=200"))
    assert check_landscape_black("example.mp4")
