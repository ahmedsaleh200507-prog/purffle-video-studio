"""Real source multi-image Qwen diagnostic; no production or new model."""
import argparse
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import time
from hybrid_subject_audit import CASES,TOPICS,source_urls,replay_frames
from hybrid_subject_guard import profile_for,caption_state
from media_validation import VideoDownloader
from visual_language_review import _infer_sequence

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--topic",choices=CASES,required=True)
    topic=p.parse_args().topic
    report={"topic":topic,"scope":"historical model-labelled real source clips, sampled frames; not human or continuous action validation","cases":[]}
    # One positive and one negative per topic; bounded CPU audit.
    selected=[next(c for c in CASES[topic] if c[2]==expected) for expected in (True,False)]
    for provider,identifier,expected,label in selected:
        row={"id":identifier,"label":label,"attempts":[]}
        start=time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                downloader=VideoDownloader(cache_dir=Path(tmp),max_bytes=120*1024*1024,max_cache_bytes=512*1024*1024,total_timeout=60)
                frames=replay_frames(source_urls(provider,identifier),downloader,row["attempts"])
            text=_infer_sequence(frames)
            verdict=caption_state(profile_for(TOPICS[topic]),text)
            row.update(caption=text,verdict=verdict,sample_count=3,
                       passed=verdict==("corroborated" if expected else "contradicted"))
        except Exception as exc:
            row.update(error_type=type(exc).__name__,passed=False)
        row["seconds"]=round(time.monotonic()-start,2)
        report["cases"].append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    report["passed"]=all(r["passed"] for r in report["cases"])
    out=Path("hybrid-subject-audit")
    out.mkdir(exist_ok=True)
    (out/(topic+"-multiframe.json")).write_text(json.dumps(report,indent=2))
    return 0 if report["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
