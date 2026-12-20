"""Experimental long-form documentary renderer. Shorts workflow remains untouched."""
import argparse, json, os, re, subprocess, math
from pathlib import Path
from types import SimpleNamespace

OUT = Path("long_video_output")
# B-roll varies by the documentary chapter rather than rotating randomly.
# Scenes must STILL pass a real-frame visual check; text metadata alone is weak.
LONG_CHAPTER_QUERIES = (
    "volcano eruption", "volcanic mountain tectonic plates", "molten lava",
    "lava flowing from volcano", "volcano gas plume", "explosive volcano eruption",
    "lava flow volcano", "volcano seismic monitoring", "volcano eruption smoke",
    "volcanic ash cloud", "lava river", "volcano crater",
    "volcanic landscape after eruption", "volcano aerial",
)
LONG_FALLBACK_QUERIES = ("volcano eruption", "lava flow", "volcano crater", "volcanic ash")
# Genuine modern glacier footage is illustrative of the environment, not
# footage of prehistoric events or scenes from a copyrighted animated film.
FIRE_AND_ICE_QUERIES = (
    "volcano under glacier iceland", "glacier mountain ice aerial",
    "volcano lava eruption", "volcanic lava icy mountain",
    "volcano steam eruption", "glacier ice cave",
    "glacier river flood", "iceland volcano eruption",
    "volcano volcanic ash cloud", "volcano smoke eruption",
    "glacier mountain aerial", "glacier ice sheet",
    "volcano crater aerial", "iceland volcanic mountain",
)
GLACIER_VISUAL_CHAPTERS = frozenset((1, 5, 6, 10, 11, 12))
GLACIER_FALLBACK_QUERIES = (
    "glacier ice mountain", "glacier aerial", "ice glacier",
    "snow glacier mountains", "glacier ice cave",
)


def long_expected_subject(index, topic, chapter=None):
    if isinstance(chapter, dict) and chapter.get("visual_subject"):
        return str(chapter["visual_subject"]).strip().lower()
    from long_script import is_fire_and_ice
    return ("glacier" if is_fire_and_ice(topic)
            and index % 14 in GLACIER_VISUAL_CHAPTERS else "volcano")





def long_visual_queries(index, topic="", chapter=None):
    """Language-neutral English stock keywords for the actual chapter subject."""
    if isinstance(chapter, dict) and chapter.get("visual_search_query"):
        requested = str(chapter["visual_search_query"]).strip()
        subject = str(chapter.get("visual_subject") or "").strip()
        # Search visible chapter subject with a few common real-video tags.
        # All returned footage still passes metadata and local CLIP checks.
        if chapter.get("shared_subject_pool"):
            return list(dict.fromkeys(chapter["pool_queries"]))
        searches = [requested, subject]
        if subject and len(subject.split()) <= 3:
            searches += [subject + " nature", subject + " wildlife"]
        return list(dict.fromkeys(q for q in searches if q))
    from long_script import is_fire_and_ice
    if is_fire_and_ice(topic):
        selected = FIRE_AND_ICE_QUERIES[index % len(FIRE_AND_ICE_QUERIES)]
        fallback = (GLACIER_FALLBACK_QUERIES
                    if long_expected_subject(index, topic) == "glacier"
                    else LONG_FALLBACK_QUERIES)
    else:
        selected = LONG_CHAPTER_QUERIES[index % len(LONG_CHAPTER_QUERIES)]
        fallback = LONG_FALLBACK_QUERIES
    return list(dict.fromkeys((selected, *fallback)))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def run(args, timeout=1800):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"{Path(args[0]).name}: exit {p.returncode}, {p.stderr[-250:]}")
    return p.stdout


def probe(path):
    d = json.loads(run(["ffprobe","-v","error","-show_streams","-show_format",
                        "-of","json",str(path)],60))
    v = next((x for x in d["streams"] if x["codec_type"]=="video"),{})
    a = next((x for x in d["streams"] if x["codec_type"]=="audio"),{})
    return float(d["format"].get("duration",0)), int(v.get("width",0)), int(v.get("height",0)), bool(a)


def words(s):
    return len(re.findall(r"\b[\w'-]+\b",s))


def chapters(topic, language="en"):
    from long_audience import enabled,build
    if enabled():
        return build(topic,language)
    from long_script import build_documentary
    # Preserve the proven English volcano workflow. Mixed-language jobs and
    # other documentary subjects receive genuinely topic-specific outlines.
    if language == "en" and any(
            term in topic.casefold() for term in ("volcano", "volcan", "lava")):
        return build_documentary(topic)
    from long_generic import build_multilingual_documentary
    return build_multilingual_documentary(topic, language)

def voice_segments(text):
    """Preserve narration exactly, while keeping 2-6 natural speech segments.

    Merge the shortest adjacent sentences as needed instead of cutting every
    25 words mid-sentence. The approved voice code validates the entire spoken
    transcript and independently validates each real audio segment.
    """
    pieces = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
    while len(pieces) > 6:
        index = min(range(len(pieces)-1),
                    key=lambda k: len(pieces[k]) + len(pieces[k+1]))
        pieces[index:index+2] = [pieces[index] + " " + pieces[index+1]]
    if (not 2 <= len(pieces) <= 6 or
            any(not 10 <= len(piece) <= 350 or words(piece) < 6 for piece in pieces)):
        raise RuntimeError("Narration cannot be segmented safely at sentence boundaries")
    if " ".join(pieces) != " ".join(text.split()):
        raise RuntimeError("Sentence chunking changed the narration")
    return pieces


def real_word_captions(speech, chapter_start):
    """Use the pinned upstream Word.text contract, not Whisper's raw Word.word.

    Strict validation here prevents the late AttributeError previously seen
    after spending several minutes producing private reference audio. Caption
    times are checked directly against real voice WAV samples; never guessed.
    """
    duration = float(speech.duration)
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError("long_voice_contract: invalid recorded audio duration")
    raw_words = getattr(speech, "words", None)
    if not raw_words:
        raise RuntimeError("long_voice_contract: no aligned words")
    validated = []
    previous_end = 0.0
    for number, word in enumerate(raw_words, 1):
        text = getattr(word, "text", None)
        start = getattr(word, "start", None)
        end = getattr(word, "end", None)
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError(
                f"long_voice_contract: word {number} missing required upstream Word.text")
        try:
            start, end = float(start), float(end)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                f"long_voice_contract: word {number} lacks real timing") from exc
        if (not math.isfinite(start) or not math.isfinite(end)
                or start < -0.01 or start < previous_end - 0.08
                or end <= start or end > duration + 0.15):
            raise RuntimeError(
                f"long_voice_contract: word {number} timestamps are invalid")
        validated.append((text.strip(), max(0.0, start), end))
        previous_end = end
    captions = []
    for j in range(0, len(validated), 6):
        group = validated[j:j+6]
        captions.append((
            float(chapter_start) + group[0][1],
            float(chapter_start) + group[-1][2],
            " ".join(word[0] for word in group)
        ))
    return captions


