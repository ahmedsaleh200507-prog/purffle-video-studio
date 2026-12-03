import unittest
import tempfile
from pathlib import Path
from production_checkpoint import Checkpoint

class CheckpointTests(unittest.TestCase):
    def test_resume_exact_identity(self):
        with tempfile.TemporaryDirectory() as d:
            c=Checkpoint(d,"Amazon","en","rev1")
            c.put("script",["Amazon","en"],[{"narration":"approved"}])
            self.assertEqual(Checkpoint(d,"Amazon","en","rev1").get("script",["Amazon","en"]),[{"narration":"approved"}])
            self.assertIsNone(Checkpoint(d,"Amazon","de","rev1").get("script",["Amazon","en"]))
            self.assertIsNone(Checkpoint(d,"Amazon","en","rev2").get("script",["Amazon","en"]))
    def test_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.wav";p.write_bytes(b"test audio")
            c=Checkpoint(d,"topic","en","rev")
            saved=c.store_file("voice-01",["sentence"],p,{"duration":30})
            self.assertIsNotNone(c.get_file("voice-01",["sentence"],".wav"))
            self.assertIsNone(c.get_file("voice-01",["different sentence"],".wav"))
            saved.write_bytes(b"bad")
            self.assertIsNone(c.get_file("voice-01",["sentence"],".wav"))
if __name__=="__main__": unittest.main()


def test_changed_json_and_expired_stage_are_not_reused(tmp_path):
    import json,time
    c=Checkpoint(tmp_path,"question","en","revision")
    c.put("research","question",{"source":"actual excerpt"})
    path=c.root/"research.json"
    payload=json.loads(path.read_text())
    payload["value"]["source"]="modified excerpt"
    path.write_text(json.dumps(payload))
    assert c.get("research","question") is None
    c.put("research","question",{"source":"actual excerpt"})
    payload=json.loads(path.read_text())
    payload["saved_at"]=time.time()-8*86400
    path.write_text(json.dumps(payload))
    assert c.get("research","question") is None


def test_source_and_voice_files_survive_different_working_directory(tmp_path):
    import shutil
    c=Checkpoint(tmp_path/"first-run","same question","de","commit")
    c.put("research","same question",{"sources":[{"id":"s","excerpt":"Verified passage"}]})
    wav=tmp_path/"voice.wav"
    wav.write_bytes(b"original Piper bytes fixture")
    c.store_file("voice",["exact narration","thorsten"],wav,{"duration":4.})
    shutil.copytree(tmp_path/"first-run",tmp_path/"second-run")
    wav.unlink()
    resumed=Checkpoint(tmp_path/"second-run","same question","de","commit")
    assert resumed.get("research","same question")["sources"][0]["id"]=="s"
    assert resumed.get_file("voice",["exact narration","thorsten"],".wav")[0].read_bytes()==b"original Piper bytes fixture"
    assert resumed.get_file("voice",["different narration","thorsten"],".wav") is None
    assert Checkpoint(tmp_path/"second-run","other question","de","commit").get("research","same question") is None
    assert Checkpoint(tmp_path/"second-run","same question","en","commit").get("research","same question") is None
    assert Checkpoint(tmp_path/"second-run","same question","de","different commit").get("research","same question") is None


