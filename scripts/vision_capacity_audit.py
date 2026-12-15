"""Compare pinned local Qwen 2B and 4B on the same real-source frames.
No external image upload, synthetic media, render or production admission."""
import argparse
import gc
import json
import re
import shutil
import tempfile
import time
from pathlib import Path
import resource

from hybrid_subject_audit import CASES,source_urls,replay_frames
from media_validation import VideoDownloader
from visual_language_audit import load_engine,caption_frames,MODELS

CANDIDATE=("Qwen/Qwen3-VL-4B-Instruct","ebb281ec70b05090aa6165b016eac8ec08e71b17")
LABELS={"domestic cat":r"\b(?:domestic cat|house cat|kitten|tabby|cat)\b",
        "tiger":r"\btigers?\b","lion":r"\b(?:lions?|lioness(?:es)?)\b"}
def classify(caption):
    # Specific wild cats take precedence over generic "cat". Ambiguous
    # descriptions abstain; labels are historical, not human annotation.
    wild=[k for k in ("tiger","lion") if re.search(LABELS[k],caption,re.I)]
    if len(wild)==1:
        return wild[0]
    if wild:
        return "uncertain"
    if re.search(LABELS["domestic cat"],caption,re.I):
        return "domestic cat"
    return "uncertain"

def available_gib():
    values={}
    for line in Path("/proc/meminfo").read_text().splitlines():
        parts=line.split()
        if len(parts)>=2:
            values[parts[0].rstrip(":")]=int(parts[1])
    return values.get("MemAvailable",0)/1024**2

def main():
    import torch
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",choices=("qwen","qwen4b"),required=True)
    args=parser.parse_args()
    MODELS["qwen4b"]=CANDIDATE
    for phrase,expected in (("white lioness","lion"),("two lionesses","lion"),("tiger","tiger"),("tabby cat","domestic cat"),("tiger and lioness","uncertain")):
        if classify(phrase)!=expected:
            raise RuntimeError("animal label regression")
    torch.set_num_threads(2)
    out=Path("vision-capacity-audit")
    out.mkdir(exist_ok=True)
    report={"model":MODELS[args.model][0],"revision":MODELS[args.model][1],
        "scope":"three historical model-labelled animal clips, local ordered frames; not human accuracy or camera provenance proof",
        "available_ram_gib":round(available_gib(),2),"disk_free_gib":round(shutil.disk_usage(".").free/1024**3,2),"cases":[]}
    started=time.monotonic()
    try:
        min_ram=12 if args.model=="qwen4b" else 7
        if report["available_ram_gib"]<min_ram or report["disk_free_gib"]<min_ram:
            report["state"]="insufficient_runner_capacity"
            return 0
        # Decode once per source before loading model. The digest allows
        # comparing only identical downloaded media between matrix jobs.
        fixtures=[]
        for provider,identifier,_,label in CASES["cats"]:
            case={"source":identifier,"expected_historical_label":label,"attempts":[]}
            report["cases"].append(case)
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    dl=VideoDownloader(cache_dir=Path(tmp),max_bytes=120*1024**2,max_cache_bytes=512*1024**2,total_timeout=60)
                    frames=replay_frames(source_urls(provider,identifier),dl,case["attempts"])
                for frame in frames:
                    frame.thumbnail((384,384))
                fixtures.append((case,frames))
            except Exception as exc:
                case.update(state="fixture_unavailable",error_type=type(exc).__name__)
        if len(fixtures)!=len(CASES["cats"]):
            report["state"]="fixture_coverage_incomplete"
            return 1
        t=time.monotonic()
        processor,model=load_engine(args.model)
        report["load_seconds"]=round(time.monotonic()-t,2)
        for case,frames in fixtures:
            t=time.monotonic()
            try:
                answer=caption_frames(processor,model,frames)
                label=classify(answer)
                case.update(state="inferred",caption=answer,predicted=label,
                    matches_historical_label=label==case["expected_historical_label"])
            except Exception as exc:
                case.update(state="inference_failed",error_type=type(exc).__name__)
            case["seconds"]=round(time.monotonic()-t,2)
        del model,processor
        gc.collect()
        report["matches"]=sum(c.get("matches_historical_label",False) for c in report["cases"])
        report["state"]="diagnostic_complete"
        return 0 if all(c.get("state")=="inferred" for c in report["cases"]) else 1
    except Exception as exc:
        report.update(state="model_unavailable",error_type=type(exc).__name__)
        return 1
    finally:
        report["seconds"]=round(time.monotonic()-started,2)
        report["peak_rss_gib"]=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2,2)
        (out/(args.model+".json")).write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":
    raise SystemExit(main())
