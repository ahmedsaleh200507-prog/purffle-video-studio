import unittest
from unittest.mock import patch
from types import SimpleNamespace
from long_llm import get_long_client
from local_llm import enabled,local_completion

class LocalLLMTests(unittest.TestCase):
    def test_disabled_default(self):
        self.assertFalse(enabled({}))
    def test_no_keys_local_only(self):
        c=get_long_client(environ={"PURFFLE_LOCAL_LLM":"1"})
        with patch("local_llm.local_completion",return_value="local") as call:
            self.assertEqual(c.chat.completions.create(messages=[]),"local")
            call.assert_called_once()
    def test_cloud_errors_route_local(self):
        error=RuntimeError("quota")
        error.status_code=429
        groq=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(error))))
        c=get_long_client(groq=groq,environ={"PURFFLE_LOCAL_LLM":"1","GEMINI_API_KEY":"test"},
            post=lambda *a,**kw: SimpleNamespace(status_code=503))
        with patch("local_llm.local_completion",return_value="local") as call:
            self.assertEqual(c.chat.completions.create(messages=[]),"local")
            call.assert_called_once()
    def test_schema_preserved(self):
        schema={"type":"object"}
        with patch("local_llm.complete_adaptive") as q:
            q.return_value='{"ok":true}'
            result=local_completion(messages=[],response_format={"type":"json_schema","json_schema":{"schema":schema}})
            self.assertEqual(result.choices[0].message.content,'{"ok":true}')
            self.assertEqual(q.call_args.kwargs["schema"],schema)
    def test_default_is_quality(self):
        from local_llm import complete_adaptive
        with patch.dict("os.environ",{"PURFFLE_LOCAL_QUALITY":"1"}), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
            q.return_value.complete.return_value='{"ok":true}'
            self.assertEqual(complete_adaptive([]),'{"ok":true}')
            q.assert_called_once_with("quality")
    def test_quality_selection_and_schema(self):
        from local_llm import complete_adaptive
        with patch.dict("os.environ",{"PURFFLE_LOCAL_QUALITY":"1"}), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
            q.return_value.complete.return_value='{"ok":true}'
            self.assertEqual(complete_adaptive([],prefer="quality"),'{"ok":true}')
            q.assert_called_once_with("quality")
    def test_quality_failure_falls_back_to_fast(self):
        from local_llm import complete_adaptive
        with patch.dict("os.environ",{"PURFFLE_LOCAL_QUALITY":"1"}), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
            q.side_effect=[SimpleNamespace(complete=lambda *a,**k: (_ for _ in ()).throw(RuntimeError("failed"))),
                           SimpleNamespace(complete=lambda *a,**k:'{"ok":true}')]
            self.assertEqual(complete_adaptive([],prefer="quality"),'{"ok":true}')
            self.assertEqual([x.args for x in q.call_args_list],[("quality",),("fast",)])

    def test_keyless_candidates_opt_in(self):
        from local_llm import complete_adaptive, MODELS
        for tier in ("smollm", "granite", "qwen35", "gemma4e4b", "gemma412b", "gptoss20b", "gemma426b", "gemma412b_q5", "qwen38_27b", "bonsai27b", "ornith9b", "muse30b", "glm47flash", "nanbeige3b", "inkling2mini", "bonsai25_27b", "nanbeige43_33b", "spark26_4b", "lfm25_24b", "k2horizon7b", "k2horizon32b", "k2mova36b", "gemma431b", "qwen35_35b", "qwen3_30b_instruct", "qwen3_32b", "qwen36_27b", "qwen3_30b", "gemma327b"):
            with self.subTest(tier=tier), patch.dict("os.environ",{"PURFFLE_LOCAL_PRIMARY":tier,"PURFFLE_LOCAL_QUALITY":"0"},clear=True), patch("local_llm._FAILED",set()), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
                q.return_value.complete.return_value='{"ok":true}'
                self.assertEqual(complete_adaptive([],prefer="fast",max_tiers=1),'{"ok":true}')
                q.assert_called_once_with(tier)
                self.assertEqual(len(MODELS[tier][2]),64)

    def test_candidate_failure_can_fall_back_to_existing_qwen(self):
        from local_llm import complete_adaptive
        with patch.dict("os.environ",{"PURFFLE_LOCAL_PRIMARY":"granite","PURFFLE_LOCAL_QUALITY":"0"},clear=True), patch("local_llm._FAILED",set()), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
            q.side_effect=[SimpleNamespace(complete=lambda *a,**k: (_ for _ in ()).throw(RuntimeError("failed"))),SimpleNamespace(complete=lambda *a,**k:'{"ok":true}')]
            self.assertEqual(complete_adaptive([],prefer="fast"),'{"ok":true}')
            self.assertEqual([x.args for x in q.call_args_list],[("granite",),("fast",)])

    def test_large_models_have_bounded_context(self):
        from local_llm import context_size
        self.assertEqual(context_size("gptoss20b"),2048)
        self.assertEqual(context_size("gemma426b"),2048)
        self.assertEqual(context_size("qwen38_27b"),2048)
        for tier in ("bonsai27b","muse30b","glm47flash","inkling2mini","bonsai25_27b","nanbeige43_33b","lfm25_24b","k2horizon32b","k2mova36b","gemma431b","qwen35_35b","qwen3_30b_instruct","qwen3_32b","qwen36_27b","qwen3_30b","gemma327b"):
            self.assertEqual(context_size(tier),2048)
        for tier in ("ornith9b","nanbeige3b","spark26_4b","k2horizon7b"):
            self.assertEqual(context_size(tier),4096)
        self.assertEqual(context_size("gemma412b_q5"),4096)
        self.assertEqual(context_size("fast"),8192)

    def test_large_model_disk_guard(self):
        from local_llm import check_heavy_disk
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with patch("shutil.disk_usage",return_value=SimpleNamespace(free=2*1024**3)):
                with self.assertRaisesRegex(RuntimeError,"Insufficient free disk"):
                    check_heavy_disk(Path(root),Path(root)/"model.gguf",11*1024**3)

    def test_efficient_order_compact_and_complex(self):
        from local_llm import efficient_order
        self.assertEqual(efficient_order("quality",256),["fast","quality"])
        self.assertEqual(efficient_order("quality",1200),["quality","fast"])
        self.assertEqual(efficient_order("fast",1200),["fast","quality"])

    def test_efficient_order_reuses_warm_model(self):
        from local_llm import efficient_order
        self.assertEqual(efficient_order("fast",256,warm="quality"),["quality","fast"])
        self.assertEqual(efficient_order("quality",1200,warm="fast"),["quality","fast"])

    def test_efficient_order_only_cached_alternatives_and_no_heavy_models(self):
        from local_llm import efficient_order
        self.assertEqual(efficient_order("fast",256,cached={"granite","gemma426b","gptoss20b"}),
                         ["fast","quality","granite"])
        self.assertEqual(efficient_order("quality",1200,warm="qwen35"),["qwen35","quality","fast"])

    def test_quota_free_profile_excludes_failed_and_unverified(self):
        from local_llm import quota_free_order,MODELS
        for tier in ("nanbeige3b","k2mova36b","glm47flash","muse30b"):
            self.assertNotIn(tier,quota_free_order([],300,role="writer",warm=tier,cached=MODELS,primary=tier))
        self.assertEqual(quota_free_order([],300,role="writer")[:2],["quality","gemma4e4b"])
        self.assertEqual(quota_free_order([],300,role="fact_reviewer",warm="quality",excluded={"local:quality"})[0],"gemma4e4b")
        self.assertEqual(quota_free_order([],300,warm="fast")[0],"fast")
        self.assertEqual(quota_free_order([],300,role="writer",cached={"qwen35_35b"})[0],"qwen35_35b")
        self.assertNotIn("qwen35_35b",quota_free_order([{"content":"x"*4000}],300,role="writer",cached={"qwen35_35b"}))
        self.assertNotIn("gemma412b_q5",quota_free_order([],300,role="fact_reviewer",cached={"gemma412b_q5"},excluded={"local:gemma412b"}))
        self.assertEqual(quota_free_order([],300,role="fact_reviewer",excluded={"local-qwen"}),[])
        self.assertTrue(quota_free_order([],300,role="fact_reviewer",excluded={"local-qwen"},allow_reuse=True))

    def test_ranked_profile_downloads_top_models_and_preserves_independence(self):
        from local_llm import ranked_order,TOP100_ROUTINE,ranked_context_size
        self.assertEqual(len(TOP100_ROUTINE),10)
        self.assertEqual(ranked_order([],300,role="writer")[0],"qwen35_35b")
        self.assertEqual(ranked_order([],300,role="creative_reviewer",warm="qwen35_35b",excluded={"local:qwen35_35b"})[0],"gemma426b")
        self.assertEqual(ranked_order([],300,role="writer",warm="qwen3_30b_instruct")[0],"qwen3_30b_instruct")
        self.assertEqual(ranked_order([],300,warm="fast")[0],"fast")
        # Characters are not tokens; actual local tokenizer decides fit.
        self.assertEqual(ranked_order([{"content":"x"*20000}],300,role="writer")[0],"qwen35_35b")
        self.assertEqual(ranked_context_size("qwen35_35b"),8192)
        self.assertNotIn("fast",ranked_order([],300,role="writer"))
        self.assertIn("gemma327b",ranked_order([],300,role="writer"))
        self.assertNotIn("glm47flash",ranked_order([],300,role="writer"))

    def test_ranked_actual_tokenizer_context_guard(self):
        from local_llm import LocalQwen
        worker=LocalQwen("qwen35_35b")
        worker.context=8192
        worker.port=12345
        payload={"messages":[{"role":"user","content":"unchanged evidence"}],"max_tokens":512}
        with patch("time.monotonic",return_value=0):
            session=SimpleNamespace(post=lambda *a,**k: SimpleNamespace(
                raise_for_status=lambda:None,json=lambda:{"prompt":"formatted","tokens":[0]*2000}))
            worker.check_request_context(session,payload,100)
            session.post=lambda *a,**k: SimpleNamespace(
                raise_for_status=lambda:None,json=lambda:{"prompt":"formatted","tokens":[0]*8000})
            with self.assertRaisesRegex(RuntimeError,"local_context_overflow"):
                worker.check_request_context(session,payload,100)

    def test_ranked_disk_does_not_evict_user_cache(self):
        from local_llm import prepare_ranked_disk,MODELS
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/(MODELS["gemma426b"][0]+".gguf")
            path.write_bytes(b"test")
            with patch.dict("os.environ",{"GITHUB_ACTIONS":"false","PURFFLE_EVICT_RUNNER_WEIGHTS":"1"},clear=True),patch("shutil.disk_usage",return_value=SimpleNamespace(free=0)):
                with self.assertRaisesRegex(RuntimeError,"Insufficient free disk"):
                    prepare_ranked_disk(Path(root),"qwen35_35b")
            self.assertTrue(path.exists())

    def test_efficient_profile_is_opt_in(self):
        from local_llm import complete_adaptive
        with patch.dict("os.environ",{"PURFFLE_LOCAL_PROFILE":"efficient"},clear=True), patch("local_llm._FAILED",set()), patch("local_llm._INSTANCE",None), patch("local_llm.instance") as q:
            q.return_value.complete.return_value='{"ok":true}'
            self.assertEqual(complete_adaptive([],max_tokens=256,max_tiers=1),'{"ok":true}')
            q.assert_called_once_with("fast")

    def test_language_sensitive_candidates_preserve_input_and_stabilize(self):
        from local_llm import prepare_local_request
        original=[{"role":"system","content":"Write German narration and English queries."},
                  {"role":"user","content":"Quote this exact source: Ocean waves."}]
        for tier in ("granite","gemma4e4b","nanbeige3b"):
            with self.subTest(tier=tier):
                messages,temp=prepare_local_request(tier,original,.3)
                self.assertEqual(temp,0.)
                self.assertIn("output language for each field",messages[0]["content"])
                self.assertIn("literal source quotations",messages[0]["content"])
                self.assertEqual(messages[1],original[1])
                self.assertEqual(original[0]["content"],"Write German narration and English queries.")

    def test_language_sensitive_candidates_add_missing_system(self):
        from local_llm import prepare_local_request
        messages,temp=prepare_local_request("granite",[{"role":"user","content":"Deutsch"}],.2)
        self.assertEqual(messages[0]["role"],"system")
        self.assertEqual(messages[1]["content"],"Deutsch")
        self.assertEqual(temp,0.)

    def test_model_specific_structured_generation_workarounds(self):
        from local_llm import model_server_args,model_generation_options
        for tier in ("nanbeige3b","nanbeige43_33b"):
            self.assertEqual(model_server_args(tier),["--no-jinja","--chat-template","chatml"])
        self.assertEqual(model_server_args("muse30b"),["--reasoning-budget","32"])
        self.assertEqual(model_server_args("inkling2mini"),["--reasoning-budget","96"])
        self.assertEqual(model_generation_options("inkling2mini",64),{"chat_template_kwargs":{"reasoning_effort":"none"},"max_tokens":192})
        for tier in ("bonsai27b","bonsai25_27b"):
            self.assertEqual(model_generation_options(tier,64)["reasoning_effort"],"none")
            self.assertFalse(model_generation_options(tier,64)["chat_template_kwargs"]["enable_thinking"])
        self.assertEqual(model_generation_options("muse30b",64),{"chat_template_kwargs":{"reasoning_strength":"low"},"max_tokens":128})
        self.assertEqual(model_generation_options("muse30b",4500)["max_tokens"],4500)
        for tier in ("fast","quality","qwen38_27b","gptoss20b"):
            self.assertEqual(model_server_args(tier),[])
            self.assertEqual(model_generation_options(tier,64),{})

    def test_second_round_candidate_settings(self):
        from local_llm import model_server_args,model_generation_options,model_read_timeout,prepare_local_request
        for tier in ("k2horizon7b","k2horizon32b"):
            self.assertEqual(model_server_args(tier),["--reasoning-budget","96"])
            self.assertEqual(model_generation_options(tier,64),{"chat_template_kwargs":{"reasoning_effort":"low"},"max_tokens":192})
        self.assertEqual(model_server_args("k2mova36b"),["--reasoning-budget","256"])
        self.assertEqual(model_generation_options("k2mova36b",64),{"chat_template_kwargs":{"reasoning_effort":"medium"},"max_tokens":384})
        self.assertEqual(model_server_args("qwen3_30b"),["--reasoning-budget","64"])
        self.assertEqual(model_generation_options("qwen3_30b",64),{"chat_template_kwargs":{"enable_thinking":False},"max_tokens":320})
        self.assertEqual(model_generation_options("qwen3_30b",4500)["max_tokens"],4500)
        self.assertEqual(model_server_args("lfm25_24b"),["--reasoning-budget","96"])
        self.assertEqual(model_generation_options("lfm25_24b",64),{"max_tokens":192,"top_k":50,"repeat_penalty":1.05})
        self.assertEqual(model_generation_options("spark26_4b",64),{"chat_template_kwargs":{"enable_thinking":False}})
        self.assertEqual(model_read_timeout("muse30b"),600)
        self.assertEqual(model_read_timeout("fast"),235)
        source=[{"role":"system","content":"Answer in German."},{"role":"user","content":"Check this calculation."}]
        messages,temp=prepare_local_request("nanbeige3b",source,.2)
        self.assertIn("Check arithmetic carefully",messages[0]["content"])
        self.assertEqual(messages[1],source[1])
        self.assertEqual(source[0]["content"],"Answer in German.")

    def test_other_models_keep_temperature_and_instructions(self):
        from local_llm import prepare_local_request
        original=[{"role":"user","content":"Test"}]
        for tier in ("fast","quality","qwen35","gemma412b","smollm","gptoss20b"):
            messages,temp=prepare_local_request(tier,original,.3)
            self.assertEqual(messages,original)
            self.assertEqual(temp,.3)

