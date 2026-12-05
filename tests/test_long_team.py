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


def test_long_lion_research_rejects_remaining_real_wrong_domain_titles():
    from long_team import documentary_reference_ok
    topic="How do lions hunt and survive in the wild?"
    for title in ("Sea lion","South American sea lion","Steller sea lion","The Lion King","Big-game hunting","Bunting (animal behavior)"):
        assert not documentary_reference_ok(topic,{"title":title,"url":"https://example.org/ref","excerpt":"Lions are mentioned in this reference. "*8})

def test_fixed_source_slots_require_distinct_real_passages_and_sources():
    from long_team import source_selection_slots,validate_source_selection
    slots=source_selection_slots("How do lions hunt and survive in the wild?")
    assert set(slots)=={"hunting","survival","supporting_evidence"}
    passages={"p1":("zoo-a","actual hunting passage"),"p2":("zoo-b","actual survival passage"),
              "p3":("zoo-a","actual context passage"),"p4":("zoo-a","another passage")}
    valid={"hunting":"p1","survival":"p2","supporting_evidence":"p3"}
    assert validate_source_selection(valid,slots,passages)["zoo-b"][0]["quote"]=="actual survival passage"
    for bad in ({"hunting":"p1"},{**valid,"survival":"none"},{**valid,"survival":"p1"},{**valid,"survival":"p4"},{**valid,"survival":"invented"}):
        with pytest.raises(ValueError):
            validate_source_selection(bad,slots,passages)


def test_long_outline_normalizes_typography_without_changing_subject():
    from long_team import normalize_team_outline
    raw={"sections":[{"title":f"Chapter number {i+1}","visual_subject":"lion’s mane",
                      "visual_search_query":"lion’s mane close-up"} for i in range(14)]}
    result=normalize_team_outline(raw)
    assert len(result)==14 and result[0]["visual_subject"]=="lion's mane"
    assert result[0]["visual_search_query"]=="lion's mane close-up"
    raw["sections"][0]["visual_subject"]="lion / tiger"
    with pytest.raises(ValueError):
        normalize_team_outline(raw)

def test_long_outline_does_not_accept_missing_or_duplicate_chapters():
    from long_team import normalize_team_outline
    row={"title":"Lions in the wild","visual_subject":"lion","visual_search_query":"lion grassland"}
    with pytest.raises(ValueError):
        normalize_team_outline({"sections":[row]*14})
    with pytest.raises(ValueError):
        normalize_team_outline({"sections":[row]*13})


def test_long_fixed_blind_ranking_needs_all_candidates():
    from long_team import fixed_ranking_rows
    row={"scores":{k:"9" for k in WEIGHTS},"reason":"Engaging, coherent spoken storytelling."}
    raw={"candidate_1":row,"candidate_2":row}
    rows=fixed_ranking_rows(raw,["1","2"])
    assert [r["id"] for r in rows]==["1","2"]
    assert rows[0]["scores"]["hook"]==9
    for bad in ({"candidate_1":row},{**raw,"candidate_3":row},
                {**raw,"candidate_2":{**row,"scores":{k:"11" for k in WEIGHTS}}}):
        with pytest.raises(ValueError):
            fixed_ranking_rows(bad,["1","2"])

def test_long_fixed_fact_review_never_passes_missing_chapter_or_evidence():
    from long_team import fixed_fact_rows
    sentences={"1":{"1":"Lions live in prides."},"2":{"1":"They hunt prey."}}
    valid={"supported":True,"source_ids":["real"],"bad_sentences":[],"reason":"Supported by reference."}
    raw={"chapter_1":valid,"chapter_2":valid}
    assert len(fixed_fact_rows(raw,sentences,{"real"}))==2
    for bad in ({"chapter_1":valid},{**raw,"chapter_2":{**valid,"source_ids":[]}},
                {**raw,"chapter_2":{**valid,"source_ids":["invented"]}}):
        with pytest.raises(ValueError):
            fixed_fact_rows(bad,sentences,{"real"})
    negative={**valid,"supported":False,"bad_sentences":["1"],"reason":"Incorrect material claim."}
    assert not fixed_fact_rows({**raw,"chapter_2":negative},sentences,{"real"})[1]["supported"]


def test_long_revision_scope_preserves_unflagged_chapters(monkeypatch,tmp_path):
    import long_team
    from cloud_model_router import current_model_role
    from types import SimpleNamespace
    monkeypatch.setattr(long_team,"OUT",tmp_path)
    outline=[{"title":f"Chapter number {i+1}","visual_subject":"lion","visual_search_query":"lion close up"} for i in range(14)]
    chapters=[{**row,"narration":f"Original sentence in chapter {i+1}."} for i,row in enumerate(outline)]
    data={"scope":{"topic":"How do lions hunt?","language":"en"},"outline":outline,"groups":[[] for _ in range(7)]}
    class Fake:
        def complete_json(self,system,payload,schema,**kw):
            from cloud_model_router import _ROLE
            _ROLE.get()["accepted"].append("local:qwen35_35b")
            return {k:"New "+v["narration"] for k,v in payload["editable_chapters"].items()}
    monkeypatch.setattr(long_team,"validate_pair",lambda raw,rows,lang:[{**r,"narration":v["narration"]} for r,v in zip(rows,raw["chapters"])])
    monkeypatch.setattr(long_team,"validate_script",lambda *a:True)
    result=long_team.revised_chapters(Fake(),data,chapters,"qwen35_35b",{"weak_chapters":["1","3","4"],"revision":"Improve flow"})
    assert [i+1 for i in range(14) if result[i]!=chapters[i]]==[1,3,4]
    assert all(result[i]["visual_subject"]==chapters[i]["visual_subject"] for i in range(14))
    with pytest.raises(ValueError):
        long_team.revised_chapters(Fake(),data,chapters,"qwen35_35b",{"weak_chapters":[str(i) for i in range(1,15)],"revision":"Rewrite"})


