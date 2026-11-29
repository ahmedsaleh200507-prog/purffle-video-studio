import json
from unittest.mock import patch
from types import SimpleNamespace
import pytest
from cloud_model_router import Router,MODELS,model_role
from visual_language_review import observe

def response():
    return SimpleNamespace(status_code=200,json=lambda:{"choices":[{"finish_reason":"stop","message":{"content":'{"ok":true}'}}]})

def test_role_order_and_exclusion_across_instances():
    calls=[]
    def send(url,**kw):
        calls.append(kw["json"]["model"])
        return response()
    env={"GEMINI_API_KEY":"x","GROQ_API_KEY":"y"}
    one=Router(env,send)
    two=Router(env,send)
    with model_role("writer",prefer="gemini") as writer:
        one.complete([])
    assert writer["accepted"]==[MODELS[0][1]]
    with model_role("writer",prefer="groq",exclude=writer["accepted"]) as alt:
        two.complete([])
    assert alt["accepted"]==[MODELS[1][1]]
    with model_role("review",exclude=writer["accepted"]+alt["accepted"]) as reviewer:
        one.complete([])
    assert reviewer["accepted"]==[MODELS[2][1]]
    one.complete([])
    assert calls==[MODELS[0][1],MODELS[1][1],MODELS[2][1],MODELS[0][1]]

def test_excluded_local_cannot_review_itself():
    r=Router({"PURFFLE_LOCAL_LLM":"1"})
    with patch("local_llm.complete_adaptive") as local:
        with model_role("review",exclude={"local-qwen"}):
            with pytest.raises(RuntimeError,match="unavailable"):
                r.complete([])
        local.assert_not_called()

def test_ordered_multiframe_qwen_only_when_needed(monkeypatch):
    import visual_language_review as v
    monkeypatch.setenv("PURFFLE_VLM_SHADOW","1")
    monkeypatch.setenv("PURFFLE_QWEN_MULTI_FRAME","1")
    monkeypatch.setattr(v,"_COUNTS",{"florence":0,"qwen":0})
    monkeypatch.setattr(v,"_FAILED",set())
    with patch.object(v,"_infer",return_value="unclear") as one,patch.object(v,"_infer_sequence",return_value="cat across frames") as seq:
        report=observe([1,2,3],"cat","cat")
        one.assert_called_once_with("florence",2)
        seq.assert_called_once_with([1,2,3])
        assert report["models"]["qwen"]["sample_count"]==3
        assert report["models"]["qwen"]["sample_indices"]==[0,1,2]
