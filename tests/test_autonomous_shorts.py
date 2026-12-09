from autonomous_shorts import validate_blocks,writer_schema
import pytest

def test_citations_must_be_retrieved():
    passages={"p1":("source1","A real source sentence"),"p2":("source2","Another sentence")}
    raw={"title":"Test","blocks":[{"narration":"One sentence.","passages":["p1"]},{"narration":"Another sentence.","passages":["p2"]}]}
    assert validate_blocks(raw,passages)==raw["blocks"]
    raw["blocks"][0]["passages"]=["invented"]
    with pytest.raises(ValueError):
        validate_blocks(raw,passages)

def test_schema_limits_actual_ids():
    assert writer_schema(["p1"])["properties"]["blocks"]["items"]["properties"]["passages"]["items"]["enum"]==["p1"]


def test_fact_review_failure_cannot_pass():
    from autonomous_shorts import fact_review_passed
    assert fact_review_passed({"state": "passed"})
    for result in (None, {}, {"state": "unavailable"}, {"state": "rejected"}):
        assert not fact_review_passed(result)


def test_crossref_requires_real_relevant_abstract_and_distinct_doi(monkeypatch):
    import sys
    from types import SimpleNamespace
    from autonomous_shorts import crossref_rows
    monkeypatch.setitem(sys.modules, "topic_footage", SimpleNamespace(
        words=lambda s: set(s.lower().split()), STOP={"how", "do", "the"}))
    monkeypatch.setitem(sys.modules, "question_grounding", SimpleNamespace(
        reference_relevant=lambda topic,title,excerpt: "unrelated" not in title))
    text = "Ocean currents transport heat through the ocean. " * 5
    row = {"type":"journal-article", "title":["Ocean currents"],
           "DOI":"10.1234/fixture", "abstract":"<p>"+text+"</p>"}
    doc = {"message":{"items":[row, row, dict(row, DOI="invalid"),
           dict(row, DOI="10.1234/missing", abstract=""),
           dict(row, DOI="10.1234/other", title=["unrelated"]),
           dict(row, DOI="10.1234/preprint", type="posted-content")]}}
    rows = crossref_rows(doc,"ocean currents",("ocean heat",))
    assert len(rows)==1
    assert rows[0]["url"]=="https://doi.org/10.1234/fixture"
    assert "<p>" not in rows[0]["excerpt"]
    assert crossref_rows(doc,"ocean currents",(),[rows[0]["url"]])==[]


def test_research_uses_independent_index_after_existing_sources_fail(monkeypatch):
    import sys
    from types import SimpleNamespace
    import autonomous_shorts as mod
    def unavailable(*args, **kwargs):
        raise RuntimeError("science_sources_unavailable: simulated failure")
    monkeypatch.setitem(sys.modules,"science_sources",SimpleNamespace(
        Evidence=lambda topic,sources,method: SimpleNamespace(topic=topic,sources=sources,method=method),
        discover_answer_evidence=unavailable,discover_evidence=unavailable,
        plan_research_search=lambda *args: ("Ocean currents",("ocean heat",))))
    monkeypatch.setitem(sys.modules,"topic_footage",SimpleNamespace(deterministic_stock_shots=lambda *args: []))
    monkeypatch.setitem(sys.modules,"question_grounding",SimpleNamespace(animal_subjects=lambda *args: set(),research_family=lambda *args: None))
    monkeypatch.setattr(mod,"crossref_sources",lambda *args: [{"id":"crossref-1","url":"https://doi.org/10.1234/fixture","excerpt":"Test abstract."}])
    bundle, plan = mod.research("Ocean currents","en",None)
    assert bundle.sources[0]["id"]=="crossref-1"
    assert plan[0]=="Ocean currents"


def test_literal_topic_search_handles_unseen_subjects(monkeypatch):
    import topic_footage as footage
    monkeypatch.setattr(footage,"related_to_topic",lambda topic,obj,query: bool(footage.words(topic)&footage.words(obj)))
    rows=footage.literal_topic_plans("How does a solar eclipse happen?")
    assert rows[0]["object"]=="solar eclipse"
    assert rows[0]["visual_search_query"]=="solar eclipse"
    assert len(rows)<=15
    assert footage.literal_topic_plans("Why do elephants flap their ears?")==[]


def test_literal_topic_search_not_generic_filler(monkeypatch):
    import topic_footage as footage
    monkeypatch.setattr(footage,"related_to_topic",lambda topic,obj,query: False)
    assert footage.literal_topic_plans("How do magnets work?")==[]


