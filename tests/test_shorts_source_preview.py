from shorts_source_preview import ROWS,row,evidence_for,METHOD

def test_explicit_scope(monkeypatch):
    monkeypatch.delenv("PURFFLE_SHORTS_SOURCE_PREVIEW",raising=False)
    assert row("Why is the sunset blue on Mars?","en") is None
    monkeypatch.setenv("PURFFLE_SHORTS_SOURCE_PREVIEW","1")
    assert row("Why is the sunset blue on Mars?","de") is None
    assert row("Why do lions roar?","en") is None
    for topic in ROWS:
        evidence=evidence_for(topic,"en")
        assert evidence.method==METHOD
        assert evidence.sources[0]["url"].startswith("https://")
        assert evidence.sources[0]["excerpt_kind"]=="original_paraphrase_not_verbatim"
