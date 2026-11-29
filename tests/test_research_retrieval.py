from unittest.mock import Mock, patch
from types import SimpleNamespace
import json
import pytest
from research_fallback import research_queries, europe_pmc_sources, university_sources
from question_grounding import reference_relevant
from science_sources import discover_evidence, Evidence

ANT="How Does a Fungus Turn Ants Into Zombies?"
SHRIMP="How Can a Mantis Shrimp Produce a Flash of Light Underwater?"
class Response:
    status_code=200
    headers={}
    def __init__(self,body):
        self.body=body
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def iter_content(self,size):
        yield self.body if isinstance(self.body,bytes) else json.dumps(self.body).encode()

def test_reject_actual_wrong_source():
    assert not reference_relevant(SHRIMP,"List of light sources","Light is emitted by many different natural sources.")
    assert not reference_relevant(ANT,"Ant","Ants live in colonies and collect food.")
    assert research_queries(ANT)[0]=="Ophiocordyceps unilateralis"
    assert research_queries(SHRIMP)[0]=="mantis shrimp cavitation"

def test_ant_retrieval_uses_real_article_id_not_conversational_tokens():
    client=Mock()
    abstract=("A fungal parasite manipulates the behavior of carpenter ants. Fungal cells colonize muscle tissue while the brain is not invaded. ")*3
    client.get.return_value=Response({"resultList":{"result":[{"pmid":"29114054","title":"Fungal parasite networks in behaviorally manipulated ants","abstractText":abstract}]}})
    bundle=discover_evidence(ANT,session=client)
    assert bundle.sources[0]["url"]=="https://pubmed.ncbi.nlm.nih.gov/29114054/"
    assert "EXT_ID:29114054" in client.get.call_args_list[0].kwargs["params"]["query"]
    assert all("into" not in row.kwargs["params"]["query"] for row in client.get.call_args_list)

def test_university_actual_paragraph_not_metadata():
    client=Mock()
    text=("Mantis shrimp strikes produce cavitation bubbles. When the bubbles collapse, light, heat and sound are released. ")*3
    client.get.return_value=Response(("<html><p>"+text+"</p></html>").encode())
    result=university_sources(client,SHRIMP)
    assert result[0]["tier"]=="university_research"
    assert "light, heat and sound" in result[0]["excerpt"]
    assert not university_sources(client,SHRIMP,exclude_urls=[result[0]["url"]])

def test_full_failure_refreshes_reference_before_redraft(monkeypatch,tmp_path):
    from theme_story import draft_theme_story
    calls=[]
    report=tmp_path/"science.json"
    monkeypatch.setenv("SCIENCE_REPORT",str(report))
    story=SimpleNamespace(scenes=[SimpleNamespace(narration="A surprising fact explains this animal."),SimpleNamespace(narration="This mechanism explains the complete answer.")])
    old=Evidence(ANT,({"url":"https://old.example"},),"model_screened_reference")
    new=Evidence(ANT,({"url":"https://new.example"},),"model_screened_reference")
    studio=SimpleNamespace(llm=Mock(),draft=lambda *a,**k:(calls.append("draft") or (story,None,None)))
    def review(script,evidence,*a,**k):
        calls.append(evidence.sources[0]["url"])
        if evidence is old:
            report.write_text(json.dumps({"scene_checks":[{"scene":1,"supported":False,"reason":"wrong source"}]}))
            raise RuntimeError("science_claim_unverified: unsupported narration scene")
    palette=SimpleNamespace(items=[SimpleNamespace(duration=30)]*2)
    with patch("editorial_quality.assess",return_value={"state":"passed"}),patch("science_sources.screen_narration",side_effect=review),patch("science_sources.discover_evidence",return_value=new) as research,patch("science_sources.rejected_claim_feedback",return_value="repair"),patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"),patch("media_first.prepare_verified_palette",return_value=palette):
        draft_theme_story(studio,SimpleNamespace(language="en"),ANT,old)
    research.assert_called_once_with(ANT,"en",exclude_urls=["https://old.example"])
    assert calls==["draft","https://old.example","draft","https://new.example"]
