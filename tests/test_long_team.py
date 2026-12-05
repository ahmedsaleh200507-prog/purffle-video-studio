from long_team import obj,numeric_scores,validate_pair,save_bundle,load_bundle,repair
from long_theme import native_landscape,theme_queries
from editorial_quality import WEIGHTS
import pytest

def test_long_scope_and_hash(tmp_path):
    p=tmp_path/"a.json"
    ident={"topic":"volcanoes","language":"en","policy":"test"}
    save_bundle(p,{"scope":ident,"chapters":[]})
    assert load_bundle(p,ident)["chapters"]==[]
    with pytest.raises(ValueError):
        load_bundle(p,{**ident,"language":"de"})
    import json
    x=json.loads(p.read_text())
    x["data"]["chapters"]=["tampered"]
    p.write_text(json.dumps(x))
    with pytest.raises(ValueError):
        load_bundle(p,ident)

def test_scores_same_weights_as_shorts():
    from editorial_quality import weighted_score
    assert weighted_score(numeric_scores({k:"9" for k in WEIGHTS}))==90

def test_long_visual_theme_is_not_sentence_query():
    chapter={"visual_subject":"volcano","visual_search_query":"volcano crater","narration":"Invisible pressure inside the Earth."}
    queries=theme_queries(chapter)
    assert "volcano crater" in queries and "volcano wide shot" in queries
    assert all("pressure" not in q for q in queries)

def test_native_landscape_no_portrait_or_720p_upscale():
    assert native_landscape({"width":1920,"height":1080})
    assert native_landscape({"width":3840,"height":2160})
    assert not native_landscape({"width":1280,"height":720})
    assert not native_landscape({"width":1080,"height":1920})

def test_pair_rejects_changed_heading():
    outline=[{"title":"Real chapter","visual_search_query":"volcano","visual_subject":"volcano"}]
    with pytest.raises(ValueError,match="heading"):
        validate_pair({"chapters":[{"title":"Fake chapter","narration":"x "*120}]},outline,"en")


def test_animal_documentary_filters_art_and_keeps_real_behavior():
    from long_team import documentary_reference_ok
    topic="How do lions hunt and survive in the wild?"
    for title in ("The Lion Hunt (Delacroix)","The Lion Hunt (Rubens)","Lion Hunt of Ashurbanipal"):
        assert not documentary_reference_ok(topic,{"title":title,"url":"https://example.org/a","excerpt":"Lions are shown fighting hunters in a detailed depiction. "*5})
    assert documentary_reference_ok(topic,{"title":"Fission-Fusion Group Dynamics and Cooperative Hunting Stabilise Social Carnivore Populations.","url":"https://example.org/research","excerpt":"Serengeti lions fragment into small hunting groups. Data from the Serengeti ecosystem demonstrate that lion prides typically fragment into small hunting groups."})

def test_compound_animal_question_has_distinct_retrieval_facets():
    from long_team import documentary_search_plan,documentary_facets
    topic="How do lions hunt and survive in the wild?"
    rows=documentary_search_plan(topic,topic,())
    assert len(rows)>=3
    assert any("lion hunting behavior" in qs for _,qs in rows)
    assert any("lion social behavior" in qs for _,qs in rows)
    assert documentary_facets(topic)==["hunting","survival"]
