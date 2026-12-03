from types import SimpleNamespace
import pytest
from countdown_story import PILOT_PLAN,validate_plan,validated_narration,check_review,is_countdown
from countdown import allocate_entry_durations,validate_final_timeline,entry_reports

def test_countdown_has_five_distinct_grounded_subjects():
    assert is_countdown("Top 5 animals with surprising abilities")
    assert not is_countdown("Why do lions roar?")
    assert validate_plan(PILOT_PLAN)
    with pytest.raises(ValueError):
        validate_plan(PILOT_PLAN[:4])
    rows=[dict(x) for x in PILOT_PLAN]
    rows[1].update(subject=rows[0]["subject"],question=rows[0]["question"])
    with pytest.raises(ValueError):
        validate_plan(rows)

def test_spoken_ranks_and_entry_timing_are_exact():
    payload={"hook":"Five animals have tricks that sound made up.","entries":[
        {"rank":p["rank"],"narration":"This animal does something surprising in a way you would not expect."} for p in PILOT_PLAN]}
    lines=validated_narration(payload,PILOT_PLAN,"en")
    assert len(lines)==5 and "Number five." in lines[0] and lines[-1].startswith("Number one.")
    groups=[{**p,"clip_count":1} for p in PILOT_PLAN]
    timeline=[SimpleNamespace(index=i,start=i*10,end=(i+1)*10) for i in range(5)]
    durations,records=allocate_entry_durations(timeline,[11]*5,groups,50)
    assert durations==[10]*5 and records[-1]["shot_indices"]==[5]
    with pytest.raises(RuntimeError):
        allocate_entry_durations(timeline,[15,5,11,11,11],groups,50)

def test_cross_entry_footage_is_rejected():
    scenes=[{"countdown_rank":p["rank"],"countdown_subject_topic":p["question"],"plan":{"object":p["subject"]}} for p in PILOT_PLAN]
    groups=[{**p,"start":i*10,"end":(i+1)*10,"shot_indices":[i+1]} for i,p in enumerate(PILOT_PLAN)]
    track=[{"rank":p["rank"],"start":i*10,"end":(i+1)*10} for i,p in enumerate(PILOT_PLAN)]
    report={"scenes":scenes,"visual_timeline":track,"countdown_entries":groups}
    assert validate_final_timeline(report)
    scenes[1]["plan"]["object"]="gecko"
    with pytest.raises(RuntimeError,match="cross_entry"):
        validate_final_timeline(report)

def test_every_rank_requires_its_own_literal_source_quote():
    from editorial_quality import DIMENSIONS
    refs=[[{"id":str(p["rank"]),"excerpt":"A unique supporting passage about "+p["subject"]+"."}] for p in PILOT_PLAN]
    review={"hook_supported":True,"scores":{k:9 for k in DIMENSIONS},"checks":[
        {"rank":p["rank"],"supported":True,"theme_match":True,"source_id":str(p["rank"]),
         "quote":rs[0]["excerpt"],"reason":"Reviewed"} for p,rs in zip(PILOT_PLAN,refs)]}
    assert check_review(review,PILOT_PLAN,refs)
    review["checks"][0]["source_id"]=review["checks"][1]["source_id"]
    assert not check_review(review,PILOT_PLAN,refs)

def test_report_scope_restores_and_preserves_prior_entry(tmp_path,monkeypatch):
    import os
    from pathlib import Path
    monkeypatch.setenv("FOOTAGE_REPORT",str(tmp_path/"combined.json"))
    with entry_reports(tmp_path/"rank-5"):
        Path(os.environ["FOOTAGE_REPORT"]).write_text("approved")
    with pytest.raises(RuntimeError):
        with entry_reports(tmp_path/"rank-4"):
            raise RuntimeError("fixture rejection")
    assert (tmp_path/"rank-5"/"footage-report.json").read_text()=="approved"
    assert os.environ["FOOTAGE_REPORT"]==str(tmp_path/"combined.json")


def test_entry_checkpoint_requires_exact_same_rank_and_literal_excerpt():
    from countdown_story import entry_valid,compact_passages
    source={"id":"5-a","excerpt":"Geckos can climb vertical walls using their specialised toes. This remarkable ability is well documented."}
    refs=[source]
    passages=compact_passages(refs,"Why do geckos stick to walls?")
    assert passages and all(v["quote"] in source["excerpt"] for v in passages.values())
    entry={"rank":5,"narration":"Geckos can climb vertical walls using their toes without needing to hold on with claws.",
           "check":{"rank":5,"supported":True,"theme_match":True,"source_id":"5-a","quote":source["excerpt"]}}
    assert entry_valid(entry,5,refs)
    assert not entry_valid(entry,4,refs)
    entry["check"]["quote"]="An invented quote that is not in the actual retrieved passage."
    assert not entry_valid(entry,5,refs)