def test_automatic_recovery_is_bounded_and_only_for_reviewed_matching_story(tmp_path,monkeypatch):
    from batch import should_retry_approved_stages,retry_approved_stages
    from unittest.mock import patch
    from production_checkpoint import write
    monkeypatch.setenv("PURFFLE_STAGE_CHECKPOINT_DIR",str(tmp_path/"checkpoints"))
    monkeypatch.setenv("PURFFLE_SINGLE_SHORTS_PIPELINE","1")
    monkeypatch.setenv("GITHUB_SHA","revision")
    target=tmp_path/"video_01"
    target.mkdir()
    result={"status":"failed","producer_commit":"revision","topic":"question","language":"en",
            "seconds":420,"stage":"verified_picture_preflight","error":"coverage_insufficient"}
    assert not should_retry_approved_stages(result,target)
    write(target/"reviewed-script.json",{"reviewed":True,"topic":"other question","language":"en"})
    assert not should_retry_approved_stages(result,target)
    write(target/"reviewed-script.json",{"reviewed":True,"topic":"question","language":"en"})
    assert should_retry_approved_stages(result,target)
    assert not should_retry_approved_stages({**result,"producer_commit":"old"},target)
    assert should_retry_approved_stages({**result,"seconds":901},target)
    assert should_retry_approved_stages({**result,"seconds":1501},target)
    assert not should_retry_approved_stages({**result,"seconds":1800},target)
    assert not should_retry_approved_stages({**result,"stage":"coverage_first_story","error":"science_review_unavailable"},target)
    import os
    def retry(*args,**kwargs):
        assert os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1"
        assert kwargs["timeout"]==600
        return {"status":"ok","seconds":80}
    with patch("batch.run_job",side_effect=retry) as run:
        recovered=retry_approved_stages(1,"en|question",tmp_path,result)
    assert run.call_count==1 and recovered["seconds"]==500
    assert (target/"first-attempt-report.json").is_file()
    assert os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY") is None


def test_resume_original_wav_without_synthesizing_or_reencoding(tmp_path,monkeypatch):
    """Technical audio fixture, not a published video or real Piper quality test."""
    import math,struct,wave,shutil,sys
    from dataclasses import dataclass
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    from local_voice import provenance
    from production_checkpoint import save_voice,load_voice
    from coverage_first import measure_candidate,preserve_approved_voice
    @dataclass
    class Word:
        text:str
        start:float
        end:float
    @dataclass
    class Speech:
        audio:object
        words:list
        duration:float
        engine:str
        voice:str
        timing:str
    monkeypatch.setitem(sys.modules,"purffle_shorts.tts",SimpleNamespace(Speech=Speech))
    monkeypatch.setitem(sys.modules,"purffle_shorts.timing",SimpleNamespace(Word=Word,tokenize=lambda text,lang:text.split()))
    monkeypatch.setitem(sys.modules,"purffle_shorts.pipeline",SimpleNamespace(END_PAD=.6))
    source=tmp_path/"original.wav"
    with wave.open(str(source),"wb") as w:
        w.setparams((1,2,16000,0,"NONE","not compressed"))
        w.writeframes(b"".join(struct.pack("<h",int(10000*math.sin(2*math.pi*220*i/16000))) for i in range(32000)))
    settings=SimpleNamespace(language="en",tts_engine="piper")
    screenplay=SimpleNamespace(narration="Verified narration.")
    speech=Speech(source,[Word("Verified",.1,.8),Word("narration.",.9,1.9)],2.,"piper","en_US-joe-medium","aligned")
    speech.provenance=provenance("en")
    first=Checkpoint(tmp_path/"run1","topic","en","revision")
    save_voice(first,speech,screenplay,settings)
    preserve_approved_voice(speech,screenplay,settings,tmp_path/"artifacts1",stage_cache=first)
    original=(tmp_path/"artifacts1"/"approved-narration"/"narration.wav").read_bytes()
    assert original==source.read_bytes() and len(original)>1024
    shutil.copytree(tmp_path/"run1",tmp_path/"run2")
    source.unlink()
    second=Checkpoint(tmp_path/"run2","topic","en","revision")
    studio=SimpleNamespace(_speak=Mock(side_effect=AssertionError("TTS must not run")))
    result,prepared=measure_candidate(studio,settings,screenplay,tmp_path/"trial",5.,stage_cache=second)
    assert result["state"]=="fits" and prepared.speech.words==speech.words
    studio._speak.assert_not_called()
    with patch("subprocess.run",side_effect=AssertionError("Original WAV must not be transcoded")):
        preserve_approved_voice(prepared.speech,screenplay,settings,tmp_path/"artifacts2",stage_cache=second)
    assert (tmp_path/"artifacts2"/"approved-narration"/"narration.wav").read_bytes()==original
    assert not (tmp_path/"artifacts2"/"approved-narration"/"narration.mp3").exists()
    assert load_voice(second,SimpleNamespace(narration="Different narration."),settings) is None


