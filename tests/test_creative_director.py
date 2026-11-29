import json
from types import SimpleNamespace
import pytest
from creative_director import choose, enabled
from retention_storyboard import EDITORIAL_PRIORITIES

def script(*texts):
    return SimpleNamespace(scenes=[SimpleNamespace(narration=t) for t in texts])

def test_disabled_default(monkeypatch):
    monkeypatch.delenv("PURFFLE_CREATIVE_COMPARE",raising=False)
    assert not enabled()

def test_weighted_comparison():
    def review(*args):
        return {"ratings":[{"candidate":2,**{k:80 for k in EDITORIAL_PRIORITIES}},
                            {"candidate":1,**{k:60 for k in EDITORIAL_PRIORITIES}}]}
    result=choose(SimpleNamespace(complete_json=review),"cats","en",
                  [script("one"),script("two")])
    assert result["state"]=="compared"
    assert result["selected"]==2
    assert result["candidates"][1]["weighted_score"]==80

@pytest.mark.parametrize("ratings",[[],[{"candidate":1}],None])
def test_bad_comparison_keeps_first(ratings):
    result=choose(SimpleNamespace(complete_json=lambda *a:{"ratings":ratings}),
                  "cats","en",[script("one"),script("two")])
    assert result["state"]=="comparison_unavailable"
    assert result["selected"]==1

def test_single_candidate_does_not_call_model():
    result=choose(None,"cats","en",[script("one")])
    assert result["state"]=="single_screened_candidate"

@pytest.mark.parametrize("reject_second",[False,True])
def test_hybrid_only_compares_screened_drafts_and_keeps_winner_proof(tmp_path,monkeypatch,reject_second):
    import media_first
    import science_sources
    from hybrid_studio import draft_from_verified_footage
    from media_first import VerifiedPalette
    from science_sources import Evidence
    monkeypatch.setenv("PURFFLE_CREATIVE_COMPARE","1")
    path=tmp_path/"science-report.json"
    monkeypatch.setenv("SCIENCE_REPORT",str(path))
    topic="Why Do Cats Stare at Nothing?"
    evidence=Evidence(topic,({"id":"1","title":"test","url":"https://example.org","excerpt":"Cats may detect faint sounds."},),"model_screened_reference")
    palette=VerifiedPalette(topic,[{},{}],[SimpleNamespace(duration=12),SimpleNamespace(duration=12)],set(),[])
    monkeypatch.setattr(media_first,"prepare_verified_palette",lambda *a,**k:palette)
    drafts=[script("Your cat may hear something you cannot.","A faint sound can explain that mysterious stare."),
            script("That silent room may not be silent.","Your cat might be listening to faint sounds.")]
    iterator=iter(drafts)
    events=[]
    def review(s,*a,path=None,**kw):
        i=drafts.index(s)+1
        events.append(i)
        path.write_text(json.dumps({"draft":i}))
        if reject_second and i==2:
            raise RuntimeError("science_claim_unverified: unsupported narration scene")
    monkeypatch.setattr(science_sources,"screen_narration",review)
    def compare(*a):
        assert events==[1,2] and not reject_second
        return {"ratings":[{"candidate":1,**{k:50 for k in EDITORIAL_PRIORITIES}},
                            {"candidate":2,**{k:90 for k in EDITORIAL_PRIORITIES}}]}
    studio=SimpleNamespace(llm=SimpleNamespace(complete_json=compare),
                           draft=lambda *a,**k:(next(iterator),"pick","writer"))
    result=draft_from_verified_footage(studio,SimpleNamespace(language="en"),topic,evidence)
    expected=1 if reject_second else 2
    assert result[1] is drafts[expected-1]
    assert json.loads(path.read_text())["draft"]==expected
    assert json.loads((tmp_path/"creative-director-report.json").read_text())["selected_draft_attempt"]==expected
