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
    api_calls = [row for row in client.get.call_args_list if "params" in row.kwargs]
    assert "EXT_ID:29114054" in api_calls[0].kwargs["params"]["query"]
    assert all("into" not in row.kwargs["params"]["query"] for row in api_calls)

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


def test_ant_university_reference_and_exclusion():
    client = Mock()
    paragraph = ("The fungus invades muscle fibers in carpenter ants but not the brain. "
                 "Infected ants climb vegetation and bite into leaves before dying. "
                 "How the parasite coordinates the behavior is not fully understood.")
    client.get.return_value = Response(("<html><p>" + paragraph + "</p></html>").encode())
    rows = university_sources(client, ANT)
    assert rows[0]["url"].startswith("https://www.psu.edu/")
    assert "not the brain" in rows[0]["excerpt"]
    assert "not fully understood" in rows[0]["excerpt"]
    assert university_sources(client, ANT, exclude_urls=[rows[0]["url"]]) == []

def test_topic_mismatch_rewrites_without_discarding_sources(monkeypatch, tmp_path):
    from theme_story import draft_theme_story
    from science_sources import review_feedback
    monkeypatch.setenv("SCIENCE_REPORT", str(tmp_path / "science.json"))
    story = SimpleNamespace(scenes=[SimpleNamespace(narration="The fungus invades ant muscles."),
                                   SimpleNamespace(narration="The full mechanism remains uncertain.")])
    original = Evidence(ANT, ({"url": "https://original.example"},), "model_screened_reference")
    feedbacks = []
    def draft(*a, **k):
        feedbacks.append(review_feedback())
        return story, None, None
    studio = SimpleNamespace(llm=Mock(), draft=draft)
    palette = SimpleNamespace(items=[SimpleNamespace(duration=30)]*2)
    with patch("science_sources.screen_narration", side_effect=[RuntimeError("science_claim_unverified: unsupported narration scene (topic mismatch)"), None]), patch("science_sources.discover_evidence") as research, patch("science_sources.rejected_claim_feedback", return_value=""), patch("editorial_quality.assess", return_value={"state":"passed"}), patch("science_fact_guard.validate_unsourced_quantities"), patch("retention_storyboard.audit_storyboard"), patch("short_recovery.save_reviewed_script"), patch("media_first.prepare_verified_palette", return_value=palette):
        draft_theme_story(studio, SimpleNamespace(language="en"), ANT, original)
    research.assert_not_called()
    assert len(feedbacks) == 2 and "ANSWER THE EXACT QUESTION" in feedbacks[1]
    report = json.loads((tmp_path / "editorial-quality-report.json").read_text())
    assert report["attempts"][0]["state"] == "pre_editorial_rejected"
    assert report["selected_attempt"] == 2
