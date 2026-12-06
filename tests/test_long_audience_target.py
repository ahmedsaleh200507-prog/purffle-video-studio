import long_audience_target as t

def review(scores,weighted):
    return {"weighted_score":weighted,"dimensions":{k:{"score":v} for k,v in scores.items()}}

def test_target_requires_80_and_both_curiosity_dimensions():
    assert t.target_met(review({"opening_curiosity":8,"sustained_interest":8},80))
    assert not t.target_met(review({"opening_curiosity":9,"sustained_interest":9},79.5))
    assert not t.target_met(review({"opening_curiosity":7,"sustained_interest":10},85))
    assert not t.target_met(review({"opening_curiosity":10,"sustained_interest":7},85))

def test_compact_creative_notes_keep_both_hooks_and_natural_chain():
    n=t.creative_notes({"opening":"A hook.","alternative_opening":"A different hook.",
        "curiosity_path":["First question","Next answer"],"specific_payoffs":["A fact"],
        "cut_or_simplify":"Cut repetition","final_image":"A closing image."})
    assert n["opening"]=="A hook."
    assert n["alternative_opening"]=="A different hook."
    assert n["curiosity_path"]==["First question","Next answer"]
