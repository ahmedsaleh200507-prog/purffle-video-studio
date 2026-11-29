"""Replay five previously logged real source IDs; no render, no TTS.

Expected labels come from production #114 model observations, not human labels.
This test samples the source anew, using a smaller rendition when available;
it does not claim the exact previously rendered interval or general accuracy.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

import requests
from PIL import Image
from hybrid_subject_guard import profile_for, review_candidate
from hybrid_visual import use_hybrid
from media_validation import SceneMatcher

CASES = {
    "cats": [
        ("pixabay", "213130", False, "tiger"),
        ("pixabay", "170617", True, "domestic cat"),
        ("pixabay", "215334", False, "lion"),
    ],
    "dreams": [
        ("wikimedia", "151009661", True, "sleeping baby"),
        ("wikimedia", "184587014", False, "gym"),
    ],
}
TOPICS={"cats":"Why Do Cats Stare at Nothing?",
        "dreams":"Why Do We Forget Our Dreams?"}
HEADERS={"User-Agent":"PurffleVideoStudio/1.0 (source replay audit; https://github.com/ahmedsaleh200507-prog/purffle-video-studio)"}


def trusted_video(url, domains):
    p=urlsplit(url)
    if p.scheme!="https" or not any(p.hostname==d or (p.hostname or "").endswith("."+d) for d in domains):
        raise ValueError("unexpected media host")
    return url


def source_url(provider, identifier):
    if provider=="pixabay":
        key=os.environ.get("PIXABAY_API_KEY")
        if not key:
            raise RuntimeError("missing Pixabay key")
        response=requests.get("https://pixabay.com/api/videos/",params={"key":key,"id":identifier},headers=HEADERS,timeout=(10,25))
        if response.status_code!=200:
            raise RuntimeError("Pixabay metadata unavailable")
        hits=response.json().get("hits",[])
        hit=next(x for x in hits if str(x.get("id"))==identifier)
        variants=[v for v in hit.get("videos",{}).values()
                  if v.get("url") and min(v.get("width",0),v.get("height",0))>=360]
        if not variants:
            raise RuntimeError("no suitable replay rendition")
        variant=min(variants,key=lambda v:v.get("size") or 10**12)
        return trusted_video(variant["url"],("pixabay.com","cdn-pixabay.com")),float(hit["duration"])
    response=requests.get("https://commons.wikimedia.org/w/api.php",params={
        "action":"query","pageids":identifier,"prop":"imageinfo","iiprop":"url|mime|size","format":"json"},
        headers=HEADERS,timeout=(10,25))
    if response.status_code!=200:
        raise RuntimeError("Wikimedia metadata unavailable")
    info=response.json()["query"]["pages"][identifier]["imageinfo"][0]
    if not info.get("mime","").startswith("video/"):
        raise ValueError("source is not video")
    url=trusted_video(info["url"],("wikimedia.org",))
    probe=subprocess.run(["ffprobe","-v","error","-rw_timeout","12000000",
        "-user_agent",HEADERS["User-Agent"],"-show_entries","format=duration",
        "-of","default=noprint_wrappers=1:nokey=1",url],capture_output=True,timeout=30,check=True)
    return url,float(probe.stdout.strip())


def sample(url,duration):
    if duration<1:
        raise ValueError("source too short")
    seconds=min(7.5,duration)
    frames=[]
    for t in (.15,max(.2,seconds*.45),max(.3,min(seconds*.85,seconds-.25))):
        out=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-loglevel","error",
            "-rw_timeout","12000000","-user_agent",HEADERS["User-Agent"],"-threads","2",
            "-ss",str(t),"-i",url,"-vf","scale=192:340:force_original_aspect_ratio=increase,crop=192:340,setsar=1",
            "-frames:v","1","-f","image2pipe","-vcodec","mjpeg","-"],
            capture_output=True,timeout=35,check=True)
        with Image.open(io.BytesIO(out.stdout)) as image:
            frames.append(image.convert("RGB").copy())
    return frames


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--topic",choices=CASES,required=True)
    args=parser.parse_args()
    profile=profile_for(TOPICS[args.topic])
    spec=SimpleNamespace(object="cat" if args.topic=="cats" else "person",
                         visual_search_query="domestic cat" if args.topic=="cats" else "person sleeping")
    matcher=SceneMatcher()
    report={"topic":TOPICS[args.topic],"scope":"source replay of historical model-labelled clips; center crops; no production or human annotation","cases":[]}
    with use_hybrid():
        for provider,identifier,expected,label in CASES[args.topic]:
            case={"provider":provider,"id":identifier,"historical_label":label,"expected_not_contradicted":expected}
            start=time.monotonic()
            try:
                url,duration=source_url(provider,identifier)
                frames=sample(url,duration)
                verdict,captions=review_candidate(profile,frames,matcher,spec)
                case.update(guard=verdict,captions=captions,pass_=((verdict["state"]!="contradicted")==expected))
            except Exception as exc:
                # Never print a requests/ffmpeg exception (could contain a key or URL).
                case.update(error_type=type(exc).__name__,pass_=False)
            case["seconds"]=round(time.monotonic()-start,2)
            report["cases"].append(case)
            print(json.dumps(case,ensure_ascii=False),flush=True)
    report["pass"]=all(c["pass_"] for c in report["cases"])
    folder=Path("hybrid-subject-audit")
    folder.mkdir(exist_ok=True)
    (folder/(args.topic+".json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({"topic":args.topic,"pass":report["pass"]}),flush=True)
    return 0 if report["pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
