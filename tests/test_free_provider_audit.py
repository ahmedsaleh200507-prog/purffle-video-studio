import json
from types import SimpleNamespace
import pytest
from free_provider_audit import eligibility,free_catalog,request,TEXT_SCHEMA,text_case

MODEL="google/gemma-4-31b-it:free"
ROWS=[{"id":MODEL,"pricing":{"prompt":"0","completion":"0","image":"0","request":"0"}}]
ENV={"OPENROUTER_API_KEY":"test","PURFFLE_OPENROUTER_FREE_CONFIRMED":"1"}

def test_missing_key_and_unconfirmed_accounts():
    assert eligibility("nvidia",{})=="missing_key"
    assert eligibility("mistral",{"MISTRAL_API_KEY":"x"})=="free_account_not_confirmed"
    assert eligibility("cloudflare",{"CLOUDFLARE_API_TOKEN":"x"})=="missing_or_invalid_account_id"

@pytest.mark.parametrize("rows,model", [([],MODEL),([{"id":MODEL,"pricing":{"prompt":"0","completion":"0.01"}}],MODEL),(ROWS,"google/gemma-4-31b-it")])
def test_pricing_fails_closed(rows,model):
    assert not free_catalog(rows,model)

def test_free_zero_price_and_no_fallback():
    calls=[]
    def send(url,**kw):
        calls.append(kw)
        value={"en":["one","two"],"de":["eins","zwei"]}
        return SimpleNamespace(status_code=200,json=lambda:{"choices":[{"finish_reason":"stop","message":{"content":json.dumps(value)}}]})
    request("openrouter",MODEL,text_case(),TEXT_SCHEMA,env=ENV,rows=ROWS,post=send)
    assert calls[0]["json"]["provider"]=={"allow_fallbacks":False,"max_price":{"prompt":0,"completion":0,"image":0,"request":0}}
    assert calls[0]["allow_redirects"] is False

def test_no_request_on_missing_confirmation_or_nonzero_price():
    def fail(*a,**k):
        pytest.fail("network should not be called")
    with pytest.raises(RuntimeError,match="free_account_not_confirmed"):
        request("openrouter",MODEL,text_case(),TEXT_SCHEMA,env={"OPENROUTER_API_KEY":"x"},rows=ROWS,post=fail)
    with pytest.raises(RuntimeError,match="zero_price_not_verified"):
        request("openrouter",MODEL,text_case(),TEXT_SCHEMA,env=ENV,rows=[],post=fail)

def test_local_schema_validation():
    def send(*a,**kw):
        return SimpleNamespace(status_code=200,json=lambda:{"choices":[{"finish_reason":"stop","message":{"content":'{"en":["one"],"de":["eins","zwei"]}'}}]})
    with pytest.raises(RuntimeError,match="invalid_json_or_schema"):
        request("openrouter",MODEL,text_case(),TEXT_SCHEMA,env=ENV,rows=ROWS,post=send)

def test_image_price_must_be_explicit():
    assert not free_catalog([{"id":MODEL,"pricing":{"prompt":"0","completion":"0"}}],MODEL,vision=True)


def test_lightning_reasoning_budget_and_single_truncation_retry():
    from free_provider_audit import request,TEXT_SCHEMA,text_case
    calls=[]
    def send(url,**kw):
        calls.append(dict(kw["json"]))
        finish="length" if len(calls)==1 else "stop"
        value={"en":["one","two"],"de":["eins","zwei"]}
        return SimpleNamespace(status_code=200,json=lambda:{"choices":[{"finish_reason":finish,"message":{"content":json.dumps(value)}}]})
    request("nvidia","nvidia/nemotron-3.5-lightning-30b-a3b",text_case(),TEXT_SCHEMA,
            env={"NVIDIA_API_KEY":"test","PURFFLE_NVIDIA_FREE_CONFIRMED":"1"},post=send)
    assert len(calls)==2
    assert calls[0]["reasoning_budget"]==384
    assert calls[0]["max_tokens"]==1600
    assert calls[1]["max_tokens"]==3200

def test_rate_limit_is_not_retried():
    calls=[]
    def send(*a,**kw):
        calls.append(kw)
        return SimpleNamespace(status_code=429)
    with pytest.raises(RuntimeError,match="http_429"):
        request("openrouter",MODEL,text_case(),TEXT_SCHEMA,env=ENV,rows=ROWS,post=send)
    assert len(calls)==1


@pytest.mark.parametrize("topic",["cats","crows","dreams","blackholes"])
def test_shared_dossier_fixture(topic):
    from free_provider_audit import TOPICS
    messages=text_case(topic)
    assert all(title in messages[-1]["content"] for title in TOPICS[topic])
    assert "existing reviewed factual briefs" in messages[-1]["content"]

def test_structural_rejection_is_not_transport_failure():
    from free_provider_audit import shortlist_state
    rows=[{"topic":t,"state":"received_valid_json","structural_screen_passed":False}
          for t in ("cats","crows")]
    assert shortlist_state(rows,("cats","crows"))=="repeated_structure_failure"
    rows[1]["state"]="http_503"
    assert shortlist_state(rows,("cats","crows"))=="availability_or_schema_incomplete"
    assert shortlist_state(rows,("cats","crows","dreams"))=="coverage_incomplete"

def test_no_quality_admission_from_json_alone():
    from free_provider_audit import shortlist_state
    rows=[{"topic":t,"state":"received_valid_json","structural_screen_passed":True}
          for t in ("cats","crows")]
    assert shortlist_state(rows,("cats","crows"))=="ready_for_source_and_human_review"
