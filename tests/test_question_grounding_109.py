from types import SimpleNamespace
import pytest
from question_grounding import reference_relevant, narration_relevant, wildlife_anchor
from geography_policy import scene_requirement
from fact_checked_topics import ground_verified_documentary
from science_sources import discover_evidence, screen_narration

def test_wrong_domain_and_wrong_question_are_rejected():
    assert not reference_relevant("Can Jellyfish Live Forever?", "Jellyfish (band)", "Jellyfish were an American rock band.")
    assert not reference_relevant("Why Do Penguins Never Freeze?", "Donkey Kong Country: Tropical Freeze", "It is a video game.")
    assert not narration_relevant("Why Do Penguins Never Freeze?", ["Penguins are birds that dive to hunt fish."])
    assert narration_relevant("Why Do Penguins Never Freeze?", ["Penguins use feathers and fat to retain heat."])
    assert reference_relevant("Can Jellyfish Live Forever?", "Immortal jellyfish", "Jellyfish can return to the polyp stage.")

@pytest.mark.parametrize("topic,subject", [("Can Jellyfish Live Forever?", "jellyfish"), ("Why Do Penguins Never Freeze?", "penguin")])
def test_dossiers_pass_exact_science_gate_and_use_real_animal(topic, subject, tmp_path):
    evidence = discover_evidence(topic)
    assert evidence.method == "curated_editor_reviewed"
    for n in (2, 3, 4):
        data = ground_verified_documentary({}, topic, "en", scene_count=n)
        assert len(data["scenes"]) == n
        assert all(s["object"] == subject and subject in s["visual_search_query"] for s in data["scenes"])
        script = SimpleNamespace(scenes=[SimpleNamespace(**s) for s in data["scenes"]])
        screen_narration(script, evidence, None, path=tmp_path/"science.json")
        script.scenes[0].narration = "An unrelated invented claim."
        with pytest.raises(RuntimeError, match="science_claim_unverified"):
            screen_narration(script, evidence, None, path=tmp_path/"science.json")

def test_invented_visual_location_does_not_block_generic_wildlife():
    plan = {"object": "penguin", "location": "Antarctica",
            "_visual_contract": {"family": "illustrative_subject", "narration": "Penguins have dense feathers."}}
    assert scene_requirement(plan, "Why Do Penguins Never Freeze?") == []
    assert scene_requirement(plan, "Penguins in Antarctica") == ["antarctica"]
    assert wildlife_anchor({"main_character": "emperor penguin", "object": "ocean water", "visual_search_query": "penguin swimming"}, "Why Do Penguins Never Freeze?")["object"] == "penguin"
