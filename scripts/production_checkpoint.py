"""Atomic production checkpoint scoped to topic, language and compatible stage code."""
import hashlib
import json
import os
import shutil
import time
import math
from pathlib import Path
def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()
def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def write(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".part")
    temp.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True),encoding="utf8")
    temp.replace(path)
def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError,ValueError,TypeError):
        return None
class Checkpoint:
    def __init__(self,root,topic,language,revision,*,stage_revisions=None):
        def scoped(rev):
            return signature({"topic":topic,"language":language,"revision":rev,"schema":1})
        self.identity=scoped(revision)
        self.root=Path(root)/self.identity
        self.root.mkdir(parents=True,exist_ok=True)
        self._stage_roots={key:Path(root)/scoped(rev) for key,rev in (stage_revisions or {}).items()}
        for folder in self._stage_roots.values():
            folder.mkdir(parents=True,exist_ok=True)
    def _root_for(self,key):
        if key.startswith("picture-") and "long_picture" in self._stage_roots:
            return self._stage_roots["long_picture"]
        if key.startswith(("v6-approved-","v6-packet-","v6-source-")) and "long_reviewed_story" in self._stage_roots:
            return self._stage_roots["long_reviewed_story"]
        if key.startswith("v6-voice-") and "long_voice" in self._stage_roots:
            return self._stage_roots["long_voice"]
        return self._stage_roots.get(key,self.root)
    def get(self,key,identity):
        path=self._root_for(key)/(key+".json")
        if path.is_symlink():
            return None
        data=read(path)
        if isinstance(data,dict) and data.get("identity")==signature(identity):
            if (data.get("value_sha256")!=signature(data.get("value")) or
                    not isinstance(data.get("saved_at"),(float,int)) or
                    not 0<=time.time()-data["saved_at"]<=7*86400):
                return None
            return data.get("value")
        return None
    def put(self,key,identity,value):
        write(self._root_for(key)/(key+".json"),{"identity":signature(identity),"value":value,
              "value_sha256":signature(value),"saved_at":time.time()})
    def store_file(self,key,identity,source,metadata):
        source=Path(source)
        if source.is_symlink() or not source.is_file():
            raise ValueError("Checkpoint source is not a regular file")
        dest=self._root_for(key)/(key+source.suffix)
        if source.resolve()==dest.resolve():
            return dest
        temp=dest.with_suffix(dest.suffix+".part")
        shutil.copyfile(source,temp)
        sha=digest(temp)
        temp.replace(dest)
        self.put(key,identity,{"name":dest.name,"sha256":sha,"metadata":metadata})
        return dest
    def get_file(self,key,identity,suffix):
        data=self.get(key,identity)
        if not isinstance(data,dict) or data.get("name")!=key+suffix:
            return None
        path=self._root_for(key)/data["name"]
        try:
            if not path.is_file() or path.is_symlink() or digest(path)!=data.get("sha256"):
                return None
        except OSError:
            return None
        return path,data.get("metadata",{})
def get_script_part(key,identity):
    root=os.getenv("PURFFLE_SCRIPT_CHECKPOINT")
    data=read(Path(root)/(key+".json")) if root else None
    return data.get("value") if isinstance(data,dict) and data.get("identity")==signature(identity) else None
def put_script_part(key,identity,value):
    root=os.getenv("PURFFLE_SCRIPT_CHECKPOINT")
    if root:
        write(Path(root)/(key+".json"),{"identity":signature(identity),"value":value})


