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
