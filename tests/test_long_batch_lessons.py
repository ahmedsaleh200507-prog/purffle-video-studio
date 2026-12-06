import pytest
import long_batch_lessons as l

def test_long_broll_metadata_accepts_objects_without_fake_ambient_action():
    from media_validation import SceneSpec,ValidationError
    M=l.matcher_class()
    spec=SceneSpec(object="car",action="ambient",visual_search_query="car")
    assert M.validate_metadata(spec,"car, road, driving")==1
    with pytest.raises(ValidationError):
        M.validate_metadata(spec,"boat, sea")

def test_actual_wrong_lion_source_excluded():
    assert ("wikimedia-video","165955911") in l.BLOCKED_SOURCES
    assert not l.actual_metadata("lion","P-54 sniffs camera")
    assert not l.actual_metadata("lion","mountain lion wildlife")
    assert l.actual_metadata("lion","african lion wildlife")

def test_dynamic_coverage_and_real_fallback():
    rows=[("a",12,{"theme_rank":90,"query":"lion hunt"}),("b",11,{"theme_rank":80,"query":"lion run"}),("c",10,{"theme_rank":75,"query":"lioness"})]
    keep,d=l.choose_coverage(19,rows)
    assert max(d)<=7 and sum(d)==pytest.approx(19)
    keep,d=l.choose_coverage(30,rows)
    assert sum(d)==pytest.approx(30) and all(t<=rows[i][1] for i,t in zip(keep,d))
    with pytest.raises(RuntimeError):
        l.choose_coverage(34,rows)
