"""Optional original, locally synthesized quiet suspense bed. No external assets.
Dry narration/video must pass QA before calling; the output is replaced only
after the mixed file independently passes the caller's final QA.
"""
import math
import os
from pathlib import Path
import subprocess
import tempfile
import wave


def write_original_bed(path, seconds, sample_rate=44100):
    import numpy as np
    seconds=float(seconds)
    if not math.isfinite(seconds) or not 1 <= seconds <= 180:
        raise ValueError("invalid soundtrack duration")
    t=np.arange(round(seconds*sample_rate),dtype=np.float64)/sample_rate
    # Airy minor-mode harmonic texture, slow pulsing rather than a loud song.
    # Original synthesis: no sampled tracks, copyrighted melody or downloads.
    x=(.48*np.sin(2*np.pi*110*t)+.26*np.sin(2*np.pi*164.81*t)
       +.14*np.sin(2*np.pi*220*t+.25*np.sin(2*np.pi*.27*t))
       +.12*np.sin(2*np.pi*261.63*t))
    x *= .56+.44*np.sin(2*np.pi*.55*t)**2
    # Brief soft opening accent, followed by the quieter bed.
    x += .13*np.sin(2*np.pi*440*t)*np.exp(-4*t)*np.minimum(t/.12,1)
    fade=np.minimum(1,t/.30)*np.minimum(1,np.maximum(0,(seconds-t)/.65))
    # Source voice is dominant. Peak music < -29 dBFS before AAC.
    samples=(np.clip(x*fade,-1,1)*.034*32767).astype("<i2")
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,sample_rate,0,"NONE","not compressed"))
        out.writeframes(samples.tobytes())


def mix_soundtrack(path, seconds, *, validator):
    path=Path(path).resolve()
    if os.environ.get("PURFFLE_SHORTS_SOUNDTRACK","0") != "1" or os.environ.get("MUSIC_VOLUME") == "0":
        return {"state":"disabled","dry_voice_preserved":True}
    try:
        with tempfile.TemporaryDirectory(prefix=".soundtrack-",dir=path.parent) as tmp:
            bed=Path(tmp)/"original.wav"
            mixed=Path(tmp)/"mixed.mp4"
            write_original_bed(bed,seconds)
            subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","error","-y",
                "-i",str(path),"-i",str(bed),
                "-filter_complex","[0:a]volume=0.95[a];[1:a]aformat=channel_layouts=stereo[b];[a][b]amix=inputs=2:duration=first:normalize=0[m]",
                "-map","0:v:0","-map","[m]","-map_metadata","0","-c:v","copy",
                "-c:a","aac","-b:a","192k","-ar","44100","-ac","2",
                "-t",f"{float(seconds):.6f}","-movflags","+faststart",str(mixed)],
                check=True,capture_output=True,timeout=90)
            qa=validator(mixed)
            if qa.get("state")!="passed":
                raise RuntimeError("mixed soundtrack failed final QA")
            os.replace(mixed,path)
        return {"state":"applied","source":"original_local_procedural_synthesis",
                "external_audio_assets":False,"video_reencoded":False,
                "music_peak_linear":.034,"narration_gain":.95,
                "dry_voice_validated_first":True,"mixed_output_qa":qa,
                "note":"No listening test; audio level is an engineering target."}
    except Exception as exc:
        print("[OPTIONAL SOUNDTRACK] Kept validated dry narration:",type(exc).__name__,flush=True)
        return {"state":"dry_fallback","dry_voice_preserved":True,
                "error_type":type(exc).__name__}