def narrate(data,work,language="en",checkpoint=None,scene_groups=None,*,enforce_total=True,key_prefix="voice"):
    if language not in ("en","de"):
        raise RuntimeError("Only English or German long documentaries are supported")
    from local_voice import synthesize as piper_synthesize
    from long_audience import enabled,MIN_SECONDS,MAX_SECONDS
    adaptive=enabled()
    low_seconds=15 if adaptive else 20
    audios, lines, offset=[],[],0.0
    for i,c in enumerate(data):
        text=c["narration"]
        from local_voice import provenance
        identity=[text,language,provenance(language)["model_sha256"]]
        key=f"{key_prefix}-{i+1:02d}"
        saved=checkpoint.get_file(key,identity,".wav") if checkpoint else None
        if saved:
            import wave
            path,info=saved
            try:
                with wave.open(str(path),"rb") as wav:
                    duration=wav.getnframes()/wav.getframerate()
                if not low_seconds<=duration<=110 or abs(duration-info["duration"])>.02:
                    saved=None
            except (OSError,ValueError,KeyError,wave.Error,EOFError):
                saved=None
        if saved and scene_groups is not None and not info.get("groups"):
            saved=None
        if saved:
            captions=info["captions"]
            if scene_groups is not None:
                scene_groups[i]=info["groups"]
            print(f"[VOICE RESUME] chapter={i+1}",flush=True)
        else:
            speech=piper_synthesize(text,work/f"voice-{i+1}",SimpleNamespace(language=language))
            from studio_runtime import _validate_free_speech
            _validate_free_speech(speech, "piper", language)
            if (not Path(speech.audio).is_file() or not speech.words
                    or not low_seconds<=speech.duration<=110):
                raise RuntimeError(f"Chapter {i+1} {language} voice invalid")
            duration=float(speech.duration)
            captions=real_word_captions(speech,0.)
            path=Path(speech.audio)
            groups=None
            if scene_groups is not None:
                from long_sentence_plan import timed_groups
                try:
                    groups=timed_groups(text,speech.words,duration)
                except ValueError as exc:
                    print("[TIMED ALIGNMENT UNAVAILABLE]",i+1,str(exc),flush=True)
                scene_groups[i]=groups
            if checkpoint:
                path=checkpoint.store_file(key,identity,path,{"duration":duration,"captions":captions,"groups":groups})
        audios.append((path,duration))
        lines.extend((offset+a,offset+b,line) for a,b,line in captions)
        offset+=duration
        print(f"[VOICE] language={language} chapter={i+1}/{len(data)} "
              f"seconds={duration:.1f}",flush=True)
    minimum,maximum=(MIN_SECONDS,MAX_SECONDS) if adaptive else (540,660)
    if enforce_total and not minimum<=offset<=maximum:
        raise RuntimeError(
            f"Real {language} narration duration={offset:.1f}s "
            f"outside {minimum}-{maximum}s; no silent padding")
    return audios,lines,offset


def srt_time(t):
    ms=round(t*1000)
    h,ms=divmod(ms,3600000)
    m,ms=divmod(ms,60000)
    s,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# Only pre-existing, permission-screened real MP4 sources. No scraping,
# premium/synthetic material, bypassing credentials, or fake
# stock. Try Pixabay first; Wikimedia and NASA require no API keys.
LONG_STOCK_PROVIDERS = (
    "pixabay", "wikimedia-video", "nasa-video",
    "coverr-video", "archive-video", "europeana-video", "nps-video",
    "usgs-video", "freenaturestock-video",
)


def confirm_long_stock_sources(registry):
    """Fail before narration if no known real-video provider is enabled.

    A working Pixabay
    credential or an existing open public video catalog is sufficient.
    """
    ready = set(getattr(registry, "enabled", [])) & set(LONG_STOCK_PROVIDERS)
    if not ready:
        raise RuntimeError(
            "long_stock_preflight: no licensed real-video source available; "
            "enable Pixabay or public Wikimedia/NASA video catalogs")
    return sorted(ready)


def long_visual_verifier(path, metadata, need, *, matcher=None,
                         expected_subject="volcano", visual_query=None, subject_pool=False):
    """Reject mismatched real frames even when provider keywords say 'volcano'.

    This screening is only for 10-minute documentaries. Shorts keep their
    existing visual selection engine, untouched. Acceptable volcanic imagery
    must show an observable volcano, lava or ash; a road or bridge alone is not
    suitable footage for a volcano film.
    """
    from media_validation import SceneMatcher, SceneSpec, ValidationError
    matcher = matcher if matcher is not None else SceneMatcher(threshold=.22)
    details = str(metadata or "").casefold()
    if visual_query:
        subject, query = expected_subject, str(visual_query)
    elif expected_subject == "glacier":
        # Only real glacier footage; do not confuse general snow or a mountain
        # roadway with a continental ice sheet.
        subject, query = "glacier", "glacier ice mountain"
    elif "lava" in details or "magma" in details:
        subject, query = "lava", "molten lava flowing"
    elif "ash" in details and ("volcan" in details or "erupt" in details):
        subject, query = "volcano", "volcanic ash eruption plume"
    else:
        subject, query = "volcano", "volcano mountain eruption"
    spec = SceneSpec(main_character="", object=subject, action="ambient",
                     visual_search_query=query)
    if subject_pool:
        # The caller independently requires the exact source-named visible
        # subject. Ambient/action tags are not evidence of real-frame content.
        from hybrid_visual import use_hybrid
        with use_hybrid():
            result=matcher.match(path,spec,metadata=metadata,duration=need)
        if result.get("verification")!="local_clip_screening":
            raise ValidationError("Long documentary visual-verifier proof missing")
        result["visual_role"]="illustrative_subject_only"
        return result
    try:
        result = matcher.match(path, spec, metadata=metadata, duration=need)
        result["visual_role"] = "direct_chapter_match"
    except ValidationError as exc:
        # An uploaded whale video can be tagged only "humpback whale", not
        # "humpback whale migration". Only metadata-missing actions may
        # fall back to illustrative B-roll of that exact visible subject.
        # Still require a complete subject match and real-frame CLIP proof.
        if not visual_query or "metadata" not in str(exc).lower():
            raise
        generic = SceneSpec(
            main_character="", object=subject, action="ambient",
            visual_search_query=subject)
        if SceneMatcher.metadata_score(generic, metadata) < 1.0:
            raise
        result = matcher.match(path, generic, metadata=metadata, duration=need)
        result["visual_role"] = "illustrative_subject_only"
    if result.get("verification") != "local_clip_screening":
        raise ValidationError("Long documentary visual-verifier proof missing")
    return result


