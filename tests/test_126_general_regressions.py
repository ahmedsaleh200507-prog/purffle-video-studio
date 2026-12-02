from types import SimpleNamespace
from unittest.mock import Mock,patch
import pytest
from staged_visual_review import explicit_visual_disagreement
from question_grounding import animal_subjects
from science_sources import Evidence,screen_answer_sources,relevant_extract,discover_answer_evidence
from editorial_quality import audit_claim_support

def observation(caption):
    return {"state":"observed","caption":caption}

def measured_zero():
    return {"state":"observed","matching_frames":0,"sampled_frames":3,"agrees":False}

@pytest.mark.parametrize("topic,subject,captions",[
    ("How can camels survive without water?","camel",("Lions in the water.","The main visible subject is a group of lions.")),
    ("Why do fireflies glow?","firefly",("A building with lights.","The main visible subject is the illuminated Osaka Castle.")),
    ("Why do fireflies glow?","firefly",("A black object on pink.","A blue USB flash drive.")),
    ("Why do some mushrooms glow?","mushroom",("A castle at night.","The main visible subject is a castle.")),
])
def test_measured_wrong_topic_not_accepted_without_special_profile(topic,subject,captions):
    match={"crop_subject_proof":{"siglip_shadow_review":measured_zero()}}
    review={"models":{"florence":observation(captions[0]),"qwen":observation(captions[1])}}
    assert explicit_visual_disagreement(topic,subject,match,review)
    assert not explicit_visual_disagreement(topic,subject,{},review)

def test_positive_caption_keeps_uncertain_true_subject():
    match={"crop_subject_proof":{"siglip_shadow_review":measured_zero()}}
    review={"models":{"florence":observation("A monkey."),"qwen":observation("A close-up of a camel.")}}
    assert not explicit_visual_disagreement("How can camels survive without water?","camel",match,review)
    assert animal_subjects("Why do fireflies glow?")=={"firefly"}

def test_source_screen_requires_contiguous_retrieved_passage():
    quote="Elephants retreat from the sound of disturbed bees."
    good={"id":"a","excerpt":quote,"url":"https://example.test/a"}
    wrong={"id":"b","excerpt":"Elephant habitat and rodent behavior were measured.","url":"https://example.test/b"}
    bundle=Evidence("Why do elephants fear bees?",(good,wrong),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"answer_scope":"direct","selected":[{"source_id":"a","quote":quote}]}
    selected=screen_answer_sources(llm,bundle.topic,bundle).sources
    assert selected==({**good,"answer_passages":[quote]},)
    llm.complete_json.return_value={"answer_scope":"direct","selected":[{"source_id":"b","quote":quote}]}
    with pytest.raises(RuntimeError,match="science_review_unavailable: source reviewer"):
        screen_answer_sources(llm,bundle.topic,bundle)

def test_generic_english_question_plans_before_source_lookup():
    topic="Why do tigers have striped skin?"
    bundle=Evidence(topic,({"id":"a","excerpt":"Skin and hair follicle pigmentation are related."},),"model_screened_reference")
    llm=Mock()
    plan=(topic,("tiger skin hair follicle pigmentation",))
    with patch("science_sources.plan_research_search",return_value=plan) as planner,patch("science_sources.discover_evidence",return_value=bundle) as search,patch("science_sources.screen_answer_sources",return_value=bundle):
        result,actual=discover_answer_evidence(topic,"en",llm)
    planner.assert_called_once()
    assert search.call_args.kwargs["extra_queries"]==plan[1]
    assert result==bundle and actual==plan

def test_claim_audit_rejects_tangential_true_quote():
    llm=Mock()
    llm.complete_json.return_value={"exact_answer_supported":False,"all_material_claims_supported":False,"reason":"Platelet resistance does not establish hydration survival."}
    story=SimpleNamespace(scenes=[SimpleNamespace(narration="Camels survive dehydration because their platelets prevent clotting.")])
    evidence=Evidence("How can camels survive without water?",({"id":"s","excerpt":"Camel platelets resist heat."},),"model_screened_reference")
    result=audit_claim_support(llm,evidence.topic,story,evidence,[{"claim":"platelets prevent clotting"}])
    assert result["state"]=="rejected"