def test_stage_code_compatibility_is_selective_and_fails_closed(tmp_path):
    from production_checkpoint import runtime_fingerprints
    repo=tmp_path/"repo"
    scripts=repo/"scripts"
    scripts.mkdir(parents=True)
    for name in ("production_checkpoint.py","studio_runtime.py","science_sources.py",
                 "simple_story.py","footage_search.py","local_voice.py"):
        (scripts/name).write_text("original")
    first=runtime_fingerprints(repo)
    (repo/"README.md").write_text("documentation")
    assert runtime_fingerprints(repo)==first
    (scripts/"footage_search.py").write_text("visual fix")
    visual=runtime_fingerprints(repo)
    assert visual["visual"]!=first["visual"]
    assert all(visual[k]==first[k] for k in ("research","story","voice"))
    (scripts/"simple_story.py").write_text("writer fix")
    story=runtime_fingerprints(repo)
    assert story["story"]!=visual["story"] and story["visual"]!=visual["visual"]
    assert story["research"]==visual["research"] and story["voice"]==visual["voice"]
    (scripts/"studio_runtime.py").write_text("shared runtime fix")
    assert all(runtime_fingerprints(repo)[k]!=story[k] for k in story)


def test_same_store_reuses_only_compatible_stages(tmp_path):
    roots=tmp_path/"cache"
    first=Checkpoint(roots,"topic","en","visual-a",
        stage_revisions={"research":"r","approved-story":"s","voice":"v"})
    first.put("research","topic",{"sources":["source"]})
    first.put("approved-story","topic",{"text":"approved"})
    first.put("clips","topic",["old clip"])
    wav=tmp_path/"original.wav"
    wav.write_bytes(b"original audio")
    first.store_file("voice","exact narration",wav,{"duration":4.})
    second=Checkpoint(roots,"topic","en","visual-b",
        stage_revisions={"research":"r","approved-story":"s","voice":"v"})
    assert second.get("research","topic")=={"sources":["source"]}
    assert second.get("approved-story","topic")=={"text":"approved"}
    assert second.get("clips","topic") is None
    assert second.get_file("voice","exact narration",".wav")[0].read_bytes()==b"original audio"
    assert second.get_file("voice","changed narration",".wav") is None
    third=Checkpoint(roots,"topic","en","visual-c",
        stage_revisions={"research":"r","approved-story":"s-new","voice":"v"})
    assert third.get("approved-story","topic") is None
    assert third.get("research","topic") is not None
    assert third.get_file("voice","exact narration",".wav") is not None


def test_text_outage_can_recover_without_claiming_unapproved_story_is_approved(tmp_path,monkeypatch):
    from batch import should_retry_text_stage,retry_approved_stages
    from unittest.mock import patch
    import os
    monkeypatch.setenv("PURFFLE_STAGE_CHECKPOINT_DIR",str(tmp_path/"checkpoints"))
    monkeypatch.setenv("GITHUB_SHA","revision")
    target=tmp_path/"video_01"
    target.mkdir()
    result={"status":"failed","producer_commit":"revision","topic":"question","language":"en",
            "seconds":300,"stage":"coverage_first_story","error":"science_review_unavailable: LLMError"}
    assert should_retry_text_stage(result)
    assert not should_retry_text_stage({**result,"error":"editorial_quality_rejected"})
    def retry(*args,**kwargs):
        assert os.getenv("PURFFLE_TEXT_RECOVERY")=="1"
        assert os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")!="1"
        assert kwargs["timeout"]==900
        return {"status":"failed","seconds":80}
    with patch("batch.run_job",side_effect=retry) as run:
        recovered=retry_approved_stages(1,"en|question",tmp_path,result)
    assert run.call_count==1 and recovered["status"]=="failed" and recovered["seconds"]==380
    assert not (target/"reviewed-script.json").exists()


