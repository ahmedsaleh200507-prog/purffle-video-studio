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
