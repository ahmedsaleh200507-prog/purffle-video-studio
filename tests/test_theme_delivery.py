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
