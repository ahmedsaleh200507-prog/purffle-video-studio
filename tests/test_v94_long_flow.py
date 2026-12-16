"""Exercise production write/audit calls (mocked inference, real schemas/cache)."""
import json
from types import SimpleNamespace
import pytest

def test_real_single_chapter_write_review_and_resume(monkeypatch,tmp_path):
    import long_story_v6 as story
    from production_checkpoint import Checkpoint
    from cloud_model_router import _ROLE
    monkeypatch.setenv("PURFFLE_V9_PILOT","1")
    calls=[]
    narration="Wolves live in family groups. Their social lives are closely connected to their pack."
    def complete(**kwargs):
        role=_ROLE.get()
        calls.append(role["role"])
        if role["role"]=="documentary_writer":
            assert "Life inside a wolf family" in kwargs["messages"][1]["content"]
            role["accepted"].append("local:fast")
            raw={"narration":narration}
        else:
            assert "local:fast" in role["exclude"]
            role["accepted"].append("local:gemma4e4b")
            raw={"passed":False,"reason":"fixture deliberately rejects"}
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop",message=SimpleNamespace(content=json.dumps(raw)))])
    client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))
    section=story.research_plan("wolf",14)[0]
    refs=[{"title":"Test wolf reference","url":"https://example.org/reference","excerpt":"Wolves live in family groups. "*10}]
    items=[(0,section,refs,[],{})]
    cp=Checkpoint(tmp_path,"wolf","en","fixture")
    drafts=story.write_batch(client,"wolf","en",items,{0:120},"",["Life inside a wolf family"],cp)
    assert drafts[0]["narration"]==narration
    assert story.audit_batch(client,"wolf",items,drafts)[0]["passed"] is False
    assert story.write_batch(client,"wolf","en",items,{0:120},"",["Life inside a wolf family"],cp)==drafts
    assert calls==["documentary_writer","fact_reviewer"]

def test_baseline_checkpoint_is_picture_only(tmp_path):
    from production_checkpoint import Checkpoint
    old=Checkpoint(tmp_path,"wolf","en","old")
    old.put("picture-pool-100","identity",["verified"])
    old.put("v6-pending-0","identity",{"old":True})
    new=Checkpoint(tmp_path,"wolf","en","new",stage_revisions={"long_picture":"old"})
    assert new.get("picture-pool-100","identity")==["verified"]
    assert new.get("v6-pending-0","identity") is None

def test_v96_reviewed_checkpoint_does_not_restore_rejected_pending(tmp_path):
    from production_checkpoint import Checkpoint
    old=Checkpoint(tmp_path,"wolf","en","old")
    old.put("v6-approved-2","identity",{"fact_review":{"passed":True}})
    old.put("v6-pending-3","identity",{"rejected":True})
    new=Checkpoint(tmp_path,"wolf","en","new",stage_revisions={"long_reviewed_story":"old"})
    assert new.get("v6-approved-2","identity")["fact_review"]["passed"] is True
    assert new.get("v6-approved-2","different") is None
    assert new.get("v6-pending-3","identity") is None

def test_measured_selection_chooses_only_coverable_story():
    from long_story_v6 import choose_measured
    rows=[{"speech":(None,d),"row":{"narration":("wolf "*140).strip()}} for d in [50]*12]
    assert len(choose_measured(rows,540,660,600,10,1200))==12
    chosen=choose_measured(rows,540,660,600,10,1200,feasible=lambda candidate:len(candidate)==11)
    assert len(chosen)==11
    assert choose_measured(rows,540,660,600,10,1200,feasible=lambda candidate:False) is None

def test_v96_measured_expansion_bounds():
    from v9_quality import documentary_expansion_target
    assert documentary_expansion_target(94,35.085,449.4,560)>120
    assert documentary_expansion_target(170,55,449.4,560)<=185

def test_v97_reserve_chapters_have_distinct_ids_and_live_evidence(monkeypatch,tmp_path):
    import long_story_v6 as story
    import science_sources
    from production_checkpoint import Checkpoint
    rows=story.reserve_chapters("wolf")
    assert len(rows)==4 and len({i for i,_ in rows})==4
    assert min(i for i,_ in rows)>14
    assert story.reserve_chapters("waterfall")==[]
    cp=Checkpoint(tmp_path,"wolf","en","fixture")
    _,section=rows[0]
    calls=[]
    def fetch(*a,**kw):
        calls.append(kw["kind_override"])
        return [{"url":"https://www.nps.gov/articles/yellowstone-wolf-facts.htm","title":"Fixture","excerpt":"Test source paragraph about wolf coat color. "*10}]
    monkeypatch.setattr(science_sources,"live_official_sources",fetch)
    assert story.reserve_references(section,"wolf",cp)
    assert story.reserve_references(section,"wolf",cp)
    assert calls==[section["official_source_kind"]]
    monkeypatch.setattr(science_sources,"live_official_sources",lambda *a,**kw:[])
    assert story.reserve_references(rows[1][1],"wolf",cp)==[]

def test_v97_reserve_selection_preserves_end_and_max_chapters():
    from long_story_v6 import choose_measured
    rows=[{"speech":(None,39.),"row":{"narration":"wolf "*110,"id":i}} for i in range(12)]
    assert choose_measured(rows) is None
    for i in range(3):
        rows.insert(-1,{"speech":(None,42.),"row":{"narration":"wolf "*120,"id":1000+i}})
    selected=choose_measured(rows,540,577,562,10,1200)
    assert selected is not None
    assert 10<=len(selected)<=14
    assert selected[0] is rows[0] and selected[-1] is rows[-1]
    assert sum(x["speech"][1] for x in selected)>=540

def test_v910_long_voice_only_checkpoint_reuse(tmp_path):
    from production_checkpoint import Checkpoint
    old=Checkpoint(tmp_path,"wolf","en","old")
    old.put("v6-voice-0-01","identity",{"verified":True})
    old.put("chapter-01","identity",{"old_render":True})
    new=Checkpoint(tmp_path,"wolf","en","new",stage_revisions={"long_voice":"old"})
    assert new.get("v6-voice-0-01","identity")=={"verified":True}
    assert new.get("v6-voice-0-01","different") is None
    assert new.get("chapter-01","identity") is None
