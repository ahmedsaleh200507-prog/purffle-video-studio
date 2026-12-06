import pytest
import long_unique_batch as b
from long_quality_gate import verify_narration,DocumentaryQualityError

def flags(monkeypatch):
    for name in ("PURFFLE_LONG_UNIQUE_BATCH","PURFFLE_LEARNED_BATCH","PURFFLE_LONG_RELAXED_PREVIEW"):
        monkeypatch.setenv(name,"1")

def credit(id="a",reused=False):
    return {"source":"pixabay","id":id,"sha256":"a"*64,"frame_dhash":["0"*16,"f"*16,"5"*16],
        "media_type":"video","visual_check":"local_clip_screening","reused":reused,"subject":"lion"}

def test_reuse_only_same_video(monkeypatch):
    flags(monkeypatch)
    c=credit()
    assert b.validate_credits([c,credit(reused=True)])
    with pytest.raises(ValueError):
        b.validate_credits([credit(reused=True)],[c])
    with pytest.raises(ValueError):
        b.validate_credits([c,c])
    with pytest.raises(ValueError):
        b.validate_credits([c,credit("b",True)])

def test_repetition_is_advisory_in_relaxed_preview(monkeypatch):
    flags(monkeypatch)
    common=" ".join("common"+str(j) for j in range(90))
    chapters=[{"title":str(i),"narration":common+" "+str(i)} for i in range(8)]
    proof=verify_narration(chapters,variable=True,preview=True)
    assert proof["narration_overlap_warnings"]
    monkeypatch.delenv("PURFFLE_LONG_RELAXED_PREVIEW")
    with pytest.raises(DocumentaryQualityError):
        verify_narration(chapters,variable=True,preview=True)

def test_shortage_uses_current_video_verified_clip(tmp_path,monkeypatch):
    flags(monkeypatch)
    from long_batch_lessons import shortage_coverage
    p=tmp_path/"a.mp4"; p.touch()
    q=tmp_path/"b.mp4"; q.touch()
    old=credit()
    new={**credit("b"),"sha256":"b"*64,"frame_dhash":["1"*16,"2"*16,"3"*16]}
    seen=b.validate_credits([old])
    rows=shortage_coverage([(q,5.,new)],[(p,8.,old)],9.,2,{"lion"},seen)
    assert sum(c["shot_seconds"] for _,_,c in rows)==pytest.approx(9)
    assert [c["reused"] for _,_,c in rows]==[False,True]
    b.validate_credits([old,*[c for _,_,c in rows]])