def test_long_reference_passage_is_real_text():
    passage="Elephants retreat when they hear disturbed bees. The behavior can reduce encounters with stinging insects."
    raw="An introductory sentence. Other background information. "+passage
    selected=relevant_extract(raw,"Why do elephants fear bees?",("elephant bee sound retreat",))
    assert passage in selected


def test_full_reference_fetch_uses_single_page_no_illegal_char_limit():
    import json
    from science_sources import full_reference_extract
    response=Mock(status_code=200)
    response.__enter__=Mock(return_value=response)
    response.__exit__=Mock(return_value=False)
    response.iter_content.return_value=[json.dumps({"query":{"pages":[{"pageid":123,"extract":"Full article text."}]}}).encode()]
    client=Mock();client.get.return_value=response
    assert full_reference_extract(client,"https://en.wikipedia.org/w/api.php",123)=="Full article text."
    params=client.get.call_args.kwargs["params"]
    assert params["pageids"]=="123" and "exchars" not in params and "exintro" not in params

@pytest.mark.parametrize("topic,animal",[
    ("Why Do Wolves Howl at Night?","wolf"),("Warum heulen Wölfe nachts?","wolf"),
    ("Why Do Horses Sleep Standing Up?","horse"),("Warum schlafen Pferde im Stehen?","horse"),
    ("Why Do Seals Clap Underwater?","seal"),("Warum klatschen Robben unter Wasser?","seal"),
    ("Why do flies rub their legs?","fly"),("Why do foxes hunt at night?","fox"),
])
def test_named_subject_has_real_search_fallback(topic,animal):
    from topic_footage import fallback_subject_plans,related_to_topic
    assert animal_subjects(topic)=={animal}
    rows=fallback_subject_plans(topic)
    assert rows and rows[0]["visual_search_query"]==animal
    assert all(related_to_topic(topic,p["object"],p["visual_search_query"]) for p in rows)

def test_127_explicit_people_and_sea_lion_captions_cannot_be_outvoted_by_similarity():
    from staged_visual_review import stable_visual_evidence
    positive={"state":"observed","matching_frames":3,"sampled_frames":3,"agrees":True}
    match={"crop_subject_proof":{"siglip_shadow_review":positive},"theme_review":positive}
    people={"models":{"florence":observation("A group of people sitting on chairs."),
                      "qwen":observation("The main visible subject is a person moving through a crowd.")}}
    sea_lion={"models":{"florence":observation("An animal in the water."),
                        "qwen":observation("The main visible subject is a sea lion in the water.")}}
    horse={"models":{"florence":observation("A person on a horse."),
                     "qwen":observation("A horse grazing in a field.")}}
    assert stable_visual_evidence("Why do horses sleep standing up?","horse",match,people)["state"]=="rejected"
    assert stable_visual_evidence("Why do seals clap underwater?","seal",match,sea_lion)["state"]=="rejected"
    assert stable_visual_evidence("Why do horses sleep standing up?","horse",match,horse)["state"]=="passed"

@pytest.mark.parametrize("topic,expected",[
    ("Why do hummingbirds fly backwards?",{"hummingbird"}),
    ("Why do bats fly at night?",{"bat"}),
    ("Why do airplanes fly?",set()),
    ("Warum fliegen Vögel?",{"bird"}),
    ("Why do flies rub their legs?",{"fly"}),
    ("Warum reiben Fliegen ihre Beine?",{"fly"}),
])
def test_animal_noun_not_a_flight_verb(topic,expected):
    assert animal_subjects(topic)==expected

def test_wolf_plural_is_also_valid_visual_caption():
    from hybrid_subject_guard import profile_for,caption_state
    assert caption_state(profile_for("Why do wolves howl at night?"),"Two wolves walking in snow.")=="corroborated"


def test_answer_source_retry_excludes_previous_rejected_bundle():
    from unittest.mock import Mock,patch
    from science_sources import Evidence,discover_answer_evidence
    topic="Why do wolves howl at night?"
    old=Evidence(topic,({"url":"https://example.test/old","excerpt":"Old source."},),"model_screened_reference")
    new=Evidence(topic,({"url":"https://example.test/new","excerpt":"New source."},),"model_screened_reference")
    with patch("science_sources.discover_evidence",side_effect=[old,new]) as lookup,patch("science_sources.screen_answer_sources",side_effect=[RuntimeError("science_sources_unavailable: rejected"),new]):
        result,_=discover_answer_evidence(topic,"en",Mock(),search_plan=(topic,("wolf howling",)))
    assert result is new
    assert "https://example.test/old" in lookup.call_args.kwargs["exclude_urls"]


