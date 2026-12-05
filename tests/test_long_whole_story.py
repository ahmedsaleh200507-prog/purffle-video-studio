import pytest
import long_whole_story as whole

def sample_story():
    # 14 groups * 5 sentences * 23 words: 1610 actual words.
    return " ".join(
        " ".join([f"Observation{i}"]+["spoken"]*21+["detail."])
        for i in range(70))

def test_partition_preserves_every_spoken_word():
    story=sample_story()
    blocks=whole.partition_story(story,"en")
    assert len(blocks)==14
    assert " ".join(blocks)==story
    assert all(90<=whole.count_words(b)<=135 for b in blocks)

def test_partition_cannot_change_narration():
    story=sample_story()
    blocks=whole.partition_story(story,"en")
    blocks[0]=blocks[0].replace("Observation0","Invented")
    with pytest.raises(ValueError,match="changed spoken text"):
        whole.check_partition(story,blocks,"en")

def test_whole_writer_has_no_chapter_outline():
    data={"scope":{"topic":"How do lions hunt?","language":"en"},
          "sources":[{"id":"r1","title":"Lion","excerpt":"Lions live in groups. Lions hunt prey."}]}
    payload=whole.writer_reference_payload(data)
    assert set(payload)=={"topic","language","references"}
    assert "outline" not in payload and "chapters" not in payload

def test_full_story_length_gate_and_duplicate_rejection():
    identity={"topic":"How do lions hunt?","language":"en"}
    with pytest.raises(ValueError):
        whole.validate_story("Too short.",identity)
    repeated=" ".join(["Lions hunt in groups and find food together."]*180)
    with pytest.raises(ValueError):
        whole.validate_story(repeated,identity)

def test_partition_keeps_closing_quotes():
    assert whole.sentences('A lion roars. "Watch closely!" It moves.')==[
        "A lion roars.",'"Watch closely!"',"It moves."]

def test_whole_candidate_requires_exact_provenance(tmp_path):
    from local_llm import WRITER_TEAM
    data={"scope":{"topic":"How do lions hunt?","language":"en"}}
    with pytest.raises(RuntimeError,match="two complete independent"):
        whole.candidates(data,tmp_path)
