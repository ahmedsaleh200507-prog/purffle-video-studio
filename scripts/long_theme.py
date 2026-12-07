"""Independent landscape theme montage for long documentaries.

Uses existing licensed video providers and local frame checks. Search chapter
themes, never individual spoken sentences. No images, loops, time stretch,
or script changes. Select only from actually verified candidate intervals.
"""
import os
import time
from pathlib import Path

def native_landscape(q):
    w,h=int(q["width"]),int(q["height"])
    return w>=1920 and h>=1080 and min(w,h*16/9)>=1920-1e-6 and min(h,w*9/16)>=1080-1e-6

def theme_queries(chapter):
    subject=chapter["visual_subject"].strip()
    return list(dict.fromkeys([chapter["visual_search_query"],subject,subject+" close up",
                               subject+" wide shot",subject+" moving"]))

def preview_coverage(rows,bank,seconds,chapter_index,subject):
    """Reuse only an already screened real interval, never invent seconds.
    Repetition is a labeled preview compromise, not production quality.
    """
    import math
    if not math.isfinite(seconds) or seconds<=0:
        raise ValueError("invalid preview speech duration")
    available=[r for r in bank if r[2]["subject"]==subject and Path(r[0]).is_file()]
    if not available:
        raise RuntimeError("no licensed verified real footage for preview")
    fresh=list(rows)
    remaining=seconds
    selected=[]
    used=set()
    # Distribute cuts to cover narration exactly, at normal source speed.
    cuts=max(1,math.ceil(seconds/7.))
    target=seconds/cuts
    cursor=0
    while remaining>1e-6:
        pool=fresh if fresh else available
        path,span,original=pool.pop(0) if fresh else pool[cursor%len(pool)]
        cursor+=1
        if span<=0:
            raise ValueError("invalid verified interval")
        cut=min(remaining,target,span)
        # Use the verified interval only. Mark repeated uses honestly.
        key=(original["source"],str(original["id"]))
        reused=not any(r[2]["id"]==original["id"] and r[2]["source"]==original["source"] for r in rows) or key in used
        credit={**original,"chapter":chapter_index,"shot_seconds":cut,
                "source_offset_seconds":0.,"reused":reused,
                "preview_reuse":reused}
        selected.append((path,span,credit))
        used.add(key)
        remaining-=cut
    return selected


