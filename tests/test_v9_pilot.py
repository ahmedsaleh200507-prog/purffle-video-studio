from v9_quality import compact_model_order,motion_filter,motion_problem,varied_allocation
from autonomous_shorts import fact_review_passed
from autonomous_visual_focus import family,allowed_plan,wrong_subject

def test_independent_compact_models(monkeypatch):
    monkeypatch.setenv("PURFFLE_V9_PILOT","1")
    assert compact_model_order("writer")[0]=="quality"
    assert "gemma4e4b" not in compact_model_order("fact_reviewer",["local:gemma4e4b"])
    assert not fact_review_passed({"state":"passed","independent":False,"models":["local:quality"]})
    assert fact_review_passed({"state":"passed","independent":True,"models":["local:gemma4e4b"]})
    assert not fact_review_passed({"state":"unavailable","independent":True,"models":["local:gemma4e4b"]})

def test_iceberg_and_pink_sand_specific():
    topic="Why are icebergs blue?"
    assert family(topic)=="blue_iceberg"
    assert wrong_subject(topic,"A jellyfish in the water")
    assert not allowed_plan(topic,"jellyfish","jellyfish swimming")
    assert allowed_plan(topic,"blue iceberg","blue iceberg close up")
    assert wrong_subject("Why is pink sand pink?","A white sand beach")

def test_motion():
    assert "d=0.18" in motion_filter()
    assert "freezedetect" in motion_filter(True)
    assert motion_problem("black_start:7.80 black_end:8.07")=="black_interval"
    assert motion_problem("lavfi.freezedetect.freeze_start: 6.0")=="frozen_interval"
    assert not motion_problem("normal decode")

def test_varied_edit_never_exceeds_distinct_capacity():
    caps=[9.5]*8
    spans=varied_allocation(caps,48)
    assert abs(sum(spans)-48)<1e-5
    assert min(spans)>=2.4 and max(spans)<=9.5
    assert len(set(round(x,2) for x in spans))>=3
    assert varied_allocation([3,3],7) is None

def test_known_bad_optics_and_retry_indices():
    from v9_quality import known_mechanism_issue,retained_indices,compact_output_budget
    topic="Why are icebergs blue?"
    assert known_mechanism_issue(topic,["Pressure squeezes out air, letting light bend and turn blue."])
    assert not known_mechanism_issue(topic,["Ice absorbs more red light, leaving blue light visible."])
    assert known_mechanism_issue(topic,["Ice has fewer bubbles, so it looks blue."])
    assert retained_indices(5,[2,4,0,9,None])==[0,2,4]
    assert compact_output_budget({"properties":{"supported":{},"answers_question":{},"reason":{}}},4000)==300

def test_source_and_documentary_regressions():
    from v9_quality import optical_source_excerpt,long_bank_sufficient,single_chapter_schema,compact_model_order
    paragraph="Ice absorbs red light. Blue light travels through ice. The longer its path, the bluer ice appears."
    assert optical_source_excerpt(["Unrelated glacier paragraph",paragraph])==paragraph
    assert optical_source_excerpt(["Icebergs have many colors."])==""
    assert not long_bank_sufficient(584,5)
    assert long_bank_sufficient(585,2)
    assert not long_bank_sufficient(614,0)
    assert long_bank_sufficient(650,0)
    assert single_chapter_schema("chapters")["required"]==["narration"]
    assert compact_model_order("documentary_writer")[0]=="fast"

def test_wolf_plan_has_distinct_research_questions():
    from long_story_v6 import research_plan
    rows=research_plan("wolf",14)
    assert len(rows)==14
    assert len({r["title"] for r in rows})==14
    assert all(r["reference_titles"] and r["research_query"] for r in rows)

