"""Use pinned upstream normalization and real autonomous story orchestration."""
import json
from types import SimpleNamespace
import pytest

def test_real_normalizer_cleans_before_review():
    from v9_quality import canonical_spoken_lines
    from purffle_shorts import script
    blocks=[{"narration":"Ice can look white—but not every iceberg looks white."},
            {"narration":"  Ice absorbs red light.   Blue light travels through ice. "}]
    lines=canonical_spoken_lines(blocks)
    normalized=script.normalize({"scenes":[{"narration":line} for line in lines]},"ice","facts","en")
    assert [s.narration for s in normalized.scenes]==lines
    assert "—" not in lines[0]

def test_real_autonomous_draft_reviews_clean_speech(monkeypatch,tmp_path):
    import autonomous_shorts as shorts
    import autonomous_editorial as editorial
    import science_sources
    from cloud_model_router import _ROLE
    from v9_quality import canonical_spoken_lines,retention_words_ok
    monkeypatch.setenv("PURFFLE_V9_PILOT","1")
    monkeypatch.setenv("PURFFLE_V93_RETENTION","1")
    monkeypatch.setenv("SCIENCE_REPORT",str(tmp_path/"science.json"))
    monkeypatch.setenv("PURFFLE_REVIEWED_SCRIPT",str(tmp_path/"reviewed.json"))
    raw_lines=[
        "Ice can look white—but a glacier can also reveal a surprising blue color when you see its ice.",
        "The secret is how ice handles light. Ice absorbs red light more strongly, leaving more blue light visible.",
        "Air bubbles scatter light and can make snow or ice appear white rather than the deep blue of dense ice.",
        "So that blue color is a clue to how light moves through the ice and which colors are left."
    ]
    blocks=[{"narration":line,"passages":["p1"]} for line in raw_lines]
    expected=canonical_spoken_lines(blocks)
    assert retention_words_ok(expected)
    evidence=science_sources.Evidence("Why are icebergs blue?",({"id":"s1","title":"Fixture","url":"https://example.org","excerpt":"Ice absorbs red light, leaving blue light visible. Air bubbles scatter light."},),shorts.METHOD)
    monkeypatch.setattr(science_sources,"literal_source_passages",lambda *a,**kw:{"p1":("s1",evidence.sources[0]["excerpt"])})
    monkeypatch.setattr("writer_preflight.language_issues",lambda *a,**kw:[])
    monkeypatch.setattr("science_fact_guard.validate_unsourced_quantities",lambda *a,**kw:None)
    monkeypatch.setattr(editorial,"review",lambda *a,**kw:{"state":"reviewed","weighted_score":90,"scores":{k:9 for k in editorial.WEIGHTS}})
    checks=[]
    targets=[]
    measured=[]
    def complete(system,user,schema):
        role=_ROLE.get()
        if role["role"]=="writer":
            targets.append(json.loads(user)["word_target"])
            model=next(m for m in ("local:quality","local:qwen35","local:gemma4e4b") if m not in role["exclude"])
            role["accepted"].append(model)
            return {"title":"Blue ice","blocks":blocks}
        payload=json.loads(user)
        checks.append([b["narration"] for b in payload["blocks"]])
        model=next(m for m in ("local:gemma4e4b","local:fast","local:qwen35","local:quality") if m not in role["exclude"])
        role["accepted"].append(model)
        return {"supported":True,"answers_question":True,"reason":"fixture approval only"}
    studio=SimpleNamespace(llm=SimpleNamespace(complete_json=complete))
    def probe(candidate):
        measured.append(candidate.narration)
        return 22.984 if len(measured)==1 else 32.0
    result=shorts.draft(studio,SimpleNamespace(language="en"),"Why are icebergs blue?",evidence,tmp_path,word_limit=75,measure_voice=probe)
    assert len(measured)>=2 and targets[1]>targets[0]
    assert [s.narration for s in result[0].scenes]==expected
    assert len(checks)>=2 and all(lines==expected for lines in checks)
    report=json.loads((tmp_path/"reviewed.json").read_text())
    assert report["publication_ready"] is False
    assert len(report["fact_review"]["models"])==2
    audit=json.loads((tmp_path/"editorial-quality-report.json").read_text())
    selected=next(a for a in audit["attempts"] if a["attempt"]==audit["selected_attempt"] and "verdict" in a)
    assert selected["measured_voice_seconds"]==32.0
    assert audit["attempts"][0]["state"]=="draft_retry"
    assert "verdict" not in audit["attempts"][0]
