import pytest
import long_viewer_review as v

def test_viewer_weights_and_scores():
    assert sum(v.WEIGHTS.values())==100
    assert v.weighted_score(dict.fromkeys(v.WEIGHTS,8))==80
    assert v.weighted_score({"attention":10,"sustained_curiosity":10,"storytelling":6,
                            "surprising_information":5,"memorable_payoff":4})==82
    with pytest.raises(ValueError):
        v.weighted_score(dict.fromkeys(v.WEIGHTS,11))

def test_viewer_rating_is_anchored_and_keeps_factual_concerns_separate():
    raw={"dimensions":{k:{"score":"8","sentence_id":"1","reason":"Engaging detail."} for k in v.WEIGHTS},
         "improvements":"Shorten the lecture.","factual_concerns":"Verify a claim."}
    result=v.review_result(raw,{"1":"A lion waits."})
    assert result["weighted_score"]==80
    assert result["factual_concerns"]=="Verify a claim."
    assert all(x["actual_sentence"]=="A lion waits." for x in result["dimensions"].values())
    raw["dimensions"]["attention"]["sentence_id"]="2"
    with pytest.raises(ValueError):
        v.review_result(raw,{"1":"A lion waits."})