def test_long_revision_one_segment_at_a_time_and_keeps_scope(monkeypatch,tmp_path):
    import long_team
    monkeypatch.setattr(long_team,"OUT",tmp_path)
    outline=[{"title":f"Chapter number {i+1}","visual_subject":"lion","visual_search_query":"lion close up"} for i in range(14)]
    chapters=[{**row,"narration":f"Original sentence in chapter {i+1}."} for i,row in enumerate(outline)]
    data={"scope":{"topic":"How do lions hunt?","language":"en"},"outline":outline,"groups":[[] for _ in range(7)]}
    calls=[]
    class Fake:
        def complete_json(self,system,payload,schema,**kw):
            from cloud_model_router import _ROLE
            _ROLE.get()["accepted"].append("local:qwen35_35b")
            keys=list(payload["editable_chapters"])
            assert len(keys)==1 and set(schema["required"])==set(keys)
            calls.append(keys[0])
            return {k:"New "+v["narration"] for k,v in payload["editable_chapters"].items()}
    monkeypatch.setattr(long_team,"validate_pair",lambda raw,rows,lang:[{**r,"narration":v["narration"]} for r,v in zip(rows,raw["chapters"])])
    monkeypatch.setattr(long_team,"validate_script",lambda *a:True)
    result=long_team.revised_chapters(Fake(),data,chapters,"qwen35_35b",{"weak_chapters":["1","3","4"],"revision":"Improve flow"})
    assert calls==["chapter_1","chapter_3","chapter_4"]
    assert [i+1 for i in range(14) if result[i]!=chapters[i]]==[1,3,4]

def test_long_revision_falls_back_only_to_pinned_team_and_preserves_partial(monkeypatch,tmp_path):
    import long_team
    monkeypatch.setattr(long_team,"OUT",tmp_path)
    outline=[{"title":f"Chapter number {i+1}","visual_subject":"lion","visual_search_query":"lion close up"} for i in range(14)]
    chapters=[{**row,"narration":f"Original sentence in chapter {i+1}."} for i,row in enumerate(outline)]
    data={"scope":{"topic":"How do lions hunt?","language":"en"},"outline":outline,"groups":[[] for _ in range(7)]}
    class Fake:
        def complete_json(self,system,payload,schema,**kw):
            from cloud_model_router import _ROLE
            role=_ROLE.get()
            if role["exact_tier"]=="qwen35_35b":
                raise RuntimeError("local_ranked_models_unavailable: output truncated")
            assert role["exact_tier"]=="gemma412b"
            key=next(iter(payload["editable_chapters"]))
            if key=="chapter_3":
                raise RuntimeError("local_ranked_models_unavailable: timeout")
            role["accepted"].append("local:gemma412b")
            return {key:"New "+payload["editable_chapters"][key]["narration"]}
    monkeypatch.setattr(long_team,"validate_pair",lambda raw,rows,lang:[{**r,"narration":v["narration"]} for r,v in zip(rows,raw["chapters"])])
    monkeypatch.setattr(long_team,"validate_script",lambda *a:True)
    result=long_team.revised_chapters(Fake(),data,chapters,"qwen35_35b",{"weak_chapters":["1","3","4"],"revision":"Improve flow"})
    assert [i+1 for i in range(14) if result[i]!=chapters[i]]==[1]


def test_source_story_plan_requires_seven_beats_and_distinct_real_passages():
    import long_team
    from long_story_rescue import validate_story_plan
    sources={"a":{"url":"https://example.org/a"},"b":{"url":"https://example.org/b"}}
    passages={f"p{i}":("a" if i%2 else "b",f"An actual retrieved passage number {i}.") for i in range(1,15)}
    def segment(i):
        return {"title":f"Distinct segment {i}","focus":f"New insight {i}",
                "visual_subject":"lion","visual_search_query":"lion close up","passage_id":f"p{i}"}
    plan={f"beat_{i}":{"beat":f"Story beat {i}","first":segment(2*i-1),"second":segment(2*i)} for i in range(1,8)}
    result=validate_story_plan(long_team,plan,sources,passages)
    assert len(result)==14 and result[0]["quote"]==passages["p1"][1]
    import copy
    for invalid in ("p1","invented"):
        bad=copy.deepcopy(plan)
        bad["beat_7"]["second"]["passage_id"]=invalid
        with pytest.raises(ValueError):
            validate_story_plan(long_team,bad,sources,passages)
    with pytest.raises(ValueError):
        validate_story_plan(long_team,{k:v for k,v in plan.items() if k!="beat_7"},sources,passages)