def test_v93_rejects_six_second_success_and_sparse_footage(monkeypatch):
    import pytest
    from v9_quality import retention_duration_ok,retention_words_ok,retention_pool_ready,retention_spans,validate_retention_output
    from theme_montage import choose_best_theme_indices
    monkeypatch.setenv("PURFFLE_V93_RETENTION","1")
    assert not retention_duration_ok(6.6)
    assert retention_duration_ok(30)
    assert not retention_duration_ok(45.1)
    assert not retention_words_ok(["Ice absorbs red light.","It looks blue."])
    assert not retention_pool_ready([20,20],30)
    assert retention_pool_ready([5]*8,30)
    spans=retention_spans(30,[5]*8)
    assert abs(sum(spans)-30)<1e-5 and max(spans)<=4.5 and min(spans)>=1.5
    assert len(set(round(s,2) for s in spans))>=3
    with pytest.raises(RuntimeError):
        choose_best_theme_indices(30,[20,20],[9,9],["a","b"],[0])
    keep=choose_best_theme_indices(30,[5]*8,[9]*8,[str(i) for i in range(8)],[0])
    assert len(keep)>=7 and 0 in keep
    footage={"scenes":[{"source":"test","id":i+1,"sha256":str(i+1)} for i in range(8)],
             "visual_timeline":[{"duration":d} for d in spans]}
    assert validate_retention_output(30,footage)["state"]=="passed"
    footage["scenes"][1]["sha256"]=footage["scenes"][0]["sha256"]
    with pytest.raises(RuntimeError):
        validate_retention_output(30,footage)

def test_native_voice_calibration_and_isolated_report(monkeypatch,tmp_path):
    import os
    from pathlib import Path
    from types import SimpleNamespace
    from v9_quality import next_retention_word_target,probe_retention_voice
    assert next_retention_word_target(75,22.984)>75
    assert next_retention_word_target(100,50)<100
    assert next_retention_word_target(75,10)==120
    report=tmp_path/"selected.json"
    report.write_text("selected")
    monkeypatch.setenv("VOICE_REPORT",str(report))
    def speak(script,folder,settings):
        assert Path(os.environ["VOICE_REPORT"]).parent==folder
        Path(os.environ["VOICE_REPORT"]).write_text("candidate")
        return SimpleNamespace(duration=31.)
    total=probe_retention_voice(SimpleNamespace(_speak=speak),None,None,tmp_path)
    assert 31<=total<=32
    assert report.read_text()=="selected"
    assert os.environ["VOICE_REPORT"]==str(report)
    assert list(tmp_path.iterdir())==[report]

def test_v97_writer_rotation_does_not_reset_after_two_models():
    from v9_quality import diverse_writer_exclusions,short_narrative_angle
    blocked=diverse_writer_exclusions({"local:quality","local:gemma4e4b"},set(),editing=True)
    assert blocked=={"local:quality","local:gemma4e4b"}
    assert "local:qwen35" not in blocked
    assert len({short_narrative_angle(i) for i in range(4)})==4

def test_v98_reserve_survives_two_missing_shots():
    from v9_quality import reserve_picture_ready
    assert reserve_picture_ready([4.5]*11,37.5)
    assert not reserve_picture_ready([4.5]*9,37.5)
    assert not reserve_picture_ready([4.5]*8,27.6)

def test_v98_bounded_model_recovery_preserves_independence():
    from v9_quality import restore_retryable_models,recoverable_model_failure
    failed={"fast","quality","gemma4e4b"}
    recover={"fast":10,"quality":10}
    retried=set()
    # The caller already excluded the author. Never reopen it.
    assert restore_retryable_models(["fast","gemma4e4b"],failed,recover,retried,9)==[]
    assert restore_retryable_models(["fast","gemma4e4b"],failed,recover,retried,11)==["fast"]
    failed.add("fast")
    assert restore_retryable_models(["fast","gemma4e4b"],failed,recover,retried,100)==[]
    assert "quality" in failed
    assert recoverable_model_failure("Local Qwen JSON generation failed: RuntimeError")
    assert not recoverable_model_failure("checksum mismatch")

def test_v99_direct_mechanism_sources_exclude_unrelated_passages(monkeypatch):
    from v9_quality import direct_mechanism_kind,direct_mechanism_excerpt
    from science_sources import _official_kind
    monkeypatch.setenv("PURFFLE_V9_PILOT","1")
    cases=[
        ("Why do goats have rectangular pupils?","goat_pupils",
         "Horizontally elongated pupils provide a panoramic view for detecting predators."),
        ("Why do ducks have waterproof feathers?","duck_feathers",
         "Feather microstructure is essential to maintain plumage waterproofness."),
        ("Why do airplane windows have tiny holes?","aircraft_window_vent",
         "A small vent hole in the window pane lets cabin pressure into the space between the panes."),
    ]
    for topic,kind,paragraph in cases:
        assert direct_mechanism_kind(topic)==kind
        assert _official_kind(topic)==kind
        assert direct_mechanism_excerpt(kind,["Borehole pressure relief technology.",paragraph])==paragraph
        assert direct_mechanism_excerpt(kind,["Unrelated material."])==""
    assert direct_mechanism_kind("Why are icebergs blue?") is None

