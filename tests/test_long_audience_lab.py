import pytest
import long_audience_lab as lab

def test_audience_story_is_complete_but_no_word_quota():
    assert lab.story_text({"story":"A lion waits. Then it hunts."})=="A lion waits. Then it hunts."
    with pytest.raises(ValueError,match="incomplete"):
        lab.story_text({"story":"A lion waits and"})
    with pytest.raises(ValueError,match="missing"):
        lab.story_text({"outline":"Not narration"})

def test_audience_review_anchors_actual_story_and_does_not_veto_low_scores():
    units={"1":"A lion waits.","2":"A zebra moves away."}
    raw={"dimensions":{k:{"score":"6","sentence_id":"2","reason":"Specific observation."}
                       for k in lab.DIMENSIONS},
         "improvements":"Strengthen transitions.","factual_concerns":"None stated."}
    result=lab.review_result(raw,units)
    assert result["weighted_score"]==60
    assert all(v["actual_sentence"]==units["2"] for v in result["dimensions"].values())
    raw["dimensions"]["opening_curiosity"]["sentence_id"]="99"
    with pytest.raises(ValueError,match="grounded"):
        lab.review_result(raw,units)

def test_audience_weighted_score():
    assert lab.compare_scores(dict.fromkeys(lab.DIMENSIONS,10))==100
    with pytest.raises(ValueError):
        lab.compare_scores(dict.fromkeys(lab.DIMENSIONS,11))
