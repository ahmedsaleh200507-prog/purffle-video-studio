"""Offline regressions reproducing Production #91's six footage-stage failures.

These tests use no paid API, live video downloads or claimed production success.
Every video still needs real HD moving source footage and a science review.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fact_checked_topics import (
    ground_verified_documentary, verified_documentary_kind)
from science_sources import discover_evidence, screen_narration
from retention_storyboard import audit_storyboard
from media_first import (
    scene_footage_seconds, prepare_verified_palette,
    validate_narration_timing)
from visual_director import build_contract


TOPICS = [
    ("Warum beschlägt der Badezimmerspiegel?", "de", "mirror_condensation"),
    ("Why Do Icebergs Break Apart?", "en", "iceberg_breakup"),
    ("Why Do Whales Jump?", "en", "whale_breaching"),
    ("Why Do We See Lightning Before Hearing Thunder?",
     "en", "lightning_thunder_delay"),
    ("Warum leuchtet das Meer nachts blau?", "de",
     "ocean_glow_bioluminescence"),
]


@pytest.mark.parametrize("topic,lang,kind", TOPICS)
def test_full_science_narration_has_two_short_non_filler_scenes(
        topic, lang, kind, tmp_path):
    assert verified_documentary_kind(topic) == kind
    approved = ground_verified_documentary({}, topic, lang, scene_count=2)
    scenes = approved["scenes"]
    assert len(scenes) == 2
    assert all(s["narration"].strip() and s["object"] for s in scenes)
    assert all(len(s["narration"].split()) >= 7 for s in scenes)
    assert all(scene_footage_seconds(s["narration"], lang) < 14
               for s in scenes)
    spoken = SimpleNamespace(scenes=[SimpleNamespace(**s) for s in scenes])
    assert audit_storyboard(topic, spoken, lang)["state"] == "editorial_screen_passed"
    evidence = discover_evidence(topic, lang)
    assert evidence.method == "curated_editor_reviewed"
    report = tmp_path / "science.json"
    screen_narration(spoken, evidence, None, path=report)
    assert json.loads(report.read_text())["state"] == "curated_editor_reviewed"
    wrong = SimpleNamespace(scenes=[
        SimpleNamespace(narration="A fabricated scientific fact about flying sharks."),
        SimpleNamespace(narration=scenes[1]["narration"]),
    ])
    with pytest.raises(RuntimeError, match="science_claim_unverified"):
        screen_narration(wrong, evidence, None, path=report)


def test_iceberg_illustrative_shot_not_fake_calving():
    topic = "Why Do Icebergs Break Apart?"
    scenes = ground_verified_documentary({}, topic, "en", scene_count=2)["scenes"]
    first = build_contract(SimpleNamespace(**scenes[0]), topic, 1)
    second = build_contract(SimpleNamespace(**scenes[1]), topic, 2)
    assert scenes[0]["visual_search_query"] == "iceberg floating ocean"
    assert first["subject"] == "iceberg"
    assert second["subject"] == "iceberg"
    assert second["event_required"] is False


def test_whale_science_ends_on_relevant_real_whale_not_fake_second_jump():
    topic = "Why Do Whales Jump?"
    scenes = ground_verified_documentary({}, topic, "en", scene_count=2)["scenes"]
    assert "breaching" in scenes[0]["visual_search_query"]
    assert "swimming" in scenes[1]["visual_search_query"]
    second = build_contract(SimpleNamespace(**scenes[1]), topic, 2)
    assert not second["event_required"]


def test_short_approved_scene_no_longer_requires_ten_seconds():
    for phrase, lang in [
        ("Light travels faster than sound. Thunder arrives later.", "en"),
        ("Am kühlen Spiegel kondensiert Wasserdampf zu winzigen Tropfen.", "de"),
    ]:
        need = scene_footage_seconds(phrase, lang)
        assert 4 <= need < 10


class FakeVerifiedVideos:
    """Only the preflight scene-boundary contract is mocked, not its meaning."""

    def __init__(self, missing_scene=None):
        self.missing_scene = missing_scene
        self.calls = []
        self.report = {"scenes": [], "state": "searching"}
        self.credits = set()

    def for_scene(self, idx, query, prompt, topic, need, directory):
        self.calls.append({"idx": idx, "need": need, "query": query})
        if idx == self.missing_scene:
            raise RuntimeError("No suitable verified REAL VIDEO for scene")
        row = {"index": idx + 1, "status": "selected", "source": "pixabay",
               "id": str(idx), "sha256": str(idx) * 64,
               "match": {"visual_score": .42, "director_check": {"verified": True}},
               "license": {"id": "PIXABAY"}}
        self.report["scenes"].append(row)
        return SimpleNamespace(
            source="pixabay", id=str(idx), duration=need + 2,
            extra={"sha256": str(idx) * 64, "match": row["match"],
                   "quality": {"width": 3840, "height": 2160},
                   "license": row["license"]})

    def _save(self):
        pass


def test_preflight_uses_each_approved_sentence_length_and_exact_scene_index(
        tmp_path, monkeypatch):
    topic = "Why Do We See Lightning Before Hearing Thunder?"
    spoken = ground_verified_documentary({}, topic, "en", scene_count=2)["scenes"]
    storyboard = SimpleNamespace(scenes=[SimpleNamespace(**s) for s in spoken])
    monkeypatch.setenv("MEDIA_FIRST_REPORT", str(tmp_path / "manifest.json"))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR", str(tmp_path / "clips"))
    fake = FakeVerifiedVideos()
    result = prepare_verified_palette(
        topic, SimpleNamespace(language="en"), visuals=fake,
        storyboard=storyboard, min_scenes=2, max_scenes=2, clip_seconds=10.0)
    assert len(result.items) == 2
    assert [call["idx"] for call in fake.calls] == [0, 1]
    assert [call["need"] for call in fake.calls] == [
        scene_footage_seconds(s["narration"], "en") for s in spoken]
    validate_narration_timing(result, storyboard, "en")
    report = json.loads((tmp_path / "manifest.json").read_text())
    assert report["required"] == report["verified"] == 2


def test_failed_first_scene_never_masquerades_as_second_scene_opening(
        tmp_path, monkeypatch):
    topic = "Why Do We See Lightning Before Hearing Thunder?"
    spoken = ground_verified_documentary({}, topic, "en", scene_count=2)["scenes"]
    storyboard = SimpleNamespace(scenes=[SimpleNamespace(**s) for s in spoken])
    monkeypatch.setenv("MEDIA_FIRST_REPORT", str(tmp_path / "failed.json"))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR", str(tmp_path / "clips"))
    fake = FakeVerifiedVideos(missing_scene=0)
    with pytest.raises(RuntimeError, match="media_preflight_insufficient_footage"):
        prepare_verified_palette(
            topic, SimpleNamespace(language="en"), visuals=fake,
            storyboard=storyboard, min_scenes=2, max_scenes=2)
    assert any(call["idx"] == 1 for call in fake.calls)
    report = json.loads((tmp_path / "failed.json").read_text())
    assert report["unavailable_scenes"][0]["scene"] == 1
    assert report["opening_review"]["state"] == "not_selected_incomplete_storyboard"


@pytest.mark.parametrize("proof", [
    {}, {"state":"failed","chosen_score":90},
    {"state":"selected","chosen_score":23.99},
    {"state":"selected","chosen_score":float("nan")},
    {"state":"selected","chosen_score":True},
    {"state":"selected"},
])
def test_fixed_order_opening_missing_or_failed_proof_cannot_commit(proof):
    from studio_runtime import require_opening_before_commit
    with pytest.raises(ValueError, match="opening_quality_unverified"):
        require_opening_before_commit({"opening_preflight":proof}, required=True)


def test_fixed_order_opening_pass_and_nonopening_candidates():
    from studio_runtime import require_opening_before_commit
    require_opening_before_commit({"opening_preflight":{"state":"selected","chosen_score":24.0}}, required=True)
    require_opening_before_commit({}, required=False)


def test_candidate_opening_gate_runs_before_accepted_clip_is_committed():
    # The commit helper is *defined* before the loop but called after the
    # candidate gate. Check executable call sites, not definition text order.
    import ast
    import inspect
    import textwrap
    from studio_runtime import StrictVisuals
    tree = ast.parse(textwrap.dedent(inspect.getsource(StrictVisuals.for_scene)))
    root = tree.body[0]
    helper = next(n for n in root.body if isinstance(n,ast.FunctionDef) and n.name=="commit_candidate")
    calls = lambda node, name: [n for n in ast.walk(node) if isinstance(n,ast.Call)
        and ((isinstance(n.func,ast.Name) and n.func.id==name)
             or (isinstance(n.func,ast.Attribute) and n.func.attr==name))]
    gate = calls(root,"prioritize_opening")
    commits = calls(root,"commit_candidate")
    # Includes the staged ranked-finalist commit path, which must also be after the gate.
    assert len(gate)==1 and len(commits)==3
    assert all(gate[0].lineno < n.lineno for n in commits)
    proof_check = calls(helper,"require_opening_before_commit")
    ledger = calls(helper,"_remember")
    assert len(proof_check)==len(ledger)==1
    assert proof_check[0].lineno < ledger[0].lineno