# The production path uses this same Checkpoint store, not a second renderer.
# No credentials, account identifiers or API response caches enter the identity.
_POLICY_KEYS=("PURFFLE_V916_QUALITY","PURFFLE_V9_PILOT","PURFFLE_V93_RETENTION","RESOLUTION","FPS","VISUAL_SOURCES","PURFFLE_STABLE_QUALITY","PURFFLE_THEME_DELIVERY","PURFFLE_DELIVERY_RECOVERY","PURFFLE_AUTONOMOUS_SHORTS",
    "PURFFLE_NO_ATTRIBUTION","PURFFLE_STAGED_VISUAL_REVIEW","PURFFLE_CLIP_THRESHOLD",
    "PURFFLE_DYNAMIC_CROP","PURFFLE_SMART_CROP","PURFFLE_ACTION_WINDOW",
    "PURFFLE_EVIDENCE_ANCHORS","PURFFLE_ANSWER_FIRST_RESEARCH",
    "PURFFLE_THEME_SCRIPT_FIRST","PURFFLE_COVERAGE_FIRST","PURFFLE_SINGLE_SHORTS_PIPELINE",
    "PURFFLE_RELIABLE_MODEL_PROFILE","PURFFLE_SIGLIP_REVIEW","PURFFLE_VLM_SHADOW",
    "PURFFLE_EVENT_THEME_REVIEW","PURFFLE_SHORTS_CENTER_CROP","PURFFLE_SHORTS_PORTRAIT_FIRST",
    "PURFFLE_VLM_REUSE","PURFFLE_QWEN_MULTI_FRAME","PURFFLE_HYBRID_VISUAL_FIRST",
    "PURFFLE_CREATIVE_COMPARE","PURFFLE_LOCAL_LLM","PURFFLE_LOCAL_QUALITY",
    "PURFFLE_CLOUD_MODEL_ROUTER","PURFFLE_NARRATOR_LOCK","LLM_PROVIDER","LLM_MODEL",
    "CANDIDATES_PER_SOURCE","PURFFLE_WRITER_TEAM","PURFFLE_LOCAL_ONLY","PURFFLE_LOCAL_PROFILE","PURFFLE_STRICT_AUDIENCE_TEXT","PURFFLE_SCIENCE_POLICY")
MAX_CLIP_BYTES=512*1024*1024

# Exclude only modules with established stage boundaries. Unknown and
# shared runtime files remain in every fingerprint: fail closed on changes.
_VISUAL_ONLY={"scripts/action_window.py","scripts/footage_search.py",
    "scripts/theme_montage.py","scripts/video_sources.py","scripts/staged_visual_review.py",
    "scripts/siglip_review.py","scripts/visual_language_review.py",
    "data/usgs_public_domain_video_catalog.json","data/freenaturestock_video_catalog.json"}
_WRITER_ONLY={"scripts/simple_story.py","scripts/theme_story.py","scripts/editorial_quality.py","scripts/writer_preflight.py","scripts/claim_ledger.py"}
_RESEARCH_ONLY={"scripts/science_sources.py","scripts/research_fallback.py","scripts/science_fact_guard.py","scripts/question_grounding.py"}

def runtime_fingerprints(root):
    root=Path(root)
    paths=list((root/"scripts").glob("*.py"))+list(root.glob("requirements*.txt"))
    paths += [p for p in (root/"data").rglob("*") if p.is_file()]
    paths += [root/name for name in ("sitecustomize.py",".github/workflows/videos.yml")
              if (root/name).is_file()]
    if not (root/"scripts"/"production_checkpoint.py").is_file():
        raise ValueError("Missing runtime source for stage compatibility")
    hashes={p.relative_to(root).as_posix():digest(p) for p in paths if p.is_file()}
    def subset(excluded):
        return signature({name:value for name,value in hashes.items() if name not in excluded})
    return {"visual":subset(set()),"story":subset(_VISUAL_ONLY),
            "research":subset(_VISUAL_ONLY|_WRITER_ONLY),
            "voice":subset(_VISUAL_ONLY|_WRITER_ONLY|_RESEARCH_ONLY)}

def production_store(topic,settings):
    root=os.getenv("PURFFLE_STAGE_CHECKPOINT_DIR")
    revision=os.getenv("GITHUB_SHA") or os.getenv("PURFFLE_BUILD_SHA")
    if not root or not revision or os.getenv("PURFFLE_RESUME","1")!="1":
        return None
    try:
        from studio_runtime import UPSTREAM_COMMIT
        from local_voice import provenance
        voice=provenance(settings.language)
        policy={"env":{k:os.getenv(k,"") for k in _POLICY_KEYS},
                "upstream":UPSTREAM_COMMIT,"voice":voice["model_sha256"],
                "size":[settings.width,settings.height],"fps":settings.fps,
                "tts":settings.tts_engine}
        fingerprints=runtime_fingerprints(Path(__file__).resolve().parents[1])
        policy_hash=signature(policy)
        def compatible(stage):
            return "stage-v2:"+stage+":"+fingerprints[stage]+":"+policy_hash
        return Checkpoint(root,str(topic),settings.language,compatible("visual"),
            stage_revisions={"research":compatible("research"),
                             "approved-story":compatible("story"),"pending-story":compatible("story"),"voice":compatible("voice")})
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError,ImportError):
        return None

