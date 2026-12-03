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


MOON = "Why Does the Moon Turn Blood Red During an Eclipse?"
GIRAFFE = "Why Don't Giraffes Faint When They Bend Down to Drink?"

def test_119_moon_wrong_sources_and_answer():
    from question_grounding import narration_relevant
    assert not reference_relevant(MOON, "Blood moon prophecy", "A prophecy about a red moon during a lunar eclipse.")
    assert not reference_relevant(MOON, "January 2018 lunar eclipse", "The moon entered Earth's shadow during the eclipse.")
    assert not narration_relevant(MOON, ["The Moon goes dark and an eclipse lasts two hours."])
    assert narration_relevant(MOON, ["During a lunar eclipse sunlight is filtered by Earth's atmosphere. Blue light scatters more and red light reaches the Moon."])

def test_119_nasa_actual_paragraph_and_alternate():
    client = Mock()
    paragraph = ("During a lunar eclipse, the Moon appears red because sunlight passes through Earth's atmosphere. "
                 "Blue light scatters more easily than red light. The red light reaches the lunar surface.")
    client.get.return_value = Response(("<html><p>"+paragraph+"</p></html>").encode())
    first = university_sources(client, MOON)
    assert first[0]["tier"] == "official_science"
    assert first[0]["url"] == "https://science.nasa.gov/moon/eclipses/"
    second = university_sources(client, MOON, exclude_urls=[first[0]["url"]])
    assert second and second[0]["url"] != first[0]["url"]
    assert not university_sources(client, MOON, exclude_urls=[first[0]["url"],second[0]["url"]])

def test_119_giraffe_verified_paper_retrieval():
    client = Mock()
    abstract = ("In giraffes, when the head was lowered for drinking, central blood pressure decreased and heart rate fell. "
                "Carotid blood flow was unchanged while cephalic resistance increased. Drinking caused a rise in central blood pressure.")
    client.get.return_value = Response({"resultList":{"result":[{"pmid":"40260757","title":"Hemodynamics and Drinking in the Giraffe","abstractText":abstract}]}})
    rows = europe_pmc_sources(client, GIRAFFE)
    assert rows[0]["url"] == "https://pubmed.ncbi.nlm.nih.gov/40260757/"
    assert "EXT_ID:40260757" in client.get.call_args_list[0].kwargs["params"]["query"]
    assert not reference_relevant(GIRAFFE, "Giraffe", "Giraffes have long necks and drink water.")

def test_119_partial_tangent_refreshes_reference(monkeypatch, tmp_path):
    from theme_story import draft_theme_story
    report = tmp_path / "science.json"
    monkeypatch.setenv("SCIENCE_REPORT", str(report))
    draft = SimpleNamespace(scenes=[SimpleNamespace(narration="The Moon turns red in a lunar eclipse."),
                                   SimpleNamespace(narration="Light is filtered through the atmosphere.")])
    old = Evidence(MOON, ({"url":"https://old.example","title":"January 2018 lunar eclipse","excerpt":"The eclipse lasted two hours."},), "model_screened_reference")
    new = Evidence(MOON, ({"url":"https://new.example","title":"Lunar eclipse","excerpt":"Red light reaches the Moon after scattering in Earth's atmosphere during a lunar eclipse."},), "model_screened_reference")
    studio = SimpleNamespace(llm=Mock(), draft=Mock(return_value=(draft,None,None)))
    def review(script,evidence,*a,**k):
        if evidence is old:
            report.write_text(json.dumps({"scene_checks":[{"scene":1,"supported":False,"reason":"The provided sources do not explain the causal mechanism."},{"scene":2,"supported":True}]}))
            raise RuntimeError("science_claim_unverified: unsupported narration scene")
    palette = SimpleNamespace(items=[SimpleNamespace(duration=30)]*2)
    with patch("science_sources.screen_narration",side_effect=review),patch("science_sources.discover_evidence",return_value=new) as refresh,patch("science_sources.rejected_claim_feedback",return_value="repair"),patch("editorial_quality.assess",return_value={"state":"passed"}),patch("science_fact_guard.validate_unsourced_quantities"),patch("retention_storyboard.audit_storyboard"),patch("short_recovery.save_reviewed_script"),patch("media_first.prepare_verified_palette",return_value=palette):
        draft_theme_story(studio,SimpleNamespace(language="en"),MOON,old)
    refresh.assert_called_once_with(MOON,"en",exclude_urls=["https://old.example"])
    assert studio.draft.call_count == 2


def test_119_specific_real_footage_queries():
    from topic_footage import deterministic_stock_shots
    moon = deterministic_stock_shots(MOON)
    giraffe = deterministic_stock_shots(GIRAFFE)
    assert moon and all("eclipse" in row["visual_search_query"] or "moon" in row["visual_search_query"] for row in moon)
    assert giraffe and all("giraffe" in row["visual_search_query"] for row in giraffe)
    assert any("drinking" in row["visual_search_query"] for row in giraffe)


