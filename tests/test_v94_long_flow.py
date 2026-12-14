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
