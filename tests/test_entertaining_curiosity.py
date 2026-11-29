"""Offline regression tests for casual, entertainment-first factual scripts."""
from types import SimpleNamespace
import pytest
from retention_storyboard import curiosity_writer_brief, audit_storyboard
from science_sources import Evidence, source_fact_cards, curiosity_fact_bonus, discover_evidence, screen_narration
from fact_checked_topics import ground_verified_documentary

def test_writer_applies_to_more_than_science_without_dropping_truth():
    p=curiosity_writer_brief()
    for needle in ("history", "technology", "everyday life", "ONE compelling",
                   "everyday words", "source-supported", "NOT A LECTURE",
                   "Do not require extra shots"):
        assert needle in p

def test_source_ranking_prefers_surprise_only_among_literal_relevant_cards():
    ordinary="Jellyfish taxonomy is based on differences in their anatomical features."
    surprising="Some jellyfish can reverse their life cycle and return to an earlier form."
    unrelated="Rare diamonds were discovered in a distant mountain range."
    e=Evidence("Jellyfish", ({"id":"wiki-1","title":"Jellyfish",
        "excerpt":" ".join([ordinary,surprising,unrelated])},), "model_screened_reference")
    cards=source_fact_cards(e)
    assert cards[0]=="[wiki-1] "+surprising
    assert all(c.partition("] ")[2] in (ordinary,surprising) for c in cards)
    assert -1 <= curiosity_fact_bonus(ordinary) < curiosity_fact_bonus(surprising) <= 2

@pytest.mark.parametrize("topic",["Can Jellyfish Live Forever?","Why Do Penguins Never Freeze?"])
@pytest.mark.parametrize("language",["en","de"])
@pytest.mark.parametrize("count",[2,3,4])
def test_casual_dossiers_still_require_exact_source_approved_text(topic,language,count,tmp_path):
    raw=ground_verified_documentary({},topic,language,scene_count=count)
    script=SimpleNamespace(scenes=[SimpleNamespace(**s) for s in raw["scenes"]])
    assert len(script.scenes)==count
    assert audit_storyboard(topic,script,language)["creative_style"]=="curiosity_first_social_short"
    screen_narration(script,discover_evidence(topic,language),None,path=tmp_path/"science.json")
    assert "polyp" not in " ".join(s.narration for s in script.scenes).casefold()
    script.scenes[-1].narration="This animal can never die."
    with pytest.raises(RuntimeError,match="science_claim_unverified"):
        screen_narration(script,discover_evidence(topic,language),None,path=tmp_path/"science.json")


def test_curiosity_priority_and_single_call_hook_selection():
    from retention_storyboard import EDITORIAL_PRIORITIES, storyboard_writer_brief
    assert EDITORIAL_PRIORITIES == {
        "curiosity":40,"engaging_delivery":30,
        "surprising_supported_fact":20,"necessary_explanatory_detail":10}
    assert sum(EDITORIAL_PRIORITIES.values()) == 100
    for count in (2,3,4):
        prompt=storyboard_writer_brief(count)
        for needle in ("three openings", "ONLY the final script",
                       "one connected thought", "not weighted trade-offs",
                       "two-shot story", "worth telling someone else",
                       "native everyday speech", "source-supported"):
            assert needle in prompt

def test_creative_preferences_are_reported_not_an_extra_gate():
    script=SimpleNamespace(scenes=[
        SimpleNamespace(narration="A cat might hear a sound you cannot."),
        SimpleNamespace(narration="That faint noise can explain its mysterious stare.")])
    audit=audit_storyboard("Why do cats stare at nothing?",script,"en")
    assert audit["state"]=="editorial_screen_passed"
    assert audit["editorial_priorities"]["curiosity"]==40
    assert audit["editorial_pacing"]["enforcement"]=="advisory_not_a_new_failure_gate"