def safe_put(store,key,identity,value):
    if store is not None:
        try:
            store.put(key,identity,value)
        except (OSError,ValueError,TypeError) as exc:
            print("[CHECKPOINT WRITE FAILED]",key,type(exc).__name__,flush=True)

def evidence_data(evidence):
    return {"topic":evidence.topic,"sources":list(evidence.sources),"method":evidence.method}

def evidence_from(value):
    from science_sources import Evidence
    if not isinstance(value,dict) or not isinstance(value.get("sources"),list) or not value["sources"]:
        raise ValueError("Missing source bundle")
    if not all(isinstance(s,dict) and s.get("id") and s.get("url") and
               (s.get("excerpt") or value.get("method")=="curated_editor_reviewed")
               for s in value["sources"]):
        raise ValueError("Incomplete source bundle")
    return Evidence(str(value["topic"]),tuple(value["sources"]),str(value["method"]))

def save_pending_story(store,topic,settings,screenplay,evidence,writer_models):
    """Unapproved narration for a technical review retry, never for TTS."""
    if store is None:
        return
    from dataclasses import asdict
    try:
        safe_put(store,"pending-story",str(topic),{
            "state":"awaiting_review","payload":asdict(screenplay),
            "narration":[str(s.narration) for s in screenplay.scenes],
            "evidence_signature":signature(evidence_data(evidence)),
            "writer_models":sorted(set(writer_models))})
    except (TypeError,ValueError,AttributeError):
        pass

def load_pending_story(store,topic,settings,evidence):
    if store is None:
        return None
    data=store.get("pending-story",str(topic))
    try:
        if (not isinstance(data,dict) or data.get("state")!="awaiting_review" or
                data.get("evidence_signature")!=signature(evidence_data(evidence))):
            return None
        payload=data["payload"]
        if payload.get("topic")!=topic or payload.get("language")!=settings.language:
            return None
        from purffle_shorts import script
        from purffle_shorts.topics import Topic
        from theme_story import use_theme
        from hybrid_visual import use_hybrid
        with use_theme(),use_hybrid():
            screenplay=script.normalize(payload,topic,"facts",settings.language)
        if [str(s.narration) for s in screenplay.scenes]!=data["narration"]:
            return None
        return (screenplay,Topic(topic,"manual"),"resumed_unapproved_story"),data["writer_models"]
    except (RuntimeError,ValueError,TypeError,KeyError,AttributeError,ImportError):
        return None

def save_approved_story(store,topic,settings,screenplay,evidence,quality,search_plan,quality_attempts):
    if store is None or quality.get("state")!="passed":
        return
    # A positive score alone is insufficient: require an all-block material
    # factual verdict, either combined with editing or from a separate review.
    if quality.get("independent_claim_review",{}).get("state")!="passed":
        return
    if os.getenv("PURFFLE_WRITER_TEAM")=="1" and os.getenv("PURFFLE_LOCAL_ONLY")=="1":
        from claim_ledger import validate_saved
        if not validate_saved(quality["independent_claim_review"].get("claim_ledger"),[str(s.narration) for s in screenplay.scenes],evidence):
            return
    from dataclasses import asdict
    try:
        payload=asdict(screenplay)
        if [str(s["narration"]) for s in payload["scenes"]]!=quality["narration"]:
            return
        safe_put(store,"approved-story",str(topic),{"payload":payload,
                 "evidence":evidence_data(evidence),"quality":quality,
                 "quality_attempts":quality_attempts,"plan":search_plan})
        print("[CHECKPOINT] approved narration saved",flush=True)
    except (TypeError,ValueError,KeyError,AttributeError):
        pass