@pytest.mark.parametrize("passage_id,first_verdict,first_reason,expected,calls", [
    ("p1", True, "Assess source passage.", True, 2),
    ("invented", True, "Assess source passage.", False, 2),
    ("p1", False, "Assess source passage.", False, 1),
    ("p1", True, "The claim is not explicitly supported.", False, 1),
])
def test_120_citation_repair_never_bypasses_science_gate(tmp_path,passage_id,first_verdict,first_reason,expected,calls):
    from science_sources import screen_narration
    quote = "Blue light scatters more readily in Earth's atmosphere than red light."
    source = {"id":"nasa","title":"Lunar eclipse","url":"https://example.test/source",
              "tier":"official_science","license":"fixture","excerpt":quote}
    bundle = Evidence(MOON, (source,), "model_screened_reference")
    script = SimpleNamespace(scenes=[SimpleNamespace(narration="During a lunar eclipse, red light reaches the Moon because blue light scatters more in Earth's atmosphere.")])
    first = {"checks":[{"scene":1,"supported":first_verdict,"source_id":"nasa","quote":"","reason":first_reason}]}
    second = {"checks":[{"scene":1,"supported":True,"passage_id":passage_id,"reason":"Assess source passage."}]}
    with patch("science_sources._strict_science_review_json",side_effect=[first,second]) as review:
        if expected:
            screen_narration(script,bundle,Mock(),path=tmp_path/"science.json")
            report = json.loads((tmp_path/"science.json").read_text())
            assert report["scene_checks"][0]["quote"] == quote
        else:
            with pytest.raises(RuntimeError,match="unsupported narration scene"):
                screen_narration(script,bundle,Mock(),path=tmp_path/"science.json")
        assert review.call_count == calls

@pytest.mark.parametrize("topic,url,excerpt", [
    (MOON, "https://science.nasa.gov/moon/eclipses/",
     "In a lunar eclipse red sunlight passes through the atmosphere. Blue wavelengths scatter more easily. Sunsets look red for the same reason."),
    (GIRAFFE, "https://pure.au.dk/portal/en/publications/hemodynamics-and-drinking-in-the-giraffe/",
     "In giraffes carotid blood flow was unchanged while drinking. Brain arteries exhibit a myogenic response. A pressure increase is likely due to the jugular veins being affected by swallowing."),
])
def test_source_seed_only_for_exact_question_with_retrieved_support(topic,url,excerpt):
    from editorial_seed import seed_payload
    from question_grounding import narration_relevant
    source = {"url":url,"excerpt":excerpt}
    evidence = Evidence(topic,(source,),"model_screened_reference")
    payload = seed_payload(topic,"en",evidence)
    assert payload and len(payload["scenes"]) == 3
    assert narration_relevant(topic,[s["narration"] for s in payload["scenes"]])
    assert not seed_payload(topic + " in a different context","en",evidence)
    assert not seed_payload(topic,"de",evidence)
    assert not seed_payload(topic,"en",Evidence(topic,({"url":url,"excerpt":"Unrelated."},),"model_screened_reference"))


def test_autumn_source_must_explain_color_change_not_just_leaf_or_moth():
    topic="Warum färben sich Blätter im Herbst bunt?"
    assert not reference_relevant(topic,"Fall webworm","A moth whose larvae eat leaves in fall.")
    assert not reference_relevant(topic,"Leaf","Leaves are green due to chlorophyll.")
    paragraph="In autumn, leaves lose chlorophyll. Carotenoid pigments become visible and red anthocyanin pigments may be newly produced in some leaves."
    assert reference_relevant(topic,"The Process of Leaf Color Change",paragraph)
    client=Mock()
    client.get.return_value=Response(("<html><p>"+paragraph+"</p></html>").encode())
    rows=university_sources(client,topic)
    assert len(rows)==2
    assert rows[0]["url"].startswith("https://harvardforest.fas.harvard.edu/")
    assert rows[1]["url"].startswith("https://hort.extension.wisc.edu/")
    assert rows[0]["excerpt"]==paragraph

def test_animal_research_not_metaphorical_balance_test_or_robot():
    assert not reference_relevant("Why do flamingos stand on one leg?","Relationship between physical development and coordinative abilities in adolescent girls","The flamingo one leg test measured muscle balance.")
    assert not reference_relevant("Why do dolphins jump?","Quantifying the leaping motion using a bionic robotic dolphin platform","Dolphin leaping and energy efficiency were modeled.")


def test_125_answer_specific_research_and_ocean_routing():
    from question_grounding import research_family,answer_signal
    from fact_checked_topics import verified_documentary_kind
    humming="Why do hummingbirds fly backwards?"
    chameleon="How do chameleons really change color?"
    assert research_family(humming)=="hummingbird_backward"
    assert research_family(chameleon)=="chameleon_color"
    assert not reference_relevant(humming,"Sword-billed hummingbird","It uses its bill to drink nectar from flowers and hawks for insects.")
    assert not reference_relevant(chameleon,"Bioinspired Photodriven Camouflaged Soft Robot","Chameleon guanine lattice reflects different wavelengths.")
    assert answer_signal(humming,"Hummingbirds adjust their wing kinematics during backward flight.")
    assert answer_signal(chameleon,"Chameleons tune guanine crystal lattice spacing and change reflected wavelengths.")
    assert verified_documentary_kind("Why Do Some Ocean Waves Glow Blue at Night?")=="ocean_glow_bioluminescence"
    assert verified_documentary_kind("Why do ocean waves form?")=="ocean_waves"


