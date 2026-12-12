"""Bounded optional caption observations; never decide footage acceptance.

Reuse the pinned audited engines. Limit CPU inference per worker process and
optionally reuse engines with memory headroom. A caption is evidence, not proof of an action.
"""
import gc
import os
import re
import threading
import time

_LOCK = threading.RLock()
_COUNTS = {"florence": 0, "qwen": 0}
_LIMITS = {"florence": 2, "qwen": 1}
_FAILED = set()
_SHORTLIST_COUNTS = {"florence":0,"qwen":0}
_SHORTLIST_LIMITS = {"florence":16,"qwen":8}
_ENGINES = {}
_CAPTION_CACHE = {}

def usable_caption(answer):
    # A model stopped during CPU prefill used to return "The" and was
    # recorded as observed. Do not cache or vote with incomplete output.
    tokens=re.findall(r"[A-Za-z0-9]+",str(answer).strip().lower())
    return bool(tokens and tokens[-1] not in {"a","an","the","of","and","is","are","in","with","on","to","or"})


def _caption_cache_key(key,frames,indices):
    """Reuse only identical decoded pixel samples and the same model."""
    import hashlib
    try:
        h=hashlib.sha256()
        for i in indices:
            frame=frames[i]
            h.update(str((frame.mode,frame.size)).encode())
            h.update(frame.tobytes())
        return key,len(indices),h.hexdigest()
    except (AttributeError,TypeError,ValueError):
        return None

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
        if _ENGINES:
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
        image.thumbnail((320, 320) if key=="qwen" else (640, 640))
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
            # The existing independent embeddings already screen three
            # actual frames. Multi-image Qwen prefill repeatedly returned
            # only "The" in #60. Compact single frame is the normal mode.
            multi=(key=="qwen" and len(frames)>=3 and
                   os.environ.get("PURFFLE_QWEN_MULTI_FRAME")=="1")
            indices=[0,len(frames)//2,len(frames)-1] if multi else [result["sample_index"]]
            cache_key=_caption_cache_key(key,frames,indices)
            cached=_CAPTION_CACHE.get(cache_key) if cache_key is not None else None
            if cached is not None:
                result["models"][key]={**cached,"sample_indices":indices,"seconds":0.0,"cached":True}
                if multi:
                    result["scope"]="ordered sampled frame descriptions; no acceptance or continuous action verdict"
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
            from media_validation import remaining_media_time,ValidationError
            try:
                # Avoid starting expensive CPU inference when the
                # remaining shortlist window is already too short.
                minimum=(12. if key=="florence" else 35.) if shortlisted else 1.
                if remaining_media_time(minimum)<minimum:
                    raise ValidationError("visual_stage_budget_exhausted")
            except ValidationError:
                result["models"][key]={"state":"budget_exhausted"}
                continue
            counts[key] += 1
            t = time.monotonic()
            import sys
            local_module=sys.modules.get("local_llm")
            local_active=getattr(local_module,"_GENERATING",None)
            resources={"available_memory_before_bytes":_available_memory(),
                       "local_text_active_at_start":bool(local_active and local_active.is_set())}
            try:
                resources["cpu_load_1m"]=round(os.getloadavg()[0],2)
            except OSError:
                pass
            try:
                answer=(_infer_sequence([frames[i] for i in indices]) if multi
                        else _infer(key,frames[indices[0]]))
                if not usable_caption(answer):
                    result["models"][key]={"state":"incomplete_caption","seconds":round(time.monotonic()-t,2)}
                    if key=="qwen":
                        _FAILED.add(key)
                        _ENGINES.pop(key,None)
                        gc.collect()
                    continue
                result["models"][key] = {"state": "observed", "caption": str(answer)[:1000],
                    "sample_indices":indices,"sample_count":len(indices),
                    "seconds": round(time.monotonic()-t, 2),
                    "resources":{**resources,"available_memory_after_bytes":_available_memory(),
                        "local_text_active_at_end":bool(local_active and local_active.is_set())}}
                if cache_key is not None:
                    if len(_CAPTION_CACHE)>=64:
                        _CAPTION_CACHE.pop(next(iter(_CAPTION_CACHE)))
                    _CAPTION_CACHE[cache_key]=dict(result["models"][key])
                if multi:
                    result["scope"]="ordered sampled frame descriptions; no acceptance or continuous action verdict"
            except ValidationError:
                result["models"][key]={"state":"budget_exhausted"}
            except Exception as exc:
                _FAILED.add(key)
                _ENGINES.pop(key,None)
                gc.collect()
                result["models"][key] = {"state": "unavailable", "error_type": type(exc).__name__,
                    "error_detail": str(exc)[:300] if isinstance(exc, ImportError) else "see error type"}
        print("[VLM SHADOW]", result, flush=True)
    return result
