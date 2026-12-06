import long_discovery_lab as d
import pytest

def sample_plan():
    return {"discoveries":[
        {"source_id":"r1","exact_quote":"lions   hunt","discovery":"Hunting","why_interesting":"Real behavior"},
        {"source_id":"r1","exact_quote":"lions fly","discovery":"Fabrication","why_interesting":"Not evidence"}],
        "hooks":{"contrast":"Fast but patient.","observation":"One hunt.","question":"Why wait?"},
        "chosen_hook":"contrast",
        "curiosity_chain":[{"question":"Why wait?","answer":"Ambush.","next_question":"Why groups?","source_id":"r1"}],
        "payoff":"Timing matters."}

def test_plan_only_grounded_quotes_become_evidence():
    refs=[{"id":"r1","excerpt":"Some lions hunt at night."}]
    result=d.grounded_plan(sample_plan(),refs)
    assert len(result["discoveries"])==1
    assert result["advisories"][0]["type"]=="unmatched_quote"
    assert result["chosen_hook"]=="contrast"
    assert result["curiosity_chain"][0]["next_question"]=="Why groups?"

def test_planning_advisories_do_not_create_a_score_gate():
    raw=sample_plan()
    raw["discoveries"]=[]
    raw["curiosity_chain"]=[]
    raw["hooks"]=dict.fromkeys(d.HOOKS,"Same")
    result=d.grounded_plan(raw,[{"id":"r1","excerpt":"Some lions hunt at night."}])
    assert len(result["advisories"])==3

def test_author_payload_preserves_evidence_and_excludes_old_narration():
    refs=[{"id":"r1","excerpt":"Some lions hunt at night."}]
    prepared={"scope":{"topic":"Why lions hunt?","language":"en"},"references":refs,
              "plan":d.grounded_plan(sample_plan(),refs),"baseline":"Old story","previous_candidate":{"story":"Old candidate"}}
    payload=d.author_payload(prepared)
    assert payload["references"]==refs
    assert "baseline" not in payload and "previous_candidate" not in payload
    assert len(payload["creative_preparation"]["discoveries"])==1
    assert payload["creative_preparation"]["chosen_hook"]=="contrast"