if __name__=="__main__": unittest.main()


def test_bounded_cpu_failure_never_loads_second_model(monkeypatch):
    from local_llm import complete_adaptive
    import local_llm
    import pytest
    monkeypatch.setattr(local_llm,"_INSTANCE",None)
    monkeypatch.setattr(local_llm,"_FAILED",set())
    monkeypatch.setenv("PURFFLE_LOCAL_QUALITY","1")
    with patch("local_llm.instance") as q:
        q.return_value.complete.side_effect=RuntimeError("deadline")
        with pytest.raises(RuntimeError,match="unavailable"):
            complete_adaptive([],prefer="fast",budget_seconds=75,max_tiers=1)
        q.assert_called_once_with("fast")
        assert q.return_value.complete.call_args.kwargs["deadline"]>0
        assert "fast" in local_llm._FAILED


def test_cold_cpu_model_gets_separate_bounded_setup_only_on_demand(monkeypatch,tmp_path):
    import local_llm
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    monkeypatch.setenv("PURFFLE_LAZY_LOCAL_DOWNLOAD","1")
    monkeypatch.setenv("PURFFLE_LOCAL_QUALITY","0")
    monkeypatch.setattr(local_llm,"_FAILED",set())
    worker=SimpleNamespace(process=None,root=tmp_path,model="test-model",
        start=Mock(),complete=Mock(return_value='{"ok":true}'))
    with patch("local_llm.instance",return_value=worker):
        assert local_llm.complete_adaptive([],prefer="fast",budget_seconds=75,max_tiers=1)=='{"ok":true}'
    worker.start.assert_called_once()
    worker.complete.assert_called_once()


def test_retention_role_priority_beats_warm_model_and_respects_exclusions(monkeypatch):
    from local_llm import ranked_order,team_review_order
    monkeypatch.setenv("PURFFLE_WRITER_TEAM","1")
    monkeypatch.setenv("PURFFLE_RETENTION_MODEL_ROLES","1")
    assert ranked_order([],300,role="writer",warm="qwen35_35b")[0]=="gemma412b"
    assert ranked_order([],300,role="writer",excluded={"local:gemma412b"})[0]=="qwen35_35b"
    fact=ranked_order([],300,role="fact_reviewer",warm="qwen35_35b",excluded={"local:gemma412b"})
    assert team_review_order(fact,"fact_reviewer")[0]=="qwen38_27b"
    assert "gemma412b" not in fact
    independent=ranked_order([],300,role="fact_reviewer",excluded={"local:qwen38_27b"})
    assert "qwen38_27b" not in team_review_order(independent,"fact_reviewer")
    creative=ranked_order([],300,role="creative_reviewer",warm="qwen38_27b")
    assert team_review_order(creative,"creative_reviewer")[0]=="gemma426b"
