"""Offline regression for targeted subject guards; no inference accuracy claim."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from hybrid_subject_guard import profile_for, caption_state, contrast_review, review_candidate
from hybrid_visual import use_hybrid, seed_plans
from science_sources import Evidence, source_fact_cards, evidence_prompt

CAT=profile_for("Why Do Cats Stare at Nothing?")
SLEEP=profile_for("Warum vergessen wir unsere Träume?")
SPEC=SimpleNamespace(object="cat",visual_search_query="pet cat")

@pytest.mark.parametrize("profile,text,state",[
    (CAT,"A tiger lying in a forest.","contradicted"),
    (CAT,"A lion in the grass.","contradicted"),
    (CAT,"A white cat standing on a piano.","corroborated"),
    (CAT,"A cat and a tiger.","uncertain"),
    (CAT,"Not a tiger, a domestic cat.","uncertain"),
    (SLEEP,"A man using gym equipment.","contradicted"),
    (SLEEP,"A newborn baby sleeping in a stroller.","corroborated"),
    (SLEEP,"A woman in a bed.","corroborated"),
    (SLEEP,"A person.","uncertain")])
def test_caption_conflicts(profile,text,state):
    assert caption_state(profile,text)==state

def test_profiles_are_narrow_and_bilingual():
    assert profile_for("Warum starren Katzen ins Leere?")==CAT
    assert profile_for("Why Do We Forget Our Dreams?")==SLEEP
    assert profile_for("How do lions hunt?")["generic_animal"]
    assert caption_state(profile_for("How do lions hunt?"),"A zebra in grass.")=="contradicted"
    assert all("cat" in p["visual_search_query"] for p in seed_plans("Why Do Cats Stare at Nothing?"))
    assert any("domestic cat" in p["visual_search_query"] for p in seed_plans("Why Do Cats Stare at Nothing?"))

def test_multi_frame_contrast_rejects_majority_wrong_not_single_frame():
    wrong=[.22,.21,.31,.20,.20,.20]
    good=[.32,.29,.20,.21,.21,.20]
    assert contrast_review(CAT,[1,2,3],lambda f,c:[wrong,wrong,good])["state"]=="contradicted"
    assert contrast_review(CAT,[1,2,3],lambda f,c:[good,good,wrong])["state"]=="corroborated"
    near=[.24,.23,.24,.23,.20,.20]
    assert contrast_review(CAT,[1,2,3],lambda f,c:[near]*3)["state"]=="uncertain"

def test_bad_scores_fail_closed():
    with pytest.raises(ValueError):
        contrast_review(CAT,[1,2,3],lambda f,c:[[float("nan")]*5]*3)
    with pytest.raises(ValueError):
        contrast_review(CAT,[1],lambda f,c:[])

def test_two_caption_models_can_reject_clips_before_pool():
    matcher=SimpleNamespace(_similarities=lambda f,c:[[.31,.29]+[.2]*(len(c)-2)]*3)
    review={"models":{"florence":{"state":"observed","caption":"A tiger."},
                      "qwen":{"state":"observed","caption":"A tiger in a forest."}}}
    with patch("visual_language_review.observe",return_value=review):
        result,_=review_candidate(CAT,[1,2,3],matcher,SPEC)
    assert result["reason"]=="two_caption_models_explicit_conflict"

def test_missing_or_single_caption_is_not_a_new_hard_failure():
    matcher=SimpleNamespace(_similarities=lambda f,c:[[.31,.29]+[.2]*(len(c)-2)]*3)
    for review in ({"state":"disabled"},{"models":{"florence":{"state":"observed","caption":"A tiger."}}}):
        with patch("visual_language_review.observe",return_value=review):
            result,_=review_candidate(CAT,[1,2,3],matcher,SPEC)
        assert result["state"] in {"corroborated", "uncertain"}

def test_selective_qwen_saves_call_only_after_corroboration():
    import visual_language_review as review
    with use_hybrid(), patch.dict("os.environ",{"PURFFLE_VLM_SHADOW":"1"}), patch.object(review,"_COUNTS",{"florence":0,"qwen":0}), patch.object(review,"_FAILED",set()), patch.object(review,"_infer",return_value="A domestic cat.") as infer:
        output=review.observe([1,2,3],"cat","cat",positive_caption=lambda text:caption_state(CAT,text)=="corroborated")
        assert output["models"]["qwen"]["state"]=="not_needed_corroborated"
        assert infer.call_count==1

def test_editorial_cards_keep_actual_answer_even_without_title_overlap():
    excerpt="Ever wake up with a dream? Storing and retrieving memories matters. Sleep affects recall."
    e=Evidence("Warum vergessen wir unsere Träume?",({"id":"editorial-1","title":"Prior brief","url":"https://example.org","excerpt":excerpt},),"model_screened_editorial_dossier")
    assert source_fact_cards(e)==["[editorial-1] Storing and retrieving memories matters.", "[editorial-1] Sleep affects recall."]
    assert "A question-only hook cannot pass" in evidence_prompt(e)

def test_guard_is_before_candidate_pool():
    from pathlib import Path
    source=Path("scripts/studio_runtime.py").read_text()
    assert source.index('match["hybrid_subject_guard"], match["visual_language_review"] = review_candidate(')<source.index("pool.add(")


@pytest.mark.parametrize("topic", ["Why Do Some Beaches Have Black Sand?",
                                  "Warum haben manche Strände schwarzen Sand?"])
def test_production_115_black_sand_qualifier(topic):
    from topic_footage import deterministic_stock_shots, specific_stock_queries
    profile = profile_for(topic)
    assert profile is not None
    assert caption_state(profile, "A beach covered with rounded pebbles.") == "contradicted"
    assert caption_state(profile, "Waves rolling onto black sand.") == "corroborated"
    assert caption_state(profile, "Ocean waves.") == "uncertain"
    wrong = [.20,.19,.31,.28,.25]
    right = [.32,.30,.20,.21,.21]
    assert contrast_review(profile,[1,2,3],lambda f,c:[wrong,wrong,right])["state"] == "contradicted"
    assert contrast_review(profile,[1,2,3],lambda f,c:[right,right,wrong])["state"] == "corroborated"
    assert all("black" in p["visual_search_query"] for p in deterministic_stock_shots(topic))
    assert "beach" not in specific_stock_queries(topic,["beach","black sand beach"])


def test_production_115_glowing_ocean_searches_preserve_phenomenon():
    from topic_footage import specific_stock_queries
    query = specific_stock_queries("Why Does the Ocean Glow at Night?",
                                   ["wave","wave ambient","glowing plankton sea"])
    assert "wave" not in query and "wave ambient" not in query
    assert "glowing plankton sea" in query
    assert "noctiluca sea sparkle" in query
    assert len(query) == len(set(query))
    original = ["wave", "wave ambient"]
    assert specific_stock_queries("Why Do Waves Break?",original) == original


def test_benchmark_dream_political_rally_and_black_sand_road():
    from topic_footage import specific_stock_queries
    assert caption_state(SLEEP,"An audience at a political event, speaker at a podium.")=="contradicted"
    assert caption_state(profile_for("Why Do Some Beaches Have Black Sand?"),
                         "A coastal road through a rugged rocky landscape.")=="contradicted"
    queries=specific_stock_queries("Warum vergessen wir unsere Träume?",["person","person ambient","person waking up"])
    assert "person" not in queries and "person ambient" not in queries
    assert "person waking up" in queries


def test_benchmark_mirror_is_not_a_writing_board():
    profile=profile_for("Warum beschlägt ein Badezimmerspiegel?")
    assert profile is not None
    assert caption_state(profile,"A hand writing the word Bye with a red marker.")=="contradicted"
    assert caption_state(profile,"A fogged mirror covered in water droplets.")=="corroborated"


@pytest.mark.parametrize("topic,correct,wrong", [
    ("How Can a Mantis Shrimp Produce a Flash of Light Underwater?",
     "A peacock mantis shrimp on the sea floor.", "A jellyfish drifting in the water."),
    ("How Can a Mantis Shrimp Produce a Flash of Light Underwater?",
     "A stomatopod underwater.", "Ice cubes floating in water."),
    ("Wie erzeugt ein Fangschreckenkrebs Licht?",
     "A mantis shrimp underwater.", "A fish swimming underwater."),
    ("How Does a Zombie Ant Fungus Control Ants?",
     "A carpenter ant crawling on a leaf.", "A woodpecker on a tree."),
    ("Wie kontrolliert ein Pilz Zombie-Ameisen?",
     "An ant on a leaf.", "A bird perched on a branch."),
])
def test_real_animal_false_positive_profiles(topic, correct, wrong):
    profile = profile_for(topic)
    assert profile is not None
    assert caption_state(profile, correct) == "corroborated"
    assert caption_state(profile, wrong) == "contradicted"
    assert caption_state(profile, "Water and leaves.") == "uncertain"
    matcher = SimpleNamespace(_similarities=lambda f,c:[[.32,.30,.20,.21,.22]]*3)
    review = {"models": {name: {"state":"observed","caption":wrong}
                          for name in ("florence","qwen")}}
    with patch("visual_language_review.observe", return_value=review):
        result,_ = review_candidate(profile,[1,2,3],matcher,SPEC)
    assert result["state"] == "contradicted"
    assert result["reason"] == "two_caption_models_explicit_conflict"

def test_animal_guard_requires_positive_frame_evidence():
    from pathlib import Path
    source = Path("scripts/studio_runtime.py").read_text()
    assert "'aurora','mantis_shrimp','zombie_ant'" in source
    assert "hybrid_subject_secondary_disagreement" in source
    profile = profile_for("How does a zombie fungus control ants?")
    assert caption_state(profile, "Ophiocordyceps fungus on a tree.") == "uncertain"
    ambiguous = [.24,.23,.24,.23,.20]
    assert contrast_review(profile,[1,2,3],lambda f,c:[ambiguous]*3)["state"] == "uncertain"


def test_multiframe_negation_scope_regression():
    assert caption_state(CAT,"The main visible subject is a white cat, and the other subjects are a piano and a potted plant. There is no clear evidence of synthetic or graphic imagery.")=="corroborated"
    assert caption_state(CAT,"The main visible subject is a tiger, and there is no other subject that appears to be synthetic or graphic imagery.")=="contradicted"
    assert caption_state(CAT,"Not a tiger, a domestic cat. There is no clear evidence of synthetic or graphic imagery.")=="uncertain"
    assert caption_state(CAT,"A cat and a tiger. There is no clear evidence of synthetic or graphic imagery.")=="uncertain"
    assert caption_state(SLEEP,"The main visible subject is a newborn baby.")=="uncertain"
    assert caption_state(SLEEP,"A newborn baby sleeping with closed eyes. There is no clear evidence of synthetic or graphic imagery.")=="corroborated"
