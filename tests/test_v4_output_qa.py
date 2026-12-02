"""Real FFmpeg files below are synthetic test fixtures, never stock production."""
from pathlib import Path
import shutil
import subprocess
import pytest
from output_qa import validate_timeline, caption_intervals

pytestmark=pytest.mark.skipif(not shutil.which('ffmpeg'),reason='FFmpeg required')


def render(tmp_path, vf='testsrc2=size=160x284:rate=30', audio='sine=frequency=350:sample_rate=16000', tail=None):
    target=tmp_path/'test.mp4'
    args=['ffmpeg','-nostdin','-v','error','-y','-f','lavfi','-i',vf,'-f','lavfi','-i',audio,
          '-t','3','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac']
    if tail: args += tail
    subprocess.run(args+[str(target)],check=True,capture_output=True,timeout=25)
    caption=tmp_path/'captions.srt'
    caption.write_text('1\n00:00:00,000 --> 00:00:02,900\nTest fixture.\n')
    return target,caption


def test_real_full_decode_and_captions(tmp_path):
    video,captions=render(tmp_path)
    qa=validate_timeline(video,captions,expected_size=(160,284),expected_duration=3)
    assert qa['state']=='passed' and qa['full_decode']


@pytest.mark.parametrize('kind',['black','silence','badfps','truncated'])
def test_real_bad_mp4_never_success(tmp_path,kind):
    video,captions=render(tmp_path,vf='color=black:size=160x284:rate=30' if kind=='black' else 'testsrc2=size=160x284:rate=30',
                          audio='anullsrc=r=16000:cl=mono' if kind=='silence' else 'sine=frequency=350:sample_rate=16000',
                          tail=['-r','24'] if kind=='badfps' else None)
    if kind=='truncated': video.write_bytes(video.read_bytes()[:100])
    with pytest.raises((RuntimeError,subprocess.CalledProcessError)):
        validate_timeline(video,captions,expected_size=(160,284))


def test_caption_tail_and_out_of_order_fail(tmp_path):
    srt=tmp_path/'bad.srt';srt.write_text('1\n00:00:02,000 --> 00:00:05,000\nLate\n')
    with pytest.raises(RuntimeError): caption_intervals(srt,3)


def test_complete_caption_timing_cannot_hide_missing_sentence(tmp_path):
    video,captions=render(tmp_path)
    with pytest.raises(RuntimeError,match='caption_transcript'):
        validate_timeline(video,captions,expected_size=(160,284),expected_text='Test fixture. Missing sentence.')
    with pytest.raises(RuntimeError,match='narration_duration'):
        validate_timeline(video,captions,expected_size=(160,284),expected_duration=8)


def test_existing_probe_reused_without_weakening_full_decode(tmp_path):
    from unittest.mock import patch
    video,captions=render(tmp_path)
    info={"width":160,"height":284,"fps":30.0,"format_duration":3.0,
          "has_audio":True,"codec":"h264","audio_codec":"aac"}
    with patch("output_qa.subprocess.run",wraps=subprocess.run) as run:
        result=validate_timeline(video,captions,expected_size=(160,284),
             verified_probe=info,expected_codecs=("h264","aac"))
    assert result["probe_reused"] and result["full_decode"]
    assert run.call_count==1 and run.call_args.args[0][0]=="ffmpeg"
    with pytest.raises(RuntimeError,match="invalid_video_or_audio_codec"):
        validate_timeline(video,captions,expected_size=(160,284),
            verified_probe={**info,"audio_codec":"mp3"},expected_codecs=("h264","aac"))


def test_approved_dry_audio_checkpoint_is_preserved_without_video(tmp_path):
    from coverage_first import preserve_approved_voice
    from types import SimpleNamespace
    video,captions=render(tmp_path)
    import subprocess
    wav=tmp_path/"original.wav"
    subprocess.run(["ffmpeg","-v","error","-i",str(video),"-map","0:a:0","-c:a","pcm_s16le",str(wav)],check=True)
    speech=SimpleNamespace(audio=wav,duration=3)
    proof=preserve_approved_voice(speech,SimpleNamespace(narration="Test fixture."),
                                 SimpleNamespace(language="en"),tmp_path)
    folder=tmp_path/"approved-narration"
    assert proof["source"]=="approved dry Piper narration"
    assert (folder/"narration.wav").read_bytes()==wav.read_bytes()
    assert not (folder/"narration.mp3").exists()
    assert (folder/"narration.txt").read_text()=="Test fixture.\n"
    import json
    report=json.loads((folder/"report.json").read_text())
    assert report["state"]=="approved_narration_only" and not report["publication_ready"]


def test_caption_overlay_cannot_hide_black_video(tmp_path):
    video,captions=render(tmp_path,vf="color=black:size=160x284:rate=30,drawbox=x=10:y=130:w=140:h=20:color=white:t=fill")
    with pytest.raises(RuntimeError,match="output_qa_black_or_empty_scene"):
        validate_timeline(video,captions,expected_size=(160,284))