def find_stock(index, chapter_seconds, seen, work, registry=None, topic="",
               bank=None, reused=None, chapter=None, single_shot=False, collect_partial=False):
    """Pick real licensed HD footage: new sources first, verified unused spans last.

    A prior 10-minute Fire and Ice run failed at chapter 13 despite 12 fully
    rendered chapters: only Pixabay was enabled, 21 real-frame CLIP rejections
    occurred during 25 download attempts for the chapter, and the hard cap
    exhausted one query before testing the broader fallback terms.

    Spread a fixed candidate budget fairly across distinct search queries.
    After exhausting NEW clips, a source from another chapter may be reused
    ONCE, but only from a not-yet-played part of that same real video, and
    only after local CLIP re-verifies frames from that exact later segment.
    Reuse is explicitly recorded in credits. No static filler or blind reuse.
    """
    from media_validation import VideoDownloader, QualityValidator, reject_offtopic_science_source, download_hd_variant
    from video_sources import ProviderRegistry
    reg = registry if registry is not None else ProviderRegistry()
    dl = VideoDownloader(
        cache_dir=work/"downloads", max_bytes=175*1024*1024,
        max_cache_bytes=5*1024**3, min_free_bytes=2*1024**3,
    )
    val = QualityValidator(min_short_side=720)
    chosen, attempted = [], set()
    from long_visual_quality import enabled as clean_enabled,metadata_rejection,inspect as inspect_clean,near_duplicate
    clean=clean_enabled() and collect_partial
    if clean:
        if not hasattr(reg,"_long_clean_signatures"):
            reg._long_clean_signatures=[]
        if not hasattr(reg,"_long_clean_rejects"):
            reg._long_clean_rejects=set()
    from long_audience import enabled,allocate_picture_seconds
    adaptive=enabled() and not single_shot
    shared=bool(collect_partial and chapter and chapter.get("shared_subject_pool"))
    attempts, max_attempts, max_per_query, max_per_provider = (0, 14, 8, 2) if single_shot else (0, 60, 24, 3)
    if adaptive:
        max_attempts,max_per_query,max_per_provider=90,30,5
        if collect_partial:
            max_attempts,max_per_query,max_per_provider=(160,45,14) if shared else (48,20,5)
    if shared and os.getenv("PURFFLE_V9_PILOT")=="1":
        # A round must not keep revalidating the same failed download.
        max_attempts,max_per_query,max_per_provider=(24,8,4) if chapter.get("reserve_bank") else (75,24,8)
        if not hasattr(reg,"_v9_candidate_attempts"):
            reg._v9_candidate_attempts={}
    expected_subject = long_expected_subject(index, topic, chapter)
    from era_policy import scene_era, footage_allowed
    era = scene_era(chapter)
    from geography_policy import scene_requirement,scoped_queries,require_geography
    required_regions=(chapter["required_regions"] if single_shot and chapter and "required_regions" in chapter
                      else scene_requirement(chapter,topic))
    for query in scoped_queries(long_visual_queries(index, topic, chapter),required_regions):
        query_attempts = 0
        providers=LONG_STOCK_PROVIDERS
        if shared and os.getenv("PURFFLE_V9_PILOT")=="1":
            rotation=(index-100)%len(providers)
            providers=providers[rotation:]+providers[:rotation]
        if query.startswith("commons-category:"):
            providers=("wikimedia-video",)
        for provider in providers:
            provider_attempts = 0
            try:
                if shared:
                    reg._long_search_page=int(chapter.get("search_page",1))
                candidates = reg.search(provider, query)
                if shared:
                    # Provider registry prioritizes portrait sources for Shorts;
                    # long-form must prioritize the available HD landscape encodes.
                    candidates=sorted(candidates,key=lambda x:(int(getattr(x,"width",0) or 0)>=1280 and int(getattr(x,"height",0) or 0)>=720 and int(getattr(x,"width",0) or 0)>=int(getattr(x,"height",0) or 0),min(int(getattr(x,"width",0) or 0),int(getattr(x,"height",0) or 0))),reverse=True)
                    candidates=[x for x in candidates if (x.source,str(x.id)) not in seen and (x.source,str(x.id)) not in attempted]
                candidates=candidates[:120 if shared else 40]
            except Exception as exc:
                print("[LONG PROVIDER UNAVAILABLE]", provider, type(exc).__name__, flush=True)
                continue
            for candidate in candidates:
                if provider_attempts >= max_per_provider:
                    break
                key = (candidate.source, str(candidate.id))
                if key in seen or key in attempted or (clean and key in reg._long_clean_rejects):
                    continue
                if shared and os.getenv("PURFFLE_V9_PILOT")=="1" and reg._v9_candidate_attempts.get(key,0)>=2:
                    continue
                if clean and metadata_rejection(candidate.text):
                    reg._long_clean_rejects.add(key)
                    print("[LONG CLEAN METADATA REJECT]",provider,candidate.id,flush=True)
                    continue
                if not footage_allowed(provider, era, candidate.text, candidate.extra.get("recorded_date","")):
                    print("[LONG ERA REJECT]",provider,candidate.id,flush=True)
                    continue
                labels = candidate.text.lower()
                if chapter and chapter.get("visual_subject"):
                    terms = tuple(x for x in expected_subject.split()
                                  if len(x) >= 3)
                else:
                    terms = (("glacier", "glacial", "ice sheet")
                             if expected_subject == "glacier"
                             else ("volcan", "lava", "magma", "eruption", "crater"))
                actual_subject=expected_subject
                if shared:
                    from long_coverage import stock_subject
                    actual_subject=stock_subject(topic,labels)
                    if not actual_subject:
                        continue
                elif not any(term in labels for term in terms):
                    continue
                if query_attempts >= max_per_query or attempts >= max_attempts:
                    break
                attempted.add(key)
                if shared and os.getenv("PURFFLE_V9_PILOT")=="1":
                    reg._v9_candidate_attempts[key]=reg._v9_candidate_attempts.get(key,0)+1
                query_attempts += 1
                provider_attempts += 1
                attempts += 1
                try:
                    geo=require_geography(required_regions,candidate.text)
                    reject_offtopic_science_source(topic, candidate.text)
                    path, q = download_hd_variant(candidate, dl, val,
                        need=chapter_seconds+.05 if single_shot else 0,
                        segment_seconds=max(15.,chapter_seconds+1 if single_shot else chapter_seconds/3+1),
                        check=lambda x: int(x["width"]) >= 1280 and int(x["height"]) >= 720)
                    duration = float(q["duration"])
                    if (int(q["width"]) < 1280 or int(q["height"]) < 720
                            or (duration < 2.5 if adaptive else duration * 1.5 < chapter_seconds / 4)):
                        continue
                    visual_span = min(duration-.1,12.0) if adaptive else min(duration, chapter_seconds if single_shot else chapter_seconds / 3)
                    if clean:
                        visual_span=min(visual_span,9.5)
                    if shared:
                        visual=long_visual_verifier(path,candidate.text,visual_span,
                            expected_subject=actual_subject,visual_query=actual_subject,subject_pool=True)
                    elif chapter and chapter.get("visual_search_query"):
                        visual = long_visual_verifier(
                            path,candidate.text,visual_span,
                            expected_subject=expected_subject,
                            visual_query=chapter["visual_search_query"])
                    else:
                        visual = long_visual_verifier(
                            path,candidate.text,visual_span,
                            expected_subject=expected_subject)
                    crop_check=None
                    if single_shot or adaptive:
                        from long_sentence_plan import crop_proof
                        from media_validation import SceneMatcher
                        crop_check=crop_proof(path,visual_span,actual_subject,
                            actual_subject if collect_partial else chapter["visual_search_query"],SceneMatcher(threshold=.22))
                    clean_proof=None
                    if clean:
                        try:
                            clean_proof=inspect_clean(path,visual_span,actual_subject)
                            if near_duplicate(clean_proof["signature"],reg._long_clean_signatures):
                                raise ValueError("long_broll_near_duplicate")
                        except ValueError as exc:
                            reg._long_clean_rejects.add(key)
                            print("[LONG CLEAN REJECT]",provider,candidate.id,str(exc),flush=True)
                            continue
                    lic = candidate.extra["license"]
                    credit = {
                        "source": candidate.source, "id": candidate.id,
                        "creator": lic["creator"], "license": lic["id"],
                        "license_url": lic["url"],
                        "attribution_required": bool(lic.get("attribution_required")),
                        "source_page": lic["source_page"], "query": query,
                        "metadata_text": str(candidate.text)[:400],
                        "recorded_date": candidate.extra.get("recorded_date",""),
                        "era_policy": era,
                        "geography_evidence":geo,
                        "subject": actual_subject, "chapter": index+1,
                        "visual_check": visual["verification"],
                        "visual_score": visual.get("visual_score"),
                        "visual_role": visual.get("visual_role", "direct_chapter_match"),
                        "download_evidence": candidate.extra.get("download_evidence", {"mode":"full_download"}),
                        "reused": False, "source_offset_seconds": 0.0,
                    }
                    if single_shot:
                        credit.update(landscape_crop_proof=crop_check,shot_seconds=chapter_seconds,media_type="video",
                            narration_group=chapter["index"],spoken_text=chapter["narration"],
                            start_frame=chapter["start_frame"],end_frame=chapter["end_frame"])
                    if adaptive:
                        if collect_partial:
                            from long_coverage import check_landscape_black
                            # Native landscape source is screened again after the exact 16:9 crop.
                            check_landscape_black(path,visual_span)
                        credit.update(landscape_crop_proof=crop_check,media_type="video",verified_capacity=visual_span)
                        if shared:
                            credit["visual_role"]="illustrative_subject_only"
                    if clean_proof:
                        credit["clean_broll"]=clean_proof
                        reg._long_clean_signatures.append(clean_proof["signature"])
                    seen.add(key)
                    chosen.append((path, duration, credit))
                    if single_shot:
                        return chosen
                    if adaptive:
                        allocation=allocate_picture_seconds([x[2]["verified_capacity"] for x in chosen],chapter_seconds)
                        if allocation is not None and len(chosen)>=3:
                            for item,seconds in zip(chosen,allocation):
                                item[2]["shot_seconds"]=seconds
                            print("[LONG V2 COVERAGE]",index+1,len(chosen),round(chapter_seconds,2),flush=True)
                            return chosen
                    elif len(chosen) >= 4:
                        return chosen
                except Exception as ex:
                    # Include bounded diagnostic reason, not provider tokens/URLs.
                    print("[LONG STOCK REJECT]", type(ex).__name__,
                          str(ex).splitlines()[0][:160], flush=True)
                finally:
                    if collect_partial and os.getenv("PURFFLE_V913_RECOVERY")=="1":
                        from long_coverage import clear_round_downloads
                        clear_round_downloads(work,retain=[x[0] for x in chosen])
            if query_attempts >= max_per_query or attempts >= max_attempts:
                break
        if attempts >= max_attempts:
            break
    if adaptive:
        if collect_partial:
            return chosen
        allocation=allocate_picture_seconds([x[2]["verified_capacity"] for x in chosen],chapter_seconds)
        if allocation is not None:
            for item,seconds in zip(chosen,allocation): item[2]["shot_seconds"]=seconds
            return chosen
        raise RuntimeError(f"long_real_coverage_insufficient chapter={index+1} verified={sum(x[2]['verified_capacity'] for x in chosen):.1f}s need={chapter_seconds:.1f}s")
    if single_shot:
        raise RuntimeError("No verified real video for timed group")
    # 3 clips each need enough unique motion for their chapter share.
    usable = [c for c in chosen
              if c[1] * 1.5 >= chapter_seconds / 3]
    if len(usable) >= 3:
        return usable[:3]

    # The previously validated source bank is restricted to the same visual
    # subject, distinct clips, and UNUSED footage from each original source.
    # This fallback must not silently weaken local CLIP image matching.
    bank = bank if bank is not None else []
    reused = reused if reused is not None else set()
    recoveries = []
    for old_path, old_duration, old_credit in reversed(bank):
        if len(usable) + len(recoveries) >= 3:
            break
        if old_credit.get("subject") != expected_subject:
            continue
        if not footage_allowed(old_credit["source"],era,old_credit.get("metadata_text",""),old_credit.get("recorded_date","")):
            continue
        try:
            require_geography(required_regions,old_credit.get("metadata_text",""))
        except ValueError:
            continue
        key = (old_credit["source"], str(old_credit["id"]))
        if key in reused or any(
                (c[2]["source"], str(c[2]["id"])) == key for c in usable):
            continue
        offset = float(old_credit.get("source_end_seconds", old_duration))
        remaining = float(old_duration) - offset
        if remaining * 1.5 < chapter_seconds / 3 or remaining <= 0:
            continue
        preview = work/"reuse_previews"/(
            f"chapter-{index+1:02d}-{len(recoveries)}.mp4")
        preview.parent.mkdir(parents=True, exist_ok=True)
        segment_length = min(remaining, chapter_seconds / 3)
        try:
            run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
                 "-ss", f"{offset:.3f}", "-i", str(old_path),
                 "-t", f"{segment_length:.3f}", "-an",
                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                 str(preview)], 180)
            # The unused section must itself still contain genuine moving HD
            # frames. Validating the entire original source is not sufficient.
            preview_quality = val.validate(preview)
            if (int(preview_quality["width"]) < 1280
                    or int(preview_quality["height"]) < 720
                    or float(preview_quality["duration"]) < segment_length - .5):
                raise RuntimeError("Unused stock portion lacks required HD motion or duration")
            if chapter and chapter.get("visual_search_query"):
                proof = long_visual_verifier(
                    preview,old_credit["metadata_text"],segment_length,
                    expected_subject=expected_subject,
                    visual_query=chapter["visual_search_query"])
            else:
                proof = long_visual_verifier(
                    preview,old_credit["metadata_text"],segment_length,
                    expected_subject=expected_subject)
            credit = {
                **old_credit,
                "chapter": index+1, "reused": True,
                "reused_from_chapter": old_credit["chapter"],
                "source_offset_seconds": round(offset, 3),
                "visual_check": proof["verification"],
                "visual_score": proof.get("visual_score"),
                "visual_role": proof.get("visual_role", "direct_chapter_match"),
            }
            recoveries.append((old_path, old_duration, credit))
        except Exception as ex:
            print("[LONG STOCK UNUSED SPAN REJECT]", type(ex).__name__,
                  str(ex).splitlines()[0][:160], flush=True)
        finally:
            preview.unlink(missing_ok=True)
    if len(usable) + len(recoveries) >= 3:
        selected = (usable + recoveries)[:3]
        for item in selected:
            if item[2].get("reused"):
                reused.add((item[2]["source"], str(item[2]["id"])))
        print(f"[LONG STOCK SELECT] chapter={index+1} new="
              f"{sum(not x[2]['reused'] for x in selected)} "
              f"verified_unused_spans={sum(x[2]['reused'] for x in selected)} "
              f"tried={attempts}", flush=True)
        return selected

    # A last alternative is two distinct new sources, but never slow them
    # more than 1.5x and never fill missing footage by freezing frames.
    pairs = [c for c in usable if c[1] * 1.5 >= chapter_seconds / 2]
    if len(pairs) >= 2:
        return pairs[:2]

    # Completion-first, still real footage: a single sufficiently LONG
    # independently licensed, HD, moving and CLIP-screened video can cover
    # this chapter without black filler, fabricated stock or frame freezes.
    # Less varied visually than three shots, but safer than discarding the
    # entire ten-minute documentary after a successful real-clip match.
    single = next((c for c in sorted(
        chosen, key=lambda c: c[1], reverse=True)
        if c[1] * 1.5 >= chapter_seconds), None)
    if single is not None:
        print(f"[LONG STOCK SINGLE CLIP] chapter={index+1} "
              f"licensed_clips=1 source_duration={single[1]:.1f}s "
              "subject_verified=True", flush=True)
        single[2]["completion_fallback"] = "one_verified_long_moving_clip"
        return [single]
    raise RuntimeError(
        f"long_stock_insufficient_chapter_{index+1}: "
        f"{len(usable)} new usable clips, {len(recoveries)} independently "
        f"verified unused stock spans (tried={attempts}); need 3 distinct "
        "usable segments or 2 long distinct clips. "
        "No off-topic or unverified clips accepted.")


