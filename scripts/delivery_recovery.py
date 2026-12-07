"""Opt-in Shorts delivery recovery: exact narration, verified clips or licensed still.
Never changes the scientific answer, source identity, or narrator. A photo
preview is not a moving-footage production approval.
"""
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlparse

def enabled():
    return os.getenv("PURFFLE_DELIVERY_RECOVERY")=="1"

def digest(path):
    with open(path,"rb") as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def frame_plan(capacities,total_frames):
    """Use each real interval at normal speed; reuse only for remaining time."""
    limits=[math.floor(float(c)*30) for c in capacities]
    if not limits or min(limits)<30 or total_frames<=0:
        raise ValueError("no usable verified intervals")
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
        if (not path.is_file() or not ex.get("strict_validated") or
            not LicenseValidator.validate(lic) or lic.get("attribution_required") or
            match.get("crop_subject_proof",{}).get("verified") is not True or
            match.get("source_interval_qa",{}).get("state")!="passed" or
            float(capacity)<1 or float(capacity)>float(match.get("verified_interval_seconds",0)) or
            digest(path)!=ex.get("sha256")):
            continue
        found.append({"path":path,"capacity":float(capacity),"focus":float(match.get("crop_focus_x",.5)),
            "source":item.source,"id":str(item.id),"subject":plan["object"],"license":lic,
            "sha256":ex["sha256"],"media_type":"video","visual_check":"original_verified_portrait_interval"})
    return found

def plain(value):
    return html.unescape(re.sub(r"<[^>]*>"," ",str(value or ""))).strip()

def photo_candidates(topic,screenplay):
    from topic_footage import deterministic_stock_shots,related_to_topic
    rows=list(deterministic_stock_shots(topic))
    rows += [{"object":str(s.object),"visual_search_query":str(s.visual_search_query)} for s in screenplay.scenes]
    seen=set()
    for row in rows:
        subject=row["object"].strip()
        query=row["visual_search_query"].strip()
        if not subject or not query or not related_to_topic(topic,subject,query):
            continue
        query=re.sub(r"\b(?:footage|video|documentary|timelapse)\b","",query,flags=re.I).strip()
        key=(subject,query)
        if key not in seen:
            seen.add(key)
            yield key

def find_photo(topic,screenplay,work):
    """Search public APIs; use declared unrestricted licenses, not arbitrary web images."""
    import requests
    from PIL import Image,ImageOps
    from video_sources import LicenseValidator,ProviderRegistry
    from media_validation import SceneMatcher
    from topic_footage import words
    from hybrid_visual import synthetic_metadata
    from hybrid_subject_guard import profile_for,animal_metadata_conflict,explicit_subject_metadata_conflict
    from video_first_policy import check_topic_metadata,contrast_prompts
    from scene_relevance import non_scene_metadata
    from staged_visual_review import graphic_wildlife_metadata
    from geography_policy import named_regions,specific,require_geography
    from era_policy import scene_era,footage_allowed
    matcher=SceneMatcher(threshold=.20)
    http=requests.Session()
    http.headers["User-Agent"]="PurffleVideoStudio/2.0 educational media lookup"
    attempts=0
    for subject,query in list(photo_candidates(topic,screenplay))[:6]:
        candidates=[]
        try:
            resp=http.get("https://commons.wikimedia.org/w/api.php",params={
                "action":"query","generator":"search","gsrsearch":"filetype:bitmap "+query,
                "gsrnamespace":6,"gsrlimit":12,"prop":"imageinfo","iiprop":"url|size|mime|extmetadata",
                "iiurlwidth":1280,"format":"json","formatversion":2},timeout=(8,20))
            resp.raise_for_status()
            for page in resp.json().get("query",{}).get("pages",[]):
                info=(page.get("imageinfo") or [{}])[0]
                meta=info.get("extmetadata",{})
                val=lambda key:plain(meta.get(key,{}).get("value",""))
                lid=LicenseValidator.identify(val("LicenseUrl"))
                if lid not in {"CC0-1.0","PDM-1.0"} or val("Restrictions"):
                    continue
                lic=ProviderRegistry.license(lid,val("LicenseUrl"),val("Artist") or val("Credit"),info.get("descriptionurl",""))
                if not str(lic.get("creator","")).strip() or not LicenseValidator.validate(lic):
                    continue
                candidates.append(("wikimedia-photo",str(page.get("pageid")),info.get("thumburl") or info.get("url"),
                    page.get("title","")+" "+val("ImageDescription")+" "+val("ObjectName"),
                    lic,"upload.wikimedia.org"))
        except (requests.RequestException,ValueError,TypeError,KeyError):
            pass
        key=os.getenv("PIXABAY_API_KEY")
        if key:
            try:
                resp=http.get("https://pixabay.com/api/",params={"key":key,"q":query[:100],"image_type":"photo",
                      "safesearch":"true","per_page":20},timeout=(8,20))
                resp.raise_for_status()
                for hit in resp.json().get("hits",[]):
                    lic=ProviderRegistry.license("PIXABAY",LicenseValidator.STOCK["PIXABAY"],hit.get("user",""),hit.get("pageURL",""))
                    if LicenseValidator.validate(lic):
                        candidates.append(("pixabay-photo",str(hit.get("id")),hit.get("largeImageURL"),
                            hit.get("tags",""),lic,"pixabay.com"))
            except (requests.RequestException,ValueError,TypeError,KeyError):
                pass
        for source,identifier,url,metadata,lic,host in candidates:
            if attempts>=20:
                return None
            if (not isinstance(url,str) or urlparse(url).scheme!="https" or
                urlparse(url).hostname not in {host,"cdn.pixabay.com"} or
                not words(subject)&words(metadata) or synthetic_metadata(metadata) or
                non_scene_metadata(topic,metadata) or graphic_wildlife_metadata(topic,metadata) or
                animal_metadata_conflict(topic,metadata) or explicit_subject_metadata_conflict(topic,metadata)):
                continue
            try:
                check_topic_metadata(topic,metadata)
                require_geography(specific(named_regions(topic)),metadata)
                if not footage_allowed(source,scene_era({"title":topic,"time":""}),metadata,""):
                    continue
            except (ValueError,RuntimeError,TypeError):
                continue
            attempts+=1
            path=work/"candidate-photo.jpg"
            try:
                with http.get(url,timeout=(8,20),stream=True,allow_redirects=False) as response:
                    response.raise_for_status()
                    if response.status_code!=200:
                        continue
                    size=0
                    with path.open("wb") as f:
                        for chunk in response.iter_content(65536):
                            size+=len(chunk)
                            if size>12*1024*1024:
                                raise ValueError("image too large")
                            f.write(chunk)
                with Image.open(path) as raw:
                    if min(raw.size)<480 or raw.width*raw.height>40_000_000 or raw.format not in {"JPEG","PNG","WEBP"}:
                        continue
                    img=ImageOps.exif_transpose(raw).convert("RGB")
                # One still, one visual comparison: never fabricate video-frame evidence.
                profile=profile_for(topic,theme_only=True)
                pos=[f"A real documentary photograph of {subject}."]
                neg=["An unrelated landscape or object without the requested subject.",
                     "A cartoon, illustration, diagram, logo, or computer generated image."]
                if profile:
                    pos+=list(profile["positive"]); neg+=list(profile["negative"])
                neg+=contrast_prompts(subject,query)
                scores=matcher._similarities([img],pos+neg)[0]
                margin=max(scores[:len(pos)])-max(scores[len(pos):])
                if max(scores[:len(pos)])<.19 or margin<.004:
                    continue
                lic={**lic,"changes":"Resized and displayed as a still; source audio not used"}
                dest=work/"licensed-photo.jpg"
                shutil.copyfile(path,dest)
                return {"path":dest,"source":source,"id":identifier,"subject":subject,"license":lic,
                    "sha256":digest(dest),"media_type":"photo","visual_check":"single_photo_subject_contrast",
                    "subject_margin":round(margin,5),"source_metadata":metadata[:400]}
            except (OSError,ValueError,RuntimeError,requests.RequestException,TypeError,IndexError):
                continue
    return None

