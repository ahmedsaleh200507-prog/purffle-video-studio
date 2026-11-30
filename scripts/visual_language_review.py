"""Bounded optional caption observations; never decide footage acceptance.

Reuse the pinned audited engines. Limit CPU inference per worker process and
optionally reuse engines with memory headroom. A caption is evidence, not proof of an action.
"""
import gc
import os
import threading
import time

_LOCK = threading.RLock()
_COUNTS = {"florence": 0, "qwen": 0}
_LIMITS = {"florence": 2, "qwen": 1}
_FAILED = set()
_SHORTLIST_COUNTS = {"florence":0,"qwen":0}
_SHORTLIST_LIMITS = {"florence":16,"qwen":8}
_ENGINES = {}

def enabled():
    return os.environ.get("PURFFLE_VLM_SHADOW") == "1"

def _available_memory():
    """Conservative Linux host/cgroup headroom; unknown means no dual cache."""
    from pathlib import Path
    try:
        rows=Path("/proc/meminfo").read_text().splitlines()
        available=int(next(r.split()[1] for r in rows if r.startswith("MemAvailable:")))*1024
        root=Path("/sys/fs/cgroup")
        limit=(root/"memory.max").read_text().strip() if (root/"memory.max").exists() else "max"
        if limit!="max":
            available=min(available,int(limit)-int((root/"memory.current").read_text()))
        return max(0,available)
    except (OSError,ValueError,StopIteration):
        return 0


def release_engines():
    with _LOCK:
        _ENGINES.clear()
        gc.collect()


def _get_engine(key):
    from visual_language_audit import load_engine
    if os.getenv("PURFFLE_VLM_REUSE")!="1":
        return load_engine(key)
    if key not in _ENGINES:
        if _available_memory()<5*1024**3:
            release_engines()
        _ENGINES[key]=load_engine(key)
        print("[VLM ENGINE LOAD]",key,flush=True)
    else:
        print("[VLM ENGINE REUSE]",key,flush=True)
    return _ENGINES[key]


def _infer(key, frame):
    from visual_language_audit import caption
    processor, model = _get_engine(key)
    try:
        image = frame.copy()
        image.thumbnail((640, 640))
        return caption(key, processor, model, image)
    finally:
        del model, processor
        if os.getenv("PURFFLE_VLM_REUSE")!="1":
            gc.collect()

def _infer_sequence(frames):
    from visual_language_audit import caption_frames
    processor,model=_get_engine("qwen")
    try:
        images=[]
        for frame in frames:
            image=frame.copy()
            image.thumbnail((384,384))
            images.append(image)
        return caption_frames(processor,model,images)
    finally:
        del model,processor
        if os.getenv("PURFFLE_VLM_REUSE")!="1":
            gc.collect()


def observe(frames, subject, query, *, positive_caption=None, shortlisted=False, force_qwen=False):
    if not enabled():
        return {"state": "disabled"}
    if not frames:
        return {"state": "no_frames"}
    result = {"state": "shadow_only", "subject": str(subject)[:200],
              "query": str(query)[:300], "sample_index": len(frames)//2,
              "models": {}, "scope": "single sampled frame captions; no acceptance or action verdict"}
    with _LOCK:
        for key in ("florence", "qwen"):
            if key == "qwen" and positive_caption is not None and not force_qwen:
                first = result["models"].get("florence", {})
                if first.get("state") == "observed" and positive_caption(first.get("caption", "")):
                    result["models"][key] = {"state": "not_needed_corroborated"}
                    continue
            if key in _FAILED:
                result["models"][key] = {"state": "unavailable"}
                continue
            from hybrid_visual import active as hybrid_active
            limit = (3 if key == "florence" else 2) if hybrid_active() else _LIMITS[key]
            counts = _SHORTLIST_COUNTS if shortlisted else _COUNTS
            limit = _SHORTLIST_LIMITS[key] if shortlisted else limit
            if counts[key] >= limit:
                result["models"][key] = {"state": "budget_exhausted"}
                continue
            counts[key] += 1
            t = time.monotonic()
            try:
                multi=(key=="qwen" and len(frames)>=3 and
                       (shortlisted or os.environ.get("PURFFLE_QWEN_MULTI_FRAME")=="1"))
                indices=[0,len(frames)//2,len(frames)-1] if multi else [result["sample_index"]]
                answer=(_infer_sequence([frames[i] for i in indices]) if multi
                        else _infer(key,frames[indices[0]]))
                result["models"][key] = {"state": "observed", "caption": str(answer)[:1000],
                    "sample_indices":indices,"sample_count":len(indices),
                    "seconds": round(time.monotonic()-t, 2)}
                if multi:
                    result["scope"]="ordered sampled frame descriptions; no acceptance or continuous action verdict"
            except Exception as exc:
                _FAILED.add(key)
                _ENGINES.pop(key,None)
                gc.collect()
                result["models"][key] = {"state": "unavailable", "error_type": type(exc).__name__,
                    "error_detail": str(exc)[:300] if isinstance(exc, ImportError) else "see error type"}
        print("[VLM SHADOW]", result, flush=True)
    return result
