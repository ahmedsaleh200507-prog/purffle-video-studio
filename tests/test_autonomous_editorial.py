from autonomous_editorial import writer_brief,needs_polish,prefer_revision
from editorial_quality import WEIGHTS

def style(score,**kw):
    return {"state":"reviewed","scores":dict.fromkeys(WEIGHTS,score),
            "weighted_score":score*10,"structure_advisories":{},**kw}

def test_writer_brief_keeps_facts_and_hook():
    s=writer_brief()
    assert "three DIFFERENT truthful openings" in s
    assert "retrieved passage IDs" in s
    assert "Paraphrase independently" in s

def test_advisory_missing_never_blocks_or_requests_polish():
    assert not needs_polish({"state":"unavailable"})
    assert not prefer_revision(style(7),{"state":"unavailable"})

def test_polish_only_when_useful():
    assert needs_polish(style(7))
    assert not needs_polish(style(8))
    assert prefer_revision(style(7),style(8))
    assert not prefer_revision(style(8),style(7))
    revised=style(9)
    revised["scores"]["complete_exact_answer"]=5
    assert not prefer_revision(style(8),revised)

def test_advisory_generic_hook():
    s=style(9)
    s["structure_advisories"]={"hook":"generic"}
    assert needs_polish(s)
    assert not prefer_revision(style(8),s)

def test_real_review_schema_and_scores(monkeypatch):
    from autonomous_editorial import review
    class Fake:
        def complete_json(self,system,user,schema):
            return {"scores":dict.fromkeys(WEIGHTS,8),"feedback":"More concrete ending"}
    result=review(Fake(),"Why?","en",["A specific opening.","A specific ending."])
    assert result["weighted_score"]==80
    assert result["state"]=="reviewed"
    class Broken:
        def complete_json(self,*args): raise RuntimeError("offline")
    assert review(Broken(),"Why?","en",["A sentence."])["state"]=="unavailable"
