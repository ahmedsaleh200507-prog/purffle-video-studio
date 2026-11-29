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


def test_strict_science_review_cannot_bypass_role_router(monkeypatch):
    from science_sources import _strict_science_review_json
    monkeypatch.setenv("PURFFLE_LOCAL_LLM","1")
    client=SimpleNamespace(complete_json=lambda *args: (_ for _ in ()).throw(RuntimeError("unavailable")))
    with patch("local_llm.complete_adaptive") as local:
        with model_role("fact_reviewer",exclude={"local-qwen"}):
            with pytest.raises(RuntimeError,match="independent_model_unavailable"):
                _strict_science_review_json(client,"system","prompt",{})
        local.assert_not_called()

def test_roles_in_actual_hybrid_control_flow(monkeypatch,tmp_path):
    import media_first
    import science_sources
    from hybrid_studio import draft_from_verified_footage
    from media_first import VerifiedPalette
    from science_sources import Evidence
    from retention_storyboard import EDITORIAL_PRIORITIES
    monkeypatch.setenv("PURFFLE_CREATIVE_COMPARE","1")
    monkeypatch.setenv("PURFFLE_ROLE_SEPARATION","1")
    path=tmp_path/"science-report.json"
    monkeypatch.setenv("SCIENCE_REPORT",str(path))
    topic="Why Do Cats Stare at Nothing?"
    evidence=Evidence(topic,({"id":"1","title":"test","url":"https://example.org","excerpt":"Cats may detect faint sounds."},),"model_screened_reference")
    palette=VerifiedPalette(topic,[{},{}],[SimpleNamespace(duration=12),SimpleNamespace(duration=12)],set(),[])
    monkeypatch.setattr(media_first,"prepare_verified_palette",lambda *a,**k:palette)
    drafts=iter([
        ["Your cat may hear something you cannot.","A faint sound can explain that mysterious stare."],
        ["That silent room may not be silent.","Your cat might be listening to faint sounds."]])
    router=Router({"GEMINI_API_KEY":"x","GROQ_API_KEY":"y"},lambda *a,**k:response())
    def draft(*a,**k):
        router.complete([])
        return SimpleNamespace(scenes=[SimpleNamespace(narration=t) for t in next(drafts)]),"pick","writer"
    def review(s,*a,path=None,**k):
        router.complete([])
        path.write_text(json.dumps({"state":"model_screened_reference","draft":s.scenes[0].narration}))
    monkeypatch.setattr(science_sources,"screen_narration",review)
    def compare(*a):
        router.complete([])
        return {"ratings":[{"candidate":i,**{k:i*40 for k in EDITORIAL_PRIORITIES}} for i in (1,2)]}
    studio=SimpleNamespace(llm=SimpleNamespace(complete_json=compare),draft=draft)
    draft_from_verified_footage(studio,SimpleNamespace(language="en"),topic,evidence)
    report=json.loads((tmp_path/"creative-director-report.json").read_text())
    roles=report["model_roles"]
    assert roles[0]["writer_models"]==[MODELS[0][1]]
    assert roles[1]["writer_models"]==[MODELS[1][1]]
    assert all(not set(row["writer_models"]) & set(row["fact_reviewer_models"]) for row in roles)
    assert report["editor_models"]==[MODELS[2][1]]
    assert report["selected_draft_attempt"]==2
