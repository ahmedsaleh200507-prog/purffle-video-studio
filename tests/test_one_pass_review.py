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


def test_source_recovery_uses_new_queries_and_retains_prior(monkeypatch):
    import science_sources as ss
    monkeypatch.setenv("PURFFLE_ONE_PASS_SHORTS","1")
    monkeypatch.setenv("PURFFLE_WRITER_TEAM","1")
    monkeypatch.setenv("PURFFLE_LOCAL_ONLY","1")
    topic="How does a smartphone touchscreen detect your finger?"
    calls=[]
    screened=[]
    prior={"id":"old","url":"https://example.org/old","excerpt":"old passage"}
    fresh={"id":"new","url":"https://example.org/new","excerpt":"new passage"}
    def retrieve(question,language,**kw):
        calls.append(kw)
        return ss.Evidence(question,(prior if len(calls)==1 else fresh,),"model_screened_reference")
    def screen(llm,question,bundle):
        screened.append(bundle)
        if len(screened)==1:
            raise RuntimeError("science_sources_unavailable: no retrieved passage answers the exact question")
        return bundle
    monkeypatch.setattr(ss,"discover_evidence",retrieve)
    monkeypatch.setattr(ss,"screen_answer_sources",screen)
    monkeypatch.setattr(ss,"plan_research_search",lambda *a:(topic,("projected capacitive sensing",)))
    bundle,plan=ss.discover_answer_evidence(topic,"en",None,search_plan=(topic,()),screen=False)
    assert len(calls)==2 and len(screened)==2
    assert prior["url"] in calls[1]["exclude_urls"]
    assert calls[1]["extra_queries"]
    assert {s["url"] for s in bundle.sources}=={prior["url"],fresh["url"]}

def test_research_retry_after_exhausted_source_search(monkeypatch,tmp_path):
    monkeypatch.setenv("PURFFLE_ONE_PASS_SHORTS","1")
    monkeypatch.setattr(batch,"_recoverable_job",lambda r:True)
    monkeypatch.setattr(batch,"_has_reviewed_story",lambda r,t:False)
    monkeypatch.setattr(batch,"MAX_WORKER_SECONDS",9600)
    result={"status":"failed","stage":"coverage_first_story","seconds":200,"error":"science_sources_unavailable: no retrieved passage answers the exact question"}
    assert batch.recovery_decision(result,tmp_path)["mode"]=="text_stage"
    assert batch.recovery_decision(result,tmp_path,used=["text_stage"])["action"]=="stop"


def test_reviewed_reference_locations_are_topic_scoped():
    from one_pass_sources import reviewed_urls
    assert "support.apple.com" in reviewed_urls("Why do phone batteries drain faster in the cold?")[0]
    assert "si.edu" in reviewed_urls("Why do airplane windows have tiny holes?")[0]
    assert "berkeley.edu" in reviewed_urls("Why do cats have vertical pupils?")[0]
    assert reviewed_urls("Why do popcorn kernels explode?")
    assert reviewed_urls("How do noise-cancelling headphones work?")
    assert not reviewed_urls("Why do phone batteries swell?")

def test_live_reviewed_sources_still_need_screening(monkeypatch):
    import science_sources as ss
    monkeypatch.setenv("PURFFLE_ONE_PASS_SHORTS","1")
    monkeypatch.setenv("PURFFLE_WRITER_TEAM","1")
    monkeypatch.setenv("PURFFLE_LOCAL_ONLY","1")
    topic="Why do phone batteries drain faster in the cold?"
    source={"id":"official-live-1","url":"https://support.apple.com/en-us/101575","excerpt":"retrieved passage"}
    calls=[]
    def live(*args,**kwargs):
        assert source["url"] in kwargs["reviewed_urls"]
        calls.append("live")
        return [source]
    def screen(llm,question,bundle):
        assert bundle.sources==(source,)
        calls.append("screen")
        return bundle
    monkeypatch.setattr(ss,"live_official_sources",live)
    monkeypatch.setattr(ss,"screen_answer_sources",screen)
    bundle,_=ss.discover_answer_evidence(topic,"en",None,search_plan=(topic,()),screen=False)
    assert calls==["live","screen"]
    assert bundle.sources==(source,)


def test_relaxed_style_does_not_override_science():
    from editorial_quality import DIMENSIONS,apply_relaxed_audience_policy
    quality={"state":"passed","scores":{k:7 for k in DIMENSIONS},
        "has_concrete_supported_surprise":False,"independent_claim_review":{"state":"passed"}}
    result=apply_relaxed_audience_policy(quality)
    assert result["state"]=="passed" and result["quality_policy"]=="advisory_85"
    assert result["editorial_target_met"] is False
    assert all(v==7 for v in result["scores"].values())
    rejected={**quality,"state":"revision_required","independent_claim_review":{"state":"rejected"}}
    assert apply_relaxed_audience_policy(rejected)["state"]=="revision_required"

def test_relaxed_source_preflight_defers_model_screen(monkeypatch):
    import science_sources as ss
    monkeypatch.setenv("PURFFLE_ONE_PASS_SHORTS","1")
    monkeypatch.setenv("PURFFLE_RELAXED_SHORTS","1")
    monkeypatch.setenv("PURFFLE_WRITER_TEAM","1")
    monkeypatch.setenv("PURFFLE_LOCAL_ONLY","1")
    topic="Why do phone batteries drain faster in the cold?"
    source={"id":"official-live-1","url":"https://support.apple.com/en-us/101575",
        "title":"Phone battery in cold temperatures","tier":"reviewed_reference",
        "excerpt":"Cold temperatures can temporarily reduce phone battery performance."}
    monkeypatch.setattr(ss,"live_official_sources",lambda *a,**kw:[source])
    def forbidden(*args,**kwargs):
        raise AssertionError("Preliminary source selection must not block relaxed production")
    monkeypatch.setattr(ss,"screen_answer_sources",forbidden)
    bundle,_=ss.discover_answer_evidence(topic,"en",None,search_plan=(topic,()),screen=False)
    assert bundle.sources[0]["excerpt"]==source["excerpt"]
    assert bundle.sources[0]["source_screen"]=="deferred_to_final_narration_audit"