def test_citation_repair_preserves_text_and_rejects_invented_ids():
    from autonomous_shorts import repair_block_citations
    blocks=[{"narration":"First sentence.","passages":["p1"]},
            {"narration":"Second sentence.","passages":["p2"]}]
    passages={"p1":("source","First"),"p2":("source","Second")}
    fixed=repair_block_citations(blocks,{"blocks":[{"passages":["p2"]},{"passages":["p1"]}]},passages)
    assert [r["narration"] for r in fixed]==[r["narration"] for r in blocks]
    assert fixed[0]["passages"]==["p2"]
    assert blocks[0]["passages"]==["p1"]
    assert repair_block_citations(blocks,{"blocks":[{"passages":["made-up"]},{"passages":["p1"]}]},passages) is None
    assert repair_block_citations(blocks,{"blocks":[{"passages":["p1"]}]},passages) is None


def test_source_refresh_retains_original_references(monkeypatch):
    import sys
    from types import SimpleNamespace
    from autonomous_shorts import merge_source_bundles
    Evidence=lambda topic,sources,method: SimpleNamespace(topic=topic,sources=sources,method=method)
    monkeypatch.setitem(sys.modules,"science_sources",SimpleNamespace(Evidence=Evidence))
    original=Evidence("Question",({"id":"p","url":"https://example.org/a","excerpt":"Old evidence"},),"old")
    fresh=Evidence("Question",({"id":"p","url":"https://example.org/b","excerpt":"New evidence"},),"fresh")
    result=merge_source_bundles(original,fresh)
    assert len(result.sources)==2
    assert {s["excerpt"] for s in result.sources}=={"Old evidence","New evidence"}
    assert len({s["id"] for s in result.sources})==2


def test_physical_telecom_component_queries_are_grounded():
    from topic_footage import physical_component_plans
    rows=physical_component_plans("How do fiber optic cables carry information?")
    assert rows[0]["visual_search_query"]=="fiber optic cable"
    assert any(r["visual_search_query"]=="optical fibre" for r in rows)
    assert any("splicer" in r["object"] for r in rows)
    assert physical_component_plans("How do optical illusions work?")==[]
    assert physical_component_plans("Why do elephants need fiber?")==[]


def test_autonomous_provider_prefers_complete_subject_match(monkeypatch):
    from types import SimpleNamespace
    from footage_search import theme_provider_sequence
    monkeypatch.setenv("PURFFLE_AUTONOMOUS_SHORTS","1")
    queues={"stock":[SimpleNamespace(text="cable",extra={})],
            "commons":[SimpleNamespace(text="equipment",extra={"source_title":"fiber optic cable"})]}
    assert theme_provider_sequence(["stock","commons"],queues,{"fiber","optic","cable"})==["commons","stock"]


def test_duck_research_disambiguates_toys_and_requires_mechanism():
    from question_grounding import reference_relevant, research_family
    from research_fallback import mechanism_queries
    topic="Why do ducks float on water?"
    assert research_family(topic)=="duck_buoyancy"
    assert not reference_relevant(topic,"Rubber duck","A rubber duck is a toy with a flat base that floats.")
    assert not reference_relevant(topic,"Musk duck","Musk ducks have webbed feet and float low in water.")
    assert reference_relevant(topic,"Duck buoyancy","Duck feathers trap air and help ducks float on the surface.")
    assert "buoyancy" in mechanism_queries(topic)[0]
    assert research_family("Why do rubber ducks float?") is None
    assert not mechanism_queries("Why do rubber ducks float?")

def test_duck_live_reference_parses_returned_paragraphs():
    from research_fallback import university_sources
    # Synthetic HTTP fixture; no fabricated passages enter production.
    html=b"<p>Duck feathers trap air to help ducks float on water. Air sacs also contribute to buoyancy in the water, so the birds can rest on the surface.</p><p>Unrelated navigation.</p>"
    class Response:
        status_code=200
        def __enter__(self): return self
        def __exit__(self,*args): return False
        def iter_content(self,*args): yield html
    class Client:
        def get(self,url,**kwargs):
            assert url.startswith("https://sandiegozoowildlifealliance.org/")
            return Response()
    rows=university_sources(Client(),"Why do ducks float on water?")
    assert len(rows)==1
    assert "trap air" in rows[0]["excerpt"]
    assert "Unrelated navigation" not in rows[0]["excerpt"]
