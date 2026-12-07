from types import SimpleNamespace
import pytest
import one_pass_review
import editorial_quality
import cloud_model_router
import batch

@pytest.mark.parametrize("first_state,calls", [("unavailable",2),("rejected",1),("passed",1)])
def test_retry_only_technical_failure(monkeypatch,first_state,calls):
    seen=[]
    screenplay=object()
    evidence=object()
    def audit(llm,topic,script,refs,anchors,**kw):
        assert script is screenplay and refs is evidence
        role=cloud_model_router.current_model_role()
        assert "writer" in role["exclude"] and "editor" in role["exclude"]
        assert not role["allow_reuse"]
        model="fact-a" if not seen else "fact-b"
        if seen:
            assert "fact-a" in role["exclude"]
            assert kw["retry_reason"]=="test"
        seen.append(model)
        role["accepted"].append(model)
        return {"state":first_state if len(seen)==1 else "passed","reason":"test"}
    monkeypatch.setattr(editorial_quality,"audit_claim_support",audit)
    verdict,role=one_pass_review.independent_fact_review(None,"topic",screenplay,evidence,[],{"writer","editor"})
    assert len(seen)==calls
    assert verdict["state"]==("passed" if first_state=="unavailable" else first_state)
    assert role["accepted"]==[seen[-1]]

def test_late_technical_failure_can_resume(monkeypatch,tmp_path):
    monkeypatch.setattr(batch,"_recoverable_job",lambda r:True)
    monkeypatch.setattr(batch,"_has_reviewed_story",lambda r,t:False)
    monkeypatch.setattr(batch,"MAX_WORKER_SECONDS",9600)
    result={"status":"failed","stage":"coverage_first_story","seconds":2421,"error":"science_review_unavailable: invalid response"}
    monkeypatch.delenv("PURFFLE_ONE_PASS_SHORTS",raising=False)
    assert batch.recovery_decision(result,tmp_path)["action"]=="stop"
    monkeypatch.setenv("PURFFLE_ONE_PASS_SHORTS","1")
    assert batch.recovery_decision(result,tmp_path)["mode"]=="text_stage"
    assert batch.recovery_decision(result,tmp_path,used=["text_stage"])["action"]=="stop"
    result["error"]="editorial_quality_rejected: unsupported claim"
    assert batch.recovery_decision(result,tmp_path)["action"]=="stop"
