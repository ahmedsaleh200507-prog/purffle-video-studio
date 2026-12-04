import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from cloud_model_router import Router, MODELS, ModelError, validate_json
SCHEMA={"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":False}
MESSAGES=[{"role":"user","content":"Return JSON answer."}]
def response(code=200,content='{"answer":"ok"}',finish="stop"):
    return SimpleNamespace(status_code=code,json=lambda:{"choices":[{"finish_reason":finish,"message":{"content":content}}]})
class RouterTests(unittest.TestCase):
    def test_model_order_and_strict_schema(self):
        attempts=[]
        def send(url,**kw):
            attempts.append(kw["json"])
            return response(429) if len(attempts)==1 else response()
        r=Router({"GEMINI_API_KEY":"test","GROQ_API_KEY":"test"},send)
        self.assertEqual(json.loads(r.complete(MESSAGES,schema=SCHEMA)),{"answer":"ok"})
        self.assertEqual([p["model"] for p in attempts],[MODELS[0][1],MODELS[1][1]])
        self.assertTrue(attempts[1]["response_format"]["json_schema"]["strict"])
        self.assertEqual(attempts[1]["response_format"]["json_schema"]["schema"],SCHEMA)
    def test_invalid_json_falls_through(self):
        calls=[]
        def send(url,**kw):
            calls.append(kw["json"]["model"])
            return response(content='{"wrong":true}') if len(calls)==1 else response()
        r=Router({"GEMINI_API_KEY":"test","GROQ_API_KEY":"test"},send)
        self.assertEqual(json.loads(r.complete(MESSAGES,schema=SCHEMA)),{"answer":"ok"})
        self.assertEqual(len(calls),2)
    def test_daily_model_block_not_provider(self):
        calls=[]
        def send(url,**kw):
            calls.append(kw["json"]["model"])
            if len(calls)==1:
                return SimpleNamespace(status_code=429,json=lambda:{"error":{"message":"daily quota"}})
            return response(404) if len(calls)==2 else response()
        r=Router({"GEMINI_API_KEY":"test","GROQ_API_KEY":"test"},send)
        r.complete(MESSAGES,schema=SCHEMA)
        r.complete(MESSAGES,schema=SCHEMA)
        self.assertEqual(calls,[MODELS[0][1],MODELS[1][1],MODELS[2][1],MODELS[2][1]])
    def test_local_when_no_keys(self):
        r=Router({"PURFFLE_LOCAL_LLM":"1"})
        with patch("local_llm.complete_adaptive",return_value='{"answer":"ok"}') as m:
            r.complete(MESSAGES,schema=SCHEMA)
            self.assertEqual(m.call_args.kwargs["prefer"],"quality")
    def test_reject_bad_local_schema(self):
        with self.assertRaises(ModelError):
            validate_json('{"wrong":1}',SCHEMA)
    def test_nvidia_requires_explicit_free_confirmation(self):
        from cloud_model_router import NVIDIA_MODEL
        for env in ({"NVIDIA_API_KEY":"test"},{"NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"}):
            r=Router(env)
            self.assertFalse(r.keys["nvidia"])
            self.assertNotIn(("nvidia",NVIDIA_MODEL),r.models)

    def test_nvidia_strict_local_validation_and_role_exclusion(self):
        from cloud_model_router import NVIDIA_MODEL,model_role
        env={"NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_NVIDIA_FREE_CONFIRMED":"1","PURFFLE_NVIDIA_TRIAL_AUDIT":"1"}
        calls=[]
        def send(url,**kw):
            calls.append(kw)
            return response()
        r=Router(env,send)
        with model_role("writer") as role:
            self.assertEqual(json.loads(r.complete(MESSAGES,schema=SCHEMA)),{"answer":"ok"})
        self.assertEqual(role["accepted"],[NVIDIA_MODEL])
        self.assertIn("JSON Schema",calls[0]["json"]["messages"][0]["content"])
        self.assertFalse(calls[0]["allow_redirects"])
        self.assertEqual(MESSAGES,[{"role":"user","content":"Return JSON answer."}])
        with model_role("fact_reviewer",exclude=[NVIDIA_MODEL]):
            with self.assertRaises(RuntimeError):
                r.complete(MESSAGES,schema=SCHEMA)
        self.assertEqual(len(calls),1)
        bad=Router(env,lambda *a,**k:response(content='{"wrong":1}'))
        with self.assertRaises(RuntimeError):
            bad.complete(MESSAGES,schema=SCHEMA)

    def test_network_failure_skips_same_provider_temporarily(self):
        import requests
        env={"GEMINI_API_KEY":"test","GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"}
        calls=[]
        def send(url,**kw):
            calls.append(url)
            if "groq" in url:
                raise requests.Timeout()
            return response()
        r=Router(env,send,clock=lambda:0)
        r.complete(MESSAGES,schema=SCHEMA)
        self.assertEqual(len(calls),2)
        self.assertEqual(r.events[0]["status"],"network_unavailable")

    def test_retired_endpoint_not_retried(self):
        from cloud_model_router import NVIDIA_MODEL
        env={"NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_NVIDIA_FREE_CONFIRMED":"1","PURFFLE_NVIDIA_TRIAL_AUDIT":"1"}
        calls=[]
        def send(*a,**kw):
            calls.append(kw)
            return response(410)
        r=Router(env,send)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                r.complete(MESSAGES,schema=SCHEMA)
        self.assertEqual(len(calls),1)
        self.assertIn(NVIDIA_MODEL,r.blocked)

    def test_experimental_shortlist_excludes_repeated_weak_candidates(self):
        from cloud_model_router import model_order
        experimental=model_order({"PURFFLE_RELIABLE_MODEL_PROFILE":"1"})
        self.assertNotIn(("gemini","gemini-4-hydrogen"),experimental)
        self.assertNotIn(("groq","openai/gpt-oss-20b"),experimental)
        self.assertIn(("gemini","gemini-3.6-flash"),experimental)
        self.assertIn(("groq","openai/gpt-oss-120b"),experimental)
        self.assertEqual(model_order({}),MODELS)

    def test_free_prototype_confirmation_alone_cannot_enable_production(self):
        from cloud_model_router import NVIDIA_MODEL,nvidia_allowed
        env={"NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_NVIDIA_FREE_CONFIRMED":"1"}
        self.assertFalse(nvidia_allowed(env))
        self.assertFalse(Router(env).keys["nvidia"])
        self.assertNotIn(("nvidia",NVIDIA_MODEL),Router(env).models)
        self.assertTrue(nvidia_allowed({**env,"PURFFLE_NVIDIA_TRIAL_AUDIT":"1"}))
        self.assertTrue(nvidia_allowed({**env,"PURFFLE_NVIDIA_PRODUCTION_CONFIRMED":"1"}))
        self.assertFalse(nvidia_allowed({"PURFFLE_NVIDIA_PRODUCTION_CONFIRMED":"1"}))

    def test_new_cloud_candidates_are_opt_in_and_guard_direct_requests(self):
        from cloud_model_router import EXPERIMENTAL_CLOUD_MODELS
        env={"GEMINI_API_KEY":"test","NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"}
        for flags in ({},{"PURFFLE_EXPERIMENTAL_CLOUD_MODELS":"1"}):
            with patch("requests.post") as send:
                r=Router({**env,**flags})
                for provider,model in EXPERIMENTAL_CLOUD_MODELS:
                    self.assertNotIn((provider,model),r.models)
                    with self.assertRaises(ModelError) as err:
                        r.request(provider,model,messages=MESSAGES,schema=SCHEMA)
                    self.assertEqual(err.exception.status_code,403)
                send.assert_not_called()

    def test_new_cloud_candidates_preserve_default_and_validate_schema(self):
        from cloud_model_router import EXPERIMENTAL_CLOUD_MODELS,model_order
        env={"GEMINI_API_KEY":"test","NVIDIA_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1",
             "PURFFLE_EXPERIMENTAL_CLOUD_MODELS":"1","PURFFLE_GEMINI_FREE_CONFIRMED":"1",
             "PURFFLE_NVIDIA_FREE_CONFIRMED":"1"}
        self.assertEqual(model_order({}),MODELS)
        self.assertIn(EXPERIMENTAL_CLOUD_MODELS[0],model_order(env))
        self.assertNotIn(EXPERIMENTAL_CLOUD_MODELS[1],model_order(env))
        trial={**env,"PURFFLE_NVIDIA_TRIAL_AUDIT":"1"}
        from cloud_model_router import RETIRED_CLOUD_CANDIDATES
        for pair in EXPERIMENTAL_CLOUD_MODELS:
            self.assertEqual(pair in model_order(trial),pair not in RETIRED_CLOUD_CANDIDATES)
            self.assertEqual(pair in model_order({**env,"PURFFLE_NVIDIA_PRODUCTION_CONFIRMED":"1"}),pair not in RETIRED_CLOUD_CANDIDATES)
        calls=[]
        def send(url,**kw):
            calls.append(kw)
            return response()
        router=Router(trial,send)
        for provider,model in EXPERIMENTAL_CLOUD_MODELS:
            self.assertEqual(json.loads(router.request(provider,model,messages=MESSAGES,schema=SCHEMA)),{"answer":"ok"})
        self.assertEqual([x["json"]["model"] for x in calls],[m for _,m in EXPERIMENTAL_CLOUD_MODELS])
        self.assertTrue(all(not x["allow_redirects"] for x in calls))
        bad=Router(trial,lambda *a,**kw:response(content='{"wrong":1}'))
        for provider,model in EXPERIMENTAL_CLOUD_MODELS:
            with self.assertRaises(ModelError):
                bad.request(provider,model,messages=MESSAGES,schema=SCHEMA)

    def test_writer_team_exact_assignment_and_reviewer_exclusions(self):
        from cloud_model_router import model_role
        env={"PURFFLE_LOCAL_ONLY":"1","PURFFLE_LOCAL_PROFILE":"ranked","PURFFLE_WRITER_TEAM":"1"}
        r=Router(env,lambda *a,**k:self.fail("external request"))
        with patch("local_llm.complete_adaptive",side_effect=[('{"answer":"ok"}',"local:gemma412b"),('{"answer":"ok"}',"local:gemma426b")]) as local:
            with model_role("writer",exact_tier="gemma412b"):
                r.complete(MESSAGES,schema=SCHEMA)
            self.assertEqual(local.call_args.kwargs["exact_tier"],"gemma412b")
            with model_role("creative_reviewer",allow_reuse=True):
                r.complete(MESSAGES,schema=SCHEMA)
            self.assertFalse(local.call_args.kwargs["allow_reuse"])
            self.assertTrue({"local:gemma412b","local:qwen35_35b","local:qwen38_27b"}<=local.call_args.kwargs["excluded"])

    def test_ranked_compact_output_reservation(self):
        from cloud_model_router import ranked_output_budget
        self.assertEqual(ranked_output_budget({"properties":{"title":{},"narration":{}}},4000),512)
        self.assertEqual(ranked_output_budget({"properties":{"chapters":{}}},4000),4000)
        self.assertEqual(ranked_output_budget({"properties":{"scores":{},"exact_question_answered":{},"no_unsupported_or_misleading_claims":{}}},4000),1600)

    def test_local_only_blocks_all_external_inference_even_with_keys(self):
        from cloud_model_router import enabled,model_role
        env={"PURFFLE_LOCAL_ONLY":"1","GROQ_API_KEY":"test","GEMINI_API_KEY":"test","NVIDIA_API_KEY":"test"}
        self.assertTrue(enabled(env))
        r=Router(env,lambda *a,**k:self.fail("external request"))
        self.assertFalse(any(r.keys.values()))
        for provider in ("groq","gemini","nvidia"):
            with self.assertRaises(ModelError) as err:
                r.request(provider,"anything",messages=MESSAGES)
            self.assertEqual(err.exception.status_code,403)
        with patch("local_llm.complete_adaptive",side_effect=[('{"answer":"ok"}',"local:quality"),('{"answer":"ok"}',"local:gemma4e4b")]) as local:
            with model_role("writer") as writer:
                r.complete(MESSAGES,schema=SCHEMA)
            with model_role("fact_reviewer",exclude=writer["accepted"]) as reviewer:
                r.complete(MESSAGES,schema=SCHEMA)
            self.assertEqual(writer["accepted"],["local:quality"])
            self.assertEqual(reviewer["accepted"],["local:gemma4e4b"])
            self.assertEqual(local.call_args.kwargs["excluded"],{"local:quality"})
            self.assertEqual(local.call_args.kwargs["max_tiers"],2)
            self.assertEqual(local.call_args.kwargs["routing_profile"],"quota_free")

    def test_candidate_audit_retries_only_temporary_errors(self):
        from cloud_candidate_audit import request_candidate
        for status in (503,410,429,422):
            router=SimpleNamespace(request=__import__("unittest.mock",fromlist=["Mock"]).Mock(side_effect=[ModelError(status),'{"answer":"ok"}']))
            with patch("cloud_candidate_audit.time.sleep") as sleep:
                if status==503:
                    self.assertEqual(request_candidate(router,"gemini","candidate",MESSAGES,SCHEMA),'{"answer":"ok"}')
                    self.assertEqual(router.request.call_count,2)
                    sleep.assert_called_once_with(2)
                else:
                    with self.assertRaises(ModelError):
                        request_candidate(router,"gemini","candidate",MESSAGES,SCHEMA)
                    self.assertEqual(router.request.call_count,1)
                    sleep.assert_not_called()