def test_journal_doi_without_pubmed_id_is_screened_like_other_research():
    client=Mock()
    abstract=("A fungal parasite manipulates the behavior of carpenter ants. Fungal cells colonize muscle tissue while the brain is not invaded. ")*3
    row={"doi":"10.1234/fixture.ant","source":"AGR","journalTitle":"Fixture Journal","title":"Fungal parasite networks in behaviorally manipulated ants","abstractText":abstract}
    client.get.return_value=Response({"resultList":{"result":[row]}})
    results=europe_pmc_sources(client,ANT)
    assert results[0]["url"]=="https://doi.org/10.1234/fixture.ant"
    assert not europe_pmc_sources(client,ANT,exclude_urls=[results[0]["url"]])
    row["source"]="PPR"
    assert not europe_pmc_sources(client,ANT)
    row["source"]="AGR"
    row["abstractText"]="Unrelated."
    assert not europe_pmc_sources(client,ANT)


def test_generic_scholarly_search_reserves_broad_inflected_subject_query():
    from research_fallback import _scholarly_pair
    query=_scholarly_pair(["wolves","howl","night"])
    assert 'TITLE_ABS:"wolf"' in query and 'TITLE_ABS:"wolves"' in query
    assert 'TITLE_ABS:"howling"' in query and 'TITLE_ABS:"howl"' in query
    assert "night" not in query
    client=Mock()
    client.get.return_value=Response({"resultList":{"result":[]}})
    europe_pmc_sources(client,"Why do wolves howl at night?",extra_queries=("wolf nocturnal communication behavior","canis lupus vocalization frequency","wolf howl acoustic transmission"))
    queries=[row.kwargs["params"]["query"] for row in client.get.call_args_list]
    assert query in queries and len(queries)<=5


def test_general_question_avoids_unasked_application_when_direct_article_exists():
    from question_grounding import scope_general_references
    direct={"tier":"community_edited_reference","title":"Solar panel","excerpt":"Solar panels convert light into electricity. "*8}
    tangent={"tier":"community_edited_reference","title":"Solar panels on spacecraft","excerpt":"Spacecraft use solar panels. "*8}
    research=dict(tangent,tier="research_abstract")
    assert scope_general_references("How do solar panels generate electricity?",[direct,tangent,research])==[direct,research]
    assert scope_general_references("How do solar panels work on spacecraft?",[direct,tangent])==[direct,tangent]
    assert scope_general_references("How do solar panels generate electricity?",[tangent])==[tangent]
    assert not reference_relevant("How do landslides happen?","Landslide (disambiguation)","Landslide may refer to a geological process.")
    assert not reference_relevant("How do landslides happen?","Landslide","Landslide may also refer to: music and films.")


def test_audience_source_priority_removes_unasked_technology_papers():
    from science_sources import audience_reference_priority
    direct={"title":"Peafowl feather coloration","excerpt":"Peacock feathers show structural color."}
    imitation={"title":"Peacock-inspired materials for encryption","excerpt":"Peacock feathers inspired materials."}
    assert audience_reference_priority("Why do peacock feathers shimmer?",[imitation,direct])==[direct]
    assert audience_reference_priority("How do peacock-inspired materials work?",[imitation,direct])==[imitation,direct]


def test_soccer_curve_research_and_visual_queries_are_grounded():
    from science_sources import _official_kind,_OFFICIAL
    from topic_footage import deterministic_stock_shots,related_to_topic
    topic="Why does a soccer ball curve in midair?"
    assert _official_kind(topic)=="soccer_ball_curve"
    assert len(_OFFICIAL["soccer_ball_curve"])>=2
    shots=deterministic_stock_shots(topic)
    assert len(shots)>=4 and all(related_to_topic(topic,p["object"],p["visual_search_query"]) for p in shots)
    assert not related_to_topic(topic,"stadium","stadium aerial")

def test_running_side_stitch_research_excludes_disney_and_camera_angle():
    from question_grounding import reference_relevant
    from science_sources import _official_kind
    from research_fallback import mechanism_queries
    topic="Why do you get a side stitch when running?"
    assert not reference_relevant(topic,"Leroy & Stitch","Leroy & Stitch is a 2006 American animated science fiction comedy television film.")
    assert reference_relevant(topic,"Exercise-related transient abdominal pain","Exercise-related transient abdominal pain is common in running and its exact cause is unclear.")
    assert _official_kind(topic)=="side_stitch"
    assert mechanism_queries(topic)[0]=="exercise related transient abdominal pain"
