import os
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from editorial_quality import weighted_score,WEIGHTS
from parallel_stages import identity,load_candidates
from local_llm import WRITER_TEAM,MODELS,local_model_id
from production_checkpoint import write,signature

def test_weighted_score():
    assert sum(WEIGHTS.values())==100
    assert weighted_score({k:9 for k in WEIGHTS})==90
    assert weighted_score({k:10 if k=="hook" else 8 for k in WEIGHTS})==84

def test_parallel_artifacts_reject_tampering_and_wrong_topic(tmp_path):
    prompt={"question":"Why do lions roar?","language":"en","references":[]}
    draft={"title":"Why lions roar","narration":["A single roar can travel a long way.","Lions use it to communicate with their pride."]}
    tier=WRITER_TEAM[0]
    with patch.dict(os.environ,{"GITHUB_SHA":"test","GITHUB_RUN_ID":"1"}):
        record={"identity":identity(prompt),"tier":tier,"model_sha256":MODELS[tier][2],
                "accepted":[local_model_id(tier)],"draft":draft,"draft_sha256":signature(draft)}
        path=tmp_path/tier/"candidate.json"
        write(path,record)
        good,bad=load_candidates(tmp_path,prompt)
        assert good=={tier:draft} and len(bad)==2
        assert load_candidates(tmp_path,{**prompt,"question":"Other question"})[0]=={}
        record["draft"]["title"]="Tampered"
        write(path,record)
        assert load_candidates(tmp_path,prompt)[0]=={}


def test_targeted_sentence_repair_preserves_unrelated_sentences():
    from parallel_stages import repair_sentences
    old=SimpleNamespace(scenes=[SimpleNamespace(narration="One roar can trigger others. Lions mark exactly where the boundary lies."),
        SimpleNamespace(narration="Roaring strengthens the pride's bond.")])
    evidence=SimpleNamespace(sources=[{"id":"s","title":"Lions","url":"https://example.org","tier":"official_science","excerpt":"Roaring strengthens the pride's bond and lets other lions know of its domain."}])
    class LLM:
        def complete_json(self,system,user,schema):
            request=json.loads(user)
            assert len(request["editable"])==1
            assert "mark exactly" in request["editable"][0]["sentence"]
            return {"edits":[{"id":"1","sentence":"Roaring lets other lions know of their domain."}]}
    ledger=[{"scene":1,"claim":"mark exactly where the boundary lies","status":"unsupported_claim"}]
    repaired,_,_=repair_sentences(LLM(),"Why do lions roar?","en",evidence,(old,None,"writer"),ledger)
    assert repaired.scenes[0].narration=="One roar can trigger others. Roaring lets other lions know of their domain."
    assert repaired.scenes[1].narration==old.scenes[1].narration
    assert "mark exactly" in old.scenes[0].narration

def test_gptoss_reserved_for_retention_editor():
    from local_llm import team_review_order
    with patch.dict(os.environ,{"PURFFLE_PARALLEL_WRITER_DIR":"writers"}):
        order=["gemma426b","gptoss20b","qwen35","inkling2mini"]
        assert team_review_order(order,"creative_reviewer")[0]=="gptoss20b"
        assert "gptoss20b" not in team_review_order(order,"writer_selection_reviewer")
        assert team_review_order(order,"fact_reviewer")[0]=="qwen35"


def test_weighted_rank_uses_dimensions_and_explicit_tie_break():
    from simple_story import normalize_weighted_ranking,ranked_candidates
    import pytest
    ids=[{"id":"1"},{"id":"2"},{"id":"3"}]
    verdict={"winner":"2","ranking":[{"id":i,"eligible":True,"dimensions":{k:v for k in WEIGHTS}} for i,v in [("1","8"),("2","9"),("3","7")]]}
    normalize_weighted_ranking(verdict,ids)
    assert ranked_candidates(verdict,ids)[0]["id"]=="2"
    assert verdict["ranking"][0]["score"]==90
    low={"winner":"2","ranking":[{"id":i["id"],"eligible":True,"dimensions":{k:"1" for k in WEIGHTS}} for i in ids]}
    with pytest.raises(RuntimeError,match="low_quality"):
        normalize_weighted_ranking(low,ids)

