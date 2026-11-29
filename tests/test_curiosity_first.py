import wave
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
from curiosity_soundtrack import write_original_bed, mix_soundtrack
from retention_storyboard import curiosity_writer_brief, audit_storyboard
from fact_checked_topics import ground_verified_documentary
from science_sources import discover_evidence, screen_narration

def test_original_bed_is_quiet_deterministic_and_duration_exact(tmp_path):
    a,b=tmp_path/"a.wav",tmp_path/"b.wav"
    write_original_bed(a,3.5)
    write_original_bed(b,3.5)
    assert a.read_bytes()==b.read_bytes()
    with wave.open(str(a),"rb") as w:
        assert w.getnframes()==154350
        pcm=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2")
    assert 0 < np.max(np.abs(pcm)) <= .034*32767
    assert pcm[0]==0 and abs(int(pcm[-1]))<=1

def test_optional_music_failure_never_overwrites_dry_video(tmp_path,monkeypatch):
    monkeypatch.setenv("PURFFLE_SHORTS_SOUNDTRACK","1")
    import curiosity_soundtrack as sound
    original=tmp_path/"original.mp4"
    original.write_bytes(b"already validated dry video")
    def fail(*args,**kwargs):
        raise RuntimeError("mock ffmpeg")
    monkeypatch.setattr(sound.subprocess,"run",fail)
    assert mix_soundtrack(original,3,validator=lambda p: {"state":"passed"})["state"]=="dry_fallback"
    assert original.read_bytes()==b"already validated dry video"

@pytest.mark.parametrize("topic",["Can Jellyfish Live Forever?","Why Do Penguins Never Freeze?"])
def test_fast_and_compact_story_both_reviewed(topic,tmp_path):
    for count in (3,4):
        raw=ground_verified_documentary({},topic,"en",scene_count=count)
        script=SimpleNamespace(scenes=[SimpleNamespace(**s) for s in raw["scenes"]])
        assert audit_storyboard(topic,script)["creative_style"]=="curiosity_first_social_short"
        screen_narration(script,discover_evidence(topic),None,path=tmp_path/"science.json")
        assert len(script.scenes)==count

def test_writer_brief_is_advice_not_fake_virality_claim():
    prompt=curiosity_writer_brief()
    assert "NOT A LECTURE" in prompt and "source-supported" in prompt
    assert "Do not require extra shots" in prompt