def load_approved_story(store,topic,settings):
    if store is None:
        return None
    data=store.get("approved-story",str(topic))
    if not isinstance(data,dict):
        return None
    try:
        from purffle_shorts import script
        from purffle_shorts.topics import Topic
        from editorial_quality import AUDIENCE_MIN_SCORE,DIMENSIONS,validate_claim_anchors
        from science_fact_guard import validate_unsourced_quantities
        from retention_storyboard import audit_storyboard
        quality=data["quality"]
        verdict=quality["independent_claim_review"]
        if (quality["state"]!="passed" or verdict["state"]!="passed" or
                verdict.get("all_material_claims_supported") is not True or
                verdict.get("exact_answer_supported") is not True or
                not all(quality.get(k) is True for k in ("exact_question_answered",
                    "no_unsupported_or_misleading_claims")) or
                set(quality["scores"])!=set(DIMENSIONS)):
            return None
        if os.getenv("PURFFLE_PARALLEL_RENDER")=="1" or os.getenv("PURFFLE_PARALLEL_WRITER_DIR"):
            if os.getenv("PURFFLE_SCIENCE_POLICY")=="practical" and (
                    quality.get("science_policy")!="practical" or verdict.get("science_policy")!="practical"):
                return None
            from editorial_quality import weighted_score,WEIGHTS
            if (quality.get("weighted_score")!=weighted_score(quality["scores"])
                    or quality.get("weights")!=WEIGHTS or quality["weighted_score"]<85
                    or min(quality["scores"].values())<AUDIENCE_MIN_SCORE):
                return None
        weak={k for k,v in quality["scores"].items() if v<AUDIENCE_MIN_SCORE}
        if quality.get("has_concrete_supported_surprise") is not True:
            weak.update(("surprising_true_fact","hook","curiosity"))
        # Style advisory is independent of whether the all-block fact audit
        # was combined with editing or performed separately. The hard source,
        # exact-answer and full-block checks below remain mandatory.
        if weak and set(quality.get("style_advisory",[]))!=weak:
            print("[CHECKPOINT REJECTED] inconsistent style advisory",flush=True)
            return None
        evidence=evidence_from(data["evidence"])
        payload=data["payload"]
        if payload.get("topic")!=topic or payload.get("language")!=settings.language:
            print("[CHECKPOINT REJECTED] topic or language mismatch",flush=True)
            return None
        from theme_story import use_theme
        from hybrid_visual import use_hybrid
        # The original accepted draft was normalized in theme mode. The
        # legacy normalizer can replace it with a fixed dossier otherwise.
        with use_theme(),use_hybrid():
            screenplay=script.normalize(payload,topic,"facts",settings.language)
        narration=[str(s.narration) for s in screenplay.scenes]
        if narration!=quality["narration"] or not validate_claim_anchors(
                quality.get("claim_anchors"),narration,evidence.sources,topic=topic):
            print("[CHECKPOINT REJECTED] normalization or source anchor mismatch",flush=True)
            return None
        if os.getenv("PURFFLE_WRITER_TEAM")=="1" and os.getenv("PURFFLE_LOCAL_ONLY")=="1":
            from claim_ledger import validate_saved
            from writer_preflight import preflight_issues
            if (not validate_saved(verdict.get("claim_ledger"),narration,evidence)
                    or preflight_issues({"title":str(getattr(screenplay,"title","")),"narration":narration},settings.language)):
                print("[CHECKPOINT REJECTED] invalid claim ledger or writer preflight",flush=True)
                return None
        checks=verdict.get("scene_checks",[])
        if (sorted(c["scene"] for c in checks)!=list(range(1,len(narration)+1)) or
                not all(c["material_claims_supported"] is True for c in checks)):
            print("[CHECKPOINT REJECTED] incomplete material claim verdict",flush=True)
            return None
        validate_unsourced_quantities(screenplay,topic,evidence=evidence)
        audit_storyboard(topic,screenplay,settings.language,editorial_reviewed_path=True)
        return screenplay,Topic(topic,"manual"),"resumed_source_reviewed_story",evidence,data
    except (RuntimeError,ValueError,TypeError,KeyError,AttributeError,ImportError):
        return None

def voice_identity(screenplay,settings):
    from local_voice import provenance
    return {"narration":str(screenplay.narration),"language":settings.language,
            "model_sha256":provenance(settings.language)["model_sha256"]}

