from types import SimpleNamespace
from unittest.mock import Mock,patch
from dataclasses import dataclass
import sys
import json
import time
import pytest
from theme_montage import prepare_theme_pool,use_independent_montage,candidate_interval
from footage_search import TopicCandidateCatalog,topic_source_order
from topic_footage import deterministic_stock_shots,related_to_topic

def test_bilingual_autumn_plan_survives_without_model_translation():
    for topic in ("Why do leaves change color in autumn?","Warum färben sich Blätter im Herbst bunt?"):
        rows=deterministic_stock_shots(topic)
        assert len(rows)>=4
        assert all(related_to_topic(topic,row["object"],row["visual_search_query"]) for row in rows)
        assert not related_to_topic(topic,"waterfall","green forest waterfall")
        assert not related_to_topic(topic,"forest","green forest")

def test_known_short_candidate_uses_safe_interval_not_loop():
    assert candidate_interval(8,5)==4.75
    assert candidate_interval(8,0)==8
    assert candidate_interval(8,20)==8

def test_catalog_keeps_provider_results_and_no_pexels():
    item=SimpleNamespace(key="pixabay:1",source="pixabay",width=1080,height=1920,rank=0,extra={})
    registry=SimpleNamespace(_circuit=set())
    def fake(registry,sources,queries,deadline):
        for source in sources:
            yield source,[item] if source=="pixabay" else []
    catalog=TopicCandidateCatalog(registry,"Why do zebras have stripes?")
    with patch("footage_search.discover",side_effect=fake) as search:
        one=list(catalog.batches("zebra",["zebra"],["pixabay","pexels-video"],time.monotonic()+5))
        two=list(catalog.batches("zebra",["zebra"],["pixabay","pexels-video"],time.monotonic()+5))
        assert search.call_count==1
    assert one[0][1][0].key==two[0][1][0].key
    assert one[0][1][0] is not two[0][1][0]
    assert catalog.stats()["unique_provider_queries"]==1
    assert "pexels-video" not in topic_source_order("moon",["pixabay","pexels-video","nasa-video"])

def test_real_voice_duration_precedes_search_and_map_is_filled_in_place(monkeypatch,tmp_path):
    @dataclass
    class Shot:
        index:int
        start:float
        end:float
        @property
        def duration(self): return self.end-self.start
    pipeline=SimpleNamespace(SceneTiming=Shot,split_shots=Mock())
    monkeypatch.setitem(sys.modules,"purffle_shorts",SimpleNamespace(pipeline=pipeline))
    monkeypatch.setenv("MEDIA_FIRST_WORK_DIR",str(tmp_path/"clips"))
    monkeypatch.setenv("MEDIA_FIRST_REPORT",str(tmp_path/"plan.json"))
    monkeypatch.setenv("FOOTAGE_REPORT",str(tmp_path/"footage.json"))
    monkeypatch.setenv("PURFFLE_VLM_REUSE","0")
    calls=[]
    class Visuals:
        credits=set()
        def __init__(self): self.report={"scenes":[]}
        def _save(self): (tmp_path/"footage.json").write_text(json.dumps(self.report))
        def for_scene(self,idx,query,raw,topic,need,dest):
            calls.append(need)
            self.report["scenes"].append({"index":idx+1,"status":"selected","plan":json.loads(raw),"required_seconds":need})
            return SimpleNamespace(duration=need+.5,source="fixture",id=str(idx))
    script=SimpleNamespace(scenes=[SimpleNamespace(narration="A long approved narration about the surprising balance of flamingos in water.")]*3)
    with patch("opening_impact.prioritize_opening",return_value={"state":"selected"}):
        palette=prepare_theme_pool("Why do flamingos stand on one leg?",SimpleNamespace(language="en"),Mock(),script,visuals=Visuals(),defer_until_voice=True)
        from media_first import validate_narration_timing
        validate_narration_timing(palette,script)
        assert not calls and not palette.items
        media=palette.media_map
        with use_independent_montage(palette,media):
            shots=pipeline.split_shots([Shot(0,0,18)],[],0)
        assert calls and palette.target_seconds==18
        assert len(media)==len(shots)>=2 and shots[-1].end==18
        assert sum(s.duration for s in shots)==pytest.approx(18)


def test_caption_engine_reused_only_when_enabled(monkeypatch):
    import visual_language_review as review
    loader=Mock(side_effect=lambda key:(object(),object()))
    monkeypatch.setitem(sys.modules,"visual_language_audit",SimpleNamespace(load_engine=loader))
    monkeypatch.setenv("PURFFLE_VLM_REUSE","1")
    monkeypatch.setattr(review,"_ENGINES",{})
    monkeypatch.setattr(review,"_available_memory",lambda:8*1024**3)
    a=review._get_engine("florence")
    assert review._get_engine("florence") is a
    review._get_engine("qwen")
    assert review._get_engine("florence") is a
    assert loader.call_count==2
    review.release_engines()
    assert not review._ENGINES


def test_measured_voice_pool_recovery_runs_after_initial_shortfall(monkeypatch,tmp_path):
    @dataclass
    class Shot:
        index:int
        start:float
        end:float
        @property
        def duration(self): return self.end-self.start
    pipeline=SimpleNamespace(SceneTiming=Shot,split_shots=Mock())
    monkeypatch.setitem(sys.modules,"purffle_shorts",SimpleNamespace(pipeline=pipeline))
    monkeypatch.setenv("FOOTAGE_REPORT",str(tmp_path/"absent.json"))
    monkeypatch.setenv("PURFFLE_VLM_REUSE","0")
    from theme_montage import ThemePalette
    palette=ThemePalette("test",[],[],set(),[],[],20)
    def start(total):
        palette.items.extend([object(),object()])
        palette.capacities.extend([10,9.67])
    def extend(total):
        palette.items.append(object())
        palette.capacities.append(4)
    palette.start=Mock(side_effect=start)
    palette.extend=Mock(side_effect=extend)
    media=palette.media_map
    with use_independent_montage(palette,media):
        shots=pipeline.split_shots([Shot(0,0,20)],[],0)
    palette.extend.assert_called_once_with(20)
    assert len(shots)==len(media)==3 and shots[-1].end==20

def test_new_wildlife_topics_search_the_named_animal():
    from question_grounding import animal_subjects
    from hybrid_subject_guard import animal_metadata_conflict
    for animal in ("hummingbird","chameleon","axolotl"):
        topic=f"Why do {animal}s do that?"
        assert animal_subjects(topic)=={animal}
        assert deterministic_stock_shots(topic)
    assert animal_metadata_conflict("Why do hummingbirds fly backwards?","waterfall, trees, drone, flight")
    assert not animal_metadata_conflict("Why do hummingbirds fly backwards?","hummingbird, flower, wings")