def render_scene(i,audio,duration,stock,work):
    shotdir=work/f"shots-{i:02d}"
    shotdir.mkdir(parents=True,exist_ok=True)
    files=[]
    wanted=duration/len(stock)
    for j,(path,srcdur,credit) in enumerate(stock):
        wanted=float(credit.get("shot_seconds",duration/len(stock)))
        credit["screen_seconds"]=wanted
        credit.setdefault("media_type","video")
        dest=shotdir/f"shot-{j:02d}.mp4"
        if credit.get("media_type")=="photo":
            if os.getenv("PURFFLE_LONG_REAL_VIDEO_ONLY")=="1":
                raise RuntimeError("long_real_video_required: still photo fallback disabled")
            run(["ffmpeg","-hide_banner","-nostdin","-y","-loglevel","error",
                "-loop","1","-framerate","30","-i",str(path),"-frames:v",str(round(wanted*30)),
                "-an","-vf","scale=1920:1080,setsar=1,format=yuv420p","-threads","2",
                "-c:v","libx264","-preset","veryfast","-crf","25",str(dest)],600)
            files.append(dest)
            continue
        offset=float(credit.get("source_offset_seconds", 0))
        available=srcdur-offset
        if available <= 0:
            raise RuntimeError("Verified footage has no unused motion")
        factor=max(1.0,wanted/available)
        if factor>1.5:
            raise RuntimeError("Insufficient real motion for scene")
        dest=shotdir/f"shot-{j:02d}.mp4"
        vf=(f"setpts={factor:.6f}*(PTS-STARTPTS),"
            "scale=1920:1080:force_original_aspect_ratio=increase,"
            "crop=1920:1080,fps=30,format=yuv420p")
        run(["ffmpeg","-hide_banner","-nostdin","-y","-loglevel","error",
             "-ss",f"{offset:.3f}","-i",str(path),"-t",f"{wanted:.3f}",
             "-an","-vf",vf,
             "-c:v","libx264","-preset","veryfast","-crf","25",str(dest)],900)
        # Keep precise source ranges for safe later B-roll reuse.
        credit["source_end_seconds"]=round(min(srcdur,offset+wanted/factor),3)
        files.append(dest)
    manifest=shotdir/"concat.txt"
    manifest.write_text("\n".join("file '"+str(x.resolve())+"'" for x in files)+"\n")
    output=work/f"chapter-{i:02d}.mp4"
    run(["ffmpeg","-hide_banner","-nostdin","-y","-loglevel","error",
         "-f","concat","-safe","0","-i",str(manifest),"-i",str(audio),
         "-t",f"{duration:.3f}","-map","0:v:0","-map","1:a:0",
         "-c:v","copy","-c:a","aac","-b:a","160k",str(output)],900)
    return output


