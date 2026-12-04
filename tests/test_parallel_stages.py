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