if __name__=="__main__":unittest.main()


def test_review_role_can_reuse_available_model_without_skipping_schema():
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        calls.append(kw["json"]["model"])
        return response() if kw["json"]["model"]=="openai/gpt-oss-120b" else response(503)
    r=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send)
    with model_role("fact_reviewer",exclude=["openai/gpt-oss-120b"],allow_reuse=True) as role:
        assert json.loads(r.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
    assert calls==["qwen/qwen3.8-27b","openai/gpt-oss-20b","openai/gpt-oss-120b"]
    assert role["reused"]==["openai/gpt-oss-120b"]


def test_preferred_model_id_is_a_preference_not_an_exclusion():
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        calls.append(kw["json"]["model"])
        return response(429) if len(calls)==1 else response()
    r=Router({"GROQ_API_KEY":"test","GEMINI_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send)
    with model_role("writer",prefer="gemini-3.1-flash-lite"):
        r.complete(MESSAGES,schema=SCHEMA)
    assert calls==["gemini-3.1-flash-lite","openai/gpt-oss-120b"]


def test_healthy_cloud_reviewer_precedes_cold_local_after_independent_failure():
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        return response() if model=="gemini-3.1-flash-lite" else response(429)
    router=Router({"GROQ_API_KEY":"test","GEMINI_API_KEY":"test",
                   "PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_LOCAL_LLM":"1"},send)
    with patch("local_llm.complete_adaptive") as local:
        with model_role("fact_reviewer",exclude={"gemini-3.1-flash-lite"},allow_reuse=True) as role:
            assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
        local.assert_not_called()
    assert calls[-1]=="gemini-3.1-flash-lite"
    assert role["reused"]==["gemini-3.1-flash-lite"]


def test_reliable_router_bounds_local_and_does_not_repeat_failed_cpu_fallback():
    router=Router({"PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_LOCAL_LLM":"1"})
    with patch("local_llm.complete_adaptive",side_effect=RuntimeError("deadline")) as local:
        for _ in range(2):
            with __import__("pytest").raises(RuntimeError,match="unavailable"):
                router.complete(MESSAGES,schema=SCHEMA)
        local.assert_called_once()
        assert local.call_args.kwargs["budget_seconds"]<=75
        assert local.call_args.kwargs["max_tiers"]==1


def test_existing_small_model_is_only_last_independent_fact_challenger():
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        return response() if model=="openai/gpt-oss-20b" else response(429)
    router=Router({"GROQ_API_KEY":"test","GEMINI_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send)
    with model_role("fact_reviewer",exclude={"gemini-3.1-flash-lite"},allow_reuse=True) as role:
        assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
    assert role["accepted"]==["openai/gpt-oss-20b"]
    assert "gemini-3.1-flash-lite" not in calls


def test_short_explicit_rate_reset_retries_same_schema_before_cpu():
    from cloud_model_router import model_role
    now=[0.0]
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append((model,kw["json"]["response_format"]))
        if model!="openai/gpt-oss-120b":
            return response(404)
        if len([m for m,_ in calls if m==model])==1:
            return SimpleNamespace(status_code=429,headers={"Retry-After":"2"},
                                   json=lambda:{"error":{"message":"token limit per minute"}})
        return response()
    router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1",
                   "PURFFLE_LOCAL_LLM":"1"},send,clock=lambda:now[0])
    with patch("cloud_model_router.time.sleep",side_effect=lambda seconds:now.__setitem__(0,now[0]+seconds)) as sleep, patch("local_llm.complete_adaptive") as local:
        with model_role("fact_reviewer",exclude={"local-qwen"}) as role:
            assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
        sleep.assert_called_once_with(3.0)
        local.assert_not_called()
    assert calls[0]==calls[-1]
    assert role["accepted"]==["openai/gpt-oss-120b"]


def test_explicit_rate_limit_does_not_wait_if_alternate_succeeds():
    calls=[]
    def send(url,**kw):
        calls.append(kw["json"]["model"])
        if len(calls)==1:
            return SimpleNamespace(status_code=429,headers={"Retry-After":"2"},
                                   json=lambda:{"error":{"message":"per minute"}})
        return response()
    router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send)
    with patch("cloud_model_router.time.sleep") as sleep:
        assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
        sleep.assert_not_called()
    assert len(calls)==2


def test_long_or_daily_rate_limit_never_waits():
    import pytest
    for message in ("daily quota","token limit per minute"):
        calls=[]
        def send(url,**kw):
            calls.append(kw["json"]["model"])
            return SimpleNamespace(status_code=429,headers={"Retry-After":"60"},
                                   json=lambda:{"error":{"message":message}})
        router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send,clock=lambda:0)
        with patch("cloud_model_router.time.sleep") as sleep:
            with pytest.raises(RuntimeError,match="unavailable"):
                router.complete(MESSAGES,schema=SCHEMA)
            sleep.assert_not_called()
        assert len(calls)==2


def test_explicit_reset_survives_previous_successful_alternate_completion():
    from cloud_model_router import model_role
    now=[0.0]
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        if model=="openai/gpt-oss-120b" and calls.count(model)==1:
            return SimpleNamespace(status_code=429,headers={"Retry-After":"5"},
                json=lambda:{"error":{"message":"token limit per minute"}})
        if model=="qwen/qwen3.8-27b":
            return response() if calls.count(model)==1 else response(503)
        return response()
    router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send,clock=lambda:now[0])
    with patch("cloud_model_router.time.sleep",side_effect=lambda seconds:now.__setitem__(0,now[0]+seconds)) as sleep:
        with model_role("writer"):
            router.complete(MESSAGES,schema=SCHEMA)
        with model_role("creative_reviewer",exclude={"qwen/qwen3.8-27b"},allow_reuse=True):
            router.complete(MESSAGES,schema=SCHEMA)
        sleep.assert_called_once_with(6.0)
    assert calls==["openai/gpt-oss-120b","qwen/qwen3.8-27b","qwen/qwen3.8-27b","openai/gpt-oss-120b"]