def save_voice(store,speech,screenplay,settings):
    if store is None:
        return
    try:
        from studio_runtime import _validate_free_speech
        _validate_free_speech(speech,"piper",settings.language)
        identity=voice_identity(screenplay,settings)
        metadata={"duration":float(speech.duration),"voice":speech.voice,"timing":speech.timing,
                  "provenance":speech.provenance,
                  "words":[{"text":w.text,"start":float(w.start),"end":float(w.end)} for w in speech.words]}
        store.store_file("voice",identity,speech.audio,metadata)
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError):
        pass

def load_voice(store,screenplay,settings):
    if store is None:
        return None
    try:
        import wave
        from purffle_shorts.tts import Speech
        from purffle_shorts.timing import Word,tokenize
        from studio_runtime import _validate_free_speech
        identity=voice_identity(screenplay,settings)
        cached=store.get_file("voice",identity,".wav")
        if not cached:
            return None
        path,m=cached
        with wave.open(str(path),"rb") as wav:
            if abs(wav.getnframes()/wav.getframerate()-float(m["duration"]))>.05:
                return None
        words=[Word(w["text"],float(w["start"]),float(w["end"])) for w in m["words"]]
        speech=Speech(path,words,float(m["duration"]),"piper",m["voice"],m["timing"])
        speech.provenance=m["provenance"]
        _validate_free_speech(speech,"piper",settings.language)
        if (speech.provenance.get("model_sha256")!=identity["model_sha256"] or
                [w.text for w in words]!=tokenize(screenplay.narration,settings.language)):
            return None
        print("[CHECKPOINT RESUMED] original Piper audio and native word timing",flush=True)
        return speech
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,AttributeError,ImportError,EOFError,wave.Error):
        return None

def save_clip(store,topic,item,plan,row,capacity,opening):
    if store is None:
        return
    # Cache only the exact byte stream already approved by the existing
    # visual gates. No signed provider URLs are needed for a local render.
    try:
        from video_sources import LicenseValidator
        lic=row["license"]
        if (not item.extra.get("strict_validated") or row["status"]!="selected" or
                not LicenseValidator.validate(lic) or lic.get("attribution_required") or
                item.source in ("pexels","coverr-video")):
            return
        source=Path(item.path)
        if source.suffix not in (".mp4",".bin",".webm",".mov",".mkv") or source.is_symlink():
            return
        sha=digest(source)
        if sha!=row["sha256"]:
            return
        key="clip-"+sha
        manifest=store.get("clips",topic) or []
        existing=store.get_file(key,topic,source.suffix) if any(
            isinstance(x,dict) and x.get("key")==key for x in manifest) else None
        if existing and float(existing[1].get("capacity",0))>=float(capacity):
            return
        used=sum(x.stat().st_size for x in store.root.glob("clip-*") if x.is_file())
        if not existing and used+source.stat().st_size>MAX_CLIP_BYTES:
            print("[CHECKPOINT] bounded clip storage full",flush=True)
            return
        proof={k:v for k,v in row.items() if k not in ("rejections","editorial_candidates",
                "download_evidence","source_url","downloaded_file")}
        proof["source_url"]=lic["source_page"]
        proof["downloaded_file"]=""
        from studio_runtime import _redact
        proof=json.loads(_redact(json.dumps(proof,ensure_ascii=False,default=str)))
        metadata={"row":proof,"plan":plan,"capacity":float(capacity),
                  "opening":opening if row.get("index")==1 else {},
                  "credit":str(item.credit),"source":item.source,"id":str(item.id)}
        if existing:
            store.put(key,topic,{"name":existing[0].name,"sha256":sha,"metadata":metadata})
        else:
            store.store_file(key,topic,source,metadata)
        manifest=[x for x in manifest if isinstance(x,dict) and x.get("key")!=key]
        manifest.append({"key":key,"suffix":source.suffix})
        store.put("clips",topic,manifest)
    except (OSError,RuntimeError,ValueError,KeyError,TypeError,AttributeError):
        pass

