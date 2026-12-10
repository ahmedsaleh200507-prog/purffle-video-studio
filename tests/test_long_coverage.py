from pathlib import Path
import pytest
from long_coverage import capacity,fit_pool,word_budget,review_result

def test_voice_fit_never_exceeds_verified_motion():
    pool=[(Path("a.mp4"),8.,{"verified_capacity":7.5}),
          (Path("b.mp4"),12.,{"verified_capacity":11.5}),
          (Path("c.mp4"),9.,{"verified_capacity":8.5})]
    assert capacity(pool)==27.5
    assert fit_pool(pool,28.) is None
    fitted=fit_pool(pool,25.)
    assert sum(c["shot_seconds"] for _,_,c in fitted)==pytest.approx(25.)
    assert all(c["shot_seconds"]<=c["verified_capacity"] for _,_,c in fitted)
    assert all("shot_seconds" not in c for _,_,c in pool)

def test_shorter_coverage_reduces_word_budget():
    assert 45<=word_budget(22)<word_budget(42)<=105

def test_review_does_not_accept_string_boolean():
    with pytest.raises(ValueError):
        review_result({"passed":"yes","reason":"unsupported"})
    assert review_result({"passed":False,"reason":"unsupported"})["passed"] is False


def test_topic_guard_rejects_unrelated_animal():
    from long_coverage import check_outline_topic
    rows=[dict(title=f"Elephant observation {i}",visual_subject="elephant",
               visual_search_query="elephant herd") for i in range(8)]
    assert len(check_outline_topic({"sections":rows},"The secret world of elephants"))==8
    rows[3]["visual_subject"]="jellyfish"
    rows[3]["visual_search_query"]="jellyfish swimming"
    with pytest.raises(ValueError,match="unrelated visible subject"):
        check_outline_topic({"sections":rows},"The secret world of elephants")

def test_landscape_black_detection_blocks_checkpoint(monkeypatch):
    from long_coverage import check_landscape_black
    from types import SimpleNamespace
    import subprocess
    monkeypatch.setattr(subprocess,"run",lambda *a,**kw: SimpleNamespace(
        returncode=0,stderr="black_start:1.0 black_end:2.1 black_duration:1.1"))
    with pytest.raises(RuntimeError,match="long_landscape_black"):
        check_landscape_black("example.mp4")
    monkeypatch.setattr(subprocess,"run",lambda *a,**kw: SimpleNamespace(
        returncode=0,stderr="frame=200"))
    assert check_landscape_black("example.mp4")


def test_shared_pool_uses_subject_not_invented_action_tags():
    from long_coverage import pool_profile,stock_subject
    assert pool_profile("How octopuses outsmart predators")[0]=="octopus"
    assert stock_subject("How octopuses outsmart predators","octopus, ocean, underwater")=="octopus"
    assert stock_subject("How octopuses outsmart predators","jellyfish, ocean") is None
    assert stock_subject("How octopuses outsmart predators","octopus toy") is None
    assert stock_subject("The hidden power of volcanoes","lava flow")=="lava"
    assert stock_subject("Butterflies and transformation","caterpillar on leaf")=="caterpillar"

def test_partition_shares_capacity_without_repeating_sources():
    from long_coverage import partition_pool,capacity
    pool=[(Path(f"{i}.mp4"),12.,{"verified_capacity":8.+i%4}) for i in range(24)]
    groups=partition_pool(pool,6)
    assert sum(map(len,groups))==24
    assert len({str(p) for g in groups for p,_,_ in g})==24
    assert sum(map(capacity,groups))==pytest.approx(capacity(pool))
    assert min(map(capacity,groups))>=30

def test_long_pool_search_uses_concrete_queries():
    from long_video import long_visual_queries
    chapter={"visual_subject":"owl","visual_search_query":"owl","shared_subject_pool":True,
             "pool_queries":["owl","owl wildlife","owl flying","owl"]}
    assert long_visual_queries(0,"How owls hunt in the darkness",chapter)==["owl","owl wildlife","owl flying"]

def test_shared_verifier_still_demands_actual_frame_proof():
    from long_video import long_visual_verifier
    from hybrid_visual import active
    from media_validation import ValidationError
    class Matcher:
        def match(self,path,spec,metadata,duration):
            assert active()
            assert spec.object=="owl"
            assert spec.visual_search_query=="owl"
            return {"verification":"local_clip_screening","visual_score":.3}
    result=long_visual_verifier(Path("owl.mp4"),"owl",8,matcher=Matcher(),
                                 expected_subject="owl",visual_query="owl",subject_pool=True)
    assert result["visual_role"]=="illustrative_subject_only"
    assert not active()
    class Rejected:
        def match(self,*a,**kw):
            raise ValidationError("Visual scene mismatch")
    with pytest.raises(ValidationError,match="Visual scene mismatch"):
        long_visual_verifier(Path("owl.mp4"),"owl",8,matcher=Rejected(),
                            expected_subject="owl",visual_query="owl",subject_pool=True)


def test_ten_minute_duration_contract():
    from long_coverage import MIN_SECONDS,MAX_SECONDS,TARGET_SECONDS,MIN_CHAPTERS,MAX_CHAPTERS,MIN_WORDS,TARGET_BANK_SECONDS,chapter_target
    assert (MIN_SECONDS,TARGET_SECONDS,MAX_SECONDS)==(540,600,660)
    assert MIN_CHAPTERS==10 and MAX_CHAPTERS==14
    assert MIN_WORDS>=1200
    assert TARGET_BANK_SECONDS>=800
    assert chapter_target(0,14,65)==pytest.approx(600/14)
    assert chapter_target(540,1,65)==pytest.approx(60)
    assert chapter_target(0,14,40)<40

def test_repeated_chapters_are_rejected_before_voice():
    from long_coverage import narration_overlap
    text="A wolf moves through the forest with its family and communicates through different sounds."
    assert narration_overlap(text,text)
    assert narration_overlap("Listen closely. "+text,text)
    assert not narration_overlap("Waterfalls erode rock as falling water carries sediment into a deep pool.",text)