def test_network_failure_on_sibling_endpoint_does_not_skip_successful_writer():
    import requests
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        if model=="gemini-3.1-flash-lite":
            return response()
        if model=="gemini-3.6-flash":
            raise requests.Timeout()
        return response(404)
    router=Router({"GEMINI_API_KEY":"test","GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send,clock=lambda:0)
    with model_role("writer",prefer="gemini-3.1-flash-lite"):
        router.complete(MESSAGES,schema=SCHEMA)
    with model_role("creative_reviewer",exclude={"gemini-3.1-flash-lite"},allow_reuse=True) as role:
        router.complete(MESSAGES,schema=SCHEMA)
    assert "gemini-3.6-flash" in calls
    assert role["accepted"]==["gemini-3.1-flash-lite"]
    assert calls[-1]=="gemini-3.1-flash-lite"


def test_combined_editor_can_use_existing_small_fact_reviewer_before_cpu():
    from cloud_model_router import model_role
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        return response() if model=="openai/gpt-oss-20b" else response(429)
    router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_LOCAL_LLM":"1"},send)
    with patch("local_llm.complete_adaptive") as local:
        with model_role("creative_reviewer",exclude={"openai/gpt-oss-120b"},allow_reuse=True) as role:
            assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
        local.assert_not_called()
    assert role["accepted"]==["openai/gpt-oss-20b"]


def test_production_cpu_fallback_has_budget_even_when_cloud_deadline_is_consumed():
    from cloud_model_router import model_role
    now=[0.]
    def send(*a,**kw):
        now[0]+=81
        return response(503)
    router=Router({"GROQ_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_LOCAL_LLM":"1"},send,clock=lambda:now[0])
    with patch("local_llm.complete_adaptive",return_value='{"answer":"ok"}') as local:
        with model_role("creative_reviewer",allow_reuse=True) as role:
            assert json.loads(router.complete(MESSAGES,schema=SCHEMA))=={"answer":"ok"}
        assert local.call_args.kwargs["budget_seconds"]==240
        assert local.call_args.kwargs["max_tokens"]<=850
        assert local.call_args.kwargs["max_tiers"]==1
    assert role["accepted"]==["local-qwen"]


def test_explicit_shared_quota_skips_sibling_endpoints():
    from cloud_model_router import Router
    from types import SimpleNamespace
    calls=[]
    def send(url,**kw):
        model=kw["json"]["model"]
        calls.append(model)
        if model=="openai/gpt-oss-120b":
            return SimpleNamespace(status_code=429,headers={},json=lambda:{"error":{"message":"organization-wide shared quota"}})
        return response()
    router=Router({"GROQ_API_KEY":"test","GEMINI_API_KEY":"test","PURFFLE_RELIABLE_MODEL_PROFILE":"1"},send)
    router.complete(MESSAGES,schema=SCHEMA)
    assert calls==["openai/gpt-oss-120b","gemini-3.1-flash-lite"]


def test_compact_writer_empty_blocks_are_not_accepted_json():
    from simple_story import COMPACT_SCHEMA
    import pytest
    with pytest.raises(ModelError):
        validate_json('{"title":"Test","narration":["A complete line."," "]}',COMPACT_SCHEMA)
    assert validate_json('{"title":"Test","narration":["A complete line.","A second line."]}',COMPACT_SCHEMA)["title"]=="Test"
