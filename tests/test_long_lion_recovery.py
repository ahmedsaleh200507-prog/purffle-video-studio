import pytest
import long_lion_recovery as r

def test_recovery_accepts_real_720p_landscape():
    assert r.landscape({"width":1280,"height":720})
    assert r.landscape({"width":1920,"height":1080})
    assert not r.landscape({"width":720,"height":1280})

def test_coverage_never_invents_duration():
    rows=[("a",22,{"theme_rank":80}),("b",19,{"theme_rank":70}),("c",5,{"theme_rank":99})]
    indices,durations=r.choose_coverage(39,rows)
    assert len(indices)==2 and sum(durations)==pytest.approx(39)
    assert all(t<=rows[i][1] for i,t in zip(indices,durations))
    with pytest.raises(RuntimeError):
        r.choose_coverage(47,rows)

def test_theme_expansion_stays_in_context():
    pairs=r.extra_themes({"narration":"The zebra walks away from a waterhole."})
    assert ("zebra","zebra") in pairs and ("waterhole","african waterhole") in pairs
    assert not any(s=="elephant" for s,q in pairs)
