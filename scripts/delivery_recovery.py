"""Opt-in Shorts delivery recovery: real moving video only.
Never changes the scientific answer, source identity, or narrator.
No still images, slideshow, or simulated motion fallback.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

def enabled():
    return os.getenv("PURFFLE_DELIVERY_RECOVERY")=="1"

def digest(path):
    with open(path,"rb") as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def frame_plan(capacities,total_frames,*,allow_reuse=True):
    """Use each real interval at normal speed; reuse only for remaining time."""
    limits=[math.floor(float(c)*30) for c in capacities]
    if not limits or min(limits)<30 or total_frames<=0:
        raise ValueError("no usable verified intervals")
    if not allow_reuse:
        if sum(limits)<total_frames:
            raise RuntimeError("recovery_insufficient_distinct_footage: reuse disabled")
        counts=[0]*len(limits)
        remaining=int(total_frames)
        active=list(range(len(limits)))
        while active:
            share,extra=divmod(remaining,len(active))
            short=[i for i in active if limits[i]<share]
            if not short:
                for j,i in enumerate(active):
                    counts[i]=min(limits[i],share+(j<extra))
                break
            for i in short:
                counts[i]=limits[i]
                remaining-=limits[i]
                active.remove(i)
        missing=total_frames-sum(counts)
        for i in range(len(counts)):
            add=min(missing,limits[i]-counts[i])
            counts[i]+=add
            missing-=add
        if missing or sum(counts)!=total_frames:
            raise RuntimeError("recovery frame allocation mismatch")
        return [(i,n,False) for i,n in enumerate(counts) if n]
    remaining=int(total_frames)
    plan=[]
    i=0
    while remaining:
        idx=i%len(limits)
        frames=min(remaining,limits[idx])
        plan.append((idx,frames,i>=len(limits)))
        remaining-=frames
        i+=1
    return plan

def run(args,cwd=None,timeout=180):
    return subprocess.run(args,cwd=cwd,check=True,timeout=timeout,capture_output=True,text=True)

def clip_pool(palette):
    from video_sources import LicenseValidator
    if palette is None:
        return []
    found=[]
    for item,plan,capacity in zip(palette.items,palette.plans,palette.capacities):
        ex=item.extra
        path=Path(item.path).resolve()
        match=ex.get("match",{})
        lic=ex.get("license",{})
        if (item.kind!="video" or not path.is_file() or not ex.get("strict_validated") or
            not LicenseValidator.validate(lic) or lic.get("attribution_required") or
            match.get("crop_subject_proof",{}).get("verified") is not True or
            match.get("source_interval_qa",{}).get("state")!="passed" or
            float(capacity)<1 or float(capacity)>float(match.get("verified_interval_seconds",0)) or
            digest(path)!=ex.get("sha256")):
            continue
        from v916_quality import enabled as v916_enabled, prior_visual_issue
        if v916_enabled() and prior_visual_issue(plan["object"],{"source_title":ex.get("source_title"),
                "metadata_text":item.text,"source_url":item.url,"license":lic,"match":match}):
            continue
        found.append({"path":path,"capacity":float(capacity),"focus":float(match.get("crop_focus_x",.5)),
            "source":item.source,"id":str(item.id),"subject":plan["object"],"license":lic,
            "sha256":ex["sha256"],"media_type":"video","visual_check":"original_verified_portrait_interval"})
    return found

def render(context,settings,topic,target,reason):
    from batch import write_json
    from studio_runtime import _validate_free_speech
    from local_voice import provenance
    from purffle_shorts.timing import tokenize
    from short_caption_style import recovery_captions
    from output_qa import validate_timeline
    from portrait_layout import focus_filter
    from retention_storyboard import validate_short_duration
    speech=context["speech"]; screenplay=context["screenplay"]; evidence=context["evidence"]
    _validate_free_speech(speech,"piper",settings.language)
    expected=provenance(settings.language)
    if any(speech.provenance.get(k)!=expected[k] for k in ("model_sha256","model_revision","model_url")):
        raise RuntimeError("recovery voice provenance mismatch")
    text=" ".join(str(s.narration) for s in screenplay.scenes)
    if [w.text for w in speech.words]!=tokenize(text,settings.language):
        raise RuntimeError("recovery voice transcript mismatch")
    total_frames=math.ceil((float(speech.duration)+.6)*30)
    total=total_frames/30
    validate_short_duration(total)
    if (settings.width,settings.height)!=(1080,1920):
        raise ValueError("unsupported recovery format")
    out=Path(target).parent.resolve()
    work=out/"delivery-recovery-work"
    folder=out/"delivery-recovery"
    work.mkdir(parents=True,exist_ok=True);folder.mkdir(parents=True,exist_ok=True)
    video=folder/"video.mp4"
    qa_path=out/"output-qa.json"
    science=Path(os.environ["SCIENCE_REPORT"])
    voice=Path(os.environ["VOICE_REPORT"])
    footage=Path(os.environ["FOOTAGE_REPORT"])
    if not science.is_file() or not voice.is_file():
        raise ValueError("recovery requires original science and voice reports")
    try:
        # Capture original native timing; no TTS regeneration.
        shutil.copyfile(speech.audio,work/"voice.wav")
        playlist,caption_y,caption_srt=recovery_captions(speech.words,total,settings.language,work)
        (folder/"captions.srt").write_text(caption_srt,encoding="utf8")
        pool=clip_pool(context.get("palette"))
        credits=[]
        ff=["ffmpeg","-hide_banner","-nostdin","-y","-v","error","-filter_threads","1"]
        enc=["-c:v","libx264","-preset","veryfast","-crf","20","-threads","2"]
        if not pool:
            raise RuntimeError("real_video_required: no licensed theme-verified moving footage available; still images prohibited")
        allow_reuse=os.getenv("PURFFLE_NO_FOOTAGE_REUSE")!="1"
        if not allow_reuse:
            seen=set()
            distinct=[]
            for p in pool:
                key=p["sha256"]
                if key not in seen:
                    distinct.append(p)
                    seen.add(key)
            pool=distinct
        plan=frame_plan([p["capacity"] for p in pool],total_frames,allow_reuse=allow_reuse)
        parts=[]
        for j,(idx,n,reused) in enumerate(plan):
            item=pool[idx]; part=f"part-{j:03d}.mp4"
            run(ff+["-i",str(item["path"]),"-vf",focus_filter(1080,1920,item["focus"])+",fps=30,format=yuv420p",
                "-frames:v",str(n),"-an"]+enc+[part],cwd=work)
            parts.append(part)
            credits.append({k:v for k,v in item.items() if k not in {"path","capacity"}} | {
                "index":j+1,"reused":reused,"screen_seconds":n/30,"verified_seconds":item["capacity"]})
        (work/"concat.txt").write_text("".join("file '"+p+"'\n" for p in parts),encoding="utf8")
        inputs=["-f","concat","-safe","0","-i","concat.txt"]
        mode="verified_video_reuse" if allow_reuse else "verified_distinct_video"
        # Same transparent, timed Anton caption states as the normal render.
        # These PNGs are text overlays only; the picture is always real video.
        vf=f"[2:v]format=yuva420p[cap];[0:v][cap]overlay=x=0:y={caption_y}:format=yuv420,setsar=1,format=yuv420p[v]"
        run(ff+inputs+["-i","voice.wav","-f","concat","-safe","0","-i",str(playlist.resolve()),
            "-filter_complex_threads","1","-filter_complex",vf,"-af","apad","-t",str(total),"-map","[v]","-map","1:a:0",
            "-r","30"]+enc+["-c:a","aac","-b:a","160k","-movflags","+faststart",str(video)],cwd=work,timeout=240)
        probe=json.loads(run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=duration","-of","json",str(video)]).stdout)
        visual_duration=float(probe["streams"][0]["duration"])
        if abs(visual_duration-total)>.12:
            raise RuntimeError("recovery visual duration does not cover narration")
        qa=validate_timeline(video,folder/"captions.srt",expected_size=(1080,1920),
            expected_duration=total,expected_text=text,expected_codecs=("h264","aac"))
        write_json(qa_path,qa|{"delivery_mode":mode,"exact_narration_preserved":True,"caption_style":"reference_anton_active_yellow"})
        write_json(folder/"script.json",{"topic":topic,"language":settings.language,"scenes":[
            {"narration":str(s.narration),"visual_subject":str(s.object),"visual_search_query":str(s.visual_search_query)}
            for s in screenplay.scenes]})
        (folder/"narration.txt").write_text(text+"\n",encoding="utf8")
        metadata=folder/"metadata.json"
        write_json(metadata,{"title":topic,"language":settings.language,"voice":"piper:"+speech.voice,"timing":"aligned",
            "publication_ready":False,"delivery_mode":mode})
        write_json(folder/"credits.json",credits)
        (folder/"credits.txt").write_text("\n".join(f"{c['license']['creator']} | {c['license']['id']} | {c['license']['source_page']}" for c in credits)+"\n",encoding="utf8")
        if footage.is_file():
            shutil.copyfile(footage,out/"original-footage-report.json")
        write_json(footage,{"state":"validated_delivery_recovery","strategy":mode,"visual_topic":topic,
            "scenes":credits,"original_failure":str(reason)[:200],"real_moving_footage":True,"video_share":1.0,"photo_seconds":0.0,
            "publication_ready":False,"independent_visual_timeline":True})
        return {"status":"ok","stage":"complete","mp4":str(video),"test_result":"validated_recovery_output",
            "delivery_mode":mode,"publication_ready":False,"review_preview":True,
            "editorial_review":"pending_human_review","science_screening":evidence.method,
            "transcript":str(folder/"narration.txt"),"script":str(folder/"script.json"),"metadata":str(metadata),
            "captions":str(folder/"captions.srt"),"voice":"piper:"+speech.voice,"caption_timing":"aligned",
            "voice_report":str(voice),"science_report":str(science),"footage_report":str(footage),
            "output_probe":{"duration":qa["duration"],"width":1080,"height":1920,"fps":qa["fps"]},
            "sources":sorted({c["source"] for c in credits}),"fallback_reason":str(reason)[:200]}
    except Exception:
        video.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(work,ignore_errors=True)