def test_v99_supplemental_queries_are_bounded_and_specific():
    from v9_quality import extra_long_searches
    assert len(extra_long_searches("volcano"))==2
    assert all("dolphin" in query for group in extra_long_searches("dolphin") for query in group)
    assert extra_long_searches("wolf")==()

def test_v910_wet_sand_sources_and_retry_aliases(monkeypatch):
    from v9_quality import direct_mechanism_kind,direct_mechanism_excerpt,extra_long_searches,retry_short_plans,retry_extension_seconds
    from science_sources import _official_kind
    monkeypatch.setenv("PURFFLE_V9_PILOT","1")
    topic="Why does wet sand look darker?"
    assert direct_mechanism_kind(topic)==_official_kind(topic)=="wet_sand_optics"
    line="Wet sand reflects less light because water changes scattering between the grains."
    assert direct_mechanism_excerpt("wet_sand_optics",["A beach resort.",line])==line
    for subject in ("penguin","owl","crocodile","glacier","elephant"):
        assert len(extra_long_searches(subject))==4
    for topic in ("Why do crows remember human faces?","Why does honey rarely spoil?","Why do onions make us cry?"):
        rows=retry_short_plans(topic)
        assert len(rows)>=6
        assert len({r["visual_search_query"] for r in rows})==len(rows)
    assert retry_extension_seconds(True,False,True,False)==900
    assert retry_extension_seconds(False,False,True,False)==480

def test_v911_scientific_source_and_category_search():
    from v9_quality import direct_mechanism_kind,direct_mechanism_excerpt,commons_wildlife_queries,commons_category_search
    import pytest
    assert direct_mechanism_kind("Why do crows remember human faces?")=="crow_faces"
    text="Crows recognize familiar human faces associated with previous experiences."
    assert direct_mechanism_excerpt("crow_faces",["Unrelated material.",text])==text
    for subject in ("dolphin","penguin","owl","crocodile"):
        queries=commons_wildlife_queries(subject)
        assert len(queries)>=4
        assert all(commons_category_search(q).endswith(" filetype:video") for q in queries)
    assert commons_category_search("wolf") is None
    with pytest.raises(ValueError):
        commons_category_search("commons-category:Unapproved")

def test_v911_pubmed_abstract_fallback_is_literal():
    from science_sources import pubmed_mechanism_sources
    excerpt="Crows recognize familiar human faces and associate them with earlier experiences, allowing the birds to distinguish individuals."
    class Response:
        status_code=200
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def iter_content(self,*args):
            yield ("<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>22984177</PMID><Article><ArticleTitle>Fixture</ArticleTitle><Abstract><AbstractText>"+excerpt+"</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>").encode()
    class Session:
        def get(self,url,**kwargs):
            assert url=="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
            return Response()
    rows=pubmed_mechanism_sources("crow_faces",session=Session())
    assert len(rows)==1 and rows[0]["excerpt"]==excerpt

def test_v912_new_documentary_topics_have_strict_shared_subject_banks():
    from long_coverage import pool_profile,stock_subject,anchored
    pairs=[["The hidden social lives of lions","lion"],["How horses communicate and live in herds","horse"],["The extraordinary biology of giraffes","giraffe"],["How deserts are shaped by wind and water","desert"],["How rivers shape the land and sustain life","river"],["The living world inside forests","forest"],["The science of clouds and changing weather","cloud"],["How mountains form and change over time","mountain"],["The hidden energy of ocean waves","ocean wave"],["The secret organization of honey bee colonies","honey bee"]]
    for topic,subject in pairs:
        profile=pool_profile(topic)
        assert profile and profile[0]==subject,(topic,profile)
        assert len(profile[1])>=12 and len(set(profile[1]))==len(profile[1])
        assert anchored(topic,subject)
        assert stock_subject(topic,"toy "+subject) is None
        assert stock_subject(topic,"unrelated computer keyboard") is None
