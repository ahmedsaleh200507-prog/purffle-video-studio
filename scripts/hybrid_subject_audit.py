"""Replay five previously logged real source IDs; no render, no TTS.

Expected labels come from production #114 model observations, not human labels.
This test samples the source anew, using a smaller rendition when available;
it does not claim the exact previously rendered interval or general accuracy.
"""
import argparse
import tempfile
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

import requests
from opening_impact import _first_frames
from hybrid_subject_guard import profile_for, review_candidate
from hybrid_visual import use_hybrid
from media_validation import SceneMatcher, VideoDownloader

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


def source_urls(provider, identifier):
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
        # Try a small rendition first, but never rely on the API duration
        # or a single CDN variant. All candidates must decode locally.
        variants.sort(key=lambda v:v.get("size") or 10**12)
        return list(dict.fromkeys(trusted_video(v["url"],("pixabay.com","cdn-pixabay.com"))
                                  for v in variants))[:3]
    response=requests.get("https://commons.wikimedia.org/w/api.php",params={
        "action":"query","pageids":identifier,"prop":"imageinfo","iiprop":"url|mime|size","format":"json"},
        headers=HEADERS,timeout=(10,25))
    if response.status_code!=200:
        raise RuntimeError("Wikimedia metadata unavailable")
    info=response.json()["query"]["pages"][identifier]["imageinfo"][0]
    if not info.get("mime","").startswith("video/"):
        raise ValueError("source is not video")
    return [trusted_video(info["url"],("wikimedia.org",))]


def sample(path):
    # Match the actual production crop extractor. Probe the local file's
    # video stream duration instead of trusting provider metadata.
    probe=subprocess.run(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=duration:format=duration","-of","json",str(path)],
        capture_output=True,timeout=30,check=True)
    data=json.loads(probe.stdout)
    streams=data.get("streams",[])
    if not streams:
        raise ValueError("no video stream")
    values=[]
    for raw in (streams[0].get("duration"),data.get("format",{}).get("duration")):
        try:
            value=float(raw)
            if 0<value<float("inf"):
                values.append(value)
        except (TypeError,ValueError):
            pass
    if not values or min(values)<1:
        raise ValueError("video duration unavailable or too short")
    seconds=min(7.5,min(values))
    timestamps=(.15,max(.2,seconds*.45),max(.3,min(seconds*.85,seconds-.25)))
    frames=_first_frames(path,focus=.5,seconds=timestamps)
    if len(frames)!=3:
        raise ValueError("three local video frames not decoded")
    return frames


def replay_frames(urls, downloader, attempts):
    for index,url in enumerate(urls,1):
        stage="download"
        try:
            path=downloader.download(url)
            stage="decode"
            frames=sample(path)
            attempts.append({"rendition":index,"stage":"decoded","bytes":path.stat().st_size,
                             "sha256":downloader.digest(path),"frame_count":len(frames)})
            return frames
        except Exception as exc:
            attempts.append({"rendition":index,"stage":stage,"error_type":type(exc).__name__})
    raise RuntimeError("all bounded source renditions failed")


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
                case["stage"]="metadata"
                urls=source_urls(provider,identifier)
                case["stage"]="download_and_decode"
                case["attempts"]=[]
                with tempfile.TemporaryDirectory(prefix="subject-replay-") as directory:
                    downloader=VideoDownloader(cache_dir=Path(directory),max_bytes=120*1024*1024,
                        max_cache_bytes=512*1024*1024,total_timeout=60)
                    frames=replay_frames(urls,downloader,case["attempts"])
                case["stage"]="inference"
                verdict,captions=review_candidate(profile,frames,matcher,spec)
                # A positive case must actually be corroborated. Uncertain
                # is not a pass. Negative cases must be explicitly rejected.
                case.update(stage="evaluated",guard=verdict,captions=captions,
                            pass_=(verdict["state"]==("corroborated" if expected else "contradicted")))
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