def restored_clips(store,topic,visuals):
    if store is None:
        return
    from video_sources import LicenseValidator
    from geography_policy import scene_requirement,require_geography
    from era_policy import scene_era,footage_allowed
    for entry in (store.get("clips",topic) or [])[:12]:
        try:
            key,suffix=entry["key"],entry["suffix"]
            import re
            if not re.fullmatch(r"clip-[a-f0-9]{64}",key) or suffix not in (".mp4",".bin",".webm",".mov",".mkv"):
                continue
            restored=store.get_file(key,topic,suffix)
            if restored is None:
                continue
            path,m=restored
            row,plan=m["row"],m["plan"]
            lic=row["license"]
            if (row["status"]!="selected" or row["sha256"]!=key[5:] or
                    row["source"] not in visuals.s.visual_sources or row["source"] in ("pexels","coverr-video") or
                    not LicenseValidator.validate(lic) or lic.get("attribution_required") or
                    not footage_allowed(row["source"],scene_era(plan),row["metadata_text"],row.get("recorded_date",""))):
                continue
            from v916_quality import enabled as v916_enabled, prior_visual_issue
            if v916_enabled() and prior_visual_issue(topic,row):
                continue
            from scene_relevance import non_scene_metadata
            if non_scene_metadata(topic,row.get("source_title") or row["metadata_text"]):
                continue
            if row["source"] == "usgs-video":
                from video_sources import usgs_subject_families, usgs_subject_matches
                if (usgs_subject_families(plan["object"]) and
                        not usgs_subject_matches(plan["object"], row["metadata_text"])):
                    continue
            require_geography(scene_requirement(plan,topic),row["metadata_text"])
            cap=float(m["capacity"])
            need=float(row["required_seconds"])
            if not math.isfinite(cap) or cap<=0:
                continue
            quality=visuals.quality.validate(path,need=need)
            from theme_montage import verified_capacity
            if (cap>verified_capacity(quality["duration"],need,quality.get("fps"))+1e-6 or
                    float(quality["duration"])<need or min(int(quality["width"]),int(quality["height"]))<720):
                continue
            item=visuals.registry.MediaItem(row["source"],str(row["id"]),"video",lic["source_page"],
                int(quality["width"]),int(quality["height"]),duration=float(quality["duration"]),
                query=plan["visual_search_query"],rank=0,text=row["metadata_text"],credit=m["credit"])
            if item.key in visuals.used or row["sha256"] in visuals.used_hashes:
                continue
            item.path=path
            item.extra.update(quality=quality,match=row["match"],portrait_layout=row["portrait_layout"],
                start=0.,strict_validated=True,sha256=row["sha256"],original_sha256=row["original_sha256"],
                license=lic,geography_evidence=row.get("geography_evidence",{}))
            row={**row,"quality":quality,"downloaded_file":str(path),"checkpoint_reused":True}
            yield item,plan,row,cap,m.get("opening",{})
        except (OSError,RuntimeError,ValueError,KeyError,TypeError,AttributeError):
            continue

def invalidate_clips(store,topic,hashes):
    if store is None:
        return
    try:
        prior=store.get("clips",topic) or []
        invalid={"clip-"+str(x) for x in hashes}
        kept=[x for x in prior if x.get("key") not in invalid]
        store.put("clips",topic,kept)
        for entry in prior:
            if entry.get("key") in invalid:
                key=entry["key"]
                if key.startswith("clip-") and len(key)==69:
                    for path in store.root.glob(key+".*"):
                        path.unlink(missing_ok=True)
    except (OSError,ValueError,TypeError,AttributeError):
        pass


def save_visual_rejections(store,topic,visuals):
    if store is None:
        return
    # Retain only measured, deterministic technical rejects. Network,
    # exhausted budgets, uncertain model verdicts and unavailable reviews
    # must be allowed to recover on a later attempt.
    rows=getattr(visuals,"_technical_rejections",{})
    safe={str(key):str(reason)[:300] for key,reason in rows.items()
          if str(reason).startswith(("Known source below 720 short side",
                                    "insufficient_native_resolution",
                                    "Known source cannot fill"))}
    safe_put(store,"technical-rejections",topic,safe)

def restore_visual_rejections(store,topic,visuals):
    if store is None:
        return
    rows=store.get("technical-rejections",topic)
    if isinstance(rows,dict):
        visuals._technical_rejections.update({str(k):str(v) for k,v in rows.items()})