def test_source_selection_typographic_difference_needs_no_extra_call():
    text="The birds’ wing‑tip motion changes during backwards flight."
    bundle=Evidence("Why do birds fly backwards?",({"id":"a","excerpt":text},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"answer_scope":"direct","selected":[{"source_id":"a","quote":"The birds' wing-tip motion changes during backwards flight."}]}
    result=screen_answer_sources(llm,bundle.topic,bundle)
    assert tuple({k:v for k,v in source.items() if k!="answer_passages"} for source in result.sources)==bundle.sources
    assert all(source["answer_passages"] for source in result.sources)
    llm.complete_json.assert_called_once()


def test_source_quote_repair_keeps_original_retrieval():
    text="The observed animals retreat when they hear the sounds of disturbed bees."
    bundle=Evidence("Why do elephants fear bees?",({"id":"a","excerpt":text},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.side_effect=[{"answer_scope":"direct","selected":[{"source_id":"a","quote":"The animals are frightened by insect activity."}]},
                                   {"answer_scope":"direct","selected":[{"passage_id":"p1"}]}]
    result=screen_answer_sources(llm,bundle.topic,bundle)
    assert tuple({k:v for k,v in source.items() if k!="answer_passages"} for source in result.sources)==bundle.sources
    assert all(source["answer_passages"] for source in result.sources)
    assert llm.complete_json.call_count==2


def test_source_selection_failure_keeps_retrieved_passages_and_distinguishes_technical_failure(tmp_path,monkeypatch):
    import json
    from science_sources import write_source_failure
    report=tmp_path/"science-report.json"
    monkeypatch.setenv("SCIENCE_REPORT",str(report))
    text="Animals can respond to the sounds produced by disturbed insects."
    bundle=Evidence("Why do elephants fear bees?",({"id":"a","excerpt":text},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"answer_scope":"none","selected":[]}
    with pytest.raises(RuntimeError,match="science_sources_unavailable:") as error:
        screen_answer_sources(llm,bundle.topic,bundle)
    llm.complete_json.assert_called_once()
    write_source_failure(str(error.value),report)
    data=json.loads(report.read_text())
    assert data["state"]=="failed" and data["sources"][0]["reviewed_excerpt"]==text
    assert data["scene_checks"][0]["state"]=="no_direct_answer"
    llm.complete_json.reset_mock()
    llm.complete_json.side_effect=RuntimeError("503")
    with pytest.raises(RuntimeError,match="science_review_unavailable:"):
        screen_answer_sources(llm,bundle.topic,bundle)
    llm.complete_json.assert_called_once()
    assert json.loads(report.read_text())["scene_checks"][0]["state"]=="technical_error"


def test_answer_first_curated_topic_reads_live_passages_not_old_narration():
    from science_sources import Evidence,discover_answer_evidence
    topic="Wie entstehen Nordlichter?"
    rows=[{"id":"official-live-1","url":"https://example.test/actual","excerpt":"Actual retrieved scientific passage."}]
    bundle=Evidence(topic,tuple(rows),"model_screened_reference")
    plan=("How do auroras form?",("aurora particle collisions",))
    with patch("science_sources._official_kind",return_value="fixture"),patch("science_sources.live_official_sources",return_value=rows),patch("science_sources.screen_answer_sources",return_value=bundle) as screen,patch("science_sources.discover_production_evidence") as old:
        evidence,actual=discover_answer_evidence(topic,"de",Mock(),search_plan=plan)
    assert evidence==bundle and actual==plan
    assert screen.call_args.args[2].method=="model_screened_reference"
    old.assert_not_called()


def test_unavailable_official_pages_fall_back_to_live_search():
    topic="Wie entstehen Nordlichter?"
    bundle=Evidence(topic,({"id":"wiki-1","excerpt":"Actual retrieved scientific passage."},),"model_screened_reference")
    plan=("How do auroras form?",("aurora particle collisions",))
    with patch("science_sources._official_kind",return_value="fixture"),patch("science_sources.live_official_sources",return_value=[]),patch("science_sources.discover_evidence",return_value=bundle) as lookup,patch("science_sources.screen_answer_sources",return_value=bundle):
        evidence,_=discover_answer_evidence(topic,"de",Mock(),search_plan=plan)
    assert evidence==bundle and lookup.call_args.kwargs["live_only"] is True


def test_general_mechanism_without_requested_condition_is_not_a_complete_source():
    topic="Why do birds sing before sunrise?"
    passage="Birds use songs to communicate with others and defend their territories."
    evidence=Evidence(topic,({"id":"s","url":"https://example.test/actual","excerpt":passage},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"answer_scope":"partial","selected":[{"source_id":"s","quote":passage}]}
    with pytest.raises(RuntimeError,match="science_sources_unavailable:"):
        screen_answer_sources(llm,topic,evidence)
    llm.complete_json.assert_called_once()


def test_exact_retrieved_measurement_may_reach_full_semantic_audit():
    from science_fact_guard import validate_unsourced_quantities
    topic="Wie entstehen Nordlichter?"
    story=SimpleNamespace(scenes=[SimpleNamespace(narration="Das Licht entsteht in 500 Kilometern Höhe.")])
    evidence=Evidence(topic,({"id":"s","url":"https://example.test/source","excerpt":"The upper limit was 500 kilometers."},),"model_screened_reference")
    validate_unsourced_quantities(story,topic,evidence=evidence)
    with pytest.raises(RuntimeError,match="unverified_quantitative_claim"):
        validate_unsourced_quantities(story,topic)
    story.scenes[0].narration="Das Licht entsteht in 700 Kilometern Höhe."
    with pytest.raises(RuntimeError,match="unverified_quantitative_claim"):
        validate_unsourced_quantities(story,topic,evidence=evidence)


def test_source_repair_can_select_actual_passage_without_copying_quote():
    topic="How do birds fly?"
    passage="Birds use their wings to generate lift and thrust during flight."
    bundle=Evidence(topic,({"id":"s","url":"https://example.test/source","excerpt":passage},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.side_effect=[{"answer_scope":"direct","selected":[{"source_id":"s","quote":"not a literal passage"}]},
                                   {"answer_scope":"direct","selected":[{"passage_id":"p1"}]}]
    assert screen_answer_sources(llm,topic,bundle).sources==({**bundle.sources[0],"answer_passages":[passage]},)
    assert llm.complete_json.call_count==2


def test_source_selection_retains_the_exact_answer_passage_for_writer():
    from simple_story import reference_context,normalize_spoken_punctuation
    passage="The observed animals retreat when they hear the sounds of disturbed bees."
    evidence=Evidence("Why do elephants fear bees?",({"id":"a","url":"https://example.test/a","excerpt":passage},),"model_screened_reference")
    llm=Mock()
    llm.complete_json.return_value={"answer_scope":"direct","selected":[{"source_id":"a","quote":passage}]}
    selected=screen_answer_sources(llm,evidence.topic,evidence)
    assert reference_context(selected)[0]["answer_passages"]==[passage]
    assert normalize_spoken_punctuation("Das Licht leuchtet – auch nachts.")=="Das Licht leuchtet, auch nachts."
    assert normalize_spoken_punctuation("The sea is cold—very cold.")=="The sea is cold—very cold."


def test_media_timeout_is_not_a_measured_semantic_rejection():
    import subprocess
    from media_validation import _run,transient_media_failure,ValidationError
    with patch("media_validation.subprocess.run",side_effect=subprocess.TimeoutExpired("ffmpeg",1)):
        with pytest.raises(ValidationError,match="media_command_timeout") as error:
            _run(["ffmpeg"],timeout=1)
    assert transient_media_failure(str(error.value))
    assert not transient_media_failure("Actual output crop lacks the requested subject in two of three frames")


def test_full_answer_cannot_survive_a_missing_citation():
    quote = "The observers recorded calls between separated members of the group."
    evidence = Evidence("When do the calls occur?", ({"id":"s","excerpt":quote},), "model_screened_reference")
    reviewer = Mock()
    reviewer.complete_json.side_effect = [
        {"answer_scope":"direct","selected":[{"source_id":"s","quote":quote},
                                              {"source_id":"missing","quote":"At night."}]},
        {"answer_scope":"partial","selected":[{"passage_id":"p1"}]},
    ]
    with pytest.raises(RuntimeError, match="science_sources_unavailable"):
        screen_answer_sources(reviewer, evidence.topic, evidence)
    assert reviewer.complete_json.call_count == 2


def test_time_of_day_question_rejects_a_general_behavior_quote():
    topic = "Why do wolves howl at night?"
    quote = "Wolves howl to assemble the pack before and after hunts."
    evidence = Evidence(topic, ({"id":"s","excerpt":quote},), "model_screened_reference")
    reviewer = Mock()
    reviewer.complete_json.return_value = {"answer_scope":"direct","selected":[{"source_id":"s","quote":quote}]}
    with pytest.raises(RuntimeError, match="omits the time of day"):
        screen_answer_sources(reviewer, topic, evidence)


def test_source_selection_compacts_large_bundle_and_keeps_original_evidence():
    import json
    topic="Why do wolves howl at night?"
    timing="Observers recorded most wolf howls at night during the monitoring period."
    filler=" ".join(f"Wolves live in groups and were observed in region {i}." for i in range(100))
    evidence=Evidence(topic,tuple({"id":f"s{i}","title":"Wolf observations","tier":"research_abstract",
                                  "excerpt":filler+" "+timing} for i in range(9)),"model_screened_reference")
    reviewer=Mock()
    def choose(system,prompt,schema):
        payload=json.loads(prompt)
        match=next(row for row in payload["literal_passages"] if row["source_id"]=="s8" and row["quote"]==timing)
        return {"answer_scope":"observed_pattern","selected":[{"passage_id":match["id"]}]}
    reviewer.complete_json.side_effect=choose
    selected=screen_answer_sources(reviewer,topic,evidence)
    payload=json.loads(reviewer.complete_json.call_args.args[1])
    assert len(payload["sources"])==9
    assert sum(len(row["quote"]) for row in payload["literal_passages"])<=9000
    assert timing in selected.sources[0]["excerpt"]


def test_source_retry_catalog_does_not_duplicate_full_excerpts():
    import json
    passage="The observed animals retreat when they hear the sounds of disturbed bees."
    evidence=Evidence("Why do elephants fear bees?",({"id":"a","excerpt":passage},),"model_screened_reference")
    reviewer=Mock()
    reviewer.complete_json.side_effect=[{"answer_scope":"direct","selected":[{"source_id":"a","quote":"invalid quote"}]},
                                       {"answer_scope":"direct","selected":[{"passage_id":"p1"}]}]
    selected=screen_answer_sources(reviewer,evidence.topic,evidence)
    payload=json.loads(reviewer.complete_json.call_args.args[1])
    assert "excerpt" not in payload["sources"][0]
    assert payload["literal_passages"][0]["quote"]==passage
    assert selected.sources[0]["answer_passages"]==[passage]


def test_catalog_keeps_complementary_sources_when_first_is_verbose():
    from science_sources import literal_source_passages
    verbose=" ".join(f"Researchers observed animal behavior during monitoring session {i}." for i in range(100))
    timing="The animals called most frequently after sunset during the study."
    evidence=Evidence("When do animals call?",({"id":"long","excerpt":verbose},{"id":"timing","excerpt":timing}),"model_screened_reference")
    catalog=literal_source_passages(evidence)
    assert len(catalog)<=75
    assert ("timing",timing) in catalog.values()
    assert any(sid=="long" for sid,_ in catalog.values())
    originals={src["id"]:src["excerpt"] for src in evidence.sources}
    assert all(quote in originals[sid] for sid,quote in catalog.values())
    assert sum(len(quote) for _,quote in catalog.values())<=9000


def test_source_refresh_reuses_existing_search_plan():
    topic="Why do wolves howl at night?"
    plan=(topic,("wolf howling daily timing",))
    evidence=Evidence(topic,({"id":"a","url":"https://example.test/a","excerpt":"New source."},),"model_screened_reference")
    with patch("science_sources.plan_research_search") as planner,patch("science_sources.discover_evidence",return_value=evidence) as search,patch("science_sources.screen_answer_sources",return_value=evidence):
        result,actual=discover_answer_evidence(topic,"en",Mock(),exclude_urls=("https://example.test/old",),search_plan=plan)
    planner.assert_not_called()
    assert search.call_args.kwargs["extra_queries"]==plan[1]
    assert result==evidence and actual==plan


def test_catalog_keeps_passage_after_retrieval_gap_without_joining_across_gap():
    from science_sources import literal_source_passages
    first="The wolves were monitored in a protected reserve."
    second="The highest frequency of howling occurred after sunset."
    evidence=Evidence("Why do wolves howl at night?",({"id":"s","excerpt":first+" [...] "+second},),"model_screened_reference")
    catalog=literal_source_passages(evidence)
    assert ("s",second) in catalog.values()
    assert all(quote in evidence.sources[0]["excerpt"] and "[...]" not in quote for _,quote in catalog.values())


def test_timing_studies_use_indexed_first_review_without_recopying_quotes():
    import json
    topic="Why do wolves howl at night?"
    observation="All sessions recorded occurred from dusk through early morning, with an evening peak for one pack."
    context="Howling sessions were monitored at two Minnesota wolf pack homesites for 2255 h between 29 April and 3 August 1973."
    second="As most instances of howling occur at night, the system provides location information that would otherwise be unavailable to researchers."
    evidence=Evidence(topic,(
        {"id":"a","title":"Howling at two Minnesota wolf pack summer homesites","tier":"research_abstract","excerpt":context+" "+observation},
        {"id":"b","title":"Tracking cryptic animals using acoustic multilateration: A system for long-range wolf detection.","tier":"research_abstract","excerpt":second}),"model_screened_reference")
    reviewer=Mock()
    def choose(system,prompt,schema):
        catalog=json.loads(prompt)["literal_passages"]
        ids=[row["id"] for row in catalog if row["quote"] in (observation,context)]
        assert ids and "observed_pattern, NOT partial" in system
        return {"answer_scope":"observed_pattern","selected":[{"passage_id":key} for key in ids]}
    reviewer.complete_json.side_effect=choose
    result=screen_answer_sources(reviewer,topic,evidence)
    reviewer.complete_json.assert_called_once()
    assert observation in result.sources[0]["answer_passages"]
    assert result.sources[0]["answer_scope"]=="observed_pattern"


def test_timing_scope_still_fails_closed_after_two_partial_verdicts():
    import pytest
    topic="Why do wolves howl at night?"
    evidence=Evidence(topic,tuple({"id":str(i),"tier":"research_abstract","excerpt":"The wolves called at night during the monitoring period."} for i in range(2)),"model_screened_reference")
    reviewer=Mock()
    reviewer.complete_json.return_value={"answer_scope":"partial","selected":[]}
    with pytest.raises(RuntimeError,match="science_sources_unavailable"):
        screen_answer_sources(reviewer,topic,evidence)
    assert reviewer.complete_json.call_count==2


def test_production_reuses_retrieved_timing_evidence_without_quote_selection_call():
    topic="Why do wolves howl at night?"
    observation="All sessions recorded occurred from dusk through early morning, with an evening peak for one pack."
    bundle=Evidence(topic,({"id":"a","url":"https://example.test/study","tier":"research_abstract","excerpt":observation},),"model_screened_reference")
    reviewer=Mock()
    with patch("science_sources._official_kind",return_value=None),patch("science_sources.discover_evidence",return_value=bundle) as search,patch("science_sources.screen_answer_sources") as screen:
        evidence,plan=discover_answer_evidence(topic,"en",reviewer,search_plan=(topic,("wolf howling daily timing",)),screen=False)
    assert evidence.sources==bundle.sources
    search.assert_called_once()
    screen.assert_not_called()
    reviewer.complete_json.assert_not_called()


def test_production_live_official_passages_do_not_require_extra_source_review():
    topic="Wie entstehen Nordlichter?"
    source={"id":"official-live-1","url":"https://example.test/aurora","tier":"official_science","excerpt":"Charged particles interact with gases in Earth's upper atmosphere."}
    reviewer=Mock()
    with patch("science_sources._official_kind",return_value="aurora"),patch("science_sources.live_official_sources",return_value=[source]),patch("science_sources.screen_answer_sources") as screen:
        evidence,_=discover_answer_evidence(topic,"de",reviewer,search_plan=("How do auroras form?",("aurora formation",)),screen=False)
    assert evidence.sources==(source,)
    screen.assert_not_called()


def test_production_compacts_realistic_mixed_wolf_search_results():
    topic="Why do wolves howl at night?"
    observation="All sessions recorded occurred from dusk through early morning. Much of the howling seemed to be involved in the coordination of pack activities."
    sources=[
        {"id":"journal-1","title":"Howling at two Minnesota wolf pack summer homesites","tier":"research_abstract","excerpt":observation},
        {"id":"journal-2","title":"Environmental and social factors influencing wolf howling behavior","tier":"research_abstract","excerpt":"Time of day affected wolves' responses during howling surveys."},
        {"id":"research-1","title":"Bioacoustic detection of wolves using AI","tier":"research_abstract","excerpt":"Researchers detected wolves with automated audio recordings."},
        {"id":"research-2","title":"Livestock predation patterns by gray wolves and Persian leopards","tier":"research_abstract","excerpt":"Livestock predation is an important conservation concern."},
        {"id":"research-3","title":"An ancient dog breed regulates pitch when howling with music","tier":"research_abstract","excerpt":"Dogs respond to music."},
        {"id":"wiki-1","title":"Night Wolves","tier":"community_edited_reference","excerpt":"A motorcycle club. "*200},
        {"id":"wiki-2","title":"Howling","tier":"community_edited_reference","excerpt":"Wolves howl to signal their positions to one another and to call the pack to assemble."},
        {"id":"wiki-3","title":"Japanese wolf","tier":"community_edited_reference","excerpt":"An extinct species of wolf. "*200},
    ]
    evidence=Evidence(topic,tuple(sources),"model_screened_reference")
    with patch("science_sources._official_kind",return_value=None),patch("science_sources.discover_evidence",return_value=evidence):
        selected,_=discover_answer_evidence(topic,"en",Mock(),search_plan=(topic,("wolf howling daily timing",)),screen=False)
    ids={src["id"] for src in selected.sources}
    assert {"journal-1","journal-2","wiki-2"}<=ids
    assert len(ids)<=4 and not ids.intersection({"wiki-1","research-3"})
    assert sum(len(src["excerpt"]) for src in selected.sources)<=6000


def test_native_english_production_retrieval_only_plans_after_failed_lookup():
    topic="Why do wolves howl at night?"
    bundle=Evidence(topic,({"id":"journal-1","title":"Wolf howling","url":"https://example.test/study","tier":"research_abstract","excerpt":"Howling was recorded from dusk through early morning."},),"model_screened_reference")
    with patch("science_sources._official_kind",return_value=None),patch("science_sources.discover_evidence",side_effect=[RuntimeError("science_sources_unavailable: no sources"),bundle]) as lookup,patch("science_sources.plan_research_search",return_value=(topic,("wolf howling daily activity",))) as planner:
        evidence,plan=discover_answer_evidence(topic,"en",Mock(),search_plan=(topic,()),screen=False)
    assert lookup.call_count==2 and planner.call_count==1
    assert evidence.sources==bundle.sources
    assert plan[1]==("wolf howling daily activity",)


def test_aurora_fallback_uses_physical_subject_instead_of_generic_northern_light_tokens():
    from question_grounding import reference_relevant
    topic="Wie entstehen Nordlichter?"
    unrelated={"id":"research-1","title":"Northern South China Sea granitoids","url":"https://example.test/rocks","tier":"research_abstract","excerpt":"Northern basin granitoids contain light rare earth elements."}
    related={"id":"wiki-1","title":"Aurora","url":"https://example.test/aurora","tier":"community_edited_reference","excerpt":"Auroras occur when electrons collide with gases in Earth's upper atmosphere."}
    assert not reference_relevant(topic,unrelated["title"],unrelated["excerpt"])
    assert reference_relevant(topic,related["title"],related["excerpt"])
    with patch("science_sources.live_official_sources",return_value=[]),patch("science_sources.discover_evidence",return_value=Evidence(topic,(unrelated,related),"model_screened_reference")) as retrieve,patch("science_sources.plan_research_search") as planner:
        evidence,plan=discover_answer_evidence(topic,"de",Mock(),search_plan=(topic,()),screen=False)
    assert evidence.sources==(related,)
    assert retrieve.call_args.args[0]=="How do auroras form?"
    assert retrieve.call_args.kwargs["extra_queries"][0]=="aurora borealis"
    planner.assert_not_called()


def test_known_german_physical_questions_reuse_existing_subject_vocabulary():
    from science_sources import plan_research_search
    from topic_footage import deterministic_stock_shots
    llm=Mock()
    for topic,subject in (("Wie entstehen Geysire?","geyser"),("Wie entstehen Erdrutsche?","landslide"),("Wie funktioniert ein Weltraumteleskop?","space telescope")):
        question,queries=plan_research_search(llm,topic,"de")
        assert subject in question and subject in queries
        assert deterministic_stock_shots(topic)
    llm.complete_json.assert_not_called()
