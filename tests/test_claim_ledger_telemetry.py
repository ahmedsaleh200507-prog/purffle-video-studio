import json
from types import SimpleNamespace
import pytest
from claim_ledger import validate
from model_telemetry import Attempt

TEXTS=["The roar signals territory. Its range depends on conditions.","The roar helps lions communicate."]
PASSAGES={"p1":("source1","Lions roar to advertise territory."),
          "p2":("source2","Audible range varies with environmental conditions."),
          "p3":("source1","Roaring supports communication within the pride.")}

def rows():
    return [
        {"scene":1,"claim":"The roar signals territory.","status":"supported","passage_ids":["p1"],"context":""},
        {"scene":1,"claim":"Its range depends on conditions.","status":"supported","passage_ids":["p2"],"context":"Range not guaranteed"},
        {"scene":2,"claim":"The roar helps lions communicate.","status":"supported","passage_ids":["p3"],"context":""}]

def test_literal_claim_and_evidence_roundtrip():
    result=validate(rows(),TEXTS,PASSAGES,passed=True)
    assert [r["claim_id"] for r in result]==[1,2,3]
    assert result[1]["evidence"][0]["source_id"]=="source2"
    assert result[1]["evidence"][0]["quote"]==PASSAGES["p2"][1]

@pytest.mark.parametrize("mutate",[
    lambda r:r.pop(1),
    lambda r:r.pop(2),
    lambda r:r[0].update(passage_ids=["fake"]),
    lambda r:r[0].update(claim="Lions roar to paralyze prey."),
    lambda r:r[0].update(status="unsupported_claim"),
    lambda r:r[0].update(passage_ids=[]),
])
def test_bad_positive_ledger_fails_closed(mutate):
    draft=rows()
    mutate(draft)
    with pytest.raises(ValueError):
        validate(draft,TEXTS,PASSAGES,passed=True)

def test_rejected_claim_keeps_real_evidence_and_reason():
    draft=rows()
    draft[0].update(status="citation_mismatch",context="Old anchor was anatomical; actual evidence concerns territorial signaling.")
    assert validate(draft,TEXTS,PASSAGES)[0]["status"]=="citation_mismatch"

def test_attempt_telemetry_has_no_prompt_or_credentials(monkeypatch,tmp_path):
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science-report.json"))
    attempt=Attempt("test-tier","writer",tmp_path,lambda:SimpleNamespace(process=None))
    attempt.finish("failed","ReadTimeout")
    row=json.loads((tmp_path/"model-attempts.jsonl").read_text())
    assert row["model"]=="test-tier" and row["category"]=="ReadTimeout"
    assert row["wall_seconds"]>=0 and row["before"]["disk_free_mib"]>0
    assert "prompt" not in row and "api_key" not in row
