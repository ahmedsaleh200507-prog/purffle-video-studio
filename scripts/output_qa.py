"""Full-timeline technical QC, shared by Shorts and documentaries."""
import json
import math
import os
from pathlib import Path
import re
import subprocess


def validate_source_black_interval(path, seconds, focus=.5):
    """Reject long black gaps in the exact planned portrait interval.
    The existing whole-output QC is still mandatory. This only moves a
    known failure (#62) to the point where a replacement clip is possible.
    """
    from portrait_layout import focus_filter
    from media_validation import remaining_media_time,ValidationError
    duration=float(seconds)
    if not math.isfinite(duration) or duration<=0:
        raise ValidationError("invalid source interval")
    from v9_quality import motion_filter, motion_problem, inspect_portrait_text
    v9=os.getenv("PURFFLE_V9_PILOT")=="1"
    vf=focus_filter(90,160,focus)+","+ (motion_filter(True) if v9 else "blackdetect=d=0.45:pix_th=0.05:pic_th=0.90")
    try:
        p=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","info",
            "-threads","2","-filter_threads","1","-xerror","-i",str(path),
            "-t",f"{duration:.3f}","-an","-vf",vf,"-f","null","-"],
            capture_output=True,text=True,timeout=remaining_media_time(40),check=True)
    except subprocess.TimeoutExpired as exc:
        raise ValidationError("source_black_screen_timeout") from exc
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValidationError("source_black_screen_unavailable") from exc
    blacks=re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",p.stderr)
    if blacks:
        raise ValidationError("source_black_or_empty_interval: "+str(blacks[:4]))
    if v9:
        issue=motion_problem(p.stderr)
        if issue:
            raise ValidationError("source_"+issue)
        inspect_portrait_text(path,duration,focus)
    return {"state":"passed","seconds":duration,"black_intervals":[]}


def caption_intervals(path, duration):
    text = Path(path).read_text(encoding='utf8')
    rows = re.findall(r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})', text)
    def seconds(s):
        h, m, tail = s.split(':'); sec, ms = tail.split(',')
        return int(h)*3600 + int(m)*60 + int(sec) + int(ms)/1000
    intervals = [(seconds(a), seconds(b)) for a, b in rows]
    if not intervals or any(a < 0 or b <= a or b > duration + .25 for a, b in intervals):
        raise RuntimeError('output_qa_invalid_caption_timing')
    if any(b[0] < a[1] - .08 for a, b in zip(intervals, intervals[1:])):
        raise RuntimeError('output_qa_overlapping_captions')
    if intervals[0][0] > 1.5 or duration - intervals[-1][1] > 2.5:
        raise RuntimeError('output_qa_caption_coverage_incomplete')
    return intervals


def validate_timeline(path, captions, *, expected_size, expected_duration=None, expected_text=None,
                      verified_probe=None, expected_codecs=None):
    path = Path(path)
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError('output_qa_mp4_missing_or_empty')
    # Production just probed this unchanged file. Standalone callers
    # (including documentaries) still inspect the file independently.
    if verified_probe is None:
        p=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],
                         capture_output=True,text=True,timeout=30,check=True)
        data=json.loads(p.stdout)
        v=next((s for s in data.get('streams',[]) if s.get('codec_type')=='video'),{})
        a=next((s for s in data.get('streams',[]) if s.get('codec_type')=='audio'),{})
        duration=float(data.get('format',{}).get('duration',0))
        numerator,denominator=v.get('avg_frame_rate','0/1').split('/')
        fps=float(numerator)/max(1,float(denominator))
        size=(v.get('width'),v.get('height'))
        codecs=(v.get('codec_name'),a.get('codec_name'))
        has_audio=bool(a)
    else:
        duration=float(verified_probe['format_duration'])
        fps=float(verified_probe['fps'])
        size=(verified_probe['width'],verified_probe['height'])
        codecs=(verified_probe['codec'],verified_probe['audio_codec'])
        has_audio=verified_probe['has_audio'] is True
    if (not has_audio or size!=tuple(expected_size) or abs(fps-30)>.05
            or not math.isfinite(duration) or duration<=0):
        raise RuntimeError('output_qa_invalid_resolution_fps_audio_or_duration')
    if expected_codecs is not None and codecs!=tuple(expected_codecs):
        raise RuntimeError('output_qa_invalid_video_or_audio_codec')
    if expected_duration is not None and abs(duration-float(expected_duration)) > max(.5, duration*.01):
        raise RuntimeError('output_qa_narration_duration_mismatch')
    # Detect across the WHOLE output with downscaled video and mono audio;
    # no HD frame buffers or PCM recording need to be retained in Python.
    from v9_quality import motion_filter,motion_problem
    v9=os.getenv("PURFFLE_V9_PILOT")=="1"
    vf="scale=160:-2,"+(motion_filter(tuple(expected_size)==(1920,1080)) if v9 else "blackdetect=d=0.45:pix_th=0.05:pic_th=0.90")
    p = subprocess.run(['ffmpeg','-hide_banner','-nostdin','-v','info','-threads','2',
        '-filter_threads','1','-xerror','-i',str(path),'-vf',vf,
        '-af','silencedetect=noise=-45dB:d=2.5','-f','null','-'],
        capture_output=True,text=True,timeout=max(60,min(480,duration*1.5)),check=True)
    blacks = re.findall(r'black_start:([\d.]+) black_end:([\d.]+)',p.stderr)
    silences = re.findall(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)',p.stderr)
    if blacks:
        raise RuntimeError('output_qa_black_or_empty_scene: '+str(blacks[:4]))
    if v9 and motion_problem(p.stderr):
        raise RuntimeError('output_qa_'+motion_problem(p.stderr))
    if silences or re.search(r'silence_start:',p.stderr):
        raise RuntimeError('output_qa_long_silence_detected')
    intervals = caption_intervals(captions,duration)
    if expected_text is not None:
        blocks = re.split(r'\n\s*\n', Path(captions).read_text(encoding='utf8').strip())
        actual = ' '.join(' '.join(block.splitlines()[2:]) for block in blocks)
        from v916_quality import enabled as v916_enabled, assert_clean_speech
        if v916_enabled():
            assert_clean_speech(expected_text,actual)
        def tokens(text):
            return re.findall(r"\w+", re.sub(r'<[^>]*>', '', text).casefold())
        if tokens(actual) != tokens(expected_text):
            raise RuntimeError('output_qa_caption_transcript_incomplete_or_changed')
    return {'state':'passed','duration':duration,'fps':fps,'caption_cues':len(intervals),
            'full_decode':True,'black_intervals':[],'silence_over_2_5s':[],
            'video_codec':codecs[0],'audio_codec':codecs[1],
            'probe_reused':verified_probe is not None,
            'limits':'Timing/coverage and PCM energy, not speech recognition or factual verification'}