def test_manager_recovers_different_stage_without_repeating_exhausted_mode(tmp_path,monkeypatch):
    from batch import retry_approved_stages
    from production_checkpoint import write
    from unittest.mock import patch
    import os
    monkeypatch.setenv("PURFFLE_STAGE_CHECKPOINT_DIR",str(tmp_path/"checkpoints"))
    monkeypatch.setenv("GITHUB_SHA","revision")
    target=tmp_path/"video_01"
    target.mkdir()
    first={"status":"failed","producer_commit":"revision","topic":"question","language":"en",
           "seconds":500,"stage":"coverage_first_story","error":"science_review_unavailable"}
    def worker(*args,**kwargs):
        if os.getenv("PURFFLE_TEXT_RECOVERY")=="1":
            write(target/"reviewed-script.json",{"reviewed":True,"topic":"question","language":"en"})
            assert kwargs["timeout"]==900
            return {**first,"seconds":100,"stage":"verified_picture_preflight","error":"coverage_insufficient"}
        assert os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1"
        assert os.getenv("PURFFLE_TEXT_RECOVERY") is None
        assert kwargs["timeout"]==600
        return {**first,"seconds":90,"stage":"verified_picture_preflight","error":"coverage_insufficient"}
    with patch("batch.run_job",side_effect=worker) as run:
        result=retry_approved_stages(1,"en|question",tmp_path,first)
    assert run.call_count==2
    assert result["status"]=="failed" and result["seconds"]==690
    assert [x["mode"] for x in result["production_manager"]["decisions"]]==["text_stage","approved_stages"]
    assert result["production_manager"]["final_decision"]["reason"]=="recovery_mode_exhausted"
    assert (target/"recovery-attempt-1-report.json").is_file()
    assert os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY") is None

def test_manager_timeout_uses_live_stage_not_incidental_log(tmp_path,monkeypatch):
    from batch import publish_progress,failure_details,recovery_decision
    target=tmp_path/"video_01"
    target.mkdir()
    monkeypatch.setenv("JOB_RESULT",str(target/"job-result.json"))
    monkeypatch.setenv("GITHUB_SHA","revision")
    monkeypatch.setenv("PURFFLE_STAGE_CHECKPOINT_DIR",str(tmp_path/"checkpoints"))
    publish_progress("coverage_first_story","story")
    details=failure_details(target)
    result={**details,"status":"failed","producer_commit":"revision","topic":"question",
            "language":"en","seconds":500,"error":"Video timed out after 500s"}
    assert recovery_decision(result,target)["mode"]=="text_stage"
    assert recovery_decision({**result,"error":"editorial_quality_rejected"},target)["action"]=="stop"
    assert recovery_decision(result,target,elapsed=2500)["reason"]=="worker_budget_exhausted"
    assert recovery_decision({**result,"status":"ok"},target)["action"]=="complete"

def test_black_output_invalidates_only_overlapping_source_clips():
    from render_job import black_interval_clip_hashes
    report={"visual_timeline":[{"index":1,"start":0,"end":8},{"index":2,"start":8,"end":16},
                              {"index":3,"start":16,"end":24}],
            "scenes":[{"index":1,"sha256":"a"},{"index":2,"sha256":"b"},{"index":3,"sha256":"c"}]}
    assert black_interval_clip_hashes(report,"output_qa_black_or_empty_scene: [('8.1','8.83')]")=={"b"}
    assert black_interval_clip_hashes(report,"output_qa_black_or_empty_scene: [('7.9','8.5')]")=={"a","b"}
    assert not black_interval_clip_hashes(report,"output_qa_long_silence_detected")
