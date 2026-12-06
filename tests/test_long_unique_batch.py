import pytest
import long_unique_batch as u

def credit(i,sha,fp):
    return {"source":"pixabay","id":i,"sha256":sha*64,"frame_dhash":fp,
            "media_type":"video","visual_check":"local_clip_screening","reused":False}

def test_unique_batch_rejects_source_bytes_and_frame_duplicates():
    a=credit("1","a",["0000000000000000","ffffffffffffffff","5555555555555555"])
    b=credit("2","b",["aaaaaaaaaaaaaaaa","cccccccccccccccc","3333333333333333"])
    assert u.validate_credits([b],[a])
    with pytest.raises(ValueError):
        u.validate_credits([{**b,"id":"1"}],[a])
    with pytest.raises(ValueError):
        u.validate_credits([{**b,"sha256":a["sha256"]}],[a])
    with pytest.raises(ValueError):
        u.validate_credits([{**b,"frame_dhash":a["frame_dhash"]}],[a])

def test_metadata_guard():
    assert u.metadata_ok("lion","African lion wildlife savanna")
    for x in ("mountain lion puma","sea lion","lion statue","lion zoo"):
        assert not u.metadata_ok("lion",x)

def test_themes_support_real_narration():
    c={"narration":"A zebra approaches the waterhole.","visual_subject":"lion","visual_search_query":"lion wildlife"}
    assert ("zebra","zebra herd savanna") in u.themes(c,"lion")
    assert not any(s=="rocket" for s,q in u.themes(c,"lion"))