def finish(scene_paths,subtitles,target,work):
    # Keep original timed captions as a *separate optional SRT file*, never
    # as a default or burned-in MP4 subtitle stream. Some FFmpeg/MP4 muxers
    # re-enable disposition=default even when explicitly passed "0".
    if not Path(subtitles).is_file():
        raise RuntimeError("Long documentary SRT sidecar is missing")
    manifest=work/"all-scenes.txt"
    manifest.write_text("\n".join("file '"+str(x.resolve())+"'" for x in scene_paths)+"\n")
    stitched=work/"stitched.mp4"
    run(["ffmpeg","-hide_banner","-nostdin","-y","-loglevel","error",
         "-f","concat","-safe","0","-i",str(manifest),"-c","copy",str(stitched)],1500)
    run(["ffmpeg","-hide_banner","-nostdin","-y","-loglevel","error",
         "-i",str(stitched),"-map","0:v:0","-map","0:a:0","-c:v","copy",
         "-af","loudnorm=I=-17:TP=-1.5:LRA=11","-c:a","aac","-b:a","192k",
         "-movflags","+faststart",str(target)],1500)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--topic",default="Why do volcanoes erupt?")
    p.add_argument("--language",choices=("en","de"),default="en")
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        assert srt_time(60.53)=="00:01:00,530"
        assert words("Volcanoes can erupt suddenly.")==4
        fake_voice = SimpleNamespace(
            duration=1.0,
            words=[
                SimpleNamespace(text="Volcanoes", start=.10, end=.44),
                SimpleNamespace(text="erupt.", start=.47, end=.83),
            ],
        )
        sample = real_word_captions(fake_voice, 4.0)
        assert len(sample) == 1 and sample[0][2] == "Volcanoes erupt."
        assert sample[0][0] == 4.1 and sample[0][1] == 4.83
        print("Static long-video tests passed")
        return
    from long_generic import check_long_topic
    a.topic = check_long_topic(a.topic, a.language)
    output,work=OUT/"result",OUT/"work"
    output.mkdir(parents=True,exist_ok=True)
    work.mkdir(parents=True,exist_ok=True)
    from long_audience import enabled,CHAPTERS,MIN_SECONDS,MAX_SECONDS
    adaptive=enabled()
    from long_coverage import enabled as coverage_enabled
    v3=coverage_enabled()
    report={"mode":"long_video","status":"failed","mp4":None,"topic":a.topic,
            "language":a.language,"target_duration":600,"resolution":"1920x1080"}
    from production_checkpoint import Checkpoint,digest,write
    revision=os.getenv("GITHUB_SHA") or run(["git","rev-parse","HEAD"],10).strip()
    # Explicit same-policy V9.2 baseline: only verified picture manifests and
    # their checksummed files use the previous revision; story/voice remain new.
    baseline=os.getenv("PURFFLE_LONG_PICTURE_BASELINE","")
    compatible_picture={"82866f1e5daf88de3676ee98b1e02344e9977f3a","4452c9df196d44620e8e8686bcd23bcf369e3a4d"}
    compatible_reviewed={"3319e73db8b064e8a16f80acb40aa5e9d8bee5db","4452c9df196d44620e8e8686bcd23bcf369e3a4d"}
    if os.getenv("PURFFLE_V913_RECOVERY")=="1":
        compatible_picture.add("09ae99e154733aca5697c199e877da26ded7f3a3")
        compatible_reviewed.add("09ae99e154733aca5697c199e877da26ded7f3a3")
    # V9.15 changes only writing policy. Reuse checksum-verified V9.14
    # picture and previously approved story/voice inputs; picture gates unchanged.
    if os.getenv("PURFFLE_V915_TEXT")=="1":
        compatible_picture.add("2214d55f3e6bb1fe104a56d0b475c3bc976be8b7")
        compatible_reviewed.add("2214d55f3e6bb1fe104a56d0b475c3bc976be8b7")
    if baseline in compatible_picture and os.getenv("PURFFLE_V9_PILOT")=="1":
        stage_revisions={"long_picture":baseline}
        reviewed=os.getenv("PURFFLE_LONG_REVIEWED_BASELINE","")
        if reviewed in compatible_reviewed:
            stage_revisions["long_reviewed_story"]=reviewed
        if baseline in {"4452c9df196d44620e8e8686bcd23bcf369e3a4d","09ae99e154733aca5697c199e877da26ded7f3a3","2214d55f3e6bb1fe104a56d0b475c3bc976be8b7"}:
            stage_revisions["long_voice"]=baseline
        if baseline=="09ae99e154733aca5697c199e877da26ded7f3a3":
            stage_revisions.update({"shared-outline":baseline,"shared-references":baseline})
        checkpoint=Checkpoint(OUT/"checkpoints",a.topic,a.language,revision,stage_revisions=stage_revisions)
    else:
        checkpoint=Checkpoint(OUT/"checkpoints",a.topic,a.language,revision)
    os.environ["PURFFLE_SCRIPT_CHECKPOINT"]=str(checkpoint.root)
    stage="preflight"
    try:
        from english_reference_policy import enforce_english_reference_only
        if a.language == "en":
            enforce_english_reference_only("en")
        stage="long_stock_preflight"
        from video_sources import ProviderRegistry
        registry = ProviderRegistry()
        try:
            print("[LONG SOURCES READY]", confirm_long_stock_sources(registry), flush=True)
        except RuntimeError as exc:
            print("[LONG SOURCES FALLBACK]", str(exc), flush=True)
        stage="coverage_first" if v3 else "script"
        identity=[a.topic,a.language]
        pools=None
        if v3:
            from long_coverage import prepare
            text,audio,subs,voice_seconds,pools=prepare(a.topic,a.language,work,output,checkpoint,registry,find_stock,narrate,run)
        else:
            text=checkpoint.get("complete-script",identity)
            if text is None:
                text=chapters(a.topic,a.language)
            else:
                print("[SCRIPT RESUME] complete script",flush=True)
        from long_quality_gate import verify_narration
        preliminary_qa=verify_narration(text,a.language)
        checkpoint.put("complete-script",identity,text)
        save(output/"script.json",{"language":a.language,"chapters":text})
        save(output/"script-quality.json",preliminary_qa)
        stage="fixed_piper_voice"
        scene_groups={} if not adaptive and os.getenv("PURFFLE_TIMED_LONG_SCENES","0")=="1" else None
        if not v3:
            audio,subs,voice_seconds=narrate(text,work,a.language,checkpoint=checkpoint,scene_groups=scene_groups)
        with (output/"captions.srt").open("w",encoding="utf8") as f:
            for j,(start,end,line) in enumerate(subs,1):
                f.write(f"{j}\n{srt_time(start)} --> {srt_time(end)}\n{line}\n\n")
        stage="real_stock"
        used,scenes,credits=set(),[],[]
        from long_still_recovery import render_recovery,stills
        planner_client=None
        visual_plan_report=[]
        stock_bank, reused_source_ids = [], set()
        still_ids, recovery_chapters = set(), []
        failed_chapters=[]
        resumed_chapters=[]
        completed_manifest=[]
        manifest=output/"completed-chapters.json"
        write(manifest,completed_manifest)
        def record_completed(index,path):
            completed_manifest.append({"index":index,"path":str(path.resolve()),"sha256":digest(path)})
            write(manifest,completed_manifest)
        for i,(wav,seconds) in enumerate(audio):
            chapter_identity=[text[i],digest(wav),a.language]
            if os.getenv("PURFFLE_LONG_REAL_VIDEO_ONLY")=="1":
                chapter_identity.append("real_video_only_v1")
            key=f"chapter-{i+1:02d}"
            saved=checkpoint.get_file(key,chapter_identity,".mp4")
            if saved:
                saved_path,info=saved
                try:
                    dur,w,h,audible=probe(saved_path)
                    if abs(dur-seconds)>.75 or (w,h)!=(1920,1080) or not audible:
                        saved=None
                    elif v3:
                        from long_coverage import check_landscape_black
                        check_landscape_black(saved_path)
                except Exception:
                    saved=None
            if saved:
                chapter_credits=info["credits"]
                scenes.append(saved_path)
                credits.extend(chapter_credits)
                for credit in chapter_credits:
                    source_id=(credit["source"],str(credit["id"]))
                    if credit.get("media_type")=="photo":
                        still_ids.add(source_id)
                    else:
                        used.add(source_id)
                if info["recovery"]:
                    recovery_chapters.append(i+1)
                resumed_chapters.append(i+1)
                record_completed(i+1,saved_path)
                print(f"[CHAPTER RESUME] {i+1}/{len(text)}",flush=True)
                continue
            used_before=set(used)
            still_before=set(still_ids)
            reused_before=set(reused_source_ids)
            was_recovery=False
            timed_plan=None
            if scene_groups is not None:
                try:
                    from long_sentence_plan import plan_chapter
                    if not scene_groups.get(i):
                        raise RuntimeError("Missing aligned groups")
                    plan_identity=[text[i],scene_groups[i],a.topic]
                    timed_plan=checkpoint.get(f"visual-plan-{i+1:02d}",plan_identity)
                    if timed_plan is None:
                        if planner_client is None:
                            from long_llm import get_long_client
                            planner_client=get_long_client()
                        timed_plan=plan_chapter(planner_client,scene_groups[i],text[i],a.topic)
                        checkpoint.put(f"visual-plan-{i+1:02d}",plan_identity,timed_plan)
                    visual_plan_report.append({"chapter":i+1,"groups":timed_plan,"state":"planned"})
                except Exception as plan_error:
                    print("[TIMED PLAN UNAVAILABLE]",i+1,type(plan_error).__name__,flush=True)
                    timed_plan=None
                    was_recovery=True
                    visual_plan_report.append({"chapter":i+1,"state":"chapter_level_review_only"})
                save(output/"timed-visual-plan.json",visual_plan_report)
            try:
                if timed_plan:
                    clips=[]
                    for shot in timed_plan:
                        try:
                            clip=find_stock(i,shot["seconds"],used,work,registry=registry,
                                            topic=a.topic,chapter=shot,single_shot=True)[0]
                        except Exception as shot_error:
                            print("[TIMED SHOT VIDEO RETRY]",i+1,shot["index"],type(shot_error).__name__,flush=True)
                            # A full-length stock clip can be unavailable even
                            # when two independently screened shorter clips exist.
                            # Only use the split if both cover the measured group.
                            split=[]
                            first_frames=(shot["end_frame"]-shot["start_frame"])//2
                            if first_frames>=60:
                                split_start=shot["start_frame"]
                                for part_end in (split_start+first_frames,shot["end_frame"]):
                                    part={**shot,"start_frame":split_start,"end_frame":part_end,
                                          "seconds":(part_end-split_start)/30}
                                    try:
                                        item=find_stock(i,part["seconds"],used,work,registry=registry,
                                                        topic=a.topic,chapter=part,single_shot=True)[0]
                                        split.append(item)
                                    except Exception:
                                        break
                                    split_start=part_end
                            if len(split)==2:
                                clips.extend(split)
                                continue
                            for item in split:
                                used.discard((item[2]["source"],str(item[2]["id"])))
                            if os.getenv("PURFFLE_LONG_REAL_VIDEO_ONLY")=="1":
                                raise RuntimeError("long_real_video_required: no complete verified moving shot") from shot_error
                            print("[TIMED SHOT PHOTO RECOVERY]",i+1,shot["index"],flush=True)
                            photos=stills({**shot,"topic":a.topic},i*10+shot["index"],work,still_ids,
                                         size=(1920,1080),limit=1,require_verified=True)
                            path,credit=photos[0]
                            credit.update(chapter=i+1,shot_seconds=shot["seconds"],narration_group=shot["index"],
                                spoken_text=shot["narration"],start_frame=shot["start_frame"],end_frame=shot["end_frame"])
                            clip=(path,shot["seconds"],credit)
                            was_recovery=True
                        clips.append(clip)
                    visual_plan_report[-1]["state"]="timed_review" if was_recovery else "timed_real_video"
                    save(output/"timed-visual-plan.json",visual_plan_report)
                elif v3:
                    clips=pools[i]
                else:
                    clips=find_stock(i,seconds,used,work,registry=registry,topic=a.topic,
                                     bank=stock_bank,reused=reused_source_ids,chapter=text[i])
                stage=f"render_chapter_{i+1}"
                scene=render_scene(i+1,wav,seconds,clips,work)
                stock_bank.extend(c for c in clips if not c[2].get("reused") and c[2].get("media_type")!="photo")
                chapter_credits=[c[2] for c in clips]
            except Exception as exc:
                print("[LONG CHAPTER RECOVERY]", i+1, type(exc).__name__, flush=True)
                stage=f"recover_chapter_{i+1}"
                try:
                    if timed_plan or os.getenv("PURFFLE_LONG_REAL_VIDEO_ONLY")=="1":
                        raise RuntimeError("Real moving scene missing; retry from checkpoint")
                    scene,chapter_credits=render_recovery(
                        i+1,wav,seconds,{**text[i],"topic":a.topic},work,still_ids,run)
                    was_recovery=True
                except Exception as recovery_error:
                    used.intersection_update(used_before)
                    still_ids.intersection_update(still_before)
                    reused_source_ids.intersection_update(reused_before)
                    failed_chapters.append(i+1)
                    (work/f"chapter-{i+1:02d}.mp4").unlink(missing_ok=True)
                    print(f"[CHAPTER DEFERRED] {i+1} {type(recovery_error).__name__}",flush=True)
                    continue
            try:
                dur,w,h,audible=probe(scene)
                if abs(dur-seconds)>.75 or (w,h)!=(1920,1080) or not audible:
                    raise RuntimeError("chapter checkpoint failed duration/HD/audio")
                run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(scene),"-f","null","-"],240)
                if v3:
                    from long_coverage import check_landscape_black
                    check_landscape_black(scene)
                saved_path=checkpoint.store_file(key,chapter_identity,scene,
                    {"credits":chapter_credits,"recovery":was_recovery})
                scenes.append(saved_path)
                credits.extend(chapter_credits)
                record_completed(i+1,saved_path)
                if was_recovery:
                    recovery_chapters.append(i+1)
            except Exception as check_error:
                used.intersection_update(used_before)
                still_ids.intersection_update(still_before)
                reused_source_ids.intersection_update(reused_before)
                failed_chapters.append(i+1)
                Path(scene).unlink(missing_ok=True)
                print(f"[CHAPTER DEFERRED] {i+1} {type(check_error).__name__}",flush=True)
                continue
            print(f"[RENDER] {i+1}/{len(text)}",flush=True)
            stage="real_stock"
        report.update(resumed_chapters=resumed_chapters,failed_chapters=failed_chapters,
                      completed_chapters=len(scenes))
        save(output/"credits.json",credits)
        if failed_chapters or len(scenes)!=(len(text) if v3 else CHAPTERS if adaptive else 14):
            raise RuntimeError("documentary has missing chapters; verified completed chapters saved: "+str(failed_chapters))
        if os.getenv("PURFFLE_LONG_REAL_VIDEO_ONLY")=="1" and any(c.get("media_type","video")!="video" for c in credits):
            raise RuntimeError("long_real_video_required: nonvideo source in final credits")
        stage="final_mp4"
        final=output/"long-video.mp4"
        finish(scenes,output/"captions.srt",final,work)
        duration,width,height,audible=probe(final)
        minimum,maximum=(MIN_SECONDS,MAX_SECONDS) if adaptive else (540,660)
        if v3:
            from long_coverage import MIN_SECONDS as minimum,MAX_SECONDS as maximum
        if not (minimum<=duration<=maximum and width==1920 and height==1080 and audible):
            raise RuntimeError("Final video failed measured duration/1080p/audio validation")
        stage="full_timeline_qa"
        from output_qa import validate_timeline
        full_qa=validate_timeline(final,output/"captions.srt",
            expected_size=(1920,1080),expected_duration=voice_seconds,
            expected_text=' '.join(c['narration'] for c in text))
        save(output/"output-qa.json",full_qa)
        save(output/"credits.json",credits)
        from video_first_policy import media_mix
        mix=media_mix(credits)
        save(output/"media-mix.json",mix)
        report["media_mix"]=mix
        from long_quality_gate import verify_finished
        publishing_qa=({**preliminary_qa,
            "publication_quality":"review_mixed_media",
            "photo_uses":sum(c.get("media_type")=="photo" for c in credits),
            "illustration_uses":sum(c.get("media_type")=="illustration" for c in credits),
            "recovery_chapters":recovery_chapters}
            if recovery_chapters else verify_finished(final,text,credits,language=a.language))
        save(output/"documentary-quality.json",publishing_qa)
        report.update(status="review" if recovery_chapters else "ok",mp4="long-video.mp4",duration=duration,
                      clips=len(credits),narration_duration=voice_seconds,
                      reused_unused_segments=sum(bool(c.get("reused")) for c in credits),
                      new_unique_sources=len({
                          (c["source"], str(c["id"])) for c in credits
                          if not c.get("reused")
                      }),
                      audio_target_lufs=-17,
                      burnt_in_subtitles=False,
                      subtitle_track="separate_srt_sidecar_only",
                      visual_verification="mixed_media_review" if recovery_chapters else "local_clip_screening",
                      illustrative_subject_clips=sum(
                          c.get("visual_role") == "illustrative_subject_only" for c in credits),
                      note=("Contains photo recovery or chapter-level visual fallback; review before publishing." if recovery_chapters else "All clips pass metadata + local CLIP screening. Illustrative B-roll is not exact footage of narrated events."))
    except Exception as e:
        report.update(status="failed",mp4=None,stage=stage,error=(type(e).__name__+": "+str(e))[:800])
        # A technically invalid final must not be exported as a review movie.
        (output/"long-video.mp4").unlink(missing_ok=True)
        # A fixed 602-second file with seven repeated sentences is NOT
        # a valid documentary. Do not silently turn errors into fake success.
        # The workflow will preserve any independently screened real footage
        # chapters and report the original cause honestly.
        raise
    finally:
        save(output/"report.json",report)


if __name__=="__main__":
    main()
