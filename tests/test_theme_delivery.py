from theme_delivery import advisory_evidence

def test_missing_optional_not_veto(monkeypatch):
    monkeypatch.setenv("PURFFLE_THEME_DELIVERY","1")
    match={"crop_subject_proof":{"verified":True,"matching_frames":2}}
    missing={"state":"rejected","reason":"missing_positive_independent_frame_evidence","zero_frame_checks":0}
    assert advisory_evidence(missing,match)["state"]=="passed"
    assert advisory_evidence(missing,match,unlabeled=True)["state"]=="rejected"
    assert advisory_evidence(missing,{})["state"]=="rejected"
    assert advisory_evidence({**missing,"zero_frame_checks":2},match)["state"]=="rejected"
    assert advisory_evidence({**missing,"reason":"contradicted_independent_visual_evidence"},match)["state"]=="rejected"
    monkeypatch.delenv("PURFFLE_THEME_DELIVERY")
    assert advisory_evidence(missing,match)["state"]=="rejected"

def test_relative_theme_no_absolute_score_veto():
    from theme_delivery import comparative_theme
    assert comparative_theme([[.12,.13,.11],[.11,.12,.10],[.10,.10,.11]])["accepted"]
    assert not comparative_theme([[.12,.13,.20],[.11,.12,.20],[.13,.14,.12]])["accepted"]
    assert not comparative_theme([[.1,.1,.1]]*3)["accepted"]
    assert comparative_theme([[.13,.12,.11],[.11,.11,.12],[.11,.11,.12]],allow_one=True)["accepted"]
