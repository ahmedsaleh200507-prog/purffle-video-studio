import pytest
import long_viewer_patch as p

def test_patch_preserves_all_other_sentences():
    old="Opening. Keep this. Weak passage. Another weak sentence. Keep this too. Ending."
    plan=(("a",3,4,"Improve"),)
    story,changes=p.apply_patches(old,{"a":"Fresh fact. A new discovery."},plan)
    assert story=="Opening. Keep this. Fresh fact. A new discovery. Keep this too. Ending."
    assert changes[0]["changed"]

def test_patch_validation_does_not_force_word_count_or_rewrite():
    story,changes=p.apply_patches("Opening. Same. Ending.",{"a":"Same."},(("a",2,2,"Improve"),))
    assert story=="Opening. Same. Ending."
    assert not changes[0]["changed"]
    with pytest.raises(ValueError):
        p.apply_patches("Opening. Same. Ending.",{"a":"Incomplete"},(("a",2,2,"Improve"),))

def test_target_requires_80_and_real_curiosity():
    def row(score,a,b):
        return {"weighted_score":score,"dimensions":{"attention":{"score":a},"sustained_curiosity":{"score":b}}}
    assert p.target_met(row(80,8,8))
    assert not p.target_met(row(79.5,9,9))
    assert not p.target_met(row(85,9,7))
