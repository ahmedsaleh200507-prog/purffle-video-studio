from pathlib import Path
import pytest
from long_story_v6 import indexed_rows,review_rows,choose_measured,allocate_shared,research_plan,draft_text,chapter_references
from long_coverage import capacity

def test_missing_or_duplicate_review_is_not_approval():
    with pytest.raises(ValueError):
        review_rows({"reviews":[{"id":1,"passed":True,"reason":"ok"}]},[1,2])
    with pytest.raises(ValueError):
        review_rows({"reviews":[{"id":1,"passed":True,"reason":"ok"},{"id":1,"passed":True,"reason":"ok"}]},[1,2])
    with pytest.raises(ValueError):
        review_rows({"reviews":[{"id":1,"passed":"true","reason":"ok"}]},[1])
    assert review_rows({"reviews":[{"id":1,"passed":False,"reason":"unsupported"}]},[1])[1]["passed"] is False

def test_measured_duration_uses_total_not_fixed_chapter_times():
    rows=[{"speech":(Path(f"{i}.wav"),d),"row":{"narration":" ".join(["word"]*125)}} for i,d in enumerate([30,60,37,48,42,55,33,51,39,62,40,47,50,45])]
    result=choose_measured(rows)
    assert result is not None
    assert 540<=sum(x["speech"][1] for x in result)<=660
    assert result[0] is rows[0] and result[-1] is rows[-1]
    assert choose_measured(rows[:5]) is None

def test_shared_allocation_never_reuses_or_exceeds_verified_clips():
    bank=[(Path(f"{i}.mp4"),12.,{"source_sha256":str(i),"verified_capacity":11.9}) for i in range(84)]
    durations=[31,58,43,51,45,39,61,45,38,47,42,40,35]
    groups=allocate_shared(bank,durations)
    assert groups is not None
    assert len({c["source_sha256"] for group in groups for _,_,c in group})==sum(map(len,groups))
    for group,d in zip(groups,durations):
        assert sum(c["shot_seconds"] for _,_,c in group)==pytest.approx(d)
        assert all(c["shot_seconds"]<=c["verified_capacity"] for _,_,c in group)
    assert allocate_shared(bank[:2],[60,60]) is None

def test_research_plan_contains_lookup_terms_not_preapproved_facts():
    for subject in ("waterfall","volcano"):
        plan=research_plan(subject,14)
        assert len(plan)==14
        assert len({row["title"] for row in plan})==14
        assert all(row["reference_titles"] and row["research_query"] and "narration" not in row for row in plan)
    assert research_plan("unseen-topic",14) is None

def test_reference_packet_uses_retrieved_material_not_generic_fallback(monkeypatch,tmp_path):
    import long_story_v6
    from production_checkpoint import Checkpoint
    cp=Checkpoint(tmp_path,"waterfall","en","test")
    section=research_plan("waterfall",14)[0]
    source={"title":"Waterfall","url":"https://en.wikipedia.org/wiki/Waterfall","excerpt":"A retrieved reference sentence. "*10}
    monkeypatch.setattr(long_story_v6,"retrieved_articles",lambda *a,**kw:[source])
    assert chapter_references(section,"waterfall",cp,lambda *a:[],[])==[source|{"excerpt":source["excerpt"].strip()}]
    monkeypatch.setattr(long_story_v6,"retrieved_articles",lambda *a,**kw:[])
    assert chapter_references(section,"waterfall",cp,lambda *a:[],[])[0]["title"]=="Waterfall"