def collect_chapter(index,seconds,chapter,topic,seen,work,registry,*,preview_bank=None):
    from long_video import LONG_STOCK_PROVIDERS,long_visual_verifier
    from long_sentence_plan import crop_proof
    from footage_search import discover,topic_source_order
    from media_validation import (VideoDownloader,QualityValidator,SceneMatcher,use_media_deadline,
                                  download_hd_variant,reject_offtopic_science_source)
    from video_sources import LicenseValidator
    from geography_policy import named_regions,specific,scoped_queries,require_geography
    from era_policy import scene_era,footage_allowed
    from hybrid_visual import synthetic_metadata
    from hybrid_subject_guard import animal_metadata_conflict,explicit_subject_metadata_conflict
    from scene_relevance import non_scene_metadata
    from staged_visual_review import graphic_wildlife_metadata,camera_origin_review
    from topic_footage import words
    from theme_montage import choose_best_theme_indices,allocate_durations
    from PIL import ImageOps
    from media_validation import _frame
    from production_checkpoint import digest,write
    subject=chapter["visual_subject"]
    from long_unique_batch import enabled as batch_enabled
    unique=batch_enabled()
    from long_lion_recovery import enabled as lion_recovery_enabled
    recovery=unique and lion_recovery_enabled()
    import long_batch_lessons as learned_policy
    learned=unique and learned_policy.enabled()
    from long_unique_batch import relaxed as relaxed_enabled
    relaxed=learned and relaxed_enabled()
    wide=recovery or learned
    import long_topic_guard as topic_guard
    guarded=learned and topic_guard.enabled()
    if recovery:
        from long_lion_recovery import extra_themes,landscape,choose_coverage
    if unique:
        from long_unique_batch import themes,slot,metadata_ok,subject_guard,fingerprint,collision,remember
    # Preserve explicitly requested location, not a location guessed by a
    # search phrase. Explicit chapter title locations remain binding.
    regions=specific(named_regions(topic)|named_regions(chapter["title"]))
    era=scene_era({"title":chapter["title"],"time":""})
    sources=topic_source_order(topic,[s for s in LONG_STOCK_PROVIDERS if s in registry.enabled])
    if unique:
        theme_pairs=learned_policy.extra_themes(chapter,slot()) if learned else themes(chapter,slot())
        if recovery:
            theme_pairs=list(dict.fromkeys([*extra_themes(chapter),*theme_pairs]))
        queries=[(s,q) for s,raw in theme_pairs for q in scoped_queries([raw],regions)]
    else:
        queries=[(subject,q) for q in scoped_queries(theme_queries(chapter),regions)]
    matcher=(learned_policy.matcher_class() if learned else SceneMatcher)(threshold=.22)
    dl=VideoDownloader(cache_dir=work/"downloads",max_bytes=175*1024*1024,
                       max_cache_bytes=5*1024**3,min_free_bytes=2*1024**3)
    validator=QualityValidator(min_short_side=720 if wide else 1080)
    framing=learned_policy.landscape if learned else landscape if recovery else native_landscape
    deadline=time.monotonic()+(1200 if guarded else 720 if relaxed and preview_bank else 1200 if learned else 1500 if recovery else 900 if unique else 600 if preview_bank is not None and not preview_bank else 180 if preview_bank is not None else 360)
    attempted=set()
    rows=[]
    rejects=[]
    hashes=set()
    wanted=min(24.,max(13.,seconds/3+1)) if learned else min(26.,max(16.,seconds/2+1)) if recovery else min(15.,max(8.,seconds/4+.5)) if unique else min(9.,max(5.,seconds/7+.5))
    candidate_seen=set(seen)
    max_attempts=180 if wide else 80 if unique else 30
    capacity=lambda:sum(r[1] for r in rows)
    if wide and preview_bank is not None:
        allowed={s for s,q in queries}
        for path,span,credit in sorted(preview_bank,key=lambda x:(x[1],x[2]["theme_rank"]),reverse=True):
            if credit["subject"] in allowed and Path(path).is_file() and not collision(candidate_seen,credit["source"],credit["id"],credit["sha256"],tuple(credit["frame_dhash"])):
                rows.append((path,span,{**credit,"chapter":index+1}))
                remember(candidate_seen,credit)
                hashes.add(credit["sha256"])
                if (capacity()>=seconds and (not learned or sum(min(r[1],7.) for r in rows)>=seconds)) or len(rows)>=12:
                    break
    # Prefer six-to-nine-second actual moving intervals and compare surplus
    # choices when measured chapter speech already has sufficient coverage.
    for subject,query in queries:
        if time.monotonic()>=deadline or len(rows)>=12:
            break
        if capacity()>=seconds and (recovery or (learned and sum(min(r[1],7.) for r in rows)>=seconds) or (not learned and len(rows)>=min(12, max(3,int(seconds/(9 if unique else 5))+1)))):
            break
        offers=[]
        for source,items in discover(registry,sources,[query],min(deadline,time.monotonic()+18)):
            offers.extend(items)
        offers.sort(key=lambda i:(not bool(words(subject)&words(i.text)),
            i.width<1920 or i.height<1080,sources.index(i.source),i.rank))
        tries=0
        for item in offers:
            key=(item.source,str(item.id))
            if key in candidate_seen or key in attempted or item.kind!="video":
                continue
            if len(rows)>=12 or (recovery and capacity()>=seconds) or (learned and sum(min(r[1],7.) for r in rows)>=seconds) or tries>=(24 if wide else 10 if unique else 6) or len(attempted)>=max_attempts or time.monotonic()>=deadline:
                break
            text=str(item.text)
            if guarded and not topic_guard.metadata_allowed(slot(),subject,text):
                rejects.append({"source":item.source,"id":item.id,"error_type":"TopicMetadataConflict"})
                continue
            if learned and (key in learned_policy.BLOCKED_SOURCES or not learned_policy.actual_metadata(subject,text)):
                continue
            if unique and not metadata_ok(subject,text):
                continue
            lic=item.extra.get("license")
            if (not LicenseValidator.validate(lic) or lic.get("attribution_required")
                    or not words(subject)&words(text) or synthetic_metadata(text)
                    or non_scene_metadata(topic,text) or graphic_wildlife_metadata(topic,text)
                    or animal_metadata_conflict(topic,text) or explicit_subject_metadata_conflict(topic,text)
                    or not footage_allowed(item.source,era,text,item.extra.get("recorded_date",""))):
                continue
            attempted.add(key)
            tries+=1
            try:
                geo=require_geography(regions,text)
                reject_offtopic_science_source(topic,text)
                with use_media_deadline(min(deadline,time.monotonic()+100)):
                    path,q=download_hd_variant(item,dl,validator,need=3.5,
                        segment_seconds=wanted+.5,check=framing,allow_shorter=True)
                    span=min(wanted,float(q["duration"])-.2)
                    if span<3.0 or not framing(q):
                        raise ValueError("insufficient native landscape footage")
                    sha=digest(path)
                    if sha in hashes or ("sha256",sha) in seen:
                        raise ValueError("duplicate verified media bytes")
                    # Use exact chapter theme subject, not a claim that the
                    # stock clip depicts an invisible process or historical event.
                    match=long_visual_verifier(path,text,span,matcher=matcher,expected_subject=subject,visual_query=subject)
                    crop=crop_proof(path,span,subject,subject,matcher)
                    if crop.get("verified") is not True:
                        raise ValueError("missing landscape proof")
                    sig=crop.get("siglip_shadow_review",{})
                    if sig.get("state")=="observed" and sig.get("matching_frames")==0:
                        raise ValueError("independent crop subject contradiction")
                    frames=[ImageOps.fit(_frame(path,t,448,preserve_aspect=True),(448,252))
                            for t in (.15,span*.45,span*.8)]
                    if unique:
                        subject_guard(frames,subject,matcher)
                        if learned and subject=="lion":
                            learned_policy.strong_lion(frames,matcher)
                        fp=fingerprint(frames)
                        if collision(candidate_seen,item.source,item.id,sha,fp):
                            raise ValueError("duplicate source bytes or likely repeated footage")
                    guard_proof=None
                    if guarded:
                        guard_proof=topic_guard.visual_guard(frames,slot(),subject,matcher)
                        topic_guard.screen_dark(path,span)
                    origin=camera_origin_review(frames,subject,matcher._similarities)
                    if origin["state"]=="contradicted":
                        raise ValueError("synthetic or graphic actual crop")
                    # Ranking is an engineering preference after real checks,
                    # not a probability of retention or event proof.
                    score=round(50*min(1.,max(0.,float(match.get("visual_score") or 0))/.35)
                                +25*crop["matching_moments"]/3
                                +15*min(1.,float(q.get("motion_score",0))/20)
                                +10*min(1.,float(q.get("detail_score",0))/30),2)
                    if learned:
                        score+=learned_policy.action_rank(subject,query,frames,matcher)
                hashes.add(sha)
                credit={"source":item.source,"id":item.id,"creator":lic["creator"],"license":lic["id"],
                        "license_url":lic["url"],"source_page":lic["source_page"],"attribution_required":False,
                        "query":query,"subject":subject,"chapter":index+1,"metadata_text":text[:400],
                        "visual_check":"local_clip_screening","visual_score":match.get("visual_score"),
                        "landscape_crop_proof":crop,"camera_origin_review":origin,"geography_evidence":geo,
                        "era_policy":era,"recorded_date":item.extra.get("recorded_date",""),
                        "media_type":"video","visual_role":"illustrative_subject_only","reused":False,
                        "source_offset_seconds":0.,"sha256":sha,"verified_seconds":span,"theme_rank":score}
                if guarded:
                    credit["topic_guard"]=guard_proof
                if unique:
                    credit["frame_dhash"]=list(fp)
                    remember(candidate_seen,credit)
                if wide:
                    credit["source_resolution"]=[int(q["width"]),int(q["height"])]
                    if preview_bank is not None:
                        preview_bank.append((path,span,dict(credit)))
                rows.append((path,span,credit))
                print("[LONG THEME VERIFIED]",index+1,item.source,item.id,round(span,2),score,flush=True)
            except Exception as exc:
                # Avoid recording signed URLs or credentials from transport errors.
                reason=str(exc)
                rejects.append({"source":item.source,"id":item.id,"error_type":type(exc).__name__,
                                **({"reason":reason[:180]} if learned and "http" not in reason.lower() else {})})
        if len(attempted)>=max_attempts:
            break
    report={"chapter":index+1,"theme":subject,"target_seconds":seconds,"candidate_count":len(rows),
            "verified_seconds":sum(r[1] for r in rows),"rejections":rejects,
            "candidates":[{"source":r[2]["source"],"id":r[2]["id"],"seconds":r[1],"rank":r[2]["theme_rank"]} for r in rows]}
    report_path=Path(work)/f"theme-{index+1:02d}.json"
    write(report_path,report)
    if preview_bank is not None and not unique:
        preview_bank.extend(rows)
        if not rows or sum(r[1] for r in rows)+1e-6<seconds:
            selected=preview_coverage(rows,preview_bank,seconds,index+1,subject)
            for path,span,credit in selected:
                seen.update(((credit["source"],str(credit["id"])),("sha256",credit["sha256"])))
            report.update(state="preview_selected_with_reuse",
                          selected_ids=[r[2]["id"] for r in selected],
                          reused_uses=sum(r[2]["reused"] for r in selected),
                          selection_policy="verified_real_intervals_preview_reuse")
            write(report_path,report)
            return selected
    if relaxed and preview_bank is not None and capacity()+1e-6<seconds:
        from long_batch_lessons import shortage_coverage
        selected=shortage_coverage(rows,preview_bank,seconds,index+1,{s for s,q in queries},seen)
        for path,span,credit in selected:
            remember(seen,credit)
        report.update(state="selected_with_labeled_reuse",selected_ids=[r[2]["id"] for r in selected],
                      reused_uses=sum(bool(r[2].get("reused")) for r in selected),
                      longest_cut_seconds=max(r[2]["shot_seconds"] for r in selected),
                      selection_policy="unique_first_then_verified_same_video_reuse")
        write(report_path,report)
        return selected
    if not rows or sum(r[1] for r in rows)+1e-6<seconds:
        raise RuntimeError("long theme has insufficient independently verified video seconds")
    scores=[r[2]["theme_rank"] for r in rows]
    if learned:
        keep,durations=learned_policy.choose_coverage(seconds,rows)
    elif recovery:
        keep,durations=choose_coverage(seconds,rows)
    else:
        keep=choose_best_theme_indices(seconds,[r[1] for r in rows],scores,[r[2]["query"] for r in rows],set(range(len(rows))))
        keep=sorted(keep,key=lambda i:(scores[i],-i),reverse=True)
        durations=allocate_durations(seconds,[rows[i][1] for i in keep])
    selected=[]
    for i,cut in zip(keep,durations):
        path,span,credit=rows[i]
        credit["shot_seconds"]=cut
        if cut>span+1e-6:
            raise RuntimeError("long cut exceeds verified interval")
        seen.update(((credit["source"],str(credit["id"])),("sha256",credit["sha256"])))
        if unique:
            remember(seen,credit)
        selected.append((path,span,credit))
    report.update(state="selected",selected_ids=[r[2]["id"] for r in selected],
                  longest_cut_seconds=max(durations),selection_policy="bounded_verified_theme_combination",
                  independent_visual_timeline=True)
    write(report_path,report)
    return selected