def photo_poster(source,dest,language):
    from PIL import Image,ImageOps,ImageDraw,ImageFont
    with Image.open(source) as raw:
        image=ImageOps.contain(ImageOps.exif_transpose(raw).convert("RGB"),(1080,1500))
    canvas=Image.new("RGB",(1080,1920),(18,36,55))
    canvas.paste(image,((1080-image.width)//2,(1920-image.height)//2))
    draw=ImageDraw.Draw(canvas)
    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",32)
    draw.text((540,100),"Illustrative photo" if language=="en" else "Illustratives Foto",
              font=font,anchor="mt",fill="white")
    canvas.save(dest)

def render(context,settings,topic,target,reason):
    from batch import write_json
    from studio_runtime import _validate_free_speech
    from local_voice import provenance
    from purffle_shorts.timing import caption_chunks,srt,tokenize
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
        chunks=caption_chunks(speech.words,2,total=total)
        (folder/"captions.srt").write_text(srt(chunks),encoding="utf8")
        shutil.copyfile(folder/"captions.srt",work/"captions.srt")
        pool=clip_pool(context.get("palette"))
        credits=[]
        ff=["ffmpeg","-hide_banner","-nostdin","-y","-v","error","-filter_threads","1"]
        enc=["-c:v","libx264","-preset","veryfast","-crf","20","-threads","2"]
        if pool:
            plan=frame_plan([p["capacity"] for p in pool],total_frames)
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
            mode="verified_video_reuse"
        else:
            photo=find_photo(topic,screenplay,work)
            if photo is None:
                raise RuntimeError("no licensed, theme-verified photo available")
            photo_poster(photo["path"],work/"poster.png",settings.language)
            inputs=["-loop","1","-framerate","30","-i","poster.png"]
            shutil.copyfile(photo["path"],folder/"source-photo.jpg")
            credits=[{k:v for k,v in photo.items() if k!="path"}|{"index":1,"screen_seconds":total,"reused":False}]
            mode="licensed_photo_preview"
        # Preserve readable centered captions with measured native timing;
        # use basic libass instead of another expensive visual model pass.
        vf="subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=5',setsar=1,format=yuv420p"
        run(ff+inputs+["-i","voice.wav","-vf",vf,"-af","apad","-t",str(total),"-map","0:v:0","-map","1:a:0",
            "-r","30"]+enc+["-c:a","aac","-b:a","160k","-movflags","+faststart",str(video)],cwd=work,timeout=240)
        probe=json.loads(run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=duration","-of","json",str(video)]).stdout)
        visual_duration=float(probe["streams"][0]["duration"])
        if abs(visual_duration-total)>.12:
            raise RuntimeError("recovery visual duration does not cover narration")
        qa=validate_timeline(video,folder/"captions.srt",expected_size=(1080,1920),
            expected_duration=total,expected_text=text,expected_codecs=("h264","aac"))
        write_json(qa_path,qa|{"delivery_mode":mode,"exact_narration_preserved":True})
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
            "scenes":credits,"original_failure":str(reason)[:200],"real_moving_footage":mode=="verified_video_reuse",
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