def test_indexed_review_requires_all_sentences_and_does_not_invent_claims():
    import pytest
    from claim_ledger import indexed_verdict
    texts=["A lion can roar three miles.","Roaring identifies individuals. It strengthens the pride's bond."]
    passages={"p1":("source","A lion’s roar can be heard up to 3 miles (4.8 kilometers) away."),
              "p2":("source","It identifies individuals, strengthens the pride’s bond, and lets other lions know of the pride’s domain.")}
    sources=[{"id":"source","excerpt":" ".join(q for _,q in passages.values())}]
    def row(assertion,status,pids):
        return [{"assertion":assertion,"status":status,"passage_ids":pids,"reason":"Check against the exact excerpt."}]
    good={"exact_answer_supported":True,"reason":"Complete","central":{"sentence_id":"s2_1","passage_id":"p2"},
          "sentence_reviews":{"s1_1":row("range","supported",["p1"]),"s2_1":row("identity","supported",["p2"]),"s2_2":row("bond","supported",["p2"])}}
    result=indexed_verdict(good,texts,passages,sources,"Why do lions roar?")
    assert result["state"]=="passed" and len(result["claim_ledger"])==3
    assert result["claim_ledger"][2]["claim"]==texts[1].split(". ")[1]
    incomplete={**good,"sentence_reviews":{k:v for k,v in good["sentence_reviews"].items() if k!="s2_2"}}
    with pytest.raises(ValueError,match="sentence IDs"):
        indexed_verdict(incomplete,texts,passages,sources,"Why do lions roar?")
    bad={**good,"sentence_reviews":{**good["sentence_reviews"],"s2_2":row("bond","unsupported_claim",[])}}
    result=indexed_verdict(bad,texts,passages,sources,"Why do lions roar?")
    assert result["state"]=="rejected" and result["failure_category"]=="unsupported_claim"
    assert result["claim_ledger"][2]["status"]=="unsupported_claim"

def test_prior_run_recovery_identity_bound_to_old_run():
    from parallel_stages import origin
    import pytest
    env={"PURFFLE_RECOVERY_RUN_ID":"47385631666","PURFFLE_RECOVERY_SHA":"a"*40,"PURFFLE_PARALLEL_STAGE":"editor"}
    with patch.dict(os.environ,env):
        assert origin()=={"revision":"a"*40,"run_id":"47385631666"}
    with patch.dict(os.environ,{**env,"PURFFLE_PARALLEL_STAGE":"writer"}):
        with pytest.raises(ValueError):
            origin()


def test_practical_editor_is_style_only_and_keeps_real_scores(monkeypatch):
    from editorial_quality import assess,WEIGHTS
    from types import SimpleNamespace
    from science_sources import Evidence
    monkeypatch.setenv("PURFFLE_SCIENCE_POLICY","practical")
    monkeypatch.setenv("PURFFLE_PARALLEL_WRITER_DIR","writers")
    class LLM:
        def complete_json(self,system,user,schema):
            assert "different reviewer independently checks factual accuracy" in system
            return {"scores":{k:"9" for k in WEIGHTS},"has_concrete_surprise":True,"revision":""}
    screenplay=SimpleNamespace(scenes=[SimpleNamespace(narration="A roar can reach three miles."),SimpleNamespace(narration="It is a lion's calling card.")])
    result=assess(LLM(),"Why do lions roar?","en",screenplay,Evidence("Why do lions roar?",(),"model_screened_reference"),audience_first=True)
    assert result["fact_review_pending"] is True
    assert result["state"]=="revision_required"
    assert result["no_unsupported_or_misleading_claims"] is False
    assert result["scores"]["hook"]==9

def test_practical_policy_keeps_material_fact_gate(monkeypatch):
    from claim_ledger import audit_indexed
    from types import SimpleNamespace
    from science_sources import Evidence
    monkeypatch.setenv("PURFFLE_SCIENCE_POLICY","practical")
    evidence=Evidence("Why do lions roar?",({"id":"s","excerpt":"Lions use their roar to identify individuals and communicate."},),"model_screened_reference")
    class LLM:
        def complete_json(self,system,user,schema):
            import json
            assert "not a research-paper standard" in system
            assert "Reject materially misleading claims" in system
            data=json.loads(user)
            pid=data["literal_passages"][0]["id"]
            return {"exact_answer_supported":False,"reason":"The claimed mechanism is invented.",
                    "sentence_reviews":{"s1_1":[{"assertion":"paralyzes prey","status":"unsupported_claim","passage_ids":[],"reason":"No source establishes paralysis."}]},
                    "central":{"sentence_id":"none","passage_id":"none"}}
    review=audit_indexed(LLM(),"Why do lions roar?",SimpleNamespace(scenes=[SimpleNamespace(narration="Lions roar to paralyze prey.")]),evidence)
    assert review["state"]=="rejected" and review["science_policy"]=="practical"
